"""Owner review of the gold standard (review.gold, review.gitsync) without Streamlit: the
102 candidates, assessor precedence and owner decisions, separate status and relevance,
filters, append-only draft decisions across restarts, fail-closed behaviour on changed
gold files and invalid input, and the backup to a review branch (against a local bare
repository, never GitHub). No network, no model."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_documents import no_network, process, root, store  # noqa: E402,F401 (fixtures)

from open_intelligence.review import __main__ as launcher, gitsync, gold as g  # noqa: E402
from test_gold_eval import consistent_report  # noqa: E402
from gold_fixture import reviewed_copy  # noqa: E402  (one gold-evaluation run, as the workflow writes it)

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "eval/gold/v1"


@pytest.fixture
def gold(tmp_path):
    return g.GoldSet.load(reviewed_copy(tmp_path, "reviewed"))     # the state the owner reviewed


@pytest.fixture
def decisions(tmp_path):
    return g.DecisionStore(tmp_path / "decisions.jsonl")


def copy_gold(tmp_path):
    """A repository-shaped copy (<root>/eval/gold/v1 and scripts/) to change files in, in the
    state the owner reviewed."""
    return reviewed_copy(tmp_path)


# -- reading the gold files ---------------------------------------------------------------------

def test_all_candidates_and_owner_decisions_are_shown_without_counting_them_as_confirmed(gold, decisions):
    assert gold.writable and len(gold.ids()) == 102 and gold.ids()[0] == "G1" and gold.ids()[-1] == "G102"
    assert len(g.select(gold, decisions, filter="all")) == 102
    assert g.progress(gold, decisions) == {"total": 102, "confirmed": 0, "rejected": 0, "needs_review": 0, "open": 102,
                                           "stale": 0, "adopted": 0,
                                           "owner_field_decisions": 40, "spans_with_owner_field_decisions": 38,
                                           "final_gold": 0}


def test_precedence_owner_fields_and_disputes(gold):
    v = g.view(gold, "G2")
    assert v["relevance"] == {"claude": 1, "chatgpt": 2, "owner": 2}
    assert (v["relevance_by"], v["relevance_counted"]) == ("owner", 2) and v["owner"] == {"relevance": 2}
    assert v["disputes"] == ["relevance"] and "Bewertungen weichen ab: relevance." in v["warnings"]
    v = g.view(gold, "G1")
    assert v["relevance_by"] == "chatgpt" and v["owner"] == {}
    assert g.view(gold, "G13")["owner"]["question_ids"] == ["de-1", "de-3"]


def test_corrected_wording_tables_and_pdf_pages(gold):
    for sid in ("G53", "G55"):
        v = g.view(gold, sid)
        assert v["span"]["quote"] == v["owner"]["quote"] and v["span"]["quote_corrected_from"]
        assert any("korrigiert" in w for w in v["warnings"])
    cells = [g.view(gold, f"G{n}") for n in range(69, 103)]
    assert all(c["span"]["table"]["id"].startswith("T-21/915-") for c in cells)
    assert {c["span"]["table"].get("caption") for c in cells} == {"Kalenderjahr Anzahl der Fälle",
                                                                  "Finanzielle Rückstellungen nach Instituten"}
    assert len(g.select(gold, g.DecisionStore("/nonexistent/d.jsonl"), filter="tables")) == 40
    v = g.view(gold, "G2")
    assert v["pdf_link"] == "https://dserver.bundestag.de/btd/20/129/2012988.pdf#page=2"
    assert "PDF-Prüfergebnis nicht geladen: Verifikation und ermittelte Seiten unbekannt." in v["warnings"]


def test_ambiguous_quotes_are_warned_about_and_never_resolved(gold, decisions):
    verification = {"G66": {"span_id": "G66", "status": "verified", "level": "L1", "pages": [2], "occurrences": 2,
                            "ambiguous_pages": [[2], [3]]}}
    v = g.view(gold, "G66", verification)
    assert any(w.startswith("MEHRDEUTIG: 2 Fundstellen im PDF") for w in v["warnings"])
    assert "G66" in g.select(gold, decisions, filter="duplicates", verification=verification)
    quote = g.view(gold, "G66")["span"]["quote"]
    originals = {"21/7322": {"text": f"Erste Tabelle\n{quote}\nAnzahl 21 16 17\nZweite Tabelle\n{quote}\nWert"}}
    v = g.view(gold, "G66", originals=originals)
    assert len(v["located"]["matches"]) == 2 and any("2 Fundstellen im DIP-Text" in w for w in v["warnings"])
    assert "G66" in g.select(gold, decisions, filter="duplicates", originals=originals)
    v = g.view(gold, "G1", verification={"G1": {"status": "verified", "pages": [5], "occurrences": 1}})
    assert any("Seitenangaben weichen ab" in w for w in v["warnings"])


# -- decisions ------------------------------------------------------------------------------

def test_status_and_relevance_are_separate_and_relevance_zero_is_not_rejection(gold, decisions):
    written = decisions.add(gold, "G1", relevance=0, comment="nicht einschlägig")
    assert [r["field"] for r in written] == ["relevance", "comment"]
    assert g.progress(gold, decisions)["rejected"] == 0 and g.progress(gold, decisions)["open"] == 102
    decisions.add(gold, "G1", status="needs_review")
    assert g.progress(gold, decisions)["needs_review"] == 1
    decisions.add(gold, "G3", status="rejected")
    stats = g.progress(gold, decisions)
    assert (stats["rejected"], stats["needs_review"], stats["open"]) == (1, 1, 100)
    record = decisions.current("G1")["relevance"]
    assert record["gold_manifest_sha256"] == gold.manifest_sha256 and record["inputs_sha256"] == gold.inputs_sha256
    assert record["reviewer"] == "owner" and record["supersedes"] is None


def test_decisions_survive_a_restart_and_keep_their_history(gold, tmp_path):
    first = g.DecisionStore(tmp_path / "d.jsonl")
    one = first.add(gold, "G5", status="confirmed", relevance=2)
    two = first.add(gold, "G5", status="needs_review")
    reopened = g.DecisionStore(tmp_path / "d.jsonl")                 # a new process after a restart
    assert reopened.current("G5")["status"]["value"] == "needs_review"
    assert reopened.current("G5")["status"]["supersedes"] == one[0]["decision_id"]
    assert [r["field"] for r in reopened.history("G5")] == ["status", "relevance", "status"]
    assert reopened.all()[-1] == two[0]
    with pytest.raises(g.GoldReviewError, match="nichts zu speichern"):   # unchanged: nothing new is written
        reopened.add(gold, "G5", status="needs_review")
    assert len(reopened.all()) == 3


def test_filters_and_navigation(gold, decisions):
    assert g.select(gold, decisions, filter="disputed")[:2] == ["G2", "G8"]
    decisions.add(gold, "G1", status="confirmed")
    decisions.add(gold, "G2", status="needs_review")
    unresolved = g.select(gold, decisions, filter="unresolved")
    assert "G1" not in unresolved and "G2" in unresolved and len(unresolved) == 101
    assert g.next_unresolved(gold, decisions, "G1") == "G2"
    assert g.next_unresolved(gold, decisions, "G102") == "G2"           # wraps around, skips G1
    assert set(g.select(gold, decisions, filter="recent")) == {"G1", "G2"}       # most recently edited first
    assert "G1" not in g.select(gold, decisions, filter="no_owner")
    assert all(gold.span(s)["doc_id"] == "21/7322" for s in g.select(gold, decisions, filter="all", doc_id="21/7322"))
    assert all("de-3" in gold.span(s)["question_ids"] for s in g.select(gold, decisions, filter="all", question="de-3"))
    with pytest.raises(g.GoldReviewError):
        g.select(gold, decisions, filter="unbekannt")


def test_invalid_decisions_are_refused(gold, decisions):
    for kwargs, message in (({"status": "final"}, "Status muss"), ({"relevance": 3}, "Relevanz muss"),
                            ({"relevance": True}, "Relevanz muss"), ({"relevance": "2"}, "Relevanz muss"),
                            ({"status": "confirmed", "reviewer": "x y"}, "Reviewer"),
                            ({"comment": "x" * 5000}, "Kommentar länger")):
        with pytest.raises(g.GoldReviewError, match=message):
            decisions.add(gold, "G1", **kwargs)
    with pytest.raises(g.GoldReviewError, match="unbekannte Stelle"):
        decisions.add(gold, "G999", status="confirmed")
    with pytest.raises(g.GoldReviewError, match="nichts zu speichern"):
        decisions.add(gold, "G1")
    assert decisions.all() == []


def test_a_change_of_a_final_owner_decision_needs_acknowledgement(gold, decisions):
    with pytest.raises(g.GoldReviewError, match="verbindlichen Owner-Entscheidung"):
        decisions.add(gold, "G2", relevance=1)                       # the owner decided 2 for G2
    assert decisions.all() == []
    record, = decisions.add(gold, "G2", relevance=1, acknowledge_owner_change=True)
    assert record["changes_owner_decision"] == {"field": "relevance", "value": 2}
    same, = decisions.add(gold, "G8", relevance=2)                    # equal to the owner's value: no conflict
    assert same["changes_owner_decision"] is None


def test_changed_gold_files_or_duplicate_ids_make_the_review_read_only(tmp_path):
    directory = copy_gold(tmp_path)
    lines = (directory / "candidates.jsonl").read_text(encoding="utf-8").splitlines()
    (directory / "candidates.jsonl").write_text("\n".join(lines + [lines[0]]) + "\n", encoding="utf-8")
    changed = g.GoldSet.load(directory)
    assert not changed.writable and any("not unique" in p for p in changed.problems)
    with pytest.raises(g.GoldReviewError, match="nichts gespeichert"):
        g.DecisionStore(tmp_path / "d.jsonl").add(changed, "G1", status="confirmed")
    (directory / "candidates.jsonl").write_text("\n".join(lines).replace("Cum", "Kum", 1) + "\n", encoding="utf-8")
    edited = g.GoldSet.load(directory)                                # still valid, but not the manifest's bytes
    assert not edited.writable and any("candidates.jsonl changed" in p for p in edited.problems)
    assert not (tmp_path / "d.jsonl").exists()


def test_a_damaged_or_linked_decisions_file_fails_closed(gold, tmp_path):
    path = tmp_path / "d.jsonl"
    store = g.DecisionStore(path)
    store.add(gold, "G1", status="confirmed")
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("{kaputt\n")
    with pytest.raises(g.GoldReviewError, match="kein gültiges JSON"):
        store.all()
    with pytest.raises(g.GoldReviewError):
        store.add(gold, "G2", status="confirmed")
    link = tmp_path / "link.jsonl"
    link.symlink_to(tmp_path / "elsewhere.jsonl")
    with pytest.raises(g.GoldReviewError, match="symbolischer Link"):
        g.DecisionStore(link).add(gold, "G1", status="confirmed")


# -- sources: verification and DIP texts ----------------------------------------------------

class Runner:
    def __init__(self, handler):
        self.handler, self.calls = handler, []

    def __call__(self, command, **kw):
        self.calls.append(command)
        code, out = self.handler(command)
        return subprocess.CompletedProcess(command, code, out, "")


def artifact_runner(runs):
    """A fake GitHub CLI: ``runs`` maps run ids to (verification records, pdfs.json, results.json)."""
    def handler(command):
        if command[:3] == ["gh", "run", "list"]:
            return 0, json.dumps([{"databaseId": r, "headSha": "a" * 40} for r in runs])
        records, pdfs, results = runs[int(command[3])]
        target = Path(command[command.index("-D") + 1])
        (target / "verification.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
        (target / "pdfs.json").write_text(json.dumps(pdfs, ensure_ascii=False))
        (target / "run-1").mkdir()
        (target / "run-1/results.json").write_text(json.dumps(results))
        return 0, ""
    return Runner(handler)


def test_verification_is_taken_only_from_a_run_on_exactly_these_gold_files_corpus_and_pdfs(gold, tmp_path):
    good = consistent_report(gold.directory)
    other = consistent_report(gold.directory)
    other[2]["gold_manifest"]["candidates.jsonl"] = "0" * 64
    runner = artifact_runner({42: other, 41: good})                             # newest first
    meta = g.fetch_verification(tmp_path, gold, runner=runner)
    assert meta["run"] == 41 and [c[3] for c in runner.calls[1:]] == ["42", "41"]   # 42: other gold files, skipped
    loaded, meta = g.load_verification(tmp_path, gold)
    assert len(loaded) == 102 and set(meta) >= {"verification_sha256", "pdfs_sha256", "results_sha256"}
    for name, change in (("gold files", lambda r, p, m: m["gold_manifest"].update({"gold.jsonl": "0" * 64})),
                         ("DIP corpus", lambda r, p, m: m["pipeline"]["documents"]["21/915"].update(sha256_matches=False)),
                         ("PDF file", lambda r, p, m: r[0].update(pdf_sha256="f" * 64)),
                         ("PDF from DIP", lambda r, p, m: p["documents"][0].update(md5_matches_dip=False))):
        bad = consistent_report(gold.directory)
        change(*bad)
        with pytest.raises(g.GoldReviewError, match="passt zu genau diesen Gold-Dateien"):
            g.fetch_verification(tmp_path / name, gold, runner=artifact_runner({43: bad}))
        assert g.load_verification(tmp_path / name, gold) == (None, None)        # nothing kept
    assert "--branch" in runner.calls[0] and runner.calls[0][runner.calls[0].index("--branch") + 1] == "eval/gold-standard"
    every = artifact_runner({42: other, 41: good})
    assert g.fetch_verification(tmp_path / "every", gold, runner=every, branch="*")["run"] == 41
    assert "--branch" not in every.calls[0]                          # every branch: the same check of each run
    with pytest.raises(g.GoldReviewError, match="passt zu genau diesen Gold-Dateien"):
        g.fetch_verification(tmp_path / "every-bad", gold, runner=artifact_runner({42: other}), branch="*")
    with pytest.raises(g.GoldReviewError, match="nicht abgefragt"):
        g.fetch_verification(tmp_path / "x", gold, runner=Runner(lambda c: (1, "")))
    with pytest.raises(g.GoldReviewError, match="kein erfolgreicher Lauf"):
        g.fetch_verification(tmp_path / "x", gold, runner=Runner(lambda c: (0, "[]")))
    with open(tmp_path / "verification.jsonl", "a") as handle:          # the cache was changed afterwards
        handle.write(json.dumps({"span_id": "G1", "status": "verified"}) + "\n")
    assert "verändert (verification.jsonl)" in g.load_verification(tmp_path, gold)[1]["rejected"]
    (tmp_path / "results.json").unlink()                               # a cache from before 30.10
    assert "unvollständig oder verändert" in g.load_verification(tmp_path, gold)[1]["rejected"]


def test_verification_of_another_gold_state_is_not_used(tmp_path):
    directory = copy_gold(tmp_path)
    gold = g.GoldSet.load(directory)
    cache = tmp_path / "cache"
    g.fetch_verification(cache, gold, runner=artifact_runner({41: consistent_report(directory)}))
    assert g.load_verification(cache, gold)[0] is not None
    note = json.loads((directory / "questions.json").read_text(encoding="utf-8"))
    (directory / "questions.json").write_text(json.dumps(note, ensure_ascii=False, indent=2), encoding="utf-8")
    changed = g.GoldSet.load(directory)                               # other bytes: another gold state
    verification, meta = g.load_verification(cache, changed)
    assert verification is None and "other gold files" in meta["rejected"]
    assert g.load_page_layout(cache, meta) == (None, None)             # no page breaks from a rejected run


def test_an_ambiguous_quote_has_no_location_in_the_pdf(gold):
    v = g.view(gold, "G66", {"G66": {"span_id": "G66", "status": "verified", "level": "L1", "occurrences": 2,
                                     "localization": "ambiguous", "pages": None, "ambiguous_pages": [[2], [3]],
                                     "match_class": "NEEDS_MANUAL_REVIEW", "review_reason": "2 matches"}})
    assert v["pdf_ambiguous"] and v["pages_verified"] is None and "#page=" not in (v["pdf_link"] or "")
    # an older report that still names the pages of the first match: not taken as the location
    v = g.view(gold, "G66", {"G66": {"span_id": "G66", "status": "verified", "level": "L1", "occurrences": 2,
                                     "pages": [2], "ambiguous_pages": [[2], [3]]}})
    assert v["pdf_ambiguous"] and v["pages_verified"] is None and "#page=" not in (v["pdf_link"] or "")
    v = g.view(gold, "G17", {"G17": {"span_id": "G17", "status": "verified", "level": "L1", "occurrences": 1,
                                     "localization": "unique", "pages": [1]}})
    assert not v["pdf_ambiguous"] and v["pages_verified"] == [1] and v["pdf_link"].endswith("#page=1")


def test_only_the_labelled_dip_texts_are_kept_after_checking_their_digests(root, tmp_path):
    from test_gold_eval import sealed

    text = "Antwort der Bundesregierung\nBei insgesamt 81 weiteren Fällen wurden 226,7 Mio. Euro zurückgefordert."
    original = store(root, None, json.dumps({"id": "1", "text": text}).encode(), provider="dip", name="1",
                     content_type="application/json")
    other = store(root, None, json.dumps({"id": "2", "text": "Anderes Dokument"}).encode(), provider="dip",
                  name="2", content_type="application/json")
    assert process(root, original.retrieval_id).status == process(root, other.retrieval_id).status == "indexed"
    tar = tmp_path / "corpus.tar"
    with tarfile.open(tar, "w") as archive:
        archive.add(root, arcname="store")
    digest = g._sha256(tar.read_bytes())
    directory = tmp_path / "repo/eval/gold/v1"
    directory.mkdir(parents=True)
    shutil.copytree(ROOT / "scripts", tmp_path / "repo/scripts")
    (directory / "questions.json").write_text(json.dumps({"questions": [{"id": "q1", "question": "x",
                                                                          "required_facts": [["F-a"]]}]}))
    (directory / "documents.json").write_text(json.dumps({"documents": [
        {"doc_id": "21/1", "dip_id": "1", "type": "Antwort", "pdf_url": "https://example.test/1.pdf",
         "text_original": {"corpus": {"release": "corpus-test", "sha256": digest},
                           "retrieval_id": original.retrieval_id, "sha256": original.sha256}}]}))
    (directory / "candidates.jsonl").write_text(json.dumps(
        {"span_id": "G1", "status": "candidate", "question_ids": ["q1"], "fact_id": "F-a", "doc_id": "21/1",
         "dip_id": "1", "quote": "Bei insgesamt 81 weiteren Fällen", "speaker": {"role": "government"},
         "stichtag": None, "number_semantics": [], "supersedes": [], "superseded_by": [], "needs_context": False,
         "context_anchors": []}) + "\n")
    (directory / "gold.jsonl").write_text("")
    (directory / "adjudications.jsonl").write_text("")
    sealed(directory)
    small = g.GoldSet.load(directory)
    assert small.writable, small.problems

    def release(command):
        shutil.copy(tar, Path(command[command.index("-D") + 1]) / "corpus.tar")
        return 0, ""
    cache = tmp_path / "cache"
    assert g.fetch_originals(small, cache, runner=Runner(lambda c: release(c) if c[0] == "gh" else
                                                         (subprocess.run(c).returncode, ""))) == ["21/1"]
    kept = sorted(p.name for p in (cache / "originals").iterdir())
    assert kept == [f"{original.retrieval_id}.json", f"{original.retrieval_id}.original"]   # only the labelled one
    originals, problems = g.load_originals(small, cache)
    assert originals["21/1"]["sha256"] == original.sha256 and problems == []
    located = g.view(small, "G1", originals=originals)["located"]
    assert located["level"] == "L0" and located["matches"][0]["match"] == "Bei insgesamt 81 weiteren Fällen"
    raw = cache / "originals" / f"{original.retrieval_id}.original"
    raw.write_bytes(raw.read_bytes().replace(b"81", b"82"))          # the cached text was changed
    originals, problems = g.load_originals(small, cache)
    assert originals == {} and "passt nicht zum SHA-256" in problems[0]
    tar.write_bytes(b"replaced")                                       # another corpus under the same name
    with pytest.raises(g.GoldReviewError, match="SHA-256"):
        g.fetch_originals(small, tmp_path / "c2", runner=Runner(lambda c: release(c)))


# -- backup to GitHub (here: a local bare repository) --------------------------------------

def git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repos(tmp_path):
    """A working clone with an "origin" bare repository, as in a codespace."""
    bare, work = tmp_path / "origin.git", tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "feat/gold-review-codespaces", str(work)], check=True)
    for key, value in (("user.name", "Owner"), ("user.email", "owner@example.test")):
        git(work, "config", key, value)
    (work / "README.md").write_text("repo\n")
    git(work, "add", "README.md")
    git(work, "commit", "-q", "-m", "start")
    git(work, "remote", "add", "origin", str(bare))
    git(work, "push", "-q", "origin", "feat/gold-review-codespaces")
    return bare, work


def decide(work, line):
    path = work / "eval/gold-review/decisions.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as handle:
        handle.write(line + "\n")
    return path


BRANCH = "gold-review/owner"


def test_backup_commits_only_the_decisions_file_to_the_review_branch(repos):
    bare, work = repos
    head = git(work, "rev-parse", "HEAD")
    path = decide(work, '{"n": 1}')
    assert gitsync.state(work, path, BRANCH)["state"] == "not_in_github"
    result = gitsync.push(work, path, BRANCH, "decisions")
    assert result["state"] == "in_github" and result["commit"] == git(bare, "rev-parse", BRANCH)
    assert git(bare, "show", f"{BRANCH}:eval/gold-review/decisions.jsonl") == '{"n": 1}'
    assert git(work, "rev-parse", "HEAD") == head and git(work, "branch", "--show-current") == "feat/gold-review-codespaces"
    assert git(work, "status", "--porcelain", "--untracked-files=no") == ""   # nothing staged or changed
    decide(work, '{"n": 2}')
    assert gitsync.state(work, path, BRANCH)["state"] == "local_ahead"
    second = gitsync.push(work, path, BRANCH, "decisions")
    assert git(bare, "rev-parse", f"{second['commit']}^") == result["commit"]    # fast-forward on the branch
    assert git(bare, "rev-parse", "feat/gold-review-codespaces") == head          # other branches untouched
    assert gitsync.push(work, path, BRANCH, "decisions")["state"] == "in_github"  # nothing new: no commit


def test_protected_branches_are_never_written(repos):
    _, work = repos
    path = decide(work, '{"n": 1}')
    for branch in ("main", "eval/gold-standard", "feat/gold-review-codespaces", "gold-review/../main", "gold-review/"):
        with pytest.raises(gitsync.SyncError, match="nur Review-Branches"):
            gitsync.push(work, path, branch, "x")


def test_newer_decisions_on_github_are_taken_over_and_divergence_is_refused(repos, tmp_path):
    bare, work = repos
    path = decide(work, '{"n": 1}')
    gitsync.push(work, path, BRANCH, "decisions")
    other = tmp_path / "other"                                        # a second codespace
    subprocess.run(["git", "clone", "-q", "-b", BRANCH, str(bare), str(other)], check=True)
    for key, value in (("user.name", "Owner"), ("user.email", "owner@example.test")):
        git(other, "config", key, value)
    other_path = decide(other, '{"n": 2}')
    gitsync.push(other, other_path, BRANCH, "decisions")
    assert gitsync.state(work, path, BRANCH)["state"] == "remote_ahead"
    with pytest.raises(gitsync.SyncError, match="neuere Entscheidungen"):
        gitsync.push(work, path, BRANCH, "x")
    assert gitsync.restore(work, path, BRANCH)["state"] == "in_github" and path.read_text().count("\n") == 2
    decide(work, '{"n": 3, "here": true}')
    decide(other, '{"n": 3, "there": true}')
    gitsync.push(other, other_path, BRANCH, "decisions")
    assert gitsync.state(work, path, BRANCH)["state"] == "diverged"
    with pytest.raises(gitsync.SyncError, match="unterscheiden sich"):
        gitsync.push(work, path, BRANCH, "x")


def test_a_new_codespace_restores_the_decisions_from_github(repos, tmp_path):
    bare, work = repos
    path = decide(work, '{"n": 1}')
    gitsync.push(work, path, BRANCH, "decisions")
    fresh = tmp_path / "fresh"
    subprocess.run(["git", "clone", "-q", "-b", "feat/gold-review-codespaces", str(bare), str(fresh)], check=True)
    fresh_path = fresh / "eval/gold-review/decisions.jsonl"
    assert gitsync.state(fresh, fresh_path, BRANCH)["state"] == "remote_only"
    assert gitsync.restore(fresh, fresh_path, BRANCH)["state"] == "in_github"
    assert fresh_path.read_text() == '{"n": 1}\n'


def test_refused_pushes_missing_permission_and_network_errors_fail_closed(repos):
    bare, work = repos
    path = decide(work, '{"n": 1}')
    hook = bare / "hooks/pre-receive"
    hook.write_text("#!/bin/sh\necho 'remote: Permission to many4one/open-intelligence.git denied' >&2\nexit 1\n")
    hook.chmod(0o755)
    with pytest.raises(gitsync.SyncError, match="keine Schreibberechtigung"):
        gitsync.push(work, path, BRANCH, "x")
    assert gitsync.state(work, path, BRANCH)["state"] == "not_in_github"        # not marked as backed up
    hook.write_text("#!/bin/sh\necho 'connection reset' >&2\nexit 1\n")
    with pytest.raises(gitsync.SyncError, match="Übertragung fehlgeschlagen"):
        gitsync.push(work, path, BRANCH, "x")
    hook.unlink()
    git(work, "remote", "set-url", "origin", str(bare.parent / "missing.git"))
    assert gitsync.state(work, path, BRANCH)["state"] == "unknown"
    with pytest.raises(gitsync.SyncError, match="GitHub nicht erreichbar"):
        gitsync.push(work, path, BRANCH, "x")


def test_git_messages_are_redacted():
    text = ("fatal: unable to access 'https://x-access-token:ghs_" + "a" * 36 + "@github.com/o/r.git/': 403\n"
            "Authorization: Bearer abc\npassword=hunter2")
    clean = gitsync.redact(text)
    assert "ghs_" not in clean and "hunter2" not in clean and "Bearer abc" not in clean
    assert "https://***@github.com/o/r.git" in clean


# -- launcher and codespace configuration ---------------------------------------------------

def test_launcher_starts_the_gold_review_without_a_store_on_localhost(monkeypatch, tmp_path, capsys):
    calls = []
    monkeypatch.setattr(launcher.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(launcher.subprocess, "call", lambda command, env: calls.append((command, env)) or 0)
    monkeypatch.setattr(launcher, "streamlit_option", lambda name: name == "server.corsAllowedOrigins")
    monkeypatch.setenv("CODESPACE_NAME", "owner-gold")
    monkeypatch.setenv("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN", "app.github.dev")
    assert launcher.main(["--gold", str(GOLD), "--store", str(tmp_path / "none"), "--codespaces"]) == 0
    command, env = calls[0]
    assert command[command.index("--server.address") + 1] == "127.0.0.1"
    assert "--server.enableXsrfProtection" not in command and "--server.enableCORS" not in command   # checks stay on
    assert command[command.index("--server.corsAllowedOrigins") + 1] == "https://owner-gold-8501.app.github.dev"
    assert env["OI_REVIEW_ALLOWED_ORIGINS"].split(",") == ["http://127.0.0.1:8501", "http://localhost:8501",
                                                          "https://owner-gold-8501.app.github.dev"]
    assert env["OI_REVIEW_GOLD"] == str(GOLD.resolve()) and env["OI_REVIEW_STORE"] == ""
    assert env["OI_GOLD_REVIEW_BRANCH"] == "gold-review/owner"
    assert "https://owner-gold-8501.app.github.dev (private" in capsys.readouterr().out
    calls.clear()
    assert launcher.main(["--store", str(tmp_path)]) == 0 and "--server.enableCORS" not in calls[0][0]   # local
    calls.clear()
    assert launcher.main(["--gold", str(GOLD), "--codespaces", "--relax-origin-checks"]) == 0   # explicit last resort
    assert calls[0][0][calls[0][0].index("--server.enableXsrfProtection") + 1] == "false"
    assert "owner-gold-8501" in calls[0][1]["OI_REVIEW_ALLOWED_ORIGINS"]       # the page's own check stays
    assert launcher.main(["--gold", str(tmp_path / "missing")]) == 2


def test_codespace_configuration_is_slim_private_and_starts_the_review():
    text = (ROOT / ".devcontainer/devcontainer.json").read_text()
    config = json.loads("\n".join(line for line in text.splitlines() if not line.strip().startswith("//")))
    assert config["forwardPorts"] == [8501] and config["portsAttributes"]["8501"]["label"] == "Gold-Prüfung"
    assert "public" not in text.lower().replace("nothing here or in the scripts makes a port public", "")
    assert "bash .devcontainer/start.sh" in config["postAttachCommand"].values()
    start = (ROOT / ".devcontainer/start.sh").read_text()
    setup = (ROOT / ".devcontainer/setup.sh").read_text()
    assert "--gold eval/gold/v1" in start and "--codespaces" in start and "streamlit==1.50.0" in start
    assert "uv sync --locked --no-dev" in setup and "embeddings" not in setup + start
    # the image's Python is another 3.12.x than .python-version (3.12.14): installed explicitly, before use
    pinned = "UV_PYTHON_DOWNLOADS=manual uv python install"
    assert setup.index(pinned) < setup.index("uv sync") and start.index(pinned) < start.index("exec uv run")
    assert '"UV_PYTHON_DOWNLOADS": "never"' in text and (ROOT / ".python-version").read_text().strip() == "3.12.14"
    assert "visibility" not in setup + start
    guide = (ROOT / "docs/gold-review-codespaces.md").read_text()
    assert guide.count("\n1. ") + guide.count("\n2. ") + guide.count("\n3. ") == 3 and "\n4. " not in guide


# -- review of PR #57: full validation of decision files before restore and backup ----------

def _valid_lines(gold, tmp_path):
    store = g.DecisionStore(tmp_path / "v.jsonl")
    store.add(gold, "G1", status="confirmed", relevance=2, comment="ok")
    store.add(gold, "G1", status="needs_review")
    return (tmp_path / "v.jsonl").read_text().splitlines()


def test_decision_files_are_validated_completely(gold, tmp_path):
    lines = _valid_lines(gold, tmp_path)
    assert len(g.parse_decisions("\n".join(lines), gold)) == 4
    first = json.loads(lines[0])

    def broken(**changed):
        record = {**first, **changed}
        for key in [k for k, v in changed.items() if v is ...]:
            del record[key]
        return "\n".join([json.dumps(record)] + lines[1:])
    cases = {"Felder": broken(extra="x"), "fehlen": broken(reviewer=...), "Status": broken(value="final"),
             "decision_id": broken(decision_id="kurz"), "span_id": broken(span_id="X1"),
             "created_at": broken(created_at="gestern"), "Zeitzone": broken(created_at="2026-10-29T10:00:00"),
             "Digest": broken(inputs_sha256="0"), "reviewer": broken(reviewer="a b"),
             "changes_owner_decision": broken(changes_owner_decision={"field": "relevance", "value": 2})}
    for message, text in cases.items():
        with pytest.raises(g.GoldReviewError, match=message):
            g.parse_decisions(text, gold)
    with pytest.raises(g.GoldReviewError, match="doppelt"):
        g.parse_decisions("\n".join(lines + [lines[0]]), gold)
    with pytest.raises(g.GoldReviewError, match="Verlauf unterbrochen"):
        g.parse_decisions("\n".join(lines[1:]), gold)                          # the first status decision is missing
    unknown = "\n".join(json.dumps({**json.loads(x), "span_id": "G999"}) for x in lines[:1])
    with pytest.raises(g.GoldReviewError, match="unbekannte Stelle G999"):
        g.parse_decisions(unknown, gold)
    assert g.parse_decisions(unknown)                                     # without gold: only the format


def test_invalid_decisions_on_github_are_not_restored_and_invalid_local_files_not_pushed(repos, gold):
    bare, work = repos
    path = work / "eval/gold-review/decisions.jsonl"
    lines = _valid_lines(gold, work)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")
    valid = lambda data: g.parse_decisions(data.decode("utf-8"), gold)   # noqa: E731
    gitsync.push(work, path, BRANCH, "decisions", validate=valid)
    other = work.parent / "other"
    subprocess.run(["git", "clone", "-q", "-b", BRANCH, str(bare), str(other)], check=True)
    for key, value in (("user.name", "Owner"), ("user.email", "owner@example.test")):
        git(other, "config", key, value)
    other_path = other / "eval/gold-review/decisions.jsonl"
    with open(other_path, "a") as handle:
        handle.write(json.dumps({**json.loads(lines[0]), "decision_id": "f" * 32, "value": "final"}) + "\n")
    gitsync.push(other, other_path, BRANCH, "unchecked")                  # someone pushed a broken line
    before = path.read_bytes()
    with pytest.raises(gitsync.SyncError, match="Stand in GitHub: Entscheidungsdatei ungültig"):
        gitsync.restore(work, path, BRANCH, validate=valid)
    assert path.read_bytes() == before                                    # nothing taken over
    fresh = work.parent / "fresh.jsonl"
    with open(path, "a") as handle:
        handle.write("{kaputt\n")
    with pytest.raises(gitsync.SyncError, match="lokale Datei: Entscheidungsdatei ungültig"):
        gitsync.push(work, path, BRANCH, "x", validate=valid)
    assert not fresh.exists()


# -- Codespaces fix (30.10.): the forwarded origin and a diagnosable integrity check ----------

ALLOWED = ["http://127.0.0.1:8501", "http://localhost:8501", "https://owner-8501.app.github.dev"]
PROXY = ["https://localhost:8501"]
HOST = "owner-8501.app.github.dev"


def test_the_codespaces_forwarding_origin_is_accepted_only_as_configured():
    decide = lambda headers, **kw: g.origin_decision(headers, **{"allowed": ALLOWED, "proxy_origins": PROXY,  # noqa: E731
                                                                  "forwarded_host": HOST, **kw})[0]
    assert decide({"Origin": "https://owner-8501.app.github.dev"})            # direct, configured
    assert decide({"Origin": "https://localhost:8501"})                        # as the codespace proxy sends it
    assert decide({"origin": "https://localhost:8501", "sec-fetch-site": "same-origin", "x-forwarded-host": HOST})
    assert not decide({"Origin": "https://localhost:8501", "Sec-Fetch-Site": "cross-site"})
    assert not decide({"Origin": "https://localhost:8501", "X-Forwarded-Host": "other-8501.app.github.dev"})
    assert not decide({"Origin": "https://localhost:8501"}, proxy_origins=[])  # outside Codespaces mode
    assert not decide({"Origin": "https://evil.example"})
    assert not decide({"Origin": "https://localhost:8502"})                    # another port is not configured
    assert not decide({"Origin": "null"})
    ok, reason = g.origin_decision({"Origin": "https://evil.example"}, allowed=ALLOWED)
    assert not ok and reason == "Aufruf von fremder Herkunft (https://evil.example)"
    assert g.origin_decision({}, allowed=ALLOWED) == (True, "keine Origin-Angabe (kein Browser)")


def test_the_launcher_configures_the_codespaces_proxy_origin_only_in_codespaces_mode(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(launcher.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(launcher.subprocess, "call", lambda command, env: calls.append(env) or 0)
    monkeypatch.setattr(launcher, "streamlit_option", lambda name: True)
    monkeypatch.setenv("CODESPACE_NAME", "solitary-spider")
    monkeypatch.setenv("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN", "app.github.dev")
    monkeypatch.setenv("OI_REVIEW_PROXY_ORIGINS", "https://inherited.example")   # never taken from outside
    assert launcher.main(["--gold", str(GOLD), "--codespaces"]) == 0
    assert calls[0]["OI_REVIEW_PROXY_ORIGINS"] == "https://localhost:8501"
    assert calls[0]["OI_REVIEW_FORWARDED_HOST"] == "solitary-spider-8501.app.github.dev"
    assert launcher.main(["--gold", str(GOLD)]) == 0
    assert calls[1]["OI_REVIEW_PROXY_ORIGINS"] == "" and calls[1]["OI_REVIEW_FORWARDED_HOST"] == ""


def test_the_integrity_report_names_files_with_expected_and_actual_hashes(gold, tmp_path):
    rows = g.integrity(gold)
    assert [r["file"] for r in rows] == ["README.md", "adjudications.jsonl", "candidates.jsonl", "documents.json",
                                         "gold.jsonl", "questions.json", "schema.json"]
    assert all(r["status"] == "ok" and r["expected_sha256"] == r["actual_sha256"] for r in rows)
    directory = copy_gold(tmp_path)
    before = {r["file"]: r["actual_sha256"] for r in g.integrity(g.GoldSet.load(directory))}
    path = directory / "adjudications.jsonl"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))               # e.g. line endings changed
    (directory / "notes.txt").write_text("x")
    changed = g.GoldSet.load(directory)
    report = {r["file"]: r for r in g.integrity(changed)}
    assert report["adjudications.jsonl"]["status"] == "changed"
    assert report["adjudications.jsonl"]["expected_sha256"] == before["adjudications.jsonl"]
    assert report["adjudications.jsonl"]["actual_sha256"] != before["adjudications.jsonl"]
    assert report["notes.txt"]["status"] == "not in MANIFEST.sha256" and not changed.writable
    with pytest.raises(g.GoldReviewError, match="nichts gespeichert"):          # writing only after the check
        g.DecisionStore(tmp_path / "d.jsonl").add(changed, "G1", status="confirmed")
    assert g.evaluator(directory.parents[2]).manifest_problems(directory)                  # not re-signed


# -- page breaks of the PDF in the DIP text (owner decision 30.10) -------------------------

DIP_20_14011 = (
    "Finanzinstitute, um Fonds und um Versicherungen?\n"
    "Die Umfrage ergab, dass 54 Kreditinstitute eine unmittelbare Beteiligung an \n"
    "Cum/Cum-Geschäften angegeben haben. Es handelt sich dabei um 19\n"
    "Kreditinstitute in öffentlich-rechtlicher Trägerschaft, 15 genossenschaftliche Kredit-\n"
    "Die Antwort wurde namens der Bundesregierung mit Schreiben des Bundesministeriums der Finanzen\n"
    "vom 2. Dezember 2024 übermittelt.\n"
    "Die Drucksache enthält zusätzlich – in kleinerer Schrifttype – den Fragetext.\n"
    "institute sowie 20 private Finanzinstitute. Fonds und Versicherungen waren \n"
    "nicht Adressaten dieser Umfrage.\n")
NOTE = ["Die Antwort wurde namens der Bundesregierung mit Schreiben des Bundesministeriums der Finanzen",
        "vom 2. Dezember 2024 übermittelt.",
        "Die Drucksache enthält zusätzlich – in kleinerer Schrifttype – den Fragetext."]
LAYOUT_20_14011 = {   # as verify-pdfs writes it into pdfs.json (page_layout)
    "tagged": False, "structure_tree": False,
    "breaks": [{"after_page": 1, "end_text": "übermittelt. Die Drucksache enthält zusätzlich – in kleinerer "
                                             "Schrifttype – den Fragetext.",
                "start_text": "institute sowie 20 private Finanzinstitute. Fonds und Versicherungen waren nicht"}],
    "edges": [{"page": 1, "edge": "bottom", "text": t, "identified": False,
               "evidence": {"parts": [{"text": t, "recurs_at_same_place_on_pages": [], "page_number": False}]}}
              for t in NOTE] +
             [{"page": 2, "edge": "top", "text": "Drucksache 20/14011 – 2 – Deutscher Bundestag – 20. Wahlperiode",
               "identified": False, "evidence": {"parts": []}}]}


def test_page_breaks_of_the_pdf_are_marked_in_the_dip_context_for_showing_only(gold):
    original = {"20/14011": {"text": DIP_20_14011}}
    v = g.view(gold, "G17", originals=original, layouts={"20/14011": LAYOUT_20_14011})
    (match,) = v["located"]["matches"]
    assert match["match"].startswith("Die Umfrage ergab") and original["20/14011"]["text"] == DIP_20_14011
    breaks = [k for k in match["marks"] if k["kind"] == "break"]
    assert [k["after_page"] for k in breaks] == [1]
    assert DIP_20_14011[:breaks[0]["position"]].endswith("den Fragetext.")
    assert DIP_20_14011[breaks[0]["position"]:].lstrip().startswith("institute sowie")
    edges = [k for k in match["marks"] if k["kind"] == "edge"]
    assert [DIP_20_14011[k["start"]:k["end"]] for k in edges] == NOTE           # the footnote, located
    assert not any(k["identified"] for k in edges) and v["located"]["pages"]["unplaced"] == 0
    # a break whose page end is not found exactly once is not drawn, but counted
    unclear = {**LAYOUT_20_14011, "breaks": [{"after_page": 1, "end_text": "Kreditinstitute",
                                              "start_text": "institute sowie"}]}
    v = g.view(gold, "G17", originals=original, layouts={"20/14011": unclear})
    assert v["located"]["matches"][0]["marks"] == [] and v["located"]["pages"]["unplaced"] == 1
    assert g.view(gold, "G17", originals=original)["located"]["pages"] is None


def test_match_classes_are_warned_about(gold):
    base = {"span_id": "G17", "status": "unverified", "reason": "nicht gefunden"}
    v = g.view(gold, "G17", {"G17": {**base, "match_class": "NEEDS_MANUAL_REVIEW", "review_reason": "zwei Treffer"}})
    assert any(w.startswith("Menschliche Prüfung nötig: zwei Treffer") for w in v["warnings"])
    v = g.view(gold, "G17", {"G17": {**base, "match_class": "MATCH_WITH_PAGE_ARTIFACTS"}})
    assert any("nachgewiesene Seitenkopf- oder Seitenfußzeilen" in w for w in v["warnings"])
    assert set(g.MATCH_LABELS) == set(g.evaluator(gold.root).MATCH_CLASSES)


def test_page_layout_comes_only_from_the_same_run_and_unchanged(gold, tmp_path):
    records, pdfs, results = consistent_report(gold.directory)
    next(d for d in pdfs["documents"] if d["doc_id"] == "20/14011")["page_layout"] = LAYOUT_20_14011
    meta = g.fetch_verification(tmp_path, gold, runner=artifact_runner({41: (records, pdfs, results)}))
    layouts, problem = g.load_page_layout(tmp_path, g.load_verification(tmp_path, gold)[1])
    assert problem is None and layouts == {"20/14011": LAYOUT_20_14011} and meta["pdfs_sha256"]
    (tmp_path / "pdfs.json").write_text("{}")
    assert g.load_page_layout(tmp_path, meta) == (None, "Seitenangaben im Cache wurden verändert – nicht verwendet. "
                                                        "Bitte neu laden.")
    assert g.load_verification(tmp_path, gold)[0] is None                # and the whole report is not used
    old = tmp_path / "old"
    g.fetch_verification(old, gold, runner=artifact_runner({40: consistent_report(gold.directory)}))
    assert "vor dem 30.10." in g.load_page_layout(old, g.load_verification(old, gold)[1])[1]   # no page_layout
    assert g.load_page_layout(old, None) == (None, None)


# -- decisions after a change of what they judged (review 30.10.) ------------------------------

def _change_quote(directory, span_id, suffix):
    ev = g.evaluator(directory.parents[2])
    for name in ("candidates.jsonl", "gold.jsonl"):                     # the candidate and a confirmed copy
        lines = [x for x in (directory / name).read_text(encoding="utf-8").splitlines() if x.strip()]
        for n, line in enumerate(lines):
            record = json.loads(line)
            if record["span_id"] == span_id:
                record["quote"] += suffix
                lines[n] = json.dumps(record, ensure_ascii=False)
        (directory / name).write_text("".join(x + "\n" for x in lines), encoding="utf-8")
    (directory / "MANIFEST.sha256").write_text("".join(f"{h}  {n}\n" for n, h in ev.manifest(directory).items()),
                                               encoding="utf-8")       # a reviewed change of the copy
    return g.GoldSet.load(directory)


def test_a_decision_on_a_changed_span_is_to_be_reviewed_again_and_others_stay_valid(tmp_path):
    directory = copy_gold(tmp_path)
    gold = g.GoldSet.load(directory)
    store = g.DecisionStore(tmp_path / "decisions.jsonl")
    store.add(gold, "G1", status="confirmed", relevance=2)
    store.add(gold, "G2", status="confirmed")
    changed = _change_quote(directory, "G1", " (geändert)")
    assert changed.writable
    stats = g.progress(changed, store)
    assert stats["confirmed"] == 1 and stats["stale"] == 1                  # G2 still counts, G1 no longer
    unresolved = g.select(changed, store, filter="unresolved")
    assert "G1" in unresolved and "G2" not in unresolved
    assert g.stale_fields(changed, store, "G1") == ["relevance", "status"] and g.stale_fields(changed, store, "G2") == []
    assert any("erneut prüfen" in w for w in g.view(changed, "G1", decisions=store)["warnings"])
    again = store.add(changed, "G1", status="confirmed", relevance=2)        # the same values, confirmed again
    assert [r["field"] for r in again] == ["status", "relevance"]
    assert all(r["supersedes"] for r in again) and len(store.history("G1")) == 4   # history kept
    assert g.stale_fields(changed, store, "G1") == [] and g.progress(changed, store)["confirmed"] == 2
    with pytest.raises(g.GoldReviewError, match="nichts zu speichern"):
        store.add(changed, "G2", status="confirmed")                        # unchanged and valid: nothing new


def test_decisions_written_before_span_bases_are_judged_by_the_inputs_they_name(tmp_path):
    directory = copy_gold(tmp_path)
    gold = g.GoldSet.load(directory)
    store = g.DecisionStore(tmp_path / "decisions.jsonl")
    store.add(gold, "G2", status="rejected")
    lines = [json.loads(x) for x in store.path.read_text().splitlines()]
    for r in lines:
        r.pop("basis_sha256")                                               # a file from before 30.10.
    store.path.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in lines))
    assert g.stale_fields(gold, store, "G2") == []                            # same inputs: valid
    changed = _change_quote(directory, "G1", " (geändert)")                  # another span changed
    assert g.stale_fields(changed, store, "G2") == ["status"]                 # unknown basis: review again


def test_readings_on_different_pages_are_shown_as_a_conflict_without_a_chosen_page(gold, decisions):
    """Review 31.10. (#57): localization "conflicting" (one match per reading, different
    pages) must not fall back to a single page, and belongs to the ambiguous filter."""
    record = {"span_id": "G1", "status": "verified", "level": "L1", "occurrences": 1, "localization": "conflicting",
              "pages": None, "candidate_pages": [[1], [2]],
              "views": {"reading_order": [[1]], "layout": [[2]]}}
    v = g.view(gold, "G1", {"G1": record})
    assert v["pdf_unlocated"] and v["pages_verified"] is None and "#page=" not in (v["pdf_link"] or "")
    assert any(w.startswith("WIDERSPRÜCHLICH") and "[[1], [2]]" in w for w in v["warnings"])
    assert "G1" in g.select(gold, decisions, filter="duplicates", verification={"G1": record})


# -- decisions taken over by the finalization (review 31.10.) ----------------------------------

def _finalize_by_hand(directory, store, gold, span_ids, source="gold-review/owner@test"):
    """What finalize_gold.py records for adopted decisions: owner lines, gold copies and
    finalization.json naming each adopted decision with the content it judged."""
    ev = g.evaluator(directory.parents[2])
    latest = store.latest()
    adopted = [{"decision_id": r["decision_id"], "span_id": sid, "field": f, "value": r["value"],
                "content_sha256": g.span_content(gold, sid)}
               for sid in span_ids for f, r in sorted(latest[sid].items()) if f in g.JUDGED]
    with open(directory / "adjudications.jsonl", "a", encoding="utf-8") as handle:
        for a in adopted:
            handle.write(json.dumps({"span_id": a["span_id"], "assessor": "owner", "field": a["field"],
                                     "value": a["value"], "final": True, "at": "2026-10-31",
                                     "source": f"{source} decision {a['decision_id']}"}) + "\n")
    copies = [{**c, "status": "confirmed"} for c in ev.load_jsonl(directory / "candidates.jsonl") if c["span_id"] in span_ids]
    (directory / "gold.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in copies))
    (directory / "finalization.json").write_text(json.dumps({"format": g.FINALIZATION_FORMAT, "adopted": adopted}))
    (directory / "MANIFEST.sha256").write_text("".join(f"{h}  {n}\n" for n, h in ev.manifest(directory).items()))
    return g.GoldSet.load(directory)


def test_decisions_taken_over_by_the_finalization_count_as_adopted_not_as_open(tmp_path):
    directory = copy_gold(tmp_path)
    gold = g.GoldSet.load(directory)
    store = g.DecisionStore(tmp_path / "decisions.jsonl")
    for sid in ("G1", "G3", "G5"):
        store.add(gold, sid, status="confirmed", relevance=2 if sid != "G5" else 1)
    final = _finalize_by_hand(directory, store, gold, ["G1", "G3"])
    assert final.writable
    stats = g.progress(final, store)
    assert stats["adopted"] == 2 and stats["stale"] == 0 and stats["confirmed"] == 1     # G5 is still a draft
    assert g.decision_state(final, store.current("G1")["status"]) == "adopted"
    assert g.decision_state(final, store.current("G5")["status"]) == "draft"
    unresolved = g.select(final, store, filter="unresolved")
    assert "G1" not in unresolved and "G5" not in unresolved
    v = g.view(final, "G1", decisions=store)
    assert v["adopted"] == ["relevance", "status"] and not any("erneut prüfen" in w for w in v["warnings"])
    # a later change of what was judged: no longer adopted, to be reviewed again
    changed = _change_quote(directory, "G1", " (geändert)")
    assert g.decision_state(changed, store.current("G1")["status"]) == "stale"
    assert g.progress(changed, store)["adopted"] == 1 and "G1" in g.select(changed, store, filter="unresolved")


def test_an_adoption_must_name_the_decision_field_value_and_content(tmp_path):
    directory = copy_gold(tmp_path)
    gold = g.GoldSet.load(directory)
    store = g.DecisionStore(tmp_path / "decisions.jsonl")
    store.add(gold, "G1", status="confirmed", relevance=2)
    final = _finalize_by_hand(directory, store, gold, ["G1"])
    record = json.loads((directory / "finalization.json").read_text())
    assert g.decision_state(final, store.current("G1")["status"]) == "adopted"
    for change in ({"value": "rejected"}, {"span_id": "G2"}, {"content_sha256": "0" * 64}, {"decision_id": "f" * 32}):
        broken = {**record, "adopted": [{**a, **change} if a["field"] == "status" else a for a in record["adopted"]]}
        (directory / "finalization.json").write_text(json.dumps(broken))
        ev = g.evaluator(directory.parents[2])
        (directory / "MANIFEST.sha256").write_text("".join(f"{h}  {n}\n" for n, h in ev.manifest(directory).items()))
        assert g.decision_state(g.GoldSet.load(directory), store.current("G1")["status"]) != "adopted", change
    (directory / "finalization.json").write_text(json.dumps(record))         # unsealed: gold files do not match
    assert g.decision_state(g.GoldSet.load(directory), store.current("G1")["status"]) != "adopted"
