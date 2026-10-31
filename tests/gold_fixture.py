"""The gold files as the owner reviewed them (before finalization), rebuilt exactly from the
repository's finalized files with scripts/finalize_gold.py (``before_finalization``). Tests of
the review and finalization steps run on this state; the check of its manifest proves it is
the reviewed state byte for byte."""

import importlib.util
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
REVIEWED_MANIFEST = "ad7aca9b18ef236e870be177e51a69d6aa65505d66c6537b89f0874698d38cd5"   # what the decisions name

_spec = importlib.util.spec_from_file_location("finalize_gold", ROOT / "scripts/finalize_gold.py")
finalize = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(finalize)


def reviewed_copy(tmp_path, name="repo") -> Path:
    """A repository-shaped copy (<root>/eval/gold/v1 and scripts/) in the reviewed state."""
    target = Path(tmp_path) / name
    assert finalize.before_finalization(ROOT / "eval/gold/v1", target / "eval/gold/v1") == REVIEWED_MANIFEST
    shutil.copytree(ROOT / "scripts", target / "scripts")
    return target / "eval/gold/v1"
