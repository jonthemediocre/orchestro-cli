"""Tests for ScenarioRunner."""

import json
import os
from pathlib import Path

import pytest
import yaml

from orchestro_cli.runner import ScenarioRunner, ScenarioStep, Validation


class TestScenarioStep:
    """Tests for ScenarioStep dataclass."""

    def test_step_creation_with_expect(self):
        """Test creating step with expect pattern."""
        step = ScenarioStep(expect="Ready", timeout=10.0)
        assert step.expect == "Ready"
        assert step.timeout == 10.0
        assert step.send is None

    def test_step_creation_with_send(self):
        """Test creating step with send command."""
        step = ScenarioStep(send="ls -la", note="List files")
        assert step.send == "ls -la"
        assert step.note == "List files"

    def test_step_creation_with_screenshot(self):
        """Test creating step with screenshot."""
        step = ScenarioStep(screenshot="test-screen", timeout=15.0)
        assert step.screenshot == "test-screen"
        assert step.timeout == 15.0


class TestValidation:
    """Tests for Validation dataclass."""

    def test_path_exists_validation(self):
        """Test path_exists validation creation."""
        validation = Validation(type="path_exists", path="/tmp/test.txt")
        assert validation.type == "path_exists"
        assert validation.path == "/tmp/test.txt"

    def test_file_contains_validation(self):
        """Test file_contains validation creation."""
        validation = Validation(
            type="file_contains",
            path="output.log",
            text="Success"
        )
        assert validation.type == "file_contains"
        assert validation.text == "Success"


class TestScenarioRunner:
    """Tests for ScenarioRunner class."""

    def test_init(self, scenario_file: Path, temp_workspace: Path):
        """Test ScenarioRunner initialization."""
        scenario_file.write_text(yaml.dump({
            "name": "Test Scenario",
            "command": "echo test",
            "timeout": 30,
            "steps": []
        }))

        runner = ScenarioRunner(
            scenario_path=scenario_file,
            workspace=temp_workspace,
            verbose=True
        )

        assert runner.scenario_path == scenario_file.resolve()
        assert runner.workspace == temp_workspace.resolve()
        assert runner.verbose is True
        assert runner.spec["name"] == "Test Scenario"

    def test_load_spec(self, scenario_file: Path):
        """Test loading YAML scenario specification."""
        spec = {
            "name": "Test",
            "command": "ls",
            "timeout": 10,
            "steps": [{"send": "test"}]
        }
        scenario_file.write_text(yaml.dump(spec))

        runner = ScenarioRunner(scenario_path=scenario_file)
        assert runner.spec["name"] == "Test"
        assert runner.spec["command"] == "ls"

    def test_parse_steps_with_expect(self, scenario_file: Path):
        """Test parsing steps with expect patterns."""
        spec = {
            "name": "Test",
            "command": "ls",
            "steps": [
                {"expect": "Ready", "timeout": 10},
                {"send": "hello"}
            ]
        }
        scenario_file.write_text(yaml.dump(spec))

        runner = ScenarioRunner(scenario_path=scenario_file)
        steps = runner._parse_steps()

        assert len(steps) == 2
        assert steps[0].expect == "Ready"
        assert steps[0].timeout == 10
        assert steps[1].send == "hello"

    def test_parse_steps_with_pattern_alias(self, scenario_file: Path):
        """Test parsing steps with 'pattern' alias for 'expect'."""
        spec = {
            "name": "Test",
            "command": "ls",
            "steps": [{"pattern": "Ready", "timeout": 5}]
        }
        scenario_file.write_text(yaml.dump(spec))

        runner = ScenarioRunner(scenario_path=scenario_file)
        steps = runner._parse_steps()

        assert steps[0].expect == "Ready"

    def test_parse_steps_with_screenshot(self, scenario_file: Path):
        """Test parsing steps with screenshot."""
        spec = {
            "name": "Test",
            "command": "ls",
            "steps": [{"screenshot": "test-screen", "timeout": 15}]
        }
        scenario_file.write_text(yaml.dump(spec))

        runner = ScenarioRunner(scenario_path=scenario_file)
        steps = runner._parse_steps()

        assert steps[0].screenshot == "test-screen"
        assert steps[0].timeout == 15

    def test_parse_validations(self, scenario_file: Path):
        """Test parsing validation rules."""
        spec = {
            "name": "Test",
            "command": "ls",
            "steps": [],
            "validations": [
                {"type": "path_exists", "path": "test.txt"},
                {"type": "file_contains", "path": "log.txt", "text": "Success"}
            ]
        }
        scenario_file.write_text(yaml.dump(spec))

        runner = ScenarioRunner(scenario_path=scenario_file)
        validations = runner._parse_validations()

        assert len(validations) == 2
        assert validations[0].type == "path_exists"
        assert validations[1].type == "file_contains"

    def test_prepare_env_basic(self, scenario_file: Path):
        """Test environment preparation without workspace."""
        spec = {
            "name": "Test",
            "command": "ls",
            "env": {"TEST_VAR": "test_value"}
        }
        scenario_file.write_text(yaml.dump(spec))

        runner = ScenarioRunner(scenario_path=scenario_file)
        env = runner._prepare_env()

        assert env["TEST_VAR"] == "test_value"
        assert env["VYB_AUTO_SCREENSHOT"] == "1"

    def test_prepare_env_with_workspace(self, scenario_file: Path, temp_workspace: Path):
        """Test environment preparation with workspace isolation."""
        spec = {"name": "Test", "command": "ls"}
        scenario_file.write_text(yaml.dump(spec))

        runner = ScenarioRunner(
            scenario_path=scenario_file,
            workspace=temp_workspace
        )
        env = runner._prepare_env()

        assert "HOME" in env
        assert "VYB_DATA_ROOT" in env
        assert Path(env["HOME"]).exists()
        assert Path(env["VYB_DATA_ROOT"]).exists()

    def test_run_validations_path_exists(self, scenario_file: Path, temp_workspace: Path):
        """Test path_exists validation."""
        spec = {
            "name": "Test",
            "command": "ls",
            "steps": [],
            "validations": [{"type": "path_exists", "path": "test.txt"}]
        }
        scenario_file.write_text(yaml.dump(spec))

        runner = ScenarioRunner(
            scenario_path=scenario_file,
            workspace=temp_workspace
        )

        # Create the expected file
        (temp_workspace / "test.txt").touch()

        # Should not raise
        runner._run_validations({})

    def test_run_validations_path_missing(self, scenario_file: Path, temp_workspace: Path):
        """Test path_exists validation fails when file missing."""
        spec = {
            "name": "Test",
            "command": "ls",
            "steps": [],
            "validations": [{"type": "path_exists", "path": "missing.txt"}]
        }
        scenario_file.write_text(yaml.dump(spec))

        runner = ScenarioRunner(
            scenario_path=scenario_file,
            workspace=temp_workspace
        )

        with pytest.raises(AssertionError, match="Expected path to exist"):
            runner._run_validations({})

    def test_run_validations_file_contains(self, scenario_file: Path, temp_workspace: Path):
        """Test file_contains validation."""
        spec = {
            "name": "Test",
            "command": "ls",
            "steps": [],
            "validations": [
                {"type": "file_contains", "path": "test.txt", "text": "Success"}
            ]
        }
        scenario_file.write_text(yaml.dump(spec))

        runner = ScenarioRunner(
            scenario_path=scenario_file,
            workspace=temp_workspace
        )

        # Create file with expected content
        (temp_workspace / "test.txt").write_text("Test Success Message")

        # Should not raise
        runner._run_validations({})

    def test_run_validations_file_contains_regex(self, scenario_file: Path, temp_workspace: Path):
        """Test file_contains validation with regex."""
        spec = {
            "name": "Test",
            "command": "ls",
            "steps": [],
            "validations": [
                {"type": "file_contains", "path": "test.txt", "text": r"Success.*\d+"}
            ]
        }
        scenario_file.write_text(yaml.dump(spec))

        runner = ScenarioRunner(
            scenario_path=scenario_file,
            workspace=temp_workspace
        )

        (temp_workspace / "test.txt").write_text("Success: 42 records")

        # Should not raise
        runner._run_validations({})

    def test_run_validations_unknown_type(self, scenario_file: Path):
        """Test validation with unknown type."""
        spec = {
            "name": "Test",
            "command": "ls",
            "steps": [],
            "validations": [{"type": "unknown_type"}]
        }
        scenario_file.write_text(yaml.dump(spec))

        runner = ScenarioRunner(scenario_path=scenario_file)

        with pytest.raises(ValueError, match="Unknown validation type"):
            runner._run_validations({})

    def test_missing_command(self, scenario_file: Path):
        """Test scenario without command raises error."""
        spec = {
            "name": "Test",
            "steps": []
        }
        scenario_file.write_text(yaml.dump(spec))

        runner = ScenarioRunner(scenario_path=scenario_file)

        with pytest.raises(ValueError, match="Scenario missing 'command'"):
            runner.run()


def test_snapshot_runner_captures_expect_and_eof(tmp_path):
    scenario = tmp_path / "dialog.yaml"
    scenario.write_text(yaml.safe_dump({
        "name": "exchange",
        "command": ["sh", "-c", 'echo ready; read reply; echo "$reply"; exit 7'],
        "steps": [{"expect": "ready"}, {"send": "answer"}],
    }))
    runner = ScenarioRunner(scenario, snapshot_mode="record", snapshot_dir=tmp_path)
    runner.run()
    snapshot = tmp_path / "exchange"
    assert (snapshot / "stdout.txt").read_text() == "ready\nanswer\n"
    assert json.loads((snapshot / "metadata.json").read_text())["exit_code"] == 7
    assert runner.process.closed


@pytest.mark.parametrize("field,good,bad", [
    ("expect_contains", "key", "absent"),
    ("expect_output", '{"key":42}', "other"),
    ("expect_regex", r"key.*\d+", r"^no"),
    ("expect_not_contains", "error", "key"),
    ("expect_lines", 1, 0),
    ("expect_json", {"key": 42}, {"key": 0}),
    ("expect_code", 7, 0),
])
def test_inline_assertion_runner(tmp_path, field, good, bad):
    scenario = tmp_path / "check.yaml"

    def runner(value):
        scenario.write_text(yaml.safe_dump({
            "command": ["sh", "-c", """echo '{"key":42}'; exit 7"""],
            "steps": [{field: value}],
        }))
        return ScenarioRunner(scenario)

    runner(good).run()
    failing = runner(bad)
    with pytest.raises(AssertionError, match="Step 1 inline assertion failed"):
        failing.run()
    assert failing.process.closed


def test_inline_assertions_same_step_and_follow_up(tmp_path):
    scenario = tmp_path / "shell.yaml"
    scenario.write_text(yaml.safe_dump({
        "command": "bash",
        "steps": [
            {"send": "echo first", "expect_output": "first"},
            {"send": "echo second; false"},
            {"expect_output": "second", "expect_not_contains": "first"},
            {"expect_code": 1},
            {"send": "true", "expect_code": 0, "expect_output": ""},
        ],
    }))
    ScenarioRunner(scenario).run()


def test_inline_assertion_invalid_regex(tmp_path):
    scenario = tmp_path / "invalid.yaml"
    scenario.write_text("command: echo\nsteps:\n  - expect_regex: '['\n")
    result = ScenarioRunner(scenario).validate()
    assert not result["valid"]
    assert any("expect_regex" in error for error in result["errors"])


def test_inline_assertion_read_ahead_and_delayed_eof(tmp_path):
    scenario = tmp_path / "dialog.yaml"
    scenario.write_text(yaml.safe_dump({
        "command": ["sh", "-c", "read x; echo ready; sleep 0.2; echo done"],
        "steps": [{"send": "start"}, {"expect": "ready", "expect_output": "ready\ndone"}],
    }))
    ScenarioRunner(scenario).run()


def test_inline_assertion_drains_split_output_before_next_send(tmp_path):
    scenario = tmp_path / "split.yaml"
    scenario.write_text(yaml.safe_dump({
        "command": ["sh", "-c", "read x; echo first; sleep 0.05; echo second; read y; echo third"],
        "steps": [
            {"send": "a", "expect_contains": "second"},
            {"send": "b", "expect_output": "third"},
        ],
    }))
    ScenarioRunner(scenario).run()


def test_inline_assertions_isolate_consecutive_sends(tmp_path):
    scenario = tmp_path / "dialog.yaml"
    scenario.write_text(yaml.safe_dump({
        "command": ["sh", "-c", 'while read x; do echo "$x"; done'],
        "steps": [
            {"send": "one", "expect_output": "one"},
            {"send": "two", "expect_output": "two"},
            {"control": "d", "expect_code": 0},
        ],
    }))
    ScenarioRunner(scenario).run()
