"""Finalize the gold standard from the owner's review decisions - reproducibly, never silently.

    python scripts/finalize_gold.py --gold eval/gold/v1 --decisions decisions.jsonl \\
        --source "gold-review/owner@<commit>" [--reviewed-commit SHA] [--write | --preview DIR]
    python scripts/finalize_gold.py --gold eval/gold/v1 --before DIR

Reads the append-only decisions of the gold review page (``eval/gold-review/decisions.jsonl``
on ``gold-review/owner``), checks them and, only if nothing is missing or in conflict, applies
them by the rules of ``eval/gold/v1/README.md``:

- the whole history is checked for structure, unique ids, an unbroken chain and known spans
  (``review.gold.parse_decisions``), and every line must be by the owner; earlier lines are
  kept, never rewritten;
- the active decision (the latest per span and field) of status and relevance must be valid
  by the rule of the review page (``review.gold.decision_state``: not stale); an outdated basis
  of older lines in the history does not block it;
- every span has a status ``confirmed`` or ``rejected`` and a relevance; a span marked for
  review, without a decision or rejected with relevance >= 1 stops the run (nothing is filled
  in). Confirmed with relevance 0 is allowed (docs/gold-bewertungsleitfaden.md);
- a change of a final owner decision must have been acknowledged on the page; the new owner
  line names the exact earlier line in ``replaces`` (value, date, source); the earlier stays;
- written: owner lines for status and relevance (``source``: review commit and decision id,
  ``reason``: the owner's comment), ``status: rejected`` on rejected candidates, ``gold.jsonl``
  from the confirmed ones, ``finalization.json`` (the evidence of the step: decisions file,
  reviewed input state, every adopted decision with the content it judged, the outputs) and a
  new manifest; ``evaluate_gold.py validate`` must pass first, on a copy.

Writing is all or nothing as far as the process can see: the files are written into a copy
and validated there; then the originals are replaced, and if replacing fails, every file is
restored from a backup. (A machine crash in the middle of replacing can still leave a mix;
then ``validate`` fails on the manifest and git shows the change.) ``--preview`` and
``--before`` write only into a new or empty directory outside the gold directory.

Quotes, pages, speakers, Stichtage, questions and documents are never changed by this step.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from open_intelligence.review import gold as review  # noqa: E402

FINAL_STATUS = ("confirmed", "rejected")
WRITTEN = ("adjudications.jsonl", "candidates.jsonl", "gold.jsonl", review.FINALIZATION, "MANIFEST.sha256")
DATA = ("adjudications.jsonl", "candidates.jsonl", "gold.jsonl")
FINALIZED_BY = "gold-review/owner@"           # ``source`` prefix of the owner lines this step writes


class FinalizeError(Exception):
    pass


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def latest_decisions(records: list[dict]) -> dict:
    out: dict = {}
    for r in records:
        out.setdefault(r["span_id"], {})[r["field"]] = r
    return out


def plan(gold_dir: Path, decisions_text: str, source: str, reviewed_commit: str | None = None) -> dict:
    """What finalization would write, and every problem that stops it."""
    gold = review.GoldSet.load(gold_dir)
    ev = review.evaluator(gold.root)
    problems = [f"gold files: {p}" for p in gold.problems]
    if (gold_dir / review.FINALIZATION).exists():
        problems.append(f"{review.FINALIZATION} exists: these gold files are already finalized")
    try:
        records = review.parse_decisions(decisions_text, gold)
    except review.GoldReviewError as error:
        raise FinalizeError(f"decisions file invalid: {error}") from None
    for r in records:
        if r["reviewer"] != "owner":
            problems.append(f"{r['span_id']} {r['field']} ({r['decision_id']}): decided by {r['reviewer']!r}, not the owner")
    latest = latest_decisions(records)
    owner_now = {}
    for a in gold.adjudications:
        if a.get("assessor") == "owner" and a.get("final") is True:
            owner_now[(a["span_id"], a["field"])] = a
    candidates = ev.load_jsonl(gold_dir / "candidates.jsonl")
    add, statuses, relevance, comments, revisions, adopted = [], {}, {}, {}, [], []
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
        content = review.span_content(gold, sid)
        for name, decision in (("status", status), ("relevance", rel)):
            if decision is None or (name == "status" and decision["value"] not in FINAL_STATUS):
                continue
            state = review.decision_state(gold, decision, {})
            if state != "draft":
                problems.append(f"{sid} {name} ({decision['decision_id']}): the active decision is {state} - its basis "
                                "changed since it was made; review it again")
                continue
            existing = owner_now.get((sid, name))
            line = {"span_id": sid, "assessor": "owner", "field": name, "value": decision["value"], "final": True,
                    "at": decision["created_at"][:10], "source": f"{source} decision {decision['decision_id']}"}
            if comment:
                line["reason"] = comment
            written = not (existing is not None and existing["value"] == decision["value"])
            if existing is not None and written:
                acknowledged = decision.get("changes_owner_decision")
                if acknowledged != {"field": name, "value": existing["value"]}:
                    problems.append(f"{sid} {name}: changes the final owner decision {existing['value']!r} to "
                                    f"{decision['value']!r} without acknowledgement on the page")
                    continue
                line["replaces"] = review.evaluator(gold.root).replaced_identity(existing)
                revisions.append({"span_id": sid, "field": name, "from": existing["value"], "to": decision["value"]})
            if written:
                add.append(line)
            adopted.append({"decision_id": decision["decision_id"], "span_id": sid, "field": name,
                            "value": decision["value"], "content_sha256": content,
                            "line": "written" if written else "already the owner's final decision"})
        if status:
            statuses[sid] = status["value"]
        if rel:
            relevance[sid] = rel["value"]
    counts = collections.Counter(statuses.values())
    evidence = {"format": review.FINALIZATION_FORMAT,
                "decisions": {"source": source, "file_sha256": _sha(decisions_text.encode()), "lines": len(records)},
                "reviewed": {"commit": reviewed_commit, "manifest_sha256": gold.manifest_sha256,
                             "inputs_sha256": gold.inputs_sha256, "files": ev.manifest(gold_dir)},
                "adopted": adopted}
    return {"gold": gold, "ev": ev, "candidates": candidates, "add": add, "statuses": statuses,
            "relevance": relevance, "comments": comments, "revisions": revisions, "problems": problems,
            "records": len(records), "superseded": sum(1 for r in records if r["supersedes"]), "evidence": evidence,
            "counts": {"confirmed": counts["confirmed"], "rejected": counts["rejected"],
                       "needs_review": sum(1 for s in latest.values() if (s.get("status") or {}).get("value")
                                           == "needs_review"),
                       "undecided": sum(1 for c in candidates if c["span_id"] not in statuses)},
            "relevance_counts": dict(sorted(collections.Counter(relevance.values()).items()))}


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
    evidence = {**p["evidence"], "outputs": {n: _sha((gold_dir / n).read_bytes()) for n in DATA}}
    (gold_dir / review.FINALIZATION).write_text(json.dumps(evidence, ensure_ascii=False, indent=1) + "\n",
                                                encoding="utf-8")
    (gold_dir / "MANIFEST.sha256").write_text("".join(f"{h}  {n}\n" for n, h in ev.manifest(gold_dir).items()),
                                              encoding="utf-8")
    return ev.validate(gold_dir) + ev.manifest_problems(gold_dir)


def apply(p: dict, gold_dir: Path, _copy=shutil.copyfile) -> list[str]:
    """Write the plan into a copy, validate it there, then replace the originals; if replacing
    fails, restore every file from a backup and raise. Returns the problems (empty: written)."""
    with tempfile.TemporaryDirectory() as tmp:
        copy, backup = Path(tmp) / "eval" / "gold" / gold_dir.name, Path(tmp) / "backup"
        shutil.copytree(gold_dir, copy)
        problems = _write(p, copy)
        if problems:
            return problems
        backup.mkdir()
        present = [n for n in WRITTEN if (gold_dir / n).exists()]
        for name in present:
            shutil.copyfile(gold_dir / name, backup / name)
        try:
            for name in WRITTEN:
                _copy(copy / name, gold_dir / name)
        except BaseException:
            for name in WRITTEN:
                if name in present:
                    shutil.copyfile(backup / name, gold_dir / name)
                else:
                    (gold_dir / name).unlink(missing_ok=True)
            raise
    return p["ev"].validate(gold_dir) + p["ev"].manifest_problems(gold_dir)


def safe_target(target: Path, source: Path) -> Path:
    """A directory to write into: new or empty, no symbolic link, neither inside the source nor
    containing it. Nothing is deleted."""
    if target.is_symlink():
        raise FinalizeError(f"{target}: a symbolic link is not used as output")
    resolved, src = target.resolve(), source.resolve()
    if resolved == src or src in resolved.parents or resolved in src.parents:
        raise FinalizeError(f"{target}: overlaps the gold directory {source}")
    if resolved.exists() and (not resolved.is_dir() or any(resolved.iterdir())):
        raise FinalizeError(f"{target}: exists and is not an empty directory; nothing is overwritten")
    return resolved


def preview(p: dict, gold_dir: Path, target: Path) -> list[str]:
    """``apply`` into ``target`` only (new or empty, outside the gold directory)."""
    target = safe_target(target, gold_dir)
    target.mkdir(parents=True, exist_ok=True)
    shutil.copytree(gold_dir, target, dirs_exist_ok=True)
    return _write(p, target)


def before_finalization(gold_dir: Path, target: Path) -> dict:
    """Write into ``target`` (new or empty, outside the gold directory) the data files as they
    were before finalization - without the owner lines this step wrote, candidates back to
    ``candidate``, ``gold.jsonl`` without the confirmed copies, no ``finalization.json`` - and
    return {file: (expected, rebuilt) SHA-256} for the data files against the reviewed state
    recorded in ``finalization.json``. README.md and schema.json are copied as they are now."""
    ev = review.evaluator(ROOT)
    target = safe_target(target, gold_dir)
    evidence = json.loads((gold_dir / review.FINALIZATION).read_text(encoding="utf-8"))
    target.mkdir(parents=True, exist_ok=True)
    shutil.copytree(gold_dir, target, dirs_exist_ok=True)
    (target / review.FINALIZATION).unlink()
    lines = ev.load_jsonl(gold_dir / "adjudications.jsonl")
    text = (gold_dir / "adjudications.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)
    written = [a for a in lines if str(a.get("source", "")).startswith(FINALIZED_BY)]
    decided = {a["span_id"] for a in evidence["adopted"] if a["field"] == "status"}
    (target / "adjudications.jsonl").write_text("".join(t for t, r in zip(text, lines) if r not in written),
                                                encoding="utf-8")
    candidates = [{**c, "status": "candidate"} if c["span_id"] in decided else c
                  for c in ev.load_jsonl(gold_dir / "candidates.jsonl")]
    (target / "candidates.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in candidates),
                                             encoding="utf-8")
    confirmed = [c for c in ev.load_jsonl(gold_dir / "gold.jsonl") if c["span_id"] not in decided]
    (target / "gold.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in confirmed),
                                       encoding="utf-8")
    (target / "MANIFEST.sha256").write_text("".join(f"{h}  {n}\n" for n, h in ev.manifest(target).items()),
                                            encoding="utf-8")
    return {n: (evidence["reviewed"]["files"].get(n), _sha((target / n).read_bytes())) for n in DATA}


def summary(p: dict) -> str:
    out = [f"decisions: {p['records']} lines, {p['superseded']} of them replace an earlier decision",
           "status: " + ", ".join(f"{k} {v}" for k, v in p["counts"].items()),
           "relevance: " + ", ".join(f"{k}: {v}" for k, v in p["relevance_counts"].items()),
           f"owner lines to add to adjudications.jsonl: {len(p['add'])}; adopted decisions: "
           f"{len(p['evidence']['adopted'])}",
           "revisions of final owner decisions: " + (", ".join(f"{r['span_id']} {r['field']} {r['from']}->{r['to']}"
                                                              for r in p["revisions"]) or "none"),
           f"rejected: {', '.join(s for s, v in p['statuses'].items() if v == 'rejected') or 'none'}"]
    if p["problems"]:
        out += ["PROBLEMS (nothing is written):"] + [f"  {x}" for x in p["problems"]]
    return "\n".join(out)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gold", required=True)
    parser.add_argument("--decisions", help="decisions.jsonl from the review branch")
    parser.add_argument("--source", help='where the decisions come from, e.g. "gold-review/owner@217e224"')
    parser.add_argument("--reviewed-commit", help="the git commit whose gold files the owner reviewed (recorded)")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--preview", help="write the finalized files into this new or empty directory only")
    parser.add_argument("--before", help="write the data files as they were before finalization into this new or "
                                         "empty directory and compare them with the recorded reviewed state")
    args = parser.parse_args(argv)
    gold_dir = Path(args.gold).resolve()
    try:
        if args.before:
            compared = before_finalization(gold_dir, Path(args.before))
            for name, (expected, rebuilt) in compared.items():
                print(f"{name}: {'identical' if expected == rebuilt else 'DIFFERENT'} to the reviewed state")
            return 0 if all(e == r for e, r in compared.values()) else 1
        if not (args.decisions and args.source):
            parser.error("--decisions and --source are required")
        p = plan(gold_dir, Path(args.decisions).read_text(encoding="utf-8"), args.source, args.reviewed_commit)
        print(summary(p))
        if p["problems"]:
            return 1
        if args.preview:
            after = preview(p, gold_dir, Path(args.preview))
            print(f"preview in {args.preview}" + ("; it would NOT validate:\n  " + "\n  ".join(after) if after else
                                                   "; it validates"))
            return 1 if after else 0
        if args.write:
            after = apply(p, gold_dir)
            if after:
                print("not written - the finalized files would not validate:\n  " + "\n  ".join(after),
                      file=sys.stderr)
                return 1
            print(f"written; {gold_dir} is valid and matches MANIFEST.sha256")
        return 0
    except (FinalizeError, review.GoldReviewError) as error:
        print(f"finalization refused: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
