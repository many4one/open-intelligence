"""Exercise installed entry points in fresh processes, without services."""

from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


def run_app(command: list[str], cwd: Path, level: str | None = None):
    environment = os.environ.copy()
    environment.pop("OI_LOG_LEVEL", None)
    environment.pop("PYTHONPATH", None)
    if level is not None:
        environment["OI_LOG_LEVEL"] = level
    return subprocess.run(
        command, cwd=cwd, env=environment, capture_output=True, text=True,
        timeout=10, check=False,
    )


@pytest.mark.parametrize("entry_point", ["console", "module"])
def test_installed_startup(entry_point, tmp_path):
    command = (
        [str(Path(sys.executable).with_name("open-intelligence"))]
        if entry_point == "console"
        else [sys.executable, "-m", "open_intelligence"]
    )
    result = run_app(command, tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout == "Open Intelligence bootstrap ready.\n"
    record = json.loads(result.stderr)
    assert record["level"] == "INFO"
    assert record["logger"] == "open_intelligence"
    assert record["message"] == "bootstrap_ready"
    assert datetime.fromisoformat(record["timestamp"]).utcoffset().total_seconds() == 0
    assert list(tmp_path.iterdir()) == []


def test_log_level_configuration(tmp_path):
    result = run_app([sys.executable, "-m", "open_intelligence"], tmp_path, "warning")
    assert result.returncode == 0
    assert result.stdout == "Open Intelligence bootstrap ready.\n"
    assert result.stderr == ""


def test_invalid_configuration_fails_without_echoing_value(tmp_path):
    result = run_app(
        [sys.executable, "-m", "open_intelligence"], tmp_path, "private-invalid-value"
    )
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Configuration error: OI_LOG_LEVEL must be one of:" in result.stderr
    assert "private-invalid-value" not in result.stderr
    assert "bootstrap_ready" not in result.stderr


def test_version(tmp_path):
    result = run_app([sys.executable, "-m", "open_intelligence", "--version"], tmp_path)
    assert result.returncode == 0
    assert result.stdout.strip() == "0.1.0"
    assert result.stderr == ""
