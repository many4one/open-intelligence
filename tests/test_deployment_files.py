"""Static checks of the container setup; the live persistence test runs in .github/workflows/docker-live.yml."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def test_no_port_is_published_or_exposed():
    assert not re.search(r"^\s*EXPOSE\b", (ROOT / "Dockerfile").read_text(), re.M)
    compose = (ROOT / "compose.yaml").read_text()
    assert not re.search(r"^\s*ports:", compose, re.M) and not re.search(r"^\s*network_mode:\s*host", compose, re.M)


def test_data_lives_in_a_mounted_volume_and_image_runs_unprivileged():
    dockerfile = (ROOT / "Dockerfile").read_text()
    assert "OI_STORE=/data/store" in dockerfile and re.search(r"^USER oi$", dockerfile, re.M)
    assert "uv sync --locked" in dockerfile
    assert "${OI_DATA_DIR:-./data}:/data" in (ROOT / "compose.yaml").read_text()


def test_no_secrets_in_committed_configuration():
    example = (ROOT / ".env.example").read_text()
    for name in ("OI_MODEL_API_KEY", "OI_SEC_USER_AGENT", "DIP_API_KEY", "LOBBYREGISTER_API_KEY", "LDA_API_KEY"):
        assert re.search(rf"^{name}=$", example, re.M)
    ignored = (ROOT / ".dockerignore").read_text().split()
    assert ".env" in ignored and (ROOT / ".gitignore").read_text().split().count(".env") == 1
    for path in ("Dockerfile", "compose.yaml", ".github/workflows/docker-live.yml"):
        text = (ROOT / path).read_text()
        assert not re.search(r"sk-[A-Za-z0-9]{10,}|Bearer [A-Za-z0-9]", text)


def test_workflows_with_external_requests_start_only_manually():
    """Paid model calls and requests to real sources (SEC, GLEIF, registers, DIP, ICIJ) only
    on purpose, never on a pull request or push."""
    for name in ("docker-live", "live-acquisition", "lobby-pilot", "source-pilot", "ftm-compat"):
        workflow = (ROOT / f".github/workflows/{name}.yml").read_text()
        triggers = workflow.split("\non:\n", 1)[1].split("\n\n", 1)[0]
        assert triggers.strip() == "workflow_dispatch:", name
