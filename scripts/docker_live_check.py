"""Live check in Docker: real SEC acquisition, container recreation, store migration
to another directory and SHA-256 verification. (Until 2026-12-11 also an AI analysis with two models, through
the command ``analyze-original``, which was removed with the frozen components.)

Usage: python scripts/docker_live_check.py WORK_DIR SUMMARY_FILE
Needs a built image (OI_IMAGE, default open-intelligence:live) and docker.
Environment: OI_SEC_USER_AGENT.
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
DOCUMENTS = (("NVIDIA", "NVIDIA CORP", "8-K", 4), ("Deere", "DEERE & CO", "10-K", 3))  # (search, name, form, -)
PASS_ENV = ("OI_SEC_USER_AGENT",)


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
    lines, failures, acquired = ["## Docker persistence check", ""], [], []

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

    lines += ["", "**Result: " + ("all checks passed" if not failures else "FAILED") + "**"]
    lines += [f"- {f}" for f in failures]
    Path(summary_file).parent.mkdir(parents=True, exist_ok=True)
    Path(summary_file).write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
