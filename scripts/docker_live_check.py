"""Live check in Docker: real SEC acquisition, container recreation, store migration
to another directory, SHA-256 verification and AI analysis with two models.

Usage: python scripts/docker_live_check.py WORK_DIR SUMMARY_FILE
Needs a built image (OI_IMAGE, default open-intelligence:live) and docker.
Environment: OI_SEC_USER_AGENT; for the AI part OI_MODEL_BASE_URL, OI_MODEL_API_KEY,
OI_MODEL_A, OI_MODEL_B (without them the AI part is reported as not run).
Secrets are passed to containers by name only (-e VAR), never on the command line.
"""

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

IMAGE = os.environ.get("OI_IMAGE", "open-intelligence:live")
ACTOR = "docker-live-check"
DOCUMENTS = (("NVIDIA", "NVIDIA CORP", "8-K", 4), ("Deere", "DEERE & CO", "10-K", 3))  # (search, name, form, excerpts)
PASS_ENV = ("OI_SEC_USER_AGENT", "OI_MODEL_BASE_URL", "OI_MODEL_API_KEY", "OI_MODEL_PRICES")


def docker(*args, check=False):
    done = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=1800)
    if check and done.returncode != 0:
        raise SystemExit(f"docker {args[0]} failed: {done.stderr[-500:]}")
    return done


def oi(data: Path, *args, name=None, keep=False):
    """Run one CLI command in a fresh container with the store directory mounted."""
    command = ["run"] + ([] if keep else ["--rm"]) + (["--name", name] if name else []) + [
        "--user", f"{os.getuid()}:{os.getgid()}", "--read-only", "--tmpfs", "/tmp", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges:true", "-v", f"{data.resolve()}:/data"]
    for variable in PASS_ENV:
        command += ["-e", variable]
    done = docker(*command, IMAGE, *args, "--actor", ACTOR)
    return done.returncode, done.stdout, done.stderr


def as_json(text):
    try:
        return json.loads(text)
    except ValueError:
        return None


def main(work_dir, summary_file):
    work = Path(work_dir)
    first, moved = work / "host-a" / "oi-data", work / "host-b" / "oi-data"
    first.mkdir(parents=True, exist_ok=True)
    lines, failures, acquired = ["## Docker persistence and AI analysis check", ""], [], []

    image = docker("image", "inspect", IMAGE, "--format", "{{.Id}} {{.Os}}/{{.Architecture}}")
    lines.append(f"- Image `{IMAGE}`: {image.stdout.strip() or 'missing'}")

    # 1. Acquire real filings in a container that is then removed.
    for search, name, form, _ in DOCUMENTS:
        code, out, err = oi(first, "research", search, "--source", "sec", "--json")
        result = (as_json(out) or {"results": [{}]})["results"][0]
        candidate = next((c for c in result.get("candidates", []) if c["name"] == name), None)
        if not candidate:
            failures.append(f"SEC search for {search} did not list {name}: {result.get('message', err[-200:])}")
            continue
        code, out, err = oi(first, "acquire", "sec", candidate["identifier"], "--form", form, "--max-filings", "1",
                            "--json", name="oi-acquire", keep=True)
        report = as_json(out) or {}
        docker("rm", "oi-acquire")
        gone = not docker("ps", "-a", "--filter", "name=^oi-acquire$", "--format", "{{.Names}}").stdout.strip()
        documents = [i for i in report.get("items", []) if i["record_kind"] == "filing-document"]
        lines.append(f"- Acquired {name} (CIK {candidate['identifier']}) latest {form} in a container, "
                     f"then removed the container ({'removed' if gone else 'NOT removed'}): {report.get('overall')}")
        if not documents or not gone:
            failures.append(f"acquisition of {name} {form} failed: {report.get('failures') or err[-300:]}")
            continue
        acquired.append((name, form, documents[0]))

    # 2. Migrate the store to another directory ("host"), as in the documented procedure.
    moved.parent.mkdir(parents=True, exist_ok=True)
    backup = subprocess.run(["sqlite3", str(first / "store/index.sqlite3"), f".backup '{work / 'index.backup'}'"],
                            capture_output=True, text=True)
    shutil.copytree(first, moved, symlinks=False)
    if backup.returncode == 0:
        shutil.copy2(work / "index.backup", moved / "store/index.sqlite3")
    lines.append(f"- Copied the store to a new directory (`{moved.relative_to(work)}`); SQLite index copied with "
                 f"`.backup` ({'ok' if backup.returncode == 0 else 'sqlite3 not available, plain copy'}).")

    # 3. New containers on the migrated store: verify, list, export.
    code, out, err = oi(moved, "originals", "verify")
    lines.append(f"- New container, migrated store: `originals verify` -> {out.strip().splitlines()[-1] if out.strip() else err[-200:]}")
    if code != 0:
        failures.append("verification after recreation/migration failed")
    lines += ["", "| document | bytes | SHA-256 at acquisition | SHA-256 of export from new container |",
              "| --- | ---: | --- | --- |"]
    exported = {}
    for name, form, item in acquired:
        file_name = f"export-{item['retrieval_id'][:12]}.bin"
        code, out, err = oi(moved, "originals", "export", item["retrieval_id"], "--output", f"/data/{file_name}")
        produced = moved / file_name
        data = produced.read_bytes() if produced.exists() else b""
        digest = sha256(data).hexdigest()
        exported[item["retrieval_id"]] = data
        ok = code == 0 and digest == item["sha256"] and len(data) == item["byte_length"]
        if not ok:
            failures.append(f"export after recreation failed for {name}")
        lines.append(f"| {name} {form} `{item['record_id']}` | {item['byte_length']:,} | `{item['sha256'][:20]}...` | "
                     f"`{digest[:20]}...` {'match' if ok else 'MISMATCH'} |")

    # 4. Prepare the real documents for analysis (no model contacted) to show text size and coverage.
    lines += ["", "| document | prepared text | excerpts (20,000 chars) | default run covers |",
              "| --- | ---: | ---: | ---: |"]
    for name, form, item in acquired:
        excerpts = next(d[3] for d in DOCUMENTS if d[1] == name)
        code, out, err = oi(moved, "analyze-original", item["retrieval_id"], "--dry-run", "--json",
                            "--max-chunks", str(excerpts))
        plan = as_json(out) or {}
        if code != 0 or plan.get("integrity") != "verified":
            failures.append(f"preparation of {name} failed: {err.strip()[-200:]}")
        lines.append(f"| {name} {form} | {plan.get('text_characters', 0):,} chars ({plan.get('mode')}) | "
                     f"{plan.get('excerpts_total')} | {len(plan.get('excerpts_selected', []))} excerpts = "
                     f"{plan.get('coverage_percent')}% |")

    # 5. AI analysis on the stored originals (no re-download).
    model_a, model_b = os.environ.get("OI_MODEL_A"), os.environ.get("OI_MODEL_B")
    judge = model_b or model_a  # one independent judge for every support check
    lines.append("")
    if not (model_a and os.environ.get("OI_MODEL_BASE_URL")):
        lines.append("**AI analysis: not run** - OI_MODEL_BASE_URL / OI_MODEL_A are not configured. "
                     "No AI result is claimed.")
        failures.append("live AI analysis not run (no model configuration)")
    else:
        lines.append(f"Semantic support is judged by `{judge}` with a separate prompt (model judgment, not proof). "
                     "Each component (principal statement and every attribute) is judged; a finding is supported "
                     "only if all components are. Prices (USD per million tokens in/out): "
                     + (f"`{os.environ['OI_MODEL_PRICES']}`" if os.environ.get("OI_MODEL_PRICES") else
                        "not configured, so no cost estimate") + ".")
    records = {}
    for name, form, item in acquired if model_a else ():
        original = exported.get(item["retrieval_id"], b"")
        if form == DOCUMENTS[0][2]:  # small document: both models, full coverage, every finding judged
            for model in [m for m in (model_a, model_b) if m]:
                record = analyze(moved, item, model, judge, failures, work, ["--max-chunks", "4",
                                 "--max-support-checks", "200"])
                if record:
                    records[model] = record
                    lines += summarize(record, name, form, original)
            if len(records) == 2:
                lines += compare(records[model_a], records[model_b])
        else:  # large document: complete coverage in bounded, resumable runs with model A
            runs, record = 0, None
            while runs < 4:
                runs += 1
                record = analyze(moved, item, model_a, judge, failures, work,
                                 ["--max-chunks", "8", "--max-support-checks", "40"]
                                 + (["--resume"] if runs > 1 else []))
                if not record or record["coverage"]["complete"]:
                    break
            if record:
                cov = record["coverage"]
                lines += [f"### {name} {form}: complete-coverage procedure",
                          f"- {runs} bounded runs of at most 8 excerpts (`--resume`), same analysis "
                          f"`{record['analysis_id'][:12]}`; excerpts analyzed {len(cov['excerpts_analyzed'])} of "
                          f"{cov['excerpts_total']} = {cov['coverage_percent']}%; missing: "
                          f"{cov['excerpts_missing'] or 'none'}; failed: {cov['excerpts_failed'] or 'none'}",
                          f"- Per run: " + "; ".join(f"excerpts {r['excerpts_requested']} -> {r['stop_reason']}, "
                                                     f"support {r.get('support', '-')}" for r in record["runs"])]
                lines += summarize(record, name, form, original, heading=False)
    lines += ["", "**Result: " + ("all checks passed" if not failures else "FAILED") + "**"]
    lines += [f"- {f}" for f in failures]
    Path(summary_file).parent.mkdir(parents=True, exist_ok=True)
    Path(summary_file).write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 1 if failures else 0


def analyze(store, item, model, judge, failures, work, extra):
    code, out, err = oi(store, "analyze-original", item["retrieval_id"], "--model", model, "--allow-external",
                        "--assess-support", "--support-model", judge, "--json", *extra)
    record = as_json(out)
    if record is None or code not in (0, 3):
        failures.append(f"analysis with {model} exited {code}: {err.strip()[-300:]}")
    if record is not None:
        (work / f"analysis-{record['analysis_id'][:12]}-{model}.json").write_text(out)
    return record


def cost(part):
    value = part.get("estimated_cost_usd")
    return f", est. {value:.4f} USD" if value is not None else ""


def summarize(record, name, form, original: bytes, heading=True):
    s, cov, f, usage = record["summary"], record["coverage"], record["findings"], record["usage"]
    verified = [x for x in f if x["evidence"]["verified"]]
    rejected = [x for x in f if not x["evidence"]["verified"]]
    support = s["semantic_support_of_verified"]
    lines = ([f"### {name} {form} analyzed with `{record['model']['model']}` "
              f"(served as {', '.join(record['model']['reported_models']) or 'n/a'})"] if heading else []) + [
        f"- Coverage: {len(cov['excerpts_analyzed'])} of {cov['excerpts_total']} excerpts = "
        f"{cov['coverage_percent']}% of {cov['text_characters']:,} characters" + ("" if cov["complete"] else " (partial)"),
        f"- Findings: {s['findings']} ({', '.join(f'{k} {v}' for k, v in s['by_type'].items())}); quotation verified "
        f"{s['verified_quotations']}, not found {s['unverified']}",
        f"- Semantic support of the {s['verified_quotations']} verified findings (judge `{record.get('support_model')}`): "
        + ", ".join(f"{k} {v}" for k, v in support.items()),
        f"- Tokens: extraction {usage['extraction']['prompt_tokens']:,} in / {usage['extraction']['completion_tokens']:,}"
        f" out{cost(usage['extraction'])}; support check {usage['support']['prompt_tokens']:,} in / "
        f"{usage['support']['completion_tokens']:,} out{cost(usage['support'])}"
        + (f"; total est. {usage['total_estimated_cost_usd']:.4f} USD (cumulative over all runs)"
           if usage.get("total_estimated_cost_usd") is not None else "; no cost estimate"), ""]

    def show(items, title, count):
        lines.append(title)
        lines.append("")
        for x in items[:count]:
            e, sup = x["evidence"], x["semantic_support"]
            raw = original[e["byte_start"]:e["byte_end"]].decode("utf-8", "replace") if e["verified"] else ""
            lines.append(f"- **{x['type']}**: {describe(x)}")
            lines.append(f"  - quote: \"{short(x['quote'])}\"")
            if raw:
                lines.append(f"  - original bytes {e['byte_start']}-{e['byte_end']}: `{short(raw, 200)}`")
            if sup["status"] == "supported":
                lines.append(f"  - support: **supported** ({len(sup.get('components', []))} components)")
            elif sup["status"] != "not_assessed":
                lines.append(f"  - support: **{sup['status']}**")
                for part in sup.get("components", []):
                    if part["verdict"] != "supported":
                        lines.append(f"    - `{short(part['component'], 90)}`: {part['verdict']} - "
                                     f"{short(part['reason'], 140)}")
        if not items[:count]:
            lines.append("- none in this run")
        lines.append("")

    by = {k: [x for x in verified if x["semantic_support"]["status"] == k] for k in support}
    show(pick(by["supported"], 4), "Supported (quotation verified, judged supporting):", 4)
    show(by["unsupported"], "Quotation exists but judged NOT to support the finding:", 4)
    show(by["uncertain"], "Quotation exists, support uncertain:", 3)
    show(rejected, "Quotation not found in the original (unverified):", 3)
    return lines


def compare(a, b):
    """Which useful (verified and supported) findings rest on text the other model did not cite."""
    def useful(record):
        return [x for x in record["findings"] if x["evidence"]["verified"]
                and x["semantic_support"]["status"] == "supported" and x["type"] in ("relationship", "claim")]

    def covered(x, others):
        return any(o["evidence"]["byte_start"] < x["evidence"]["byte_end"]
                   and x["evidence"]["byte_start"] < o["evidence"]["byte_end"] for o in others)
    ua, ub = useful(a), useful(b)
    only_a = [x for x in ua if not covered(x, ub)]
    only_b = [x for x in ub if not covered(x, ua)]
    name_a, name_b = a["model"]["model"], b["model"]["model"]
    lines = [f"### Model comparison on the same document: `{name_a}` vs `{name_b}`",
             f"- Supported relationships/claims: {len(ua)} vs {len(ub)}. Counts are not quality; the lists below "
             "show findings resting on passages the other model did not cite.",
             f"- Unsupported despite a verified quote: {a['summary']['semantic_support_of_verified']['unsupported']} vs "
             f"{b['summary']['semantic_support_of_verified']['unsupported']}; quotation not found: "
             f"{a['summary']['unverified']} vs {b['summary']['unverified']}", ""]
    for name, items in ((name_a, only_a), (name_b, only_b)):
        lines.append(f"Only `{name}` ({len(items)}):")
        lines += [f"- {x['type']}: {describe(x)}" for x in items[:5]] or ["- none"]
        lines.append("")
    return lines


def pick(items, count):
    """A mix of types for the examples."""
    chosen = []
    for kind in ("relationship", "claim", "entity"):
        chosen += [x for x in items if x["type"] == kind][:2]
    return chosen[:count]


def describe(x):
    c = x["content"]
    if x["type"] == "entity":
        text = f"{c['name']} ({c['entity_type']})"
    elif x["type"] == "relationship":
        text = f"{c['subject']} -[{c['predicate']}]-> {c['object']}"
    else:
        text = c["statement"]
    attributes = c.get("attributes") or {}
    return short(text + ("; " + ", ".join(f"{k}={v}" for k, v in attributes.items()) if attributes else ""))


def short(text, limit=220):
    text = " ".join((text or "").replace("`", "'").split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
