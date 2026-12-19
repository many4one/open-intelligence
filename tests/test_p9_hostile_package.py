"""Paket 9 (#207), hostile tests first: hidden wording in the free fields of an Auswertungspaket (recipient, purpose,
hosting, the reason of a full text) never reaches the package (P), nor the records the release leaves in the store
(the case's release record and the decision on the output). The stages are named in ``test_p9_hostile_article``.

The last test pins the bytes of the package without anything hidden."""

import pytest

from open_intelligence.cli_common import context
from open_intelligence.knowledge.store import KnowledgeStore
from test_case_package import case, cli, no_network, root  # noqa: F401 - fixtures
from test_p9_hostile_article import H, carries, digests, files
from test_research import EVERYTHING

def hide(root, wording=H):
    knowledge = KnowledgeStore(context(root, "fall"), EVERYTHING)
    claim = knowledge.add_claim(wording, kind="hypothese", rendering="interpretation", actor="tester")
    knowledge.block("claim", claim, reason="privacy", actor="tester")


def stored(root) -> dict[str, bytes]:
    """Every file of the store except the knowledge database, which holds the hidden claim itself."""
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*"))
            if p.is_file() and not p.name.startswith("wissen.")}


def pack(root, out, recipient="Finanzwende", purpose="Hilfestellung zur Recherche", *extra):
    return cli(root, "package", "f", "--out", str(out), "--recipient", recipient, "--purpose", purpose, *extra)


FIELDS = {
    "recipient": lambda root, out: pack(root, out, H),
    "purpose": lambda root, out: pack(root, out, "Finanzwende", H),
    "hosting": lambda root, out: pack(root, out, "Finanzwende", "Hilfestellung zur Recherche", "--hosting", H),
    "full-text reason": lambda root, out: pack(root, out, "Finanzwende", "Hilfestellung zur Recherche",
                                               "--full-text", f"S1={H}"),
}


def test_the_hidden_wording_is_hidden_and_nothing_else_of_the_store_holds_it(root, case):
    hide(root)
    assert carries(stored(root)) == []


@pytest.mark.parametrize("field", sorted(FIELDS))
def test_hidden_wording_in_a_field_of_a_package_reaches_neither_the_package_nor_the_store(root, case, tmp_path,
                                                                                          field):
    hide(root)
    out = tmp_path / "paket"
    FIELDS[field](root, out)
    assert carries(files(out) if out.is_dir() else {}) + carries(stored(root)) == []


PINNED = {   # the state before Paket 9 (eae3319); a change here is a change of what goes out
    "abdeckung.html": "cfe68fd58af376a1",
    "auftrag.json": "e96afe67025b581c",
    "ergebnis.json": "2a1d214f05ab0877",
    "freigabe.html": "99f6d08f00223bfa",
    "freigabe.json": "0d2bb7a3a8ee4873",
    "index.html": "270f0600cfbe37a6",
    "originale/S1-08dda3edc0f2.txt": "08dda3edc0f21fe1",
    "originale/T1-51c296d3d7c5.txt": "51c296d3d7c514aa",
    "paar-S1-T1.html": "785c5f23990d667f",
    "quellen.html": "a839a2ff82dde01a",
    "text-S1.html": "97c8bc850fe5d8a2",
    "text-T1.html": "0fb615543c76dc71",
}


def test_without_anything_hidden_the_package_keeps_its_bytes(root, case, tmp_path):
    out = tmp_path / "paket"
    assert pack(root, out, "Finanzwende", "Hilfestellung zur Recherche", "--hosting", "eigene Seite",
                "--full-text", "S1=Erlaubnis des Verbands per E-Mail vom 21.11.2026") == 0
    got = digests({name: data for name, data in files(out).items() if not name.startswith("kern/")})
    assert got == PINNED
