"""Semantic and hybrid search: JSON extraction, embedding storage, model identity, scope
isolation and authorization. The model is replaced by a small deterministic fake encoder;
real models run only in the separate comparison workflow."""

import json
import math
from pathlib import Path
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from open_intelligence.acquisition import sources
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.documents import cli as documents_cli, embeddings, service
from open_intelligence.documents.extract import detect_format, extract
from open_intelligence.documents import index as index_module
from open_intelligence.documents.index import DocumentIndex, fts_query

sys.path.insert(0, str(Path(__file__).parent))
from test_documents import AUTHORITY, no_network, process, root, run, search, store  # noqa: F401 (fixtures)

# Words mapped to shared "concepts" across German and English, so the fake model behaves
# like a multilingual embedding model: related texts share no word but get close vectors.
CONCEPTS = {
    "crypto": 0, "krypto": 0, "digital": 0, "asset": 0, "stablecoin": 0, "stablecoins": 0,
    "lobbied": 1, "lobbying": 1, "einfluss": 1, "influence": 1, "lobbyarbeit": 1,
    "legislation": 2, "gesetzgebung": 2, "bill": 2, "gesetz": 2, "regulation": 2, "regulierung": 2,
    "dividend": 3, "dividende": 3, "dividendenstichtag": 3, "aktien": 3, "shares": 3,
    "tax": 4, "steuer": 4, "kapitalertragsteuer": 4, "steuerschaden": 4, "refund": 4, "erstattung": 4,
    "weather": 5, "wetter": 5, "rain": 5,
}


class FakeEncoder:
    def __init__(self, name="fake/model", digest="f" * 64, dimensions=8):
        self.info = {"model": name, "revision": "0" * 40, "digest": digest, "dimensions": dimensions,
                     "query_prefix": "", "document_prefix": "", "max_tokens": 1024}
        self.calls = []

    def _vector(self, text):
        v = [0.0] * self.info["dimensions"]
        for word in "".join(c.lower() if c.isalnum() else " " for c in text).split():
            for stem, concept in CONCEPTS.items():
                if word.startswith(stem):
                    v[concept] += 1.0
        v[-1] += 0.05   # every text is slightly similar to every other
        return v

    def encode_documents(self, texts):
        self.calls.append(len(texts))
        return [self._vector(t) for t in texts]

    def encode_query(self, text):
        return self._vector(text)


LDA = json.dumps({"filing_uuid": "a" * 8, "registrant": {"name": "Example Exchange Inc."},
                  "lobbying_activities": [{"general_issue_code": "FIN",
                                           "description": "Digital asset market structure legislation; "
                                                          "stablecoin bill."}]}).encode()
DIP = json.dumps({"id": "1", "text": "Antwort der Bundesregierung\nAktiengeschäfte um den Dividendenstichtag "
                                     "führten zur Erstattung nicht gezahlter Kapitalertragsteuer.\n\nZweiter "
                                     "Absatz."}).encode()
WEATHER = b"<p>Rain is expected tomorrow, the weather stays cold.</p>"


def embedded(root, workspace=None, encoder=None, **kw):
    return service.embed(context(root, workspace), authority=AUTHORITY, encoder=encoder or FakeEncoder(), **kw)


def corpus(root, workspace=None):
    ids = [store(root, workspace, LDA, name="filing.json", content_type="application/json"),
           store(root, workspace, DIP, name="dip-text.json", content_type="application/json"),
           store(root, workspace, WEATHER, name="weather.html")]
    for r in ids:
        assert process(root, r.retrieval_id, workspace).status == "indexed"
    return ids


# -- JSON extraction ---------------------------------------------------------------------------------

def test_json_is_rendered_as_decoded_text_without_byte_ranges():
    assert detect_format(DIP, "application/json") == "json"
    result = extract(DIP, "application/json")
    assert (result.format, result.engine, result.status, result.byte_basis) == \
        ("json", "deterministic-json", "ok", "none")
    texts = [b.text for b in result.blocks]
    assert "id: \"1\"" not in texts and texts[0] == "id: 1"
    assert "Antwort der Bundesregierung" in texts and "Zweiter Absatz." in texts       # escapes decoded
    assert all(b.byte_range is None for b in result.blocks) and "not to original bytes" in result.warnings[0]
    lda = [b.text for b in extract(LDA, "application/json").blocks]
    assert lda[0].splitlines() == ["filing_uuid: aaaaaaaa", "registrant.name: Example Exchange Inc.",
                                   "lobbying_activities[0].general_issue_code: FIN",
                                   "lobbying_activities[0].description: Digital asset market structure "
                                   "legislation; stablecoin bill."]
    assert extract(b"[]", "application/json").status == "partial"
    assert extract(b'{"a": broken', "application/json").format == "plain"


# -- semantic and hybrid search ----------------------------------------------------------------------

def test_semantic_search_finds_related_text_without_shared_words(root):
    corpus(root)
    report = embedded(root)
    assert report["embedded"] == report["index"]["vectors"] == report["index"]["chunks"] > 0
    question = "Wie wurde Einfluss auf die Krypto-Gesetzgebung genommen?"
    assert search(root, question)["results"] == []                         # no shared words
    found = search(root, question, mode="semantic", encoder=FakeEncoder())
    best = found["results"][0]
    assert best["sources"][0]["record_id"] == "filing.json" and 0 < best["scores"]["cosine"] <= 1
    assert found["embedding_model"]["digest"] == "f" * 64 and "not evidence" in found["limitations"][-1]
    assert [r["scores"]["cosine"] for r in found["results"]] == \
        sorted((r["scores"]["cosine"] for r in found["results"]), reverse=True)
    assert best["extraction"]["byte_basis"] == "none" and best["location"]["original_bytes"] is None


def test_hybrid_search_fuses_word_and_semantic_rankings(root):
    corpus(root)
    embedded(root)
    report = search(root, "Kapitalertragsteuer Erstattung Dividendenstichtag", mode="hybrid", encoder=FakeEncoder())
    best = report["results"][0]
    assert best["sources"][0]["record_id"] == "dip-text.json"
    assert {"rrf", "bm25", "cosine", "bm25_rank", "cosine_rank"} <= set(best["scores"])
    assert report["fts_expression"] == '"Kapitalertragsteuer" OR "Erstattung" OR "Dividendenstichtag"'
    assert len({r["chunk_id"] for r in report["results"]}) == len(report["results"])     # no duplicates
    # words mode with --match any ranks by BM25 instead of requiring every term
    assert search(root, "Kapitalertragsteuer unbekanntesWort")["results"] == []
    assert search(root, "Kapitalertragsteuer unbekanntesWort", match="any")["results"]
    assert fts_query("x y", any_term=True) == '"x" OR "y"'
    assert fts_query("Wer sind die Verantwortlichen?", any_term=True) == '"Verantwortlichen?"'   # function words
    assert fts_query("die und", any_term=True) == '"die" OR "und"'          # nothing else left: kept
    assert fts_query("die Bank", phrase=True, any_term=True) == '"die Bank"'


def test_semantic_modes_need_a_model(root):
    corpus(root)
    with pytest.raises(ValueError):
        search(root, "Krypto", mode="semantic")
    with pytest.raises(ValueError):
        search(root, "Krypto", mode="nonsense", encoder=FakeEncoder())


def test_diagnostics_reconstruct_the_actual_fusion_without_another_query(root):
    corpus(root)
    encoder = FakeEncoder()
    embedded(root, encoder=encoder)
    plain = search(root, "Krypto Einfluss", mode="hybrid", encoder=encoder, limit=1)
    calls = []
    original = encoder.encode_query
    encoder.encode_query = lambda query: (calls.append(query), original(query))[1]
    traced = search(root, "Krypto Einfluss", mode="hybrid", encoder=encoder, limit=1, diagnostics=True)
    trace = traced.pop("diagnostics")
    assert traced == plain and calls == ["Krypto Einfluss"]
    assert len(trace["query_vector_sha256"]) == 64
    fused, documents = {}, {}
    for ranking in trace["candidates"].values():
        for entry in ranking:
            cid = entry["chunk_id"]
            documents[cid] = entry["sha256"]
            fused[cid] = fused.get(cid, 0.0) + 1 / (trace["parameters"]["rrf_k"] + entry["rank"])
    order = sorted(fused, key=lambda cid: (-fused[cid], documents[cid], cid))
    assert [r["chunk_id"] for r in traced["results"]] == order[:1]
    assert trace["not_returned_after_fusion"] == sorted(order[1:])
    assert trace["candidate_union_count"] == len(order) > 1


# -- vectors follow the chunks; one model per index ---------------------------------------------------

def test_embedding_is_incremental_and_follows_reprocessing(root):
    ids = corpus(root)
    first = embedded(root)
    assert embedded(root)["embedded"] == 0                                  # nothing missing
    process(root, ids[0].retrieval_id, force=True)                          # chunks replaced -> vectors gone
    state = DocumentIndex(root, scope="public").embedding_model()
    assert state["vectors"] < state["chunks"]
    report = search(root, "Krypto Einfluss", mode="semantic", encoder=FakeEncoder())
    assert report["coverage"]["chunks_without_vectors"] == state["chunks"] - state["vectors"]
    again = embedded(root)
    assert again["embedded"] == state["chunks"] - state["vectors"] and again["index"]["vectors"] == \
        first["index"]["vectors"]


def test_another_model_is_refused_unless_replaced(root):
    corpus(root)
    embedded(root)
    other = FakeEncoder("other/model", digest="e" * 64)
    with pytest.raises(ValueError, match="another embedding model"):
        embedded(root, encoder=other)
    report = search(root, "Krypto", mode="semantic", encoder=other)       # vectors of model f are not used
    assert report["results"] == [] and report["coverage"]["indexes_without_vectors_of_this_model"] == ["public"]
    replaced = embedded(root, encoder=other, replace=True)
    assert replaced["embedded"] == replaced["index"]["chunks"] and replaced["index"]["model"] == "other/model"
    assert search(root, "Krypto", mode="semantic", encoder=other)["results"]


def test_version_1_indexes_gain_the_embedding_tables(tmp_path):
    path = tmp_path / DocumentIndex.FILENAME
    db = sqlite3.connect(path, isolation_level=None)
    for statement in index_module.STEPS[0][1]:  # the version-1 schema, as an index of that format has it
        db.execute(statement)
    db.execute("INSERT INTO partition VALUES (1, 'public')")
    db.execute("PRAGMA user_version = 1")
    db.close()
    index = DocumentIndex(tmp_path, scope="public")
    assert index.embedding_model() == {"model": None, "vectors": 0, "chunks": 0}
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2


# -- scopes and authorization --------------------------------------------------------------------------

def test_semantic_search_respects_scopes(root):
    private = store(root, "alpha", LDA, name="notes.json", content_type="application/json")
    process(root, private.retrieval_id, "alpha")
    public = store(root, None, DIP, name="dip.json", content_type="application/json")
    process(root, public.retrieval_id)
    embedded(root, "alpha")
    embedded(root)
    question, encoder = "Krypto Einfluss Gesetzgebung", FakeEncoder()
    assert all(r["sources"][0]["record_id"] != "notes.json"
               for r in search(root, question, mode="semantic", encoder=encoder)["results"])
    assert all(r["sources"][0]["record_id"] != "notes.json"
               for r in search(root, question, "beta", mode="semantic", encoder=encoder)["results"])
    in_alpha = search(root, question, "alpha", mode="hybrid", encoder=encoder)["results"]
    assert in_alpha[0]["sources"][0]["record_id"] == "notes.json"
    assert {r["index_scope"] for r in in_alpha} == {context(root, "alpha").scope, "public"}


def test_withdrawn_permission_and_deletion_withhold_semantic_results(root, monkeypatch, capsys):
    from open_intelligence.acquisition import cli as acquisition_cli
    ids = corpus(root)
    embedded(root)
    narrowed = dict(sources.TRUSTED_RESTRICTIONS)
    narrowed["sec"] = SourceRestrictions("open-source-research", frozenset({Operation.READ, Operation.PROCESS}))
    monkeypatch.setattr(sources, "TRUSTED_RESTRICTIONS", narrowed)
    report = search(root, "Krypto Einfluss", mode="semantic", encoder=FakeEncoder())
    assert report["results"] == [] and report["coverage"]["withheld_results"] > 0
    monkeypatch.undo()
    acquisition_cli.main(["originals", "delete", ids[0].retrieval_id, "--confirm", "--actor", "t", "--store", str(root)])
    capsys.readouterr()
    report = search(root, "Krypto Einfluss Gesetzgebung", mode="semantic", encoder=FakeEncoder())
    assert all(r["source_sha256"] != ids[0].sha256 for r in report["results"])


def test_embedding_skips_originals_no_longer_permitted(root, monkeypatch):
    corpus(root)
    narrowed = dict(sources.TRUSTED_RESTRICTIONS)
    narrowed["sec"] = SourceRestrictions("open-source-research", frozenset({Operation.READ, Operation.REFERENCE}))
    monkeypatch.setattr(sources, "TRUSTED_RESTRICTIONS", narrowed)
    encoder = FakeEncoder()
    report = embedded(root, encoder=encoder)
    assert report["embedded"] == 0 and report["skipped_not_permitted"] == report["index"]["chunks"] > 0
    assert encoder.calls == []                                             # no text reached the model


# -- CLI ----------------------------------------------------------------------------------------------

def test_cli_embed_and_search_modes(root, capsys, monkeypatch):
    monkeypatch.setattr(documents_cli, "ENCODER", lambda directory, **options: FakeEncoder())
    corpus(root)
    code, out = run(root, "embed", "--model-dir", "unused", capsys=capsys)
    assert code == 0 and "Embedded" in out and "fake/model" in out
    code, out = run(root, "search", "Einfluss auf Krypto-Gesetzgebung", "--mode", "semantic", capsys=capsys)
    assert code == 0 and "filing.json" in out and "cosine" in out and "not evidence" in out
    code, out = run(root, "search", "Einfluss auf Krypto-Gesetzgebung", "--mode", "hybrid", "--json", capsys=capsys)
    assert code == 0 and json.loads(out)["mode"] == "hybrid"
    code, out = run(root, "status", capsys=capsys)
    assert "Embeddings: fake/model" in out


def test_cli_without_a_local_model_explains_and_downloads_nothing(root, capsys, monkeypatch):
    monkeypatch.delenv(embeddings.ENV_MODEL, raising=False)
    corpus(root)
    code = documents_cli.main(["search", "Krypto", "--mode", "semantic", "--actor", "t", "--store", str(root)])
    assert code == 2 and "no local embedding model" in capsys.readouterr().err
    assert run(root, "search", "Kapitalertragsteuer", capsys=capsys)[0] == 0   # words mode needs no model


# -- model directory, manifest and vector math ------------------------------------------------------

def make_model_dir(tmp_path, files=None):
    directory = tmp_path / "model"
    directory.mkdir()
    files = files or {"config.json": b"{}", "model.safetensors": b"weights"}
    for name, data in files.items():
        (directory / name).write_bytes(data)
    manifest = {"model": "BAAI/bge-m3", "revision": "1" * 40, "query_prefix": "", "document_prefix": "",
                "files": {name: {"size": len(data), "sha256": embeddings.file_digest(directory / name)}
                          for name, data in files.items()}}
    (directory / embeddings.MANIFEST).write_text(json.dumps(manifest))
    return directory, manifest


def test_model_manifest_is_checked(tmp_path):
    with pytest.raises(embeddings.ModelError, match="no local embedding model"):
        embeddings.read_manifest(tmp_path / "missing")
    directory, manifest = make_model_dir(tmp_path)
    assert embeddings.read_manifest(directory)["digest"] == embeddings.manifest_digest(manifest["files"])
    (directory / "model.safetensors").write_bytes(b"changed weights")
    with pytest.raises(embeddings.ModelError, match="missing or changed"):
        embeddings.read_manifest(directory)
    manifest["files"] = {"../outside": {"size": 1}}
    (directory / embeddings.MANIFEST).write_text(json.dumps(manifest))
    with pytest.raises(embeddings.ModelError):
        embeddings.read_manifest(directory)


def test_encoder_without_the_library_fails_safely(tmp_path, monkeypatch):
    import builtins
    real_import = builtins.__import__

    def no_library(name, *args, **kwargs):
        if name == "sentence_transformers":
            raise ImportError(name)
        return real_import(name, *args, **kwargs)
    monkeypatch.setattr(builtins, "__import__", no_library)
    for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"):
        monkeypatch.delenv(name, raising=False)
    directory, _ = make_model_dir(tmp_path)
    with pytest.raises(embeddings.ModelError, match="not installed"):
        embeddings.Encoder(directory)
    import os
    assert os.environ["HF_HUB_OFFLINE"] == "1"


def test_vectors_are_normalized_and_similarities_match(monkeypatch):
    a, b = embeddings.pack([3.0, 4.0]), embeddings.pack([1.0, 0.0])
    assert len(a) == 8
    expected = [1.0, 0.6]
    assert [round(x, 5) for x in embeddings.similarities([3, 4], [a, b])] == expected
    import builtins
    real_import = builtins.__import__
    monkeypatch.setattr(builtins, "__import__",
                        lambda name, *args, **kw: (_ for _ in ()).throw(ImportError(name)) if name == "numpy"
                        else real_import(name, *args, **kw))
    assert [round(x, 5) for x in embeddings.similarities([3, 4], [a, b])] == expected   # pure Python path
    with pytest.raises(ValueError):
        embeddings.similarities([1, 2, 3], [a])
    assert math.isclose(sum(x * x for x in embeddings.similarities([1, 0], [b])), 1.0)


def test_default_model_is_pinned_and_commit_prefixes_resolve():
    import importlib.util
    assert embeddings.KNOWN_MODELS[embeddings.DEFAULT_MODEL].revision
    path = Path(__file__).parent.parent / "scripts" / "fetch_embedding_model.py"
    spec = importlib.util.spec_from_file_location("fetch_embedding_model", path)
    fetch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fetch)

    class Api:
        def list_repo_commits(self, model):
            return [type("C", (), {"commit_id": c})() for c in ("97b0c614be" + "1" * 30, "abc" + "2" * 37)]
    assert fetch.resolve_revision(Api(), "m", "97b0c614be") == "97b0c614be" + "1" * 30
    assert fetch.resolve_revision(Api(), "m", "main") == "main"
    with pytest.raises(SystemExit):
        fetch.resolve_revision(Api(), "m", "deadbeef00")


def test_same_size_tampering_of_a_model_file_is_detected(tmp_path):
    directory, manifest = make_model_dir(tmp_path)
    (directory / "model.safetensors").write_bytes(b"WEIGHTS")              # same size, other bytes
    with pytest.raises(embeddings.ModelError, match="SHA-256"):
        embeddings.read_manifest(directory)
    assert embeddings.read_manifest(directory, verify_hashes=False)["digest"]   # sizes alone would pass
    for broken in ({"config.json": {"size": 2}}, {"config.json": {"size": "2", "sha256": "0" * 64}},
                   {"config.json": {"size": 2, "sha256": "xyz"}}, {}):
        manifest["files"] = broken
        (directory / embeddings.MANIFEST).write_text(json.dumps(manifest))
        with pytest.raises(embeddings.ModelError, match="not a valid model manifest"):
            embeddings.read_manifest(directory)


@pytest.mark.parametrize("mode", ["semantic", "hybrid"])
def test_semantic_and_hybrid_decide_each_capture_set_separately(root, monkeypatch, mode):
    from open_intelligence.documents.chunking import ChunkConfig
    from open_intelligence.documents.extract import ExtractionConfig
    from test_documents import fake_docling
    body = b"<p>Lobbying on digital asset legislation and a stablecoin bill.</p>"
    public = store(root, None, body, name="register.html")
    private = store(root, "alpha", body, name="notiz.html")
    process(root, public.retrieval_id)
    alpha = context(root, "alpha")
    service.process(alpha, private.retrieval_id, authority=AUTHORITY, extraction=ExtractionConfig(),
                    chunking=ChunkConfig(target_chars=800, max_chars=1600), docling=fake_docling())
    embedded(root)
    embedded(root, "alpha")
    narrowed = dict(sources.TRUSTED_RESTRICTIONS)
    narrowed["sec"] = SourceRestrictions("open-source-research", frozenset({Operation.READ, Operation.PROCESS}))
    monkeypatch.setattr(sources, "TRUSTED_RESTRICTIONS", narrowed)
    report = search(root, "Krypto Gesetzgebung lobbying", "alpha", mode=mode, encoder=FakeEncoder())
    assert report["results"] and {r["index_scope"] for r in report["results"]} == {alpha.scope}
    assert "register.html" not in json.dumps(report["results"])
    monkeypatch.undo()
    beta = context(root, "beta")
    hidden = store(root, "beta", body, name="geheim.html", restrictions=SourceRestrictions(
        "open-source-research", frozenset({Operation.READ, Operation.PROCESS, Operation.PERSIST})))
    service.process(beta, hidden.retrieval_id, authority=AUTHORITY, extraction=ExtractionConfig(),
                    chunking=ChunkConfig(target_chars=800, max_chars=1600), docling=fake_docling())
    embedded(root, "beta")
    report = search(root, "Krypto Gesetzgebung lobbying", "beta", mode=mode, encoder=FakeEncoder())
    assert report["results"] and {r["index_scope"] for r in report["results"]} == {"public"}
    assert "geheim.html" not in json.dumps(report["results"])


def test_withheld_semantic_results_do_not_push_permitted_ones_out(root, monkeypatch):
    for i in range(40):                                    # most similar, but will be withheld
        process(root, store(root, None, f"<p>Crypto lobbying legislation stablecoin bill {i}.</p>".encode(),
                            name=f"hoch{i}.html").retrieval_id)
    for i in range(2):
        process(root, store(root, None, f"<p>Weather report {i} with a single crypto remark.</p>".encode(),
                            provider="gleif", name=f"niedrig{i}.html").retrieval_id)
    embedded(root)
    narrowed = dict(sources.TRUSTED_RESTRICTIONS)
    narrowed["sec"] = SourceRestrictions("open-source-research", frozenset({Operation.READ, Operation.PROCESS}))
    monkeypatch.setattr(sources, "TRUSTED_RESTRICTIONS", narrowed)
    report = search(root, "Krypto Einfluss Gesetzgebung", limit=2, mode="semantic", encoder=FakeEncoder())
    assert sorted(r["sources"][0]["record_id"] for r in report["results"]) == ["niedrig0.html", "niedrig1.html"]
    assert report["coverage"]["withheld_results"] == 40 and report["coverage"]["scan_limit_reached"] == []
    monkeypatch.setattr(service, "SCAN_LIMIT", 10)
    bounded = search(root, "Krypto Einfluss Gesetzgebung", limit=2, mode="semantic", encoder=FakeEncoder())
    assert bounded["results"] == [] and bounded["coverage"]["scan_limit_reached"] == ["public"]
    traced = search(root, "Krypto Einfluss Gesetzgebung", limit=2, mode="semantic", encoder=FakeEncoder(),
                    diagnostics=True)
    assert traced.pop("diagnostics")["candidates"] == {"cosine": []}
    assert traced == bounded
    monkeypatch.setattr(service, "SCAN_LIMIT", 2000)
    traced = search(root, "Krypto Einfluss Gesetzgebung", limit=2, mode="hybrid", encoder=FakeEncoder(),
                    diagnostics=True)
    allowed = {r["source_sha256"] for r in report["results"]}
    assert all(c["sha256"] in allowed for pool in traced["diagnostics"]["candidates"].values() for c in pool)


# -- identity of stored vectors (review 30.10.) ---------------------------------------------------

def test_a_vector_is_not_stored_for_another_chunk_under_a_reused_row_id(root):
    """A chunk is deleted while its batch is being embedded and SQLite gives its row id to a
    new chunk with other text: the old vector must not be stored for the new text."""
    corpus(root)
    index = DocumentIndex(root, scope="public")
    index.use_embedding_model(FakeEncoder().info)
    rows = index.chunks_without_vectors(100)
    with sqlite3.connect(index.path) as db:
        last = max(rows, key=lambda r: r[0])
        old = db.execute("SELECT id, chunk_id, sha256, sequence, headings, heading_path, pages, kinds FROM chunks "
                         "WHERE id = ?", (last[0],)).fetchone()
        db.execute("DELETE FROM chunks WHERE id = ?", (last[0],))
        db.execute("INSERT INTO chunks (chunk_id, sha256, sequence, text, headings, heading_path, pages, kinds) "
                   "VALUES (?,?,?,?,?,?,?,?)", ("new-" + old[1], old[2], old[3], "Ganz anderer Text.", old[4], old[5],
                                                old[6], old[7]))
        assert db.execute("SELECT id FROM chunks WHERE chunk_id = ?", ("new-" + old[1],)).fetchone()[0] == last[0]
    added = index.add_vectors([(r, embeddings.pack([1.0] * 8)) for r in rows], model=FakeEncoder().info)
    assert added == len(rows) - 1
    with sqlite3.connect(index.path) as db:
        assert db.execute("SELECT count(*) FROM embeddings WHERE chunk = ?", (last[0],)).fetchone()[0] == 0


def test_the_model_identity_covers_prefixes_token_limit_and_dimensions():
    base = {"model": "m", "revision": "r", "files_digest": "a" * 64, "dimensions": 8, "query_prefix": "q: ",
            "document_prefix": "", "max_tokens": 512}
    digest = embeddings.profile_digest(base)
    for key, value in (("query_prefix", ""), ("document_prefix", "d: "), ("max_tokens", 256), ("dimensions", 16),
                       ("files_digest", "b" * 64), ("revision", "s")):
        assert embeddings.profile_digest({**base, key: value}) != digest, key
    assert embeddings.profile_digest({**base, "device": "mps", "python": "3.13"}) == digest   # not computational


def test_vectors_of_an_older_index_are_kept_only_if_their_recorded_profile_matches(root):
    corpus(root)
    legacy = {"model": "fake/model", "revision": "0" * 40, "digest": "a" * 64, "dimensions": 8,
              "query_prefix": "q: ", "document_prefix": "", "max_tokens": 512}      # files digest only (before 30.10.)
    embedded(root, encoder=FakeEncoder(digest="a" * 64))
    index = DocumentIndex(root, scope="public")
    with sqlite3.connect(index.path) as db:
        db.execute("UPDATE embedding_model SET description = ?", (json.dumps(legacy),))
    current = {**legacy, "files_digest": "a" * 64}
    for key, value in (("query_prefix", ""), ("max_tokens", 256)):          # the stored vectors were made otherwise
        with pytest.raises(ValueError, match="another embedding model"):
            index.use_embedding_model({**current, key: value})
    vectors = index.embedding_model()["vectors"]
    assert vectors and index.embedding_model()["digest"] == "a" * 64       # nothing deleted, nothing changed
    before = index.path.read_bytes()
    assert index.use_embedding_model({**current, "profile_digest": embeddings.profile_digest(current)}) == {}
    assert index.embedding_model()["digest"] == "a" * 64
    assert index.embedding_model()["vectors"] == vectors
    assert index.path.read_bytes() == before


def test_encoder_keeps_the_released_file_digest(monkeypatch):
    manifest = {"model": "fake/model", "revision": "0" * 40, "digest": "a" * 64,
                "query_prefix": "Q: ", "document_prefix": ""}
    monkeypatch.setattr(embeddings, "read_manifest", lambda _: manifest)
    monkeypatch.setattr(embeddings, "_offline_environment", lambda: None)
    monkeypatch.setitem(sys.modules, "sentence_transformers", SimpleNamespace(
        SentenceTransformer=lambda *a, **kw: SimpleNamespace(max_seq_length=2048, get_embedding_dimension=lambda: 8)))
    monkeypatch.setattr("importlib.metadata.version", lambda _: "test")
    info = embeddings.Encoder("unused").info
    assert info["digest"] == info["files_digest"] == manifest["digest"]
    assert info["profile_digest"] == embeddings.checked_profile(info) != info["digest"]


@pytest.mark.parametrize("key,value", [("query_prefix", "Q: "), ("document_prefix", "D: "),
                                      ("max_tokens", 512), ("revision", "1" * 40), ("dimensions", 16)])
def test_same_files_other_profile_is_not_searched_or_silently_reused(root, key, value):
    corpus(root)
    embedded(root)
    other = FakeEncoder()
    other.info[key] = value
    report = search(root, "Krypto", mode="semantic", encoder=other)
    assert report["results"] == []
    assert report["coverage"]["indexes_without_vectors_of_this_model"] == ["public"]
    with pytest.raises(ValueError, match="another embedding model"):
        embedded(root, encoder=other)
    replaced = embedded(root, encoder=other, replace=True)
    assert replaced["embedded"] == replaced["index"]["chunks"]
    assert replaced["index"]["digest"] == "f" * 64
    assert search(root, "Krypto", mode="semantic", encoder=other)["results"]


def test_incomplete_legacy_description_requires_explicit_replacement(root):
    corpus(root)
    embedded(root)
    index = DocumentIndex(root, scope="public")
    legacy = dict(FakeEncoder().info)
    del legacy["max_tokens"]
    with sqlite3.connect(index.path) as db:
        db.execute("UPDATE embedding_model SET description = ?", (json.dumps(legacy),))
    before = index.path.read_bytes()
    assert search(root, "Krypto", mode="semantic", encoder=FakeEncoder())["results"] == []
    with pytest.raises(ValueError, match="another embedding model"):
        embedded(root)
    assert index.path.read_bytes() == before
    assert embedded(root, replace=True)["embedded"] > 0


@pytest.mark.parametrize("change", ["text", "heading_path", "chunk_id", "remove", "identical"])
def test_chunk_snapshot_guard_covers_reindexing(root, change):
    corpus(root)
    index = DocumentIndex(root, scope="public")
    model = FakeEncoder().info
    index.use_embedding_model(model)
    row = index.chunks_without_vectors(1)[0]
    with sqlite3.connect(index.path) as db:
        if change in ("remove", "identical"):
            saved = db.execute("SELECT * FROM chunks WHERE id = ?", (row[0],)).fetchone()
            db.execute("DELETE FROM chunks WHERE id = ?", (row[0],))
            if change == "identical":
                db.execute("INSERT INTO chunks VALUES (" + ",".join("?" for _ in saved) + ")", saved)
        else:
            db.execute(f"UPDATE chunks SET {change} = {change} || ' changed' WHERE id = ?", (row[0],))
    assert index.add_vectors([(row, embeddings.pack([1.0] * 8))], model=model) == (change == "identical")


def test_inflight_batch_is_rejected_when_another_writer_changes_only_the_profile(root):
    corpus(root)
    index = DocumentIndex(root, scope="public")
    model = FakeEncoder().info
    index.use_embedding_model(model)
    rows = index.chunks_without_vectors(100)
    with ThreadPoolExecutor() as pool:
        pool.submit(index.use_embedding_model, {**model, "max_tokens": 512}, replace=True).result()
    with pytest.raises(ValueError, match="changed during the run"):
        index.add_vectors([(row, embeddings.pack([1.0] * 8)) for row in rows], model=model)
    assert index.embedding_model()["vectors"] == 0


def test_two_writers_of_the_same_profile_do_not_duplicate_vectors(root):
    corpus(root)
    index = DocumentIndex(root, scope="public")
    model = FakeEncoder().info
    index.use_embedding_model(model)
    rows = [(row, embeddings.pack([1.0] * 8)) for row in index.chunks_without_vectors(100)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(index.add_vectors, rows, model=model)
        b = pool.submit(index.add_vectors, rows, model=model)
        assert a.result() == b.result() == len(rows)
    assert index.embedding_model()["vectors"] == len(rows)


def test_inconsistent_explicit_profile_is_rejected(root):
    corpus(root)
    model = FakeEncoder().info
    index = DocumentIndex(root, scope="public")
    for extra in ({"files_digest": "a" * 64}, {"profile_digest": "b" * 64}):
        with pytest.raises(ValueError, match="incomplete or inconsistent"):
            index.use_embedding_model({**model, **extra})


def test_reindex_during_encoding_retries_the_new_chunk(root):
    process(root, store(root, None, b"<p>Crypto lobbying legislation.</p>", name="source.html").retrieval_id)
    index = DocumentIndex(root, scope="public")

    class RacingEncoder(FakeEncoder):
        def encode_documents(self, texts):
            vectors = super().encode_documents(texts)
            if len(self.calls) == 1:
                def replace():
                    with sqlite3.connect(index.path) as db:
                        db.execute("UPDATE chunks SET text = 'Weather rain cold.', chunk_id = chunk_id || '-new'")
                with ThreadPoolExecutor() as pool:
                    pool.submit(replace).result()
            return vectors

    encoder = RacingEncoder()
    assert embedded(root, encoder=encoder, batch=1)["embedded"] == 1
    assert encoder.calls == [1, 1]
    with sqlite3.connect(index.path) as db:
        heading, text, blob = db.execute("SELECT c.heading_path, c.text, e.vector FROM chunks c "
                                        "JOIN embeddings e ON c.id = e.chunk").fetchone()
    assert blob == embeddings.pack(encoder._vector(embeddings.document_text(heading, text)))
