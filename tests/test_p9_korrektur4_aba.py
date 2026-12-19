"""Paket 9 (#207), Korrektur 4, round 2: a text of a case changed and changed back while an output is made (A, B, A).

The verifier's probe (p9vr4-1): the snapshot of the subject held „Verband sauber“, the build read „Verband: H“ (a
correction after the snapshot), H was hidden, and the label was corrected back before the decision. The decision saw
texts equal to the snapshot, and H left in the package. Now the content is made from the subject's reading only
(``CaseSubject.store``): the build never sees the intermediate text, and the one rule of typed fields is asked for the
reading as well as for the case as stored at the decision."""

import pytest

from open_intelligence.cases import coverage as coverage_mod, package as package_mod
from open_intelligence.cases.store import CaseStore
import dataclasses

from open_intelligence.data.original_store import StoreError
from test_case_package import case, cli, no_network, root  # noqa: F401 - fixtures
from test_p9_hostile_article import H, carries, files
from test_p9_hostile_package import hide, pack
from test_p9_korrektur4_fall import READ, cases, correct, set_label, told


def _changed_in_between(monkeypatch, there, back, *, after=None):
    """``there`` right after the subject is made (allowed: nothing is hidden yet); after the build (``after``, by
    default the package's ``_build``) H is hidden and ``back`` restores the text the snapshot holds."""
    made_subject = CaseStore.output_subject

    def subject(self, name):
        made = made_subject(self, name)
        there()
        return made
    monkeypatch.setattr(CaseStore, "output_subject", subject)
    module, attribute = after or (package_mod, "_build")
    build = getattr(module, attribute)

    def late(*args, **kwargs):
        made = build(*args, **kwargs)
        hide(root_of[0])
        back()
        return made
    monkeypatch.setattr(module, attribute, late)


root_of = []


@pytest.fixture
def searched(root, case):
    root_of[:] = [root]
    cases(root).record_search("f", source="lobbyregister", query="Fondsliste", found=2, taken=1, actor="t")
    return case


def _aba(root, field):
    s1 = cases(root).compared("f")[0]
    if field == "label":
        set_label(root, s1.id, "Verband sauber")
        return (lambda: correct(root, member=s1.id, label=f"Verband: {H}"),
                lambda: correct(root, member=s1.id, label="Verband sauber"))
    if field == "title":
        correct(root, title="Titel sauber")
        return lambda: correct(root, title=f"Titel: {H}"), lambda: correct(root, title="Titel sauber")
    if field == "question":
        correct(root, question="Frage sauber")
        return lambda: correct(root, question=f"Frage: {H}"), lambda: correct(root, question="Frage sauber")
    if field == "search query":
        correct(root, search=1, query="Suche sauber")
        return lambda: correct(root, search=1, query=f"Suche: {H}"), lambda: correct(root, search=1, query="Suche sauber")
    if field == "note":
        correct(root, member=s1.id, note="Notiz sauber")
        return (lambda: correct(root, member=s1.id, note=f"Notiz: {H}"),
                lambda: correct(root, member=s1.id, note="Notiz sauber"))
    raise AssertionError(field)


@pytest.mark.parametrize("field", ["label", "title", "question", "search query", "note"])
def test_a_text_changed_and_changed_back_while_the_package_is_made_never_carries_the_hidden_wording(
        root, searched, tmp_path, monkeypatch, capsys, field):
    there, back = _aba(root, field)
    _changed_in_between(monkeypatch, there, back)
    out = tmp_path / "paket"
    code = pack(root, out)
    # the package was made from the reading, which holds the clean text: it may leave, and carries no H
    assert carries(files(out) if out.is_dir() else {}) == []
    assert H not in told(capsys)
    assert code == 0 and out.is_dir()


# The coverage page shows the title and the searches, never the question (``coverage.build``): a question changed in
# between could not reach it before the fix either, so it is not asked here (Korrektur 5).
@pytest.mark.parametrize("field", ["search query", "title"])
def test_a_text_changed_and_changed_back_while_the_coverage_page_is_made_never_carries_it(root, searched, tmp_path,
                                                                                          monkeypatch, capsys, field):
    there, back = _aba(root, field)
    _changed_in_between(monkeypatch, there, back, after=(coverage_mod, "build"))
    out = tmp_path / "abdeckung.html"
    cli(root, "coverage", "f", "--out", str(out))
    assert not out.exists() or H not in out.read_text(encoding="utf-8")
    assert H not in told(capsys)


def test_a_label_changed_and_changed_back_while_the_order_file_is_made_never_carries_it(root, searched, tmp_path,
                                                                                        monkeypatch, capsys):
    there, back = _aba(root, "label")
    _changed_in_between(monkeypatch, there, back, after=(CaseStore, "shown_order"))
    out = tmp_path / "auftrag.json"
    cli(root, "order", "f", "--output", str(out))
    assert not out.exists() or H not in out.read_text(encoding="utf-8")
    assert H not in told(capsys)


def test_a_reading_that_holds_a_text_hidden_since_refuses_the_package(root, searched, tmp_path, monkeypatch, capsys):
    """The other half: the snapshot itself holds the text (it was allowed then), the text is hidden while the package
    is made and corrected to clean text. The reading the package was made from holds hidden wording: refused."""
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
    assert pack(root, out) != 0 and not out.exists()
    message = told(capsys)
    assert "the label of member" in message and H not in message


def test_the_field_rule_is_asked_for_the_reading_even_when_the_texts_compare_equal(root, searched):
    """Asked directly: the reading holds a label with H, the case as stored now holds the same label (no change), and
    H is hidden after the reading. The decision names the label (a deciding condition of its own, beside the
    comparison of the texts)."""
    from open_intelligence.cases import subjects
    s1 = cases(root).compared("f")[0]
    set_label(root, s1.id, f"Verband: {H}")
    subject = cases(root).output_subject("f")
    subject.made_from(fields={})
    hide(root)
    # the case as stored now answers clean (as if corrected back, compared equal), the reading still holds H
    real = subject._store
    clean = subjects._as_read(real, "f", real.get("f"),
                              [m if m.id != s1.id else dataclasses.replace(m, label="Verband sauber")
                               for m in real.members("f")], real.searches("f"))
    subject._store = clean
    subject._members, subject._texts = subject._now()
    assert "Verband sauber" in str(subject._texts) and any(H in m.label for m in subject.store.members("f"))
    facts = subject.facts(None, READ)
    assert any("the label of member" in obstacle for obstacle in facts.obstacles)


def test_the_reading_is_read_only(root, searched):
    subject = cases(root).output_subject("f")
    with pytest.raises(StoreError):
        subject.store.correct("f", actor="t", authority=READ, title="Über die Lesung")
    with pytest.raises(StoreError):
        subject.store.record_search("f", source="lobbyregister", query="q", found=1, taken=0, actor="t")
    assert cases(root).get("f")["title"] != "Über die Lesung" and len(cases(root).searches("f")) == 1
    for write in ("correct", "add", "remove", "confirm", "record_search", "recording_release", "delete", "decide"):
        with pytest.raises(StoreError):
            getattr(subject.store, write)("f")


def test_the_reading_answers_only_for_its_case_and_from_copies(root, searched):
    subject = cases(root).output_subject("f")
    members = subject.store.members("f")
    members.clear()
    assert subject.store.members("f")
    s1 = cases(root).compared("f")[0]
    correct(root, member=s1.id, label="Neue Bezeichnung")
    assert next(m for m in subject.store.members("f") if m.id == s1.id).label != "Neue Bezeichnung"
    assert next(m for m in cases(root).members("f") if m.id == s1.id).label == "Neue Bezeichnung"


def test_the_local_comparison_view_reads_the_order_from_the_reading(root, searched, tmp_path, monkeypatch, capsys):
    """``case compare``: the order (``auftrag.json``) is made from the subject's reading; a label corrected right
    after the subject was made is not in it, and the decision refuses the view because the texts changed."""
    s1 = cases(root).compared("f")[0]
    made_subject = CaseStore.output_subject

    def subject(self, name):
        made = made_subject(self, name)
        correct(root, member=s1.id, label="Neue Bezeichnung")
        return made
    monkeypatch.setattr(CaseStore, "output_subject", subject)
    seen = []
    from open_intelligence.comparison import run as comparison
    load = comparison.load_order_bytes

    def loaded(raw, *args, **kwargs):
        seen.append(raw)
        return load(raw, *args, **kwargs)
    monkeypatch.setattr(comparison, "load_order_bytes", loaded)
    out = tmp_path / "vergleich"
    assert cli(root, "compare", "f", "--out", str(out)) != 0 and not out.exists()
    assert seen and all(b"Neue Bezeichnung" not in raw for raw in seen)
    assert "changed while the output was made" in told(capsys)


def test_the_reading_sends_every_other_case_to_the_store(root, searched):
    from open_intelligence.cases.store import CaseError
    store = cases(root)
    store.create("g", title="Anderer Fall", actor="t")
    subject = store.output_subject("f")
    store.correct("g", actor="t", authority=READ, title="Anderer Titel")
    assert subject.store.get("g")["title"] == "Anderer Titel"
    assert subject.store.members("g") == [] and subject.store.searches("g") == []
    with pytest.raises(CaseError):
        subject.store.get("nicht-da")


def _child_correct(root, member, label):
    """K4 §5.3: the second writer is another process (``case correct`` on the command line), with a time limit."""
    import os
    import subprocess
    import sys
    child = subprocess.run(
        [sys.executable, "-c", "import sys; from open_intelligence.cases import cli; sys.exit(cli.main(sys.argv[1:]))",
         "correct", "f", "--member", str(member), "--label", label, "--actor", "zweite", "--store", str(root),
         "--workspace", "fall"], capture_output=True, timeout=120, env={**os.environ, "PYTHONPATH": ":".join(sys.path)})
    return child.returncode


def test_a_second_process_changing_a_label_and_back_while_the_package_is_made_never_puts_it_in(
        root, searched, tmp_path, monkeypatch, capsys):
    s1 = cases(root).compared("f")[0]
    set_label(root, s1.id, "Verband sauber")
    done = []
    _changed_in_between(monkeypatch, lambda: done.append(_child_correct(root, s1.id, f"Verband: {H}")),
                        lambda: done.append(_child_correct(root, s1.id, "Verband sauber")))
    out = tmp_path / "paket"
    code = pack(root, out)
    assert done == [0, 0]
    assert carries(files(out) if out.is_dir() else {}) == [] and H not in told(capsys)
    assert code == 0
