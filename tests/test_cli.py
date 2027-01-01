"""Tests for CLI entry point."""

import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import pytest

from orchestro_cli.cli import main


class TestCLI:
    """Tests for CLI interface."""

    def test_main_missing_scenario(self, capsys):
        """Test CLI with missing scenario file."""
        with patch.object(sys, 'argv', ['orchestro', 'nonexistent.yaml']):
            with pytest.raises(SystemExit) as exc_info:
                main()

            assert exc_info.value.code == 1

            captured = capsys.readouterr()
            assert "not found" in captured.err

    def test_main_with_verbose_flag(self, scenario_file: Path):
        """Test CLI with verbose flag."""
        scenario_file.write_text("""
name: Test
command: echo test
timeout: 10
steps: []
""")

        with patch.object(sys, 'argv', ['orchestro', str(scenario_file), '--verbose']):
            with patch('orchestro_cli.cli.ScenarioRunner', autospec=True) as mock_runner:
                main()

                mock_runner.assert_called_once()
                call_kwargs = mock_runner.call_args[1]
                assert call_kwargs['verbose'] is True

    def test_main_with_workspace(self, scenario_file: Path, temp_workspace: Path):
        """Test CLI with workspace flag."""
        scenario_file.write_text("""
name: Test
command: echo test
timeout: 10
steps: []
""")

        with patch.object(sys, 'argv', [
            'orchestro',
            str(scenario_file),
            '--workspace',
            str(temp_workspace)
        ]):
            with patch('orchestro_cli.cli.ScenarioRunner', autospec=True) as mock_runner:
                main()

                mock_runner.assert_called_once()
                call_kwargs = mock_runner.call_args[1]
                assert call_kwargs['workspace'] == temp_workspace

    def test_main_success(self, scenario_file: Path, capsys):
        """Test successful scenario execution."""
        scenario_file.write_text("""
name: Test
command: echo test
timeout: 10
steps: []
""")

        with patch.object(sys, 'argv', ['orchestro', str(scenario_file)]):
            with patch('orchestro_cli.cli.ScenarioRunner', autospec=True) as mock_runner:
                main()

                captured = capsys.readouterr()
                assert "completed successfully" in captured.out

    def test_main_scenario_failure(self, scenario_file: Path, capsys):
        """Test scenario execution failure."""
        scenario_file.write_text("""
name: Test
command: echo test
timeout: 10
steps: []
""")

        with patch.object(sys, 'argv', ['orchestro', str(scenario_file)]):
            with patch('orchestro_cli.cli.ScenarioRunner', autospec=True) as mock_runner:
                mock_runner.return_value.run.side_effect = Exception("Test error")

                with pytest.raises(SystemExit) as exc_info:
                    main()

                assert exc_info.value.code == 1

                captured = capsys.readouterr()
                assert "failed" in captured.err

    def test_version_flag(self, capsys):
        """Test --version flag."""
        with patch.object(sys, 'argv', ['orchestro', '--version']):
            with pytest.raises(SystemExit) as exc_info:
                main()

            # --version exits with 0
            assert exc_info.value.code == 0

            captured = capsys.readouterr()
            assert "0.2.1" in captured.out


def run_cli(scenario, *args, stdin=""):
    return subprocess.run(
        [sys.executable, "-m", "orchestro_cli.cli", "run", scenario, *args],
        capture_output=True, text=True, input=stdin, timeout=10,
    )


def test_snapshot_cli_workflow(tmp_path):
    scenario = tmp_path / "sample.yaml"
    scenario.write_text("command: [echo, original]\nsteps: []\n")
    snapshots = tmp_path / "snapshots"
    snapshots.mkdir()

    def run(mode, *args, stdin=""):
        return run_cli(scenario, "--snapshot-dir", snapshots, "--snapshot", mode, *args, stdin=stdin)

    missing = run("verify")
    assert missing.returncode == 1
    assert "No snapshot found" in missing.stderr
    assert not list(snapshots.iterdir())

    assert run("record").returncode == 0
    stdout = snapshots / "sample" / "stdout.txt"
    assert stdout.read_text() == "original\n"
    assert run("verify").returncode == 0

    scenario.write_text("command: [echo, changed]\nsteps: []\n")
    report = tmp_path / "mismatch.xml"
    mismatch = run("verify", "--junit-xml", report)
    assert mismatch.returncode == 1
    assert "Output differs" in mismatch.stderr
    assert b"\x1b" not in report.read_bytes()
    failure = ET.parse(report).find(".//failure")
    assert failure is not None
    assert "Output differs" in failure.get("message")
    assert run("record").returncode == 1
    cancelled = run("update", "--snapshot-update-confirm", stdin="n\n")
    assert cancelled.returncode == 1
    assert "Update cancelled" in cancelled.stderr
    assert stdout.read_text() == "original\n"
    assert run("update").returncode == 0
    assert stdout.read_text() == "changed\n"
    assert run("verify").returncode == 0


def test_inline_assertion_cli(tmp_path):
    scenario = tmp_path / "inline.yaml"
    for expected, code in [("hello", 0), ("missing", 1)]:
        scenario.write_text(f"command: [echo, hello]\nsteps:\n  - expect_contains: {expected}\n")
        result = run_cli(scenario)
        assert result.returncode == code
        if code:
            assert "Assertion failed: contains" in result.stderr
            assert "missing" in result.stderr
