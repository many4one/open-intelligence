"""The gold files as the owner reviewed them, rebuilt from the repository's finalized files
with scripts/finalize_gold.py (``before_finalization``). The data files must equal, byte for
byte, the reviewed state that finalization.json records; README.md and schema.json are taken
as they are now. Tests of the review and finalization steps run on this state."""

import importlib.util
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location("finalize_gold", ROOT / "scripts/finalize_gold.py")
finalize = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(finalize)


def reviewed_copy(tmp_path, name="repo") -> Path:
    """A repository-shaped copy (<root>/eval/gold/v1 and scripts/) in the reviewed state."""
    target = Path(tmp_path) / name
    compared = finalize.before_finalization(ROOT / "eval/gold/v1", target / "eval/gold/v1")
    assert all(expected == rebuilt for expected, rebuilt in compared.values()), compared
    shutil.copytree(ROOT / "scripts", target / "scripts")
    return target / "eval/gold/v1"
