"""Live end-to-end check against the official GLEIF and SEC EDGAR endpoints.

Every step runs the installed CLI in a separate process, so readback happens
after the acquiring processes have exited ("restart"). Companies are found by
name; no identifiers are pinned. Writes a Markdown summary and exits non-zero
if an acceptance check fails.

Usage: python scripts/live_acquisition_check.py STORE_DIR SUMMARY_FILE
Requires OI_SEC_USER_AGENT for the SEC part (name and contact email).
"""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

# (search text, preferred exact name). Nothing here is an identifier; the CLI resolves them.
GLEIF_COMPANIES = (("Siemens Aktiengesellschaft", "Siemens Aktiengesellschaft"), ("BMW Bank GmbH", "BMW Bank GmbH"))
SEC_COMPANIES = (("Deere", "DEERE & CO", "10-K"), ("NVIDIA", "NVIDIA CORP", "8-K"))
ACTOR = "live-acquisition-check"


def cli(store, *args):
    command = [sys.executable, "-m", "open_intelligence", *args, "--actor", ACTOR, "--store", str(store)]
    done = subprocess.run(command, capture_output=True, text=True, timeout=600)
    return done.returncode, done.stdout, done.stderr


def pick(result, wanted):
    """Prefer an exact (case-insensitive) name match; otherwise the first candidate. Reported either way."""
    candidates = result.get("candidates") or []
    for candidate in candidates:
        if candidate["name"].casefold().rstrip(".") == wanted.casefold().rstrip("."):
            return candidate, "exact name match"
    return (candidates[0], "first of several candidates") if candidates else (None, "no candidate")


def main(store_dir, summary_file):
    store, lines, failures = Path(store_dir), [], []
    Path(summary_file).parent.mkdir(parents=True, exist_ok=True)
    lines += ["## Live acquisition check (GLEIF + SEC EDGAR)", "",
              "Each command ran as a separate process; readback ran in new processes after acquisition.", ""]

    acquired = []  # (provider, company, identifier, acquire report)
    for name, preferred in GLEIF_COMPANIES:
        code, out, err = cli(store, "research", name, "--source", "gleif", "--json")
        result = json.loads(out)["results"][0] if out.strip().startswith("{") else {"status": "error", "message": err}
        candidate, how = pick(result, preferred)
        lines.append(f"- GLEIF search `{name}`: status `{result['status']}`, "
                     f"{len(result.get('candidates') or [])} candidate(s) shown of {result.get('total', '?')} "
                     f"[{result.get('method', '')}]; selected: "
                     + (f"{candidate['name']} (LEI {candidate['identifier']}, {how})" if candidate else how))
        if not candidate:
            failures.append(f"GLEIF search for {name} found nothing")
            continue
        code, out, err = cli(store, "acquire", "gleif", candidate["identifier"], "--json")
        report = json.loads(out) if out.strip().startswith("{") else {"overall": "ERROR", "items": [], "failures": [err]}
        acquired.append(("gleif", candidate["name"], candidate["identifier"], report))
        for parent in report.get("parents", []):
            lines.append(f"  - parent ({parent['level']}): {parent['outcome']} - {parent['detail']}")
        if report["overall"] not in ("SUCCESS",):
            failures.append(f"GLEIF acquire {candidate['identifier']}: {report['overall']}")

    if os.environ.get("OI_SEC_USER_AGENT", "").strip():
        for name, preferred, form in SEC_COMPANIES:
            code, out, err = cli(store, "research", name, "--source", "sec", "--json")
            result = json.loads(out)["results"][0] if out.strip().startswith("{") else {"status": "error", "message": err}
            candidate, how = pick(result, preferred)
            lines.append(f"- SEC name search `{name}`: status `{result['status']}`, "
                         f"{len(result.get('candidates') or [])} candidate(s) shown of {result.get('total', '?')}; "
                         "selected: " + (f"{candidate['name']} (CIK {candidate['identifier']}, {how})"
                                         if candidate else f"{how} {result.get('message', '')}"))
            if not candidate:
                failures.append(f"SEC search for {name} found nothing")
                continue
            code, out, err = cli(store, "acquire", "sec", candidate["identifier"], "--form", form,
                                 "--max-filings", "1", "--json")
            report = json.loads(out) if out.strip().startswith("{") else {"overall": "ERROR", "items": [], "failures": [err]}
            acquired.append(("sec", candidate["name"], candidate["identifier"], report))
            if report["overall"] != "SUCCESS":
                failures.append(f"SEC acquire {candidate['identifier']} {form}: {report['overall']}")
    else:
        lines.append("- SEC: **not run** - OI_SEC_USER_AGENT is not configured")
        failures.append("SEC live check not run (no User-Agent configured)")

    # Repeat one acquisition: identical bytes must be recognized, not duplicated.
    if acquired:
        provider, _, identifier, _ = acquired[0]
        code, out, _ = cli(store, "acquire", provider, identifier, "--json")
        repeat = json.loads(out) if out.strip().startswith("{") else {"items": []}
        statuses = sorted({i["status"] for i in repeat.get("items", [])})
        lines.append(f"- Repeated acquisition of {provider} {identifier}: item statuses {statuses}")

    lines += ["", "| provider | company | id | kind | record | bytes | sha256 | readback after restart |",
              "| --- | --- | --- | --- | --- | ---: | --- | --- |"]
    exports = store.parent / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    for provider, company, identifier, report in acquired:
        for item in report.get("items", []):
            target = exports / item["retrieval_id"]
            code, _, err = cli(store, "originals", "export", item["retrieval_id"], "--output", str(target))
            data = target.read_bytes() if target.exists() else b""
            ok = code == 0 and sha256(data).hexdigest() == item["sha256"] and len(data) == item["byte_length"]
            if not ok:
                failures.append(f"readback failed for {item['retrieval_id']}")
            lines.append(f"| {provider} | {company} | {identifier} | {item['record_kind']} | "
                         f"`{item['record_id']}` | {item['byte_length']:,} | `{item['sha256'][:16]}...` | "
                         f"{'bytes and SHA-256 match' if ok else 'FAILED'} |")
        for failure in report.get("failures", []):
            lines.append(f"| {provider} | {company} | {identifier} | not stored | {failure} | | | |")

    code, out, _ = cli(store, "originals", "verify")
    lines += ["", f"`originals verify` (new process): {out.strip().splitlines()[-1] if out.strip() else 'no output'}"]
    if code != 0:
        failures.append("originals verify failed")
    lines += ["", "**Result: " + ("all live checks passed" if not failures else "FAILED") + "**"]
    lines += [f"- {f}" for f in failures]
    Path(summary_file).write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
