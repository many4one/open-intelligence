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
PASS_ENV = ("OI_SEC_USER_AGENT", "OI_MODEL_BASE_URL", "OI_MODEL_API_KEY")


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

    # 5. AI analysis on the stored originals (no re-download), with two models.
    models = [m for m in (os.environ.get("OI_MODEL_A"), os.environ.get("OI_MODEL_B")) if m]
    lines.append("")
    if not (models and os.environ.get("OI_MODEL_BASE_URL")):
        lines.append("**AI analysis: not run** - OI_MODEL_BASE_URL / OI_MODEL_A / OI_MODEL_B are not configured. "
                     "No AI result is claimed.")
        failures.append("live AI analysis not run (no model configuration)")
    for name, form, item in acquired:
        for index, model in enumerate(models):
            if index > 0 and form != DOCUMENTS[0][2]:
                continue  # second model only on the first (small) document to limit cost
            excerpts = next(d[3] for d in DOCUMENTS if d[1] == name)
            code, out, err = oi(moved, "analyze-original", item["retrieval_id"], "--model", model,
                                "--allow-external", "--max-chunks", str(excerpts), "--json")
            record = as_json(out)
            if record is None:
                failures.append(f"analysis of {name} with {model} failed: {err.strip()[-300:]}")
                lines.append(f"### {name} {form} with `{model}`: FAILED (exit {code}): {err.strip()[-300:]}")
                continue
            (work / f"analysis-{name.split()[0]}-{index}.json").write_text(out)
            lines += summarize(record, name, form, exported.get(item["retrieval_id"], b""))
            if code not in (0, 3):
                failures.append(f"analysis of {name} with {model} exited {code}")
    lines += ["", "**Result: " + ("all checks passed" if not failures else "FAILED") + "**"]
    lines += [f"- {f}" for f in failures]
    Path(summary_file).parent.mkdir(parents=True, exist_ok=True)
    Path(summary_file).write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 1 if failures else 0


def summarize(record, name, form, original: bytes):
    s, cov, f = record["summary"], record["coverage"], record["findings"]
    verified = [x for x in f if x["evidence"]["verified"]]
    rejected = [x for x in f if not x["evidence"]["verified"]]
    lines = [f"### {name} {form} analyzed with `{record['model']['model']}` "
             f"(served as {', '.join(record['model']['reported_models']) or 'n/a'})",
             f"- Coverage: excerpts {cov['excerpts_analyzed']} of {cov['excerpts_total']} = "
             f"{cov['coverage_percent']}% of {cov['text_characters']:,} text characters"
             + ("" if cov["complete"] else " (partial)") + f"; stop: {cov['stop_reason']}",
             f"- Findings: {s['findings']} total, {s['verified_quotations']} with verified quotation, "
             f"{s['unverified']} not verified; semantic support assessed: {s['semantic_support_assessed']}",
             f"- Tokens: {record['usage'].get('prompt_tokens')} in / {record['usage'].get('completion_tokens')} out",
             "", "Verified examples, compared with the original bytes at the reported range:", ""]
    for x in pick(verified, 6):
        e = x["evidence"]
        raw = original[e["byte_start"]:e["byte_end"]].decode("utf-8", "replace")
        lines.append(f"- **{x['type']}**: {describe(x)}")
        lines.append(f"  - quote: \"{short(x['quote'])}\"")
        lines.append(f"  - original bytes {e['byte_start']}-{e['byte_end']} ({e['status']}): `{short(raw, 260)}`")
    lines += ["", "Rejected examples (quotation not found in the original):", ""]
    for x in rejected[:4]:
        lines.append(f"- **{x['type']}**: {describe(x)} - proposed quote \"{short(x['quote'])}\"")
    if not rejected:
        lines.append("- none in this run")
    return lines + [""]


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
