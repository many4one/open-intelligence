"""What the connectors tell a source about their user: the program's name and version, nothing else."""
import re
from pathlib import Path

import open_intelligence

SOURCES = Path(open_intelligence.__file__).parent


def test_no_connector_sends_an_address_or_account():
    found = {}
    for path in sorted(SOURCES.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for agent in re.findall(r"""f?["']((?:OpenIntelligence|\{AGENT\})/[^"']*)["']""", text):
            found.setdefault(path.stem, set()).add(agent)
        assert "many4one" not in text, path.name
    assert {"lda", "gleif", "bundestag_hearings", "lobbyregister", "ministry_consultation", "fara",
            "fragdenstaat"} <= set(found)
    wrong = {name: agents for name, agents in found.items()
             if not agents <= {"OpenIntelligence/0.1", "{AGENT}/0.1"}}
    assert not wrong
