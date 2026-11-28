"""K0 (audit II, B-30): the locked versions of the optional document processing stay at or above the versions
that fixed the known vulnerabilities, and ``pyproject.toml`` keeps the constraints that hold them there."""

import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# package -> lowest locked version without the advisories listed in docs/audits/k0-dokumentverarbeitung.md
FLOORS = {"pillow": (13, 0, 0), "docling": (2, 154, 0), "docling-slim": (2, 154, 0), "docling-core": (2, 104, 0),
          "soupsieve": (4, 0, 0)}


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", text)[:3])


def _locked() -> dict[str, list[tuple[int, ...]]]:
    found: dict[str, list[tuple[int, ...]]] = {}
    for package in tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))["package"]:
        found.setdefault(package["name"], []).append(_version(package["version"]))
    return found


@pytest.mark.parametrize("name", sorted(FLOORS))
def test_the_lock_holds_no_version_below_the_fixed_one(name):
    versions = _locked().get(name)
    assert versions, f"{name} is no longer locked: check the floors of the documents group"
    assert min(versions) >= FLOORS[name], f"{name} {min(versions)} is below the fixed version {FLOORS[name]}"


def test_the_constraints_keep_a_later_lock_from_going_back():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    constraints = {re.split(r"[<>=!~ ]", c, maxsplit=1)[0]: c for c in project["tool"]["uv"]["constraint-dependencies"]}
    for name in ("pillow", "soupsieve", "docling-core"):
        bound = re.search(r">=\s*([\d.]+)", constraints[name])
        assert bound and _version(bound.group(1)) >= FLOORS[name], constraints[name]
    pinned = next(d for d in project["dependency-groups"]["documents"] if d.startswith("docling=="))
    assert _version(pinned.split("==")[1]) >= FLOORS["docling"]
