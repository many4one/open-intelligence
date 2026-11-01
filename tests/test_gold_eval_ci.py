"""Checks of the gold-evaluation workflow (scripts/gold_eval_ci.py and gold-eval.yml): reuse
of a saved semantic index only with matching provenance, index and model identity;
expected and unexpected embedding exits; determinism; no credentials in artifacts. The
model is a small fake encoder; no network."""

import importlib.util
import json
from pathlib import Path
import re
import shutil
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
from test_documents import AUTHORITY, no_network, process, root, store  # noqa: E402,F401 (fixtures)
from test_embeddings import FakeEncoder  # noqa: E402

spec = importlib.util.spec_from_file_location("gold_eval_ci", ROOT / "scripts/gold_eval_ci.py")
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)
WORKFLOW = (ROOT / ".github/workflows/gold-eval.yml").read_text(encoding="utf-8")
CORPUS = "c" * 64
ENV = {"GITHUB_REPOSITORY": "owner/repo", "GITHUB_RUN_ID": "41", "GITHUB_RUN_ATTEMPT": "1"}


class Encoder(FakeEncoder):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.info.update(max_tokens=1024, library="sentence-transformers 6.2.0", python="3.12.14", device="cpu")


def saved_stage(root, tmp_path, encoder=None, run_id="41"):
    """A corpus copy (``store``) and a saved, embedded stage of it (``previous``)."""
    from open_intelligence.cli_common import context
    from open_intelligence.documents import service

    for name, text in (("1", "Antwort der Bundesregierung\nKapitalertragsteuer wurde erstattet."),
                       ("2", "Dividendenstichtag und Aktien.\n\nZweiter Absatz zum Wetter.")):
        original = store(root, None, json.dumps({"id": name, "text": text}).encode(), provider="dip", name=name,
                         content_type="application/json")
        assert process(root, original.retrieval_id).status == "indexed"
    copy = tmp_path / "copy"
    copy.mkdir()
    shutil.copy(root / ci.INDEX, copy / ci.INDEX)                  # the corpus copy before embedding
    service.embed(context(root, None), authority=AUTHORITY, encoder=encoder or Encoder())
    previous = tmp_path / "previous"
    previous.mkdir()
    shutil.copy(root / ci.INDEX, previous / ci.INDEX)
    record = ci.provenance(previous, corpus_sha256=CORPUS, head_sha="a" * 40, environ={**ENV, "GITHUB_RUN_ID": run_id})
    (previous / ci.PROVENANCE).write_text(json.dumps(record))
    return copy, previous


def check(copy, previous, encoder=None, **kw):
    return ci.check_reuse(previous, copy, encoder or Encoder(), **{"run_id": "41", "repository": "owner/repo",
                                                                     "corpus_sha256": CORPUS, **kw})


def test_a_saved_stage_is_reused_only_with_matching_identity_and_provenance(root, tmp_path):
    copy, previous = saved_stage(root, tmp_path)
    assert check(copy, previous) == []
    record = json.loads((previous / ci.PROVENANCE).read_text())
    assert record["vectors"] == record["index"]["chunks"] > 0 and record["model"]["digest"] == "f" * 64
    assert any("model identity differs" in p for p in check(copy, previous, Encoder(digest="e" * 64)))
    other = Encoder()
    other.info["max_tokens"] = 512                                  # same weights, other configuration
    assert any("model identity differs" in p for p in check(copy, previous, other))
    assert any("run_id" in p for p in check(copy, previous, run_id="42"))           # artifact of another run
    assert any("repository" in p for p in check(copy, previous, repository="fork/repo"))
    assert any("corpus_sha256" in p for p in check(copy, previous, corpus_sha256="d" * 64))


def test_search_fingerprints_detect_vector_and_rowid_changes_without_modifying_index(root, tmp_path):
    copy, previous = saved_stage(root, tmp_path)
    path = previous / ci.INDEX
    before = ci.file_sha256(path)
    snapshot = ci.search_index_diagnostics(path)
    assert ci.file_sha256(path) == before
    with sqlite3.connect(path) as db:
        db.execute("UPDATE embeddings SET vector = zeroblob(length(vector))")
    changed = ci.search_index_diagnostics(path)
    assert changed["snapshot_tables"] == snapshot["snapshot_tables"]
    assert changed["vectors"] != snapshot["vectors"]
    with sqlite3.connect(path) as db:
        db.execute("UPDATE chunks SET id = id + 1000")
    renumbered = ci.search_index_diagnostics(path)
    assert renumbered["chunk_row_ids"] != changed["chunk_row_ids"]
    assert renumbered["snapshot_tables"] == changed["snapshot_tables"]
    assert ci.search_index_diagnostics(tmp_path / "absent") == {"exists": False}


def test_a_saved_stage_of_other_chunks_is_not_reused(root, tmp_path):
    copy, previous = saved_stage(root, tmp_path)
    with sqlite3.connect(copy / ci.INDEX) as db:                    # the corpus copy differs in one chunk text
        db.execute("UPDATE chunks SET text = text || ' geändert' WHERE id = (SELECT min(id) FROM chunks)")
    assert any("index identity differs" in p for p in check(copy, previous))


def test_tampered_or_inconsistent_vectors_are_not_reused(root, tmp_path):
    copy, previous = saved_stage(root, tmp_path)
    pristine = tmp_path / "pristine"
    shutil.copytree(previous, pristine)
    with sqlite3.connect(previous / ci.INDEX) as db:                # vectors replaced after the provenance
        db.execute("UPDATE embeddings SET vector = (SELECT vector FROM embeddings ORDER BY chunk DESC LIMIT 1)")
    problems = check(copy, previous)
    assert any("re-embedded chunk" in p for p in problems), problems
    shutil.rmtree(previous)
    shutil.copytree(pristine, previous)
    assert check(copy, previous) == []
    with sqlite3.connect(previous / ci.INDEX) as db:
        db.execute("DELETE FROM embeddings WHERE chunk = (SELECT min(chunk) FROM embeddings)")
    assert any("provenance records" in p for p in check(copy, previous))
    with sqlite3.connect(previous / ci.INDEX) as db:
        db.execute("UPDATE embeddings SET vector = zeroblob(8)")
    record = ci.provenance(previous, corpus_sha256=CORPUS, head_sha="a" * 40, environ=ENV)
    (previous / ci.PROVENANCE).write_text(json.dumps(record))
    assert any("wrong dimensions" in p for p in check(copy, previous))
    (previous / ci.PROVENANCE).unlink()
    assert check(copy, previous) == ["saved index unreadable (FileNotFoundError)"]


def test_parallel_embedding_runs_cannot_pass_off_each_others_stage(root, tmp_path):
    """Two runs embedding at the same time: the stage written by run 41 is bound to run 41
    (GitHub's record of the uploading run is checked against the provenance), and a stage
    that changed after its provenance was written is refused."""
    copy, previous = saved_stage(root, tmp_path, run_id="41")
    assert check(copy, previous, run_id="41") == []
    assert any("run_id" in p for p in check(copy, previous, run_id="43"))
    with sqlite3.connect(previous / ci.INDEX) as db:                # a second writer added rows meanwhile
        db.execute("DELETE FROM embeddings WHERE chunk = (SELECT max(chunk) FROM embeddings)")
    assert any("provenance records" in p for p in check(copy, previous, run_id="41"))
    group = re.search(r"concurrency:.*?\n\s+group: (.*)\n\s+cancel-in-progress: false", WORKFLOW, re.S)
    assert group and "'semantic-index'" in group.group(1) and "pull_request.number" not in group.group(1).split("||")[0]


def test_embedding_exit_codes():
    assert ci.embed_exit(0, 10, 13800) == "ok"
    assert ci.embed_exit(124, 13800, 13800) == "stage"              # the stage time limit
    assert ci.embed_exit(137, 13860, 13800) == "stage"              # killed after --kill-after
    assert ci.embed_exit(137, 600, 13800) == "error"                # killed early (e.g. out of memory)
    assert ci.embed_exit(124, 600, 13800) == "error"
    assert ci.embed_exit(1, 13800, 13800) == "error"
    assert ci.main(["embed-exit", "--code", "2", "--elapsed", "5", "--limit", "13800"]) == 1
    assert ci.main(["embed-exit", "--code", "124", "--elapsed", "13800", "--limit", "13800"]) == 0


def test_determinism_ignores_only_time_and_file_names(tmp_path):
    a = {"created_at": "1", "inputs": {"rankings": [{"file": "rankings-words-1.json", "model": None}]},
         "metrics": {"q": {"m": {"5": {"recall_rel1": [1, 2]}}}}}
    b = json.loads(json.dumps(a))
    b["created_at"], b["inputs"]["rankings"][0]["file"] = "2", "rankings-words-2.json"
    assert ci.determinism(a, b) == []
    b["metrics"]["q"]["m"]["5"]["recall_rel1"] = [2, 2]
    assert ci.determinism(a, b) == ["metrics"]
    b = json.loads(json.dumps(a))
    b["inputs"]["rankings"][0]["model"] = "other"
    assert ci.determinism(a, b) == ["inputs"]
    for name, data in (("1.json", a), ("2.json", b)):
        (tmp_path / name).write_text(json.dumps(data))
    assert ci.main(["determinism", str(tmp_path / "1.json"), str(tmp_path / "2.json")]) == 1


def test_determinism_compares_rankings_files_without_their_timing(tmp_path):
    """Each run writes its own full-text rankings file; its timing makes the file digest
    differ although the rankings agree (first seen on PR #51 after the digests were added)."""
    ranked = {"q": {"words-any": [{"rank": 1, "chunk_id": "c1", "sha256": "s", "scores": {"bm25": 1.5}}]}}

    def rankings(name, ms, content=ranked):
        path = tmp_path / name
        path.write_text(json.dumps({"corpus": {"chunks": 3}, "model": None, "timing": {"query_ms_mean": ms},
                                    "rankings": content}))
        return {"file": name, "sha256": ci.file_sha256(path), "model": None}

    def result(entry):
        return {"created_at": "t", "inputs": {"rankings": [entry]}, "metrics": {"q": {"recall": [1, 2]}}}

    a, b = result(rankings("rankings-words-1.json", 29.9)), result(rankings("rankings-words-2.json", 25.2))
    assert ci.determinism(a, b) == ["inputs"]                          # digests alone: fail closed, as before
    assert ci.determinism(a, b, rankings_dir=tmp_path) == []          # same rankings, other timing
    for name, data in (("1.json", a), ("2.json", b)):
        (tmp_path / name).write_text(json.dumps(data))
    args = ["determinism", str(tmp_path / "1.json"), str(tmp_path / "2.json")]
    assert ci.main(args) == 1 and ci.main([*args, "--rankings-dir", str(tmp_path)]) == 0

    other = json.loads(json.dumps(ranked))
    other["q"]["words-any"][0]["chunk_id"] = "c2"
    c = result(rankings("rankings-words-3.json", 25.2, other))
    assert ci.determinism(a, c, rankings_dir=tmp_path) == ["rankings"]     # other rankings
    (tmp_path / "rankings-words-2.json").write_text("{}")                  # not the measured file any more
    assert ci.determinism(a, b, rankings_dir=tmp_path) == ["rankings"]
    (tmp_path / "rankings-words-2.json").unlink()                          # missing
    assert ci.determinism(a, b, rankings_dir=tmp_path) == ["rankings"]
    b["metrics"]["q"]["recall"] = [2, 2]                                   # the metrics are still compared
    assert "metrics" in ci.determinism(a, b, rankings_dir=tmp_path)
    escaped = result({"file": "../rankings-words-1.json", "sha256": a["inputs"]["rankings"][0]["sha256"],
                      "model": None})
    assert ci.determinism(a, escaped, rankings_dir=tmp_path) == ["rankings"]   # only names inside the directory


def test_credentials_are_found_in_artifacts_without_printing_them(tmp_path, monkeypatch, capsys):
    clean = tmp_path / "clean"
    clean.mkdir()
    (clean / "report.md").write_text("Bei insgesamt 81 Fällen; https://dserver.bundestag.de/btd/21/009/2100915.pdf\n"
                                     "Token-Bucket und Schlüssel ohne Wert.")
    (clean / "index.sqlite3").write_bytes(b"\x00\xffbinary")
    assert ci.scan([clean], ["geheimer-schluessel-123"]) == []
    dirty = tmp_path / "dirty"
    dirty.mkdir()
    cases = {"a.log": "GET /api/v1/drucksache\nAuthorization: ApiKey abc",
             "b.txt": "https://blob.example/x.zip?sv=1&sig=abcdef",
             "c.json": '{"url": "https://search.dip.bundestag.de/api?apikey=abc"}',
             "d.md": "token ghs_" + "a" * 36,
             "e.md": "key sk-" + "b" * 30,
             "f.txt": "https://user:pass@example.org/",
             "g.log": "Bearer " + "c" * 24}
    for name, text in cases.items():
        (dirty / name).write_text(text)
    (dirty / "h.sqlite3").write_bytes(b"\x00\xff" + b"geheimer-schluessel-123" + b"\x00")
    found = {Path(f).name for f, _ in ci.scan([dirty], ["geheimer-schluessel-123", "short"])}
    assert found == set(cases) | {"h.sqlite3"}
    monkeypatch.setenv("DIP_API_KEY", "geheimer-schluessel-123")
    assert ci.main(["scan", str(dirty), "--secret-env", "DIP_API_KEY"]) == 1
    output = capsys.readouterr()
    assert "geheimer-schluessel-123" not in output.out + output.err and "secret value in" in output.err
    assert ci.main(["scan", str(clean), "--secret-env", "DIP_API_KEY"]) == 0


def test_workflow_pins_the_commit_and_fails_and_hides_what_it_must():
    steps = WORKFLOW.split("\n      - ")
    checkout = next(s for s in steps if s.startswith("uses: actions/checkout@"))
    assert re.match(r"uses: actions/checkout@[0-9a-f]{40} ", checkout)
    assert "ref: ${{ github.event.pull_request.head.sha }}" in checkout and "head_ref" not in WORKFLOW
    acquire = next(s for s in steps if s.startswith("name: Official PDFs"))
    assert "exit 0" not in acquire and "set +e" not in acquire and "exit 1" in acquire
    embed = next(s for s in steps if s.startswith("name: Embed the corpus copy"))
    assert "gold_eval_ci.py check-reuse" in embed and "gold_eval_ci.py embed-exit" in embed
    assert "gold_eval_ci.py provenance" in embed and ".workflow_run.repository_id == .workflow_run.head_repository_id" in embed
    assert "actions/runs/$run_id" in embed and ".github/workflows/gold-eval.yml pull_request" in embed
    measure = next(s for s in steps if s.startswith("name: Rankings and measurement"))
    assert "gold_eval_ci.py determinism" in measure and "exit 1" in measure
    uploads = [s for s in steps if s.startswith("uses: actions/upload-artifact@")]
    assert len(uploads) == 2 and all("_CLEAN == 'true'" in s for s in uploads)
    assert "work/store/documents.sqlite3" not in "".join(uploads)      # only the checked copy with provenance
    publish = next(s for s in steps if s.startswith("name: Publish"))
    assert publish.index("gold_eval_ci.py scan work/comment.md") < publish.index("gh pr comment")
    for secret in re.findall(r"\$\{\{ secrets\.(\w+) \}\}", WORKFLOW):
        assert secret == "DIP_API_KEY"
    assert not re.search(r"echo[^\n]*\$(DIP_API_KEY|GH_TOKEN|SCAN_GITHUB_TOKEN)", WORKFLOW)
    assert "set -x" not in WORKFLOW


def test_a_replaced_corpus_with_its_own_checksum_list_is_refused(tmp_path):
    documents = ROOT / "eval/gold/v1/documents.json"
    assert ci.pinned_corpus(documents) == "32ca0eb0417a62b362c6f0a825c5995f17d1a792545dc97f11b956602f6eadd0"
    replaced = tmp_path / "corpus.tar"
    replaced.write_bytes(b"another corpus")
    (tmp_path / "SHA256SUMS").write_text(f"{ci.file_sha256(replaced)}  corpus.tar\n")   # self-consistent list
    assert ci.main(["verify-corpus", "--documents", str(documents), "--file", str(replaced)]) == 1
    pinned = tmp_path / "documents.json"
    pinned.write_text(json.dumps({"documents": [{"text_original": {"corpus": {"sha256": ci.file_sha256(replaced)}}}]}))
    assert ci.main(["verify-corpus", "--documents", str(pinned), "--file", str(replaced)]) == 0
    pinned.write_text(json.dumps({"documents": [{"text_original": {"corpus": {"sha256": "a" * 64}}},
                                                {"text_original": {"corpus": {"sha256": "b" * 64}}}]}))
    try:
        ci.pinned_corpus(pinned)
        raise AssertionError("two corpus digests must be refused")
    except ValueError:
        pass
    corpus = next(s for s in WORKFLOW.split("\n      - ") if s.startswith("name: Frozen corpus"))
    assert "gold_eval_ci.py verify-corpus --documents eval/gold/v1/documents.json" in corpus
    measure = next(s for s in WORKFLOW.split("\n      - ") if s.startswith("name: Rankings and measurement"))
    assert '--modes "$modes"' in measure and "modes=words-all,words-any,semantic,hybrid" in measure


# -- seed: the frozen baseline index (M0 release) as the semantic index ----------------------

MODEL_FILES = {"model.safetensors": {"size": 3, "sha256": "a" * 64}}


def seeded(root, tmp_path, **profile):
    """A corpus copy, a release directory holding its embedded index, and an anchor for it."""
    from open_intelligence.documents.embeddings import ModelSpec, manifest_digest

    encoder = Encoder(name="fake/model", digest=manifest_digest(MODEL_FILES))
    encoder.info.update(revision="1" * 40, query_prefix="Query: ", **profile)
    copy, previous = saved_stage(root, tmp_path, encoder=encoder)
    release = tmp_path / "release"
    release.mkdir()
    shutil.copy(previous / ci.INDEX, release / "qwen-index.sqlite3")
    (release / "oi-embedding.json").write_text(json.dumps({"model": "fake/model", "revision": "1" * 40,
                                                           "files": MODEL_FILES}))
    for name in ("manifest.json", "comparability.json", "coverage.json"):
        (release / name).write_text("{}")
    (release / "SHA256SUMS").write_text("sums\n")
    anchor = {"tag": "seed-test", "release_id": 1, "source_run": 2, "source_commit": "c" * 40,
              "corpus": {"corpus_tar_sha256": CORPUS},
              "model": {"name": "fake/model", "revision": "1" * 40, "files_digest": manifest_digest(MODEL_FILES),
                        "dimensions": 8},
              "sha256sums_sha256": ci.file_sha256(release / "SHA256SUMS"),
              "assets_sha256": {n: ci.file_sha256(release / n) for n in ci.SEED_ASSETS}}
    spec = ModelSpec(query_prefix="Query: ", document_prefix="", revision="1111111")
    return copy, release, anchor, encoder, spec


def fresh(copy, release, anchor, tmp_path, name):
    """Unchanged copies of the corpus copy and the release (the store is processed only once)."""
    shutil.copytree(copy, tmp_path / name / "copy")
    shutil.copytree(release, tmp_path / name / "release")
    return tmp_path / name / "copy", tmp_path / name / "release", json.loads(json.dumps(anchor))


def seed_check(copy, release, anchor, encoder, spec, **kw):
    report = ci.check_seed(release, copy, encoder, anchor=anchor, corpus_sha256=kw.pop("corpus", CORPUS),
                           pinned_corpus_sha256=CORPUS, known_model=spec, **kw)
    return report, [c["check"] for c in report["checks"] if not c["ok"]]


def test_the_frozen_index_is_used_only_when_snapshot_and_full_model_profile_match(root, tmp_path):
    copy, release, anchor, encoder, spec = seeded(root, tmp_path)
    report, failed = seed_check(copy, release, anchor, encoder, spec)
    assert report["ok"] and failed == [] and len(report["checks"]) == 16 and report["seed"]["tag"] == "seed-test"
    other = Encoder(name="fake/model", digest=encoder.info["digest"])
    other.info.update(revision="1" * 40, query_prefix="Query: ", max_tokens=512)     # another token limit
    assert seed_check(copy, release, anchor, other, spec)[1] == [
        "full model profile of the stored vectors equals the current model"]
    configured = type(spec)(query_prefix="query: ", document_prefix="", revision="1111111")
    assert "prefixes and revision as configured for this model (KNOWN_MODELS)" in seed_check(
        copy, release, anchor, encoder, configured)[1]
    assert seed_check(copy, release, anchor, encoder, spec, corpus="d" * 64)[1] == [
        "corpus: anchor, gold files and downloaded corpus.tar"]


def test_legacy_seed_accepts_separate_profile_identity_without_migration(root, tmp_path):
    from open_intelligence.cli_common import context
    from open_intelligence.documents import embeddings, service
    from open_intelligence.documents.index import DocumentIndex

    copy, release, anchor, encoder, spec = seeded(root, tmp_path)
    path = release / "qwen-index.sqlite3"
    # Build a legacy fixture before sealing its synthetic release; never edit real baselines.
    with sqlite3.connect(path) as db:
        db.execute("UPDATE embedding_model SET description = ?", (json.dumps(encoder.info),))
    anchor["assets_sha256"]["qwen-index.sqlite3"] = ci.file_sha256(path)
    before = ci.file_sha256(path)
    encoder.info.update(files_digest=encoder.info["digest"], document_text=embeddings.DOCUMENT_TEXT)
    encoder.info["profile_digest"] = embeddings.profile_digest(encoder.info)
    report, failed = seed_check(copy, release, anchor, encoder, spec)
    assert report["ok"] and not failed and len(report["checks"]) == 16
    assert ci.file_sha256(path) == before

    # Restore into a disposable store with its originals, just as the workflow does.
    shutil.copy(path, root / ci.INDEX)
    ctx = context(root, None)
    result = service.search(ctx, "Kapitalertragsteuer", authority=AUTHORITY, mode="semantic", encoder=encoder)
    assert result["results"] and not result["coverage"]["indexes_without_vectors_of_this_model"]
    assert service.embed(ctx, authority=AUTHORITY, encoder=encoder)["embedded"] == 0
    assert ci.file_sha256(root / ci.INDEX) == before
    assert "profile_digest" not in DocumentIndex(root, scope="public").embedding_model()["description"]
    encoder.info["max_tokens"] = 512
    encoder.info["profile_digest"] = embeddings.profile_digest(encoder.info)
    assert seed_check(copy, release, anchor, encoder, spec)[1] == [
        "full model profile of the stored vectors equals the current model"]


def test_a_frozen_index_of_other_chunks_or_configuration_is_refused(root, tmp_path):
    original = seeded(root, tmp_path)
    copy, release, anchor, encoder, spec = original
    second = fresh(copy, release, anchor, tmp_path, "second")
    index = release / "qwen-index.sqlite3"
    with sqlite3.connect(index) as db:
        db.execute("UPDATE documents SET configuration = replace(configuration, '1500', '1400')")
    anchor["assets_sha256"]["qwen-index.sqlite3"] = ci.file_sha256(index)       # even with a matching anchor
    failed = seed_check(copy, release, anchor, encoder, spec)[1]
    assert "snapshot table documents (every row and column)" in failed
    assert "processing configuration (configuration, processing digest, engine, version)" in failed
    copy, release, anchor = second
    with sqlite3.connect(copy / ci.INDEX) as db:
        db.execute("UPDATE chunks SET text = text || ' x' WHERE id = (SELECT min(id) FROM chunks)")
    assert seed_check(copy, release, anchor, encoder, spec)[1] == ["snapshot table chunks (every row and column)"]


def test_a_frozen_index_with_missing_vectors_or_other_assets_is_refused(root, tmp_path):
    copy, release, anchor, encoder, spec = seeded(root, tmp_path)
    second = fresh(copy, release, anchor, tmp_path, "second")
    with sqlite3.connect(release / "qwen-index.sqlite3") as db:
        db.execute("DELETE FROM embeddings WHERE chunk = (SELECT min(chunk) FROM embeddings)")
    failed = seed_check(copy, release, anchor, encoder, spec)[1]
    assert failed == ["release assets against the committed anchor",
                      "vectors: exactly one per chunk, dimensions, finite, normalized"]
    copy, release, anchor = second
    with sqlite3.connect(release / "qwen-index.sqlite3") as db:                  # other vectors, same chunks
        db.execute("UPDATE embeddings SET vector = (SELECT vector FROM embeddings ORDER BY chunk DESC LIMIT 1)")
    anchor["assets_sha256"]["qwen-index.sqlite3"] = ci.file_sha256(release / "qwen-index.sqlite3")
    assert any(f.endswith("chunks embedded again on this runner") for f in seed_check(copy, release, anchor,
                                                                                     encoder, spec)[1])
    (release / "oi-embedding.json").unlink()
    report, failed = seed_check(copy, release, anchor, encoder, spec)
    assert not report["ok"] and failed == ["release assets against the committed anchor"]


def test_the_workflow_seeds_from_the_anchored_release_and_stops_on_a_mismatch():
    embed = next(s for s in WORKFLOW.split("\n      - ") if s.startswith("name: Embed the corpus copy"))
    assert "SEED_RELEASE: eval-baseline-qwen-2026-10-29" in WORKFLOW
    assert "gold_eval_ci.py check-seed" in embed and 'eval/baselines/$SEED_RELEASE.json' in embed
    assert embed.index("check-seed") < embed.index("cp work/seed/qwen-index.sqlite3 work/store/documents.sqlite3")
    assert "exit 1" in embed[embed.index("check-seed"):embed.index("# otherwise")]       # no silent fallback
    anchor = json.loads((ROOT / "eval/baselines/eval-baseline-qwen-2026-10-29.json").read_text())
    assert anchor["corpus"]["corpus_tar_sha256"] == ci.pinned_corpus(ROOT / "eval/gold/v1/documents.json")
    assert set(ci.SEED_ASSETS) <= set(anchor["assets_sha256"])
