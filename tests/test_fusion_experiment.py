"""E2 offline fusion experiment (scripts/fusion_experiment.py): variants, baseline check, refusals."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("fusion_experiment", ROOT / "scripts/fusion_experiment.py")
fx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fx)
case_spec = importlib.util.spec_from_file_location("analysis_cases", ROOT / "tests/test_gold_error_analysis.py")
cases = importlib.util.module_from_spec(case_spec)
case_spec.loader.exec_module(cases)

A, B = "a" * 64, "b" * 64


def hits(prefix, n, sha=A):
    return [{"chunk_id": f"{prefix}{i}", "sha256": sha} for i in range(n)]


def test_variants_follow_their_definitions():
    words = hits("w", 50)
    semantic = hits("s", 48) + [words[30], words[31]]               # two chunks in both lists, far down
    pool = fx.candidates({"words-any": words, "semantic": semantic})
    assert pool[(A, "w30")] == {"words-any": 31, "semantic": 49}
    assert fx.rrf(pool[(A, "w0")]) == 1 / 61 and fx.rrf(pool[(A, "w0")], k=20) == 1 / 21
    assert fx.rrf(pool[(A, "w0")], weights=(1.5, 1.0)) == 1.5 / 61
    base = fx.ordered(pool, fx.rrf)
    assert base[:2] == [(A, "w30"), (A, "w31")]                      # both lists beat a single rank 1
    lists = fx.fuse({"words-any": words, "semantic": semantic})
    assert all(len(v) == fx.LIMIT for v in lists.values()) and lists["rrf-k60"] == base[:50]
    assert lists["weighted"][2] == (A, "w0")                          # words-any 1.5 wins the rank-1 tie


def test_protected_adds_only_the_missing_single_list_hits_and_keeps_rrf_order():
    words = [{"chunk_id": f"x{i}", "sha256": A} for i in range(12)] + hits("w", 38)
    semantic = [{"chunk_id": f"x{i}", "sha256": A} for i in range(12)] + hits("s", 38)
    pool = fx.candidates({"words-any": words, "semantic": semantic})
    base = fx.ordered(pool, fx.rrf)
    assert all(len(pool[k]) == 2 for k in base[:10])                 # no single-list hit in the top 10
    out = fx.protected(pool, base)
    head = out[:10]
    assert head[:8] == base[:8] and {head[8], head[9]} == {(A, "s0"), (A, "w0")}   # own rank 13, the best ones
    assert head == sorted(head, key=base.index) and len(out) == len(base) and set(out) == set(base)
    assert out[10:12] == base[8:10]                                   # the displaced ones follow in RRF order
    already = base[:8] + [(A, "w0"), (A, "s0")] + [k for k in base[8:] if k not in ((A, "w0"), (A, "s0"))]
    assert fx.protected(pool, already) == already                     # two single-list hits present: unchanged


def consistent(tmp_path):
    case = cases.Case(tmp_path)
    merged = fx.analysis.rankings_by_question([case.words, case.semantic])
    measured = fx.measure(case.results, case.gold, merged)
    for q in case.questions:
        for k in fx.ev.KS:
            case.results["metrics"][q]["hybrid"][str(k)] = measured["metrics"][q]["rrf-k60"][k]
    case.write(keep_digests=True)
    return case


def run(case, capsys, *extra):
    code = fx.main(["--results", str(case.dir / "results.json"), "--gold", str(case.gold),
                    *[a for p in case.paths() for a in ("--rankings", str(p))], *extra])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_end_to_end_reports_every_variant_with_digests(tmp_path, capsys):
    case = consistent(tmp_path)
    code, out, err = run(case, capsys, "--json", str(tmp_path / "e2.json"))
    assert code == 0, err
    assert "reproduces the frozen hybrid list" in out
    for name in fx.VARIANTS:
        assert f"| {case.questions[0]} | {name} |" in out and f"| {name} |" in out
    assert "not assessed" in out and "Success criterion" in out
    record = json.loads((tmp_path / "e2.json").read_text())
    assert record["inputs"]["rankings"][0]["sha256"] == fx.analysis.sha256_file(case.paths()[0])
    assert set(record["verdict"]) == {"rrf-k20", "weighted", "protected"}
    assert record["code"]["fusion_experiment.py"] == fx.analysis.sha256_file(ROOT / "scripts/fusion_experiment.py")


def test_baseline_not_reproduced_or_inputs_inconsistent_are_refused(tmp_path, capsys):
    case = consistent(tmp_path)
    q = case.questions[0]
    hybrid = case.semantic["rankings"][q]["hybrid"]
    hybrid[0], hybrid[1] = hybrid[1], hybrid[0]
    case.write()                                                         # digests match, list is not the fusion
    merged = fx.analysis.rankings_by_question([case.words, case.semantic])
    for qq in case.questions:
        for k in fx.ev.KS:
            case.results["metrics"][qq]["hybrid"][str(k)] = fx.measure(case.results, case.gold, merged)["metrics"][qq]["rrf-k60"][k]
    case.write(keep_digests=True)
    code, out, err = run(case, capsys)
    assert code == 2 and out == "" and "does not reproduce the frozen hybrid list" in err

    case = consistent(tmp_path / "metrics")
    case.results["metrics"][q]["hybrid"]["10"] = {**case.results["metrics"][q]["hybrid"]["10"], "recall_rel1": [9, 9]}
    case.write(keep_digests=True)
    code, out, err = run(case, capsys)
    assert code == 2 and "differ from the recorded hybrid metrics" in err

    case = consistent(tmp_path / "digest")
    case.words["rankings"][q]["words-any"].append({"chunk_id": cases.cid("late"), "sha256": cases.OTHER})
    case.write(keep_digests=True)                                        # file changed after the measurement
    code, out, err = run(case, capsys)
    assert code == 2 and "rankings files given here differ" in err

    case = consistent(tmp_path / "short")
    case.semantic["rankings"][q]["semantic"] = case.semantic["rankings"][q]["semantic"][:40]
    case.semantic["rankings"][q]["hybrid"] = cases.fuse(case.words["rankings"][q]["words-any"],
                                                        case.semantic["rankings"][q]["semantic"])
    case.write()
    code, out, err = run(case, capsys)
    assert code == 2 and "shorter than 50" in err
