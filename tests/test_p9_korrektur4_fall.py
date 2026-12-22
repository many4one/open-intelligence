"""Paket 9 (#207), Korrektur 4, the case world: the owner decisions of 19.12.2026.

- **One definition of a label a person typed** (``CaseStore.typed_label``): its method is MANUAL (``case add``, the
  Redaktion's upload and „Dem Fall zuordnen“) or IMPORTED (``case import`` of a comparison order), or a person
  corrected it (``found_by["label_origin"] == "person"``). The ``[[`` rule of labels (``field_obstacles``) and
  ``marks.labels_by_a_person`` read it.
- **The packing race** (the probe of the Paket 10 scouting, p10s-kritik): ``CaseSubject._now`` also reads the texts of
  the case (title, question, the label, note and link of every member, the query and note of every search), so a text
  corrected while an output is made refuses it: the package, the order file and the coverage page. Also with the
  correction made by a second process."""

import json
import subprocess
import sys

import pytest

from open_intelligence.cases import coverage as coverage_mod, package as package_mod
from open_intelligence.cases.store import CaseStore, FoundBy, Member, Method
from open_intelligence.cli_common import context, operator_authority
from open_intelligence.core.foundation import Operation
from open_intelligence.knowledge import marks as marks_module
from open_intelligence.redaktion.messages import german
from test_case_package import case, cli, no_network, root  # noqa: F401 - fixtures
from test_p9_hostile_article import H, carries, files
from test_p9_hostile_package import hide, pack

READ = operator_authority("tester", {Operation.READ})


def cases(root) -> CaseStore:
    return CaseStore(context(root, "fall"))


def told(capsys) -> str:
    captured = capsys.readouterr()
    return captured.out + captured.err


# -- one definition of a typed label -----------------------------------------------------------------------------------

def member(method, **fields) -> Member:
    return Member(1, "0" * 64, "r", "source", "Etikett", "", "", FoundBy.of(method, **fields), "confirmed", "", "")


@pytest.mark.parametrize("method, typed", [
    (Method.MANUAL, True), (Method.IMPORTED, True), (Method.DIP, False), (Method.LOBBYREGISTER, False),
    (Method.DRAFT_BILL, False), (Method.HEARING, False), (Method.CONSULTATION, False)])
def test_a_label_is_typed_when_it_came_in_by_hand_or_from_an_order(method, typed):
    assert CaseStore.typed_label(member(method)) is typed


@pytest.mark.parametrize("method", list(Method))
def test_a_label_a_person_corrected_is_typed_whatever_its_method(method):
    assert CaseStore.typed_label(member(method, label_origin="person")) is True
    assert CaseStore.typed_label(member(method, label_origin="source")) is (method in (Method.MANUAL, Method.IMPORTED))


def set_method(root, number, method, **fields):
    with cases(root)._db() as db:
        db.execute("UPDATE members SET found_by = ? WHERE id = ?",
                   (json.dumps({"method": method, **fields}), number))


def set_label(root, number, label):
    with cases(root)._db() as db:
        db.execute("UPDATE members SET label = ? WHERE id = ?", (label, number))


@pytest.mark.parametrize("method, refused", [("manual", True), ("imported", True), ("dip-procedure", False),
                                             ("lobbyregister", False)])
def test_the_bracket_rule_of_labels_holds_every_typed_label_and_no_label_of_a_source(root, case, tmp_path, capsys,
                                                                                    method, refused):
    s1 = cases(root).compared("f")[0]
    set_method(root, s1.id, method)
    set_label(root, s1.id, "Verband [[S9]] Stellungnahme")
    obstacles = cases(root).field_obstacles("f", READ)
    named = [o for o in obstacles if o.startswith(f"the label of member {s1.id}")]
    assert bool(named) is refused
    out = tmp_path / "paket"
    capsys.readouterr()
    assert (pack(root, out) != 0) is refused
    assert out.exists() is not refused
    assert "[[S9]]" not in told(capsys)


def test_a_source_label_a_person_corrected_is_held_to_the_bracket_rule(root, case):
    s1 = cases(root).compared("f")[0]
    set_method(root, s1.id, "dip-procedure", label_origin="person")
    set_label(root, s1.id, "Verband [[S9]] Stellungnahme")
    assert any(o.startswith(f"the label of member {s1.id}") for o in cases(root).field_obstacles("f", READ))


@pytest.mark.parametrize("method, fields, typed", [
    ("manual", {}, True), ("imported", {}, True), ("dip-procedure", {}, False),
    ("dip-procedure", {"label_origin": "person"}, True), ("lobbyregister", {}, False)])
def test_labels_by_a_person_reads_the_one_definition(root, case, method, fields, typed):
    s1 = cases(root).compared("f")[0]
    set_method(root, s1.id, method, **fields)
    assert (s1.sha256 in marks_module.labels_by_a_person(context(root, "fall"), "f")) is typed


def test_the_redaktion_upload_and_the_order_import_record_a_typed_method(root, case):
    """What the ways in record (checked, not assumed): ``case import`` records IMPORTED; the Redaktion records
    ``manual`` for its upload and for „Dem Fall zuordnen“ (redaktion/sources.py, redaktion/topics.py)."""
    import inspect
    from open_intelligence.redaktion import sources, topics
    assert {m.found_by.method for m in cases(root).compared("f")} == {Method.IMPORTED}
    for module in (sources, topics):
        assert 'found_by=FoundBy.of("manual")' in inspect.getsource(module)


# -- the packing race --------------------------------------------------------------------------------------------------

def correct(root, **given):
    CaseStore(context(root, "fall")).correct("f", actor="t", authority=READ, **given)


def test_a_label_hidden_and_corrected_while_the_package_is_made_never_leaves(root, case, tmp_path, monkeypatch,
                                                                              capsys):
    """The probe of the Paket 10 scouting: the label repeats a wording; the wording is hidden after the check and
    before the build, and the label is corrected to clean text before the decision. The package was built with the
    old label, so it may not leave."""
    s1 = cases(root).compared("f")[0]
    set_label(root, s1.id, f"Verband: {H}")
    build = package_mod._build

    def late(*args, **kwargs):
        made = build(*args, **kwargs)
        hide(root)
        correct(root, member=s1.id, label="Verband sauber")
        return made
    monkeypatch.setattr(package_mod, "_build", late)
    out = tmp_path / "paket"
    assert pack(root, out) != 0
    assert not out.exists() and carries(files(out) if out.is_dir() else {}) == []
    message = told(capsys)
    assert "a text of case f (its title or question, a label, note or link of a member, or a search) changed " \
           "while the output was made; make it again" in message
    assert H not in message and "sauber" not in message


FIELDS = {
    "title": lambda root, s1: correct(root, title="Neuer Titel"),
    "question": lambda root, s1: correct(root, question="Neue Frage"),
    "label": lambda root, s1: correct(root, member=s1.id, label="Neue Bezeichnung"),
    "note": lambda root, s1: correct(root, member=s1.id, note="Neue Notiz"),
    "link": lambda root, s1: _write(root, "UPDATE members SET link = 'https://example.test/neu' WHERE id = ?", s1.id),
    "search query": lambda root, s1: correct(root, search=1, query="neue Suche"),
    "search note": lambda root, s1: correct(root, search=1, note="neue Notiz"),
    "search added": lambda root, s1: cases(root).record_search("f", source="lobbyregister", query="weitere",
                                                               found=1, taken=0, actor="t"),
}


def _write(root, statement, *values):
    with cases(root)._db() as db:
        db.execute(statement, values)


@pytest.fixture
def searched(root, case):
    cases(root).record_search("f", source="lobbyregister", query="Fondsliste", found=2, taken=1, actor="t", note="n")
    return case


@pytest.mark.parametrize("field", sorted(FIELDS))
def test_any_text_of_the_case_changed_while_the_package_is_made_refuses_it(root, searched, tmp_path, monkeypatch,
                                                                         capsys, field):
    s1 = cases(root).compared("f")[0]
    build = package_mod._build

    def late(*args, **kwargs):
        made = build(*args, **kwargs)
        FIELDS[field](root, s1)
        return made
    monkeypatch.setattr(package_mod, "_build", late)
    out = tmp_path / "paket"
    assert pack(root, out) != 0 and not out.exists()
    assert "changed while the output was made" in told(capsys)


def test_a_package_without_a_change_meanwhile_still_leaves(root, searched, tmp_path):
    out = tmp_path / "paket"
    assert pack(root, out) == 0 and out.is_dir()


def test_a_label_corrected_while_the_order_file_is_made_refuses_it(root, case, tmp_path, monkeypatch, capsys):
    s1 = cases(root).compared("f")[0]
    shown = CaseStore.shown_order

    def late(self, *args, **kwargs):
        order = shown(self, *args, **kwargs)
        correct(root, member=s1.id, label="Neue Bezeichnung")
        return order
    monkeypatch.setattr(CaseStore, "shown_order", late)
    out = tmp_path / "auftrag.json"
    assert cli(root, "order", "f", "--output", str(out)) != 0 and not out.exists()
    assert "changed while the output was made" in told(capsys)


def test_a_note_corrected_while_the_coverage_page_is_made_refuses_it(root, case, tmp_path, monkeypatch, capsys):
    s1 = cases(root).compared("f")[0]
    build = coverage_mod.build

    def late(*args, **kwargs):
        made = build(*args, **kwargs)
        correct(root, member=s1.id, note="Neue Notiz")
        return made
    monkeypatch.setattr(coverage_mod, "build", late)
    out = tmp_path / "abdeckung.html"
    assert cli(root, "coverage", "f", "--out", str(out)) != 0 and not out.exists()
    assert "changed while the output was made" in told(capsys)


def test_a_correction_by_a_second_process_while_the_package_is_made_refuses_it(root, case, tmp_path, monkeypatch,
                                                                                capsys):
    """K4 §5.3: the second writer is another process (``case correct`` on the command line), with a time limit; it
    ends before the decision is asked."""
    s1 = cases(root).compared("f")[0]
    build = package_mod._build
    done = []

    def late(*args, **kwargs):
        made = build(*args, **kwargs)
        child = subprocess.run(
            [sys.executable, "-c", "import sys; from open_intelligence.cases import cli; sys.exit(cli.main(sys.argv[1:]))",
             "correct", "f", "--member", str(s1.id), "--label", "Neue Bezeichnung", "--actor", "zweite",
             "--store", str(root), "--workspace", "fall"],
            capture_output=True, timeout=120, env={**__import__("os").environ, "PYTHONPATH": ":".join(sys.path)})
        done.append(child.returncode)
        return made
    monkeypatch.setattr(package_mod, "_build", late)
    out = tmp_path / "paket"
    assert pack(root, out) != 0 and not out.exists()
    assert done == [0]
    assert next(m for m in cases(root).members("f") if m.id == s1.id).label == "Neue Bezeichnung"
    assert "changed while the output was made" in told(capsys)


def test_the_message_is_german_in_the_redaktion_and_names_no_text():
    message = ("a text of case f (its title or question, a label, note or link of a member, or a search) changed "
               "while the output was made; make it again")
    assert german(message) == ("Ein Text des Falls f (Titel oder Frage, Bezeichnung, Notiz oder Link eines Dokuments "
                               "oder eine Suche) wurde geändert, während die Ausgabe entstand. Bitte erneut erstellen.")
