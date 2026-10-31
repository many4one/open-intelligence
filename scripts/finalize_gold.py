"""Finalize the gold standard from the owner's review decisions - reproducibly, never silently.

    python scripts/finalize_gold.py --gold eval/gold/v1 --decisions decisions.jsonl \\
        --source "gold-review/owner@<commit>" [--write]

Reads the append-only decisions of the gold review page (``eval/gold-review/decisions.jsonl``
on ``gold-review/owner``), checks them completely and, only if nothing is missing or in
conflict, applies them by the rules of ``eval/gold/v1/README.md``:

- every decision is valid and its history unbroken (``review.gold.parse_decisions``), made by
  the owner, on exactly these gold files (gold manifest and input digest of the decision);
- the latest decision per span and field counts; earlier ones stay in the decisions file;
- every span has a status ``confirmed`` or ``rejected`` and a relevance; a span marked for
  review, without a decision or rejected with relevance >= 1 stops the run (nothing is filled
  in). Confirmed with relevance 0 is allowed: a correct record that does not help the question
  (docs/gold-bewertungsleitfaden.md);
- a change of a final owner decision in ``adjudications.jsonl`` must have been acknowledged on
  the page (``changes_owner_decision``) and is written as a new owner line that names the one it
  replaces (``replaces``); the earlier line stays;
- owner lines for status and relevance are appended to ``adjudications.jsonl`` with the
  decision id and the review commit as ``source`` and the owner's comment as ``reason``;
- rejected candidates get ``status: rejected`` in ``candidates.jsonl`` (nothing else changes);
- ``gold.jsonl`` holds a copy of every confirmed candidate with ``status: confirmed``;
- ``MANIFEST.sha256`` is rewritten, then ``evaluate_gold.py validate`` must pass.

Without ``--write`` nothing is changed; the plan and every problem are printed. Quotes, pages,
speakers, Stichtage and other fields are never changed by this step.
"""

from __future__ import annotations

import argparse
import collections
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from open_intelligence.review import gold as review  # noqa: E402

FINAL_STATUS = ("confirmed", "rejected")


class FinalizeError(Exception):
    pass


def latest_decisions(records: list[dict]) -> dict:
    out: dict = {}
    for r in records:
        out.setdefault(r["span_id"], {})[r["field"]] = r
    return out


def plan(gold_dir: Path, decisions_text: str, source: str) -> dict:
    """What finalization would write, and every problem that stops it."""
    gold = review.GoldSet.load(gold_dir)
    ev = review.evaluator(gold.root)
    problems = [f"gold files: {p}" for p in gold.problems]
    try:
        records = review.parse_decisions(decisions_text, gold)
    except review.GoldReviewError as error:
        raise FinalizeError(f"decisions file invalid: {error}") from None
    for r in records:
        if r["reviewer"] != "owner":
            problems.append(f"{r['span_id']} {r['field']}: decided by {r['reviewer']!r}, not the owner")
        if r["gold_manifest_sha256"] != gold.manifest_sha256 or r["inputs_sha256"] != gold.inputs_sha256:
            problems.append(f"{r['span_id']} {r['field']} ({r['decision_id']}): made on other gold files "
                            f"(manifest {str(r['gold_manifest_sha256'])[:12]}, expected {str(gold.manifest_sha256)[:12]}; "
                            f"inputs {r['inputs_sha256'][:12]}, expected {gold.inputs_sha256[:12]})")
    latest = latest_decisions(records)
    owner_lines = [a for a in gold.adjudications if a.get("assessor") == "owner" and a.get("final") is True]
    owner_now = {}
    for a in owner_lines:
        owner_now[(a["span_id"], a["field"])] = a
    candidates = ev.load_jsonl(gold_dir / "candidates.jsonl")
    add, statuses, relevance, comments, revisions = [], {}, {}, {}, []
    for span in candidates:
        sid, fields = span["span_id"], latest.get(span["span_id"], {})
        status, rel = fields.get("status"), fields.get("relevance")
        if status is None or status["value"] not in FINAL_STATUS:
            problems.append(f"{sid}: no final status ({status['value'] if status else 'no decision'})")
        if rel is None:
            problems.append(f"{sid}: no relevance")
        if status and rel and status["value"] == "rejected" and rel["value"] >= 1:
            problems.append(f"{sid}: rejected but relevance {rel['value']} (contradiction)")
        if span.get("status") != "candidate":
            problems.append(f"{sid}: candidate status is {span.get('status')!r}, not 'candidate' (already finalized?)")
        comment = (fields.get("comment") or {}).get("value")
        if comment:
            comments[sid] = comment
        for name, decision in (("status", status), ("relevance", rel)):
            if decision is None or (name == "status" and decision["value"] not in FINAL_STATUS):
                continue
            existing = owner_now.get((sid, name))
            line = {"span_id": sid, "assessor": "owner", "field": name, "value": decision["value"], "final": True,
                    "at": decision["created_at"][:10],
                    "source": f"{source} decision {decision['decision_id']}"}
            if comment:
                line["reason"] = comment
            if existing is not None and existing["value"] == decision["value"]:
                continue                                  # already decided so: nothing to add
            if existing is not None:
                acknowledged = decision.get("changes_owner_decision")
                if acknowledged != {"field": name, "value": existing["value"]}:
                    problems.append(f"{sid} {name}: changes the final owner decision {existing['value']!r} to "
                                    f"{decision['value']!r} without acknowledgement on the page")
                    continue
                line["replaces"] = {"value": existing["value"], "at": existing.get("at"),
                                    "source": existing.get("source")}
                revisions.append({"span_id": sid, "field": name, "from": existing["value"], "to": decision["value"]})
            add.append(line)
        if status:
            statuses[sid] = status["value"]
        if rel:
            relevance[sid] = rel["value"]
    counts = collections.Counter(statuses.values())
    return {"gold": gold, "ev": ev, "candidates": candidates, "add": add, "statuses": statuses,
            "relevance": relevance, "comments": comments, "revisions": revisions, "problems": problems,
            "records": len(records), "superseded": sum(1 for r in records if r["supersedes"]),
            "counts": {"confirmed": counts["confirmed"], "rejected": counts["rejected"],
                       "needs_review": sum(1 for s in latest.values() if (s.get("status") or {}).get("value")
                                           == "needs_review"),
                       "undecided": sum(1 for c in candidates if c["span_id"] not in statuses)},
            "relevance_counts": dict(sorted(collections.Counter(relevance.values()).items()))}


def apply(p: dict, gold_dir: Path) -> list[str]:
    """Write the plan into a copy of the gold directory and validate it there; only if it is
    valid are the files copied over the originals. Returns the problems (empty: written)."""
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "eval" / "gold" / gold_dir.name
        shutil.copytree(gold_dir, copy)
        problems = _write(p, copy)
        if problems:
            return problems
        for name in ("adjudications.jsonl", "candidates.jsonl", "gold.jsonl", "MANIFEST.sha256"):
            shutil.copyfile(copy / name, gold_dir / name)
    return p["ev"].validate(gold_dir) + p["ev"].manifest_problems(gold_dir)


def _write(p: dict, gold_dir: Path) -> list[str]:
    ev = p["ev"]
    lines = (gold_dir / "adjudications.jsonl").read_text(encoding="utf-8")
    if lines and not lines.endswith("\n"):
        lines += "\n"
    lines += "".join(json.dumps(a, ensure_ascii=False) + "\n" for a in p["add"])
    (gold_dir / "adjudications.jsonl").write_text(lines, encoding="utf-8")
    candidates = [{**c, "status": "rejected"} if p["statuses"].get(c["span_id"]) == "rejected" else c
                  for c in p["candidates"]]
    (gold_dir / "candidates.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in candidates),
                                               encoding="utf-8")
    confirmed = [{**c, "status": "confirmed"} for c in p["candidates"] if p["statuses"].get(c["span_id"]) == "confirmed"]
    (gold_dir / "gold.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in confirmed),
                                         encoding="utf-8")
    (gold_dir / "MANIFEST.sha256").write_text("".join(f"{h}  {n}\n" for n, h in ev.manifest(gold_dir).items()),
                                              encoding="utf-8")
    return ev.validate(gold_dir) + ev.manifest_problems(gold_dir)


FINALIZED_BY = "gold-review/owner@"           # ``source`` of the owner lines this step writes


def before_finalization(gold_dir: Path, target: Path) -> str:
    """Write into ``target`` the gold files as they were before finalization: without the owner
    lines whose source is the review branch, with those candidates back to ``candidate`` and an
    empty gold.jsonl, and the manifest of that state. Returns the SHA-256 of that manifest, so
    that it can be compared with the manifest the decisions name (the step is exactly
    reversible; used by tests and the review smoke test on the reviewed state)."""
    import hashlib
    import shutil
    ev = review.evaluator(ROOT)
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(gold_dir, target)
    lines = [a for a in ev.load_jsonl(gold_dir / "adjudications.jsonl")]
    written = [a for a in lines if str(a.get("source", "")).startswith(FINALIZED_BY)]
    decided = {a["span_id"] for a in written if a["field"] == "status"}
    text = (gold_dir / "adjudications.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)
    kept = [line for line, record in zip(text, lines) if record not in written]
    (target / "adjudications.jsonl").write_text("".join(kept), encoding="utf-8")
    candidates = [{**c, "status": "candidate"} if c["span_id"] in decided else c
                  for c in ev.load_jsonl(gold_dir / "candidates.jsonl")]
    (target / "candidates.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in candidates),
                                             encoding="utf-8")
    confirmed = [g for g in ev.load_jsonl(gold_dir / "gold.jsonl") if g["span_id"] not in decided]
    (target / "gold.jsonl").write_text("".join(json.dumps(g, ensure_ascii=False) + "\n" for g in confirmed),
                                       encoding="utf-8")
    manifest = "".join(f"{h}  {n}\n" for n, h in ev.manifest(target).items())
    (target / "MANIFEST.sha256").write_text(manifest, encoding="utf-8")
    return hashlib.sha256(manifest.encode()).hexdigest()


def summary(p: dict) -> str:
    out = [f"decisions: {p['records']} lines, {p['superseded']} of them replace an earlier decision",
           "status: " + ", ".join(f"{k} {v}" for k, v in p["counts"].items()),
           "relevance: " + ", ".join(f"{k}: {v}" for k, v in p["relevance_counts"].items()),
           f"owner lines to add to adjudications.jsonl: {len(p['add'])}",
           f"revisions of final owner decisions: " + (", ".join(f"{r['span_id']} {r['field']} {r['from']}->{r['to']}"
                                                              for r in p["revisions"]) or "none"),
           f"rejected: {', '.join(s for s, v in p['statuses'].items() if v == 'rejected') or 'none'}"]
    if p["problems"]:
        out += ["PROBLEMS (nothing is written):"] + [f"  {x}" for x in p["problems"]]
    return "\n".join(out)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gold", required=True)
    parser.add_argument("--decisions", help="decisions.jsonl from the review branch")
    parser.add_argument("--source", help='where the decisions come from, e.g. "gold-review/owner@8b97d76"')
    parser.add_argument("--before", help="write the gold files as they were before finalization into this directory")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--preview", help="write the finalized files into this directory only (for a diff)")
    args = parser.parse_args(argv)
    gold_dir = Path(args.gold).resolve()
    if args.before:
        print(f"state before finalization in {args.before}; MANIFEST.sha256 {before_finalization(gold_dir, Path(args.before))}")
        return 0
    if not (args.decisions and args.source):
        parser.error("--decisions and --source are required")
    try:
        p = plan(gold_dir, Path(args.decisions).read_text(encoding="utf-8"), args.source)
    except (FinalizeError, review.GoldReviewError) as error:
        print(f"finalization refused: {error}", file=sys.stderr)
        return 2
    print(summary(p))
    if p["problems"]:
        return 1
    if args.preview:
        after = _preview(p, gold_dir, Path(args.preview))
        print(f"preview in {args.preview}" + ("; it would NOT validate:\n  " + "\n  ".join(after) if after else
                                               "; it validates"))
        return 1 if after else 0
    if args.write:
        after = apply(p, gold_dir)
        if after:
            print("not written - the finalized files would not validate:\n  " + "\n  ".join(after), file=sys.stderr)
            return 1
        print(f"written; {gold_dir} is valid and matches MANIFEST.sha256")
    return 0


def _preview(p: dict, gold_dir: Path, target: Path) -> list[str]:
    """``apply`` into a copy that is kept at ``target``; the gold directory is not touched."""
    import shutil
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp) / "eval" / "gold" / gold_dir.name
        shutil.copytree(gold_dir, scratch)
        problems = _write(p, scratch)
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(scratch, target)
    return problems


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
