"""K0: the vulnerability query (scripts/check_vulnerabilities.py) never reports a package as clean that it
could not judge, lists withdrawn entries apart, and asks every package of the lock file. No network."""

import importlib.util
import io
import json
import tomllib
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("check_vulnerabilities", ROOT / "scripts/check_vulnerabilities.py")
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)

LOCK = """
[[package]]
name = "open-intelligence"
version = "0.1.0"
source = { editable = "." }

[[package]]
name = "alpha"
version = "1.0.0"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "Beta_Pkg"
version = "2.0.0+cpu"
source = { registry = "https://download.example.org/whl/cpu" }
"""


def answer(name, version, entries=()):
    return json.dumps({"info": {"name": name, "version": version}, "vulnerabilities": list(entries)}).encode()


def entry(identifier, withdrawn=None, fixed=("9.9.9",)):
    return {"id": identifier, "aliases": ["CVE-2026-0001"], "fixed_in": list(fixed), "withdrawn": withdrawn}


def run(tmp_path, replies, lock=LOCK):
    path = tmp_path / "uv.lock"
    path.write_text(lock, encoding="utf-8")
    asked = []

    def fetcher(name, version):
        asked.append((name, version))
        reply = replies[name]
        if isinstance(reply, Exception):
            raise reply
        return reply

    out = io.StringIO()
    return check.main([str(path)], fetcher=fetcher, out=out), out.getvalue(), asked


CLEAN = {"alpha": answer("alpha", "1.0.0"), "Beta_Pkg": answer("beta-pkg", "2.0.0")}


def test_clean_packages_give_zero_and_a_build_from_another_index_is_asked_under_its_public_version(tmp_path):
    code, text, asked = run(tmp_path, CLEAN)
    assert code == 0 and sorted(asked) == [("Beta_Pkg", "2.0.0"), ("alpha", "1.0.0")]
    assert "NOT ASKED   open-intelligence 0.1.0: the project itself" in text
    assert "NOTE        Beta_Pkg 2.0.0+cpu: locked from https://download.example.org/whl/cpu, asked on PyPI" in text
    assert "3 packages in uv.lock: 2 judged, 0 with entries in force, 0 not judged, 1 not asked" in text


def test_an_entry_in_force_gives_one_and_names_the_fixed_version(tmp_path):
    code, text, _ = run(tmp_path, CLEAN | {"alpha": answer("alpha", "1.0.0", [entry("GHSA-aaaa")])})
    assert code == 1 and "alpha 1.0.0  GHSA-aaaa  CVE-2026-0001  fixed in: 9.9.9" in text


def test_an_entry_without_a_fixed_version_says_so(tmp_path):
    code, text, _ = run(tmp_path, CLEAN | {"alpha": answer("alpha", "1.0.0", [entry("GHSA-aaaa", fixed=())])})
    assert code == 1 and "fixed in: no fixed version" in text


def test_a_withdrawn_entry_is_listed_but_does_not_count(tmp_path):
    withdrawn = entry("GHSA-gone", withdrawn="2026-05-01T00:00:00Z")
    code, text, _ = run(tmp_path, CLEAN | {"alpha": answer("alpha", "1.0.0", [withdrawn])})
    assert code == 0 and "WITHDRAWN   alpha 1.0.0  GHSA-gone (does not count)" in text
    code, text, _ = run(tmp_path, CLEAN | {"alpha": answer("alpha", "1.0.0", [withdrawn, entry("GHSA-live")])})
    assert code == 1 and "GHSA-gone (does not count)" in text and "alpha 1.0.0  GHSA-live" in text


@pytest.mark.parametrize("failure", [
    urllib.error.HTTPError("https://pypi.org/x", 503, "Service Unavailable", None, None),
    urllib.error.HTTPError("https://pypi.org/x", 404, "Not Found", None, None),
    urllib.error.URLError("no route"),
    TimeoutError("timed out"),
])
def test_a_package_that_cannot_be_asked_is_not_judged_and_the_run_fails(tmp_path, failure):
    code, text, _ = run(tmp_path, CLEAN | {"alpha": failure})
    assert code == 2 and "NOT JUDGED  alpha 1.0.0: " in text and "1 not judged" in text


@pytest.mark.parametrize("raw, reason", [
    (b"<html>Bad gateway</html>", "answer is not JSON"),
    (b"[]", "no package description"),
    (b'{"info": {"name": "alpha", "version": "1.0.0"}}', "no list of vulnerabilities"),
    (b'{"info": {"name": "alpha", "version": "1.0.0"}, "vulnerabilities": null}', "no list of vulnerabilities"),
    (b'{"info": {"name": "alpha", "version": "1.0.0"}, "vulnerabilities": {"id": "x"}}', "no list of vulnerabilities"),
    (b'{"info": {"name": "alpha", "version": "1.0.0"}, "vulnerabilities": [{"aliases": []}]}', "entry has no id"),
    (b'{"info": {"name": "alpha", "version": "1.0.0"}, "vulnerabilities": ["GHSA-x"]}', "entry has no id"),
    (answer("alpha", "0.9.0"), "answer describes alpha 0.9.0"),
    (answer("other", "1.0.0"), "answer describes other 1.0.0"),
])
def test_an_invalid_answer_never_counts_as_clean(tmp_path, raw, reason):
    code, text, _ = run(tmp_path, CLEAN | {"alpha": raw})
    assert code == 2 and "NOT JUDGED  alpha 1.0.0: " in text and reason in text


def test_a_failed_package_outweighs_a_hit_and_both_are_printed(tmp_path):
    code, text, _ = run(tmp_path, {"alpha": answer("alpha", "1.0.0", [entry("GHSA-aaaa")]), "Beta_Pkg": OSError("reset")})
    assert code == 2 and "NOT JUDGED  Beta_Pkg 2.0.0+cpu" in text and "alpha 1.0.0  GHSA-aaaa" in text


def test_a_package_without_a_version_is_reported_and_the_run_fails(tmp_path):
    lock = LOCK + '\n[[package]]\nname = "fromgit"\nsource = { git = "https://example.org/x.git" }\n'
    code, text, asked = run(tmp_path, CLEAN, lock)
    assert code == 2 and "NOT ASKED   fromgit -: no version in the lock file" in text
    assert ("fromgit", "-") not in asked


def test_every_package_of_the_real_lock_file_is_asked_except_the_project():
    text = (ROOT / "uv.lock").read_text(encoding="utf-8")
    asked, skipped = check.locked_packages(text)
    locked = {(p["name"], p["version"]) for p in tomllib.loads(text)["package"]}
    assert {(n, v) for n, v, _ in asked} | {(n, v) for n, v, _ in skipped} == locked
    assert [(n, reason) for n, _, reason in skipped] == [("open-intelligence", "the project itself")]
    for name in ("docling", "pillow", "transformers", "torch", "soupsieve", "pytest", "starlette"):
        assert any(n == name for n, _, _ in asked), name
    # both builds of torch are asked; the one from the PyTorch index is marked
    assert sorted(note != "" for n, _, note in asked if n == "torch") == [False, True]
