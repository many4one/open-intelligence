"""Paket 5 (abdeckung-11, abdeckung-4): every folder the store creates is readable only by the operator, whichever
command comes first, and a folder that exists already keeps its permissions; the Redaktion's default export
folder ``exporte/`` is ignored by Git."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

import pytest

from model_runs import proven
from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data.claim_index import ClaimIndex
from open_intelligence.data.original_store import OperatorAuthority
from open_intelligence.data.releases import ResearchReleases
from open_intelligence.data.scope import (WorkspaceRegistry, deletion_lock, initialize_deletion_identity,
                                          renew_deletion_identity)
from open_intelligence.documents.index import ABORT_CODES, DocumentIndex
from open_intelligence.graph.store import EntityStore
from open_intelligence.knowledge.store import KnowledgeStore
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, put

REPOSITORY = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def usual_umask():
    previous = os.umask(0o022)       # the usual setting: without the fix new folders become 0755
    try:
        yield
    finally:
        os.umask(previous)


def created_folders(top: Path) -> dict[str, int]:
    found = {".": stat.S_IMODE(top.stat().st_mode)}
    for directory, names, _ in os.walk(top):
        for name in names:
            path = Path(directory) / name
            found[str(path.relative_to(top))] = stat.S_IMODE(path.stat().st_mode)
    return found


def assert_private(top: Path) -> None:
    open_to_others = {name: oct(mode) for name, mode in created_folders(top).items() if mode != 0o700}
    assert open_to_others == {}


def test_the_store_root_is_private_when_the_deletion_lock_comes_first(tmp_path):
    top = tmp_path / "neu"
    with deletion_lock(top / "store", exclusive=False):
        pass
    assert_private(top)


def test_every_folder_is_private_when_a_workspace_comes_first(tmp_path):
    top = tmp_path / "neu"
    root = top / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    store = KnowledgeStore(context(root, "fall"), AUTHORITY)
    original = put(root, STATEMENT, "stellungnahme.txt")
    claim = store.add_claim("Der Verband fordert einen Kostendeckel.", kind="quellenaussage",
                            rendering="sinngemaess", actor="tester")
    store.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="tester")
    assert (context(root, "fall").directory / "wissen" / "texte").is_dir()
    assert_private(top)


def test_every_folder_is_private_when_a_public_original_comes_first(tmp_path):
    top = tmp_path / "neu"
    put(top / "store", STATEMENT, "stellungnahme.txt", workspace=None)
    assert_private(top)


def test_an_existing_folder_keeps_its_permissions(tmp_path):
    top = tmp_path / "vorhanden"
    root = top / "store"
    root.mkdir(parents=True)
    top.chmod(0o755)
    root.chmod(0o750)
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    with deletion_lock(root, exclusive=False):
        pass
    assert stat.S_IMODE(top.stat().st_mode) == 0o755
    assert stat.S_IMODE(root.stat().st_mode) == 0o750
    assert stat.S_IMODE((root / "workspaces").stat().st_mode) == 0o700


def test_a_file_where_the_store_should_be_is_still_refused(tmp_path):
    (tmp_path / "store").write_text("kein Ordner")
    with pytest.raises(OSError):
        with deletion_lock(tmp_path / "store", exclusive=False):
            pass


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_the_default_export_folder_is_ignored_by_git(tmp_path):
    """The Redaktion writes released exports to ``exporte`` next to the store (redaktion/app.py); a store kept
    in the working tree (``open-intelligence-store/``) puts that folder at the repository root."""
    clone = tmp_path / "klon"
    clone.mkdir()
    shutil.copy(REPOSITORY / ".gitignore", clone / ".gitignore")
    environment = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    subprocess.run(["git", "init", "-q", str(clone)], check=True, env=environment, timeout=30)
    for exported in ("exporte/artikel.md", "sub/exporte/artikel.md"):
        result = subprocess.run(["git", "-C", str(clone), "check-ignore", "-q", exported], env=environment,
                                timeout=30)
        assert result.returncode == 0, f"{exported} is not ignored by Git"


# -- each place that creates a folder, reached through its own entry point while its folder is missing ----------
# (the mutation run of Paket 5 puts each place back to ``mkdir(parents=True)`` once; one of these tests fails then)

EVERYTHING = OperatorAuthority("tester", "open-source-research", frozenset({
    Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.DELETE, Operation.REFERENCE}), "test")


def new_store(tmp_path) -> tuple[Path, Path]:
    top = tmp_path / "neu"
    root = top / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    return top, root


def test_the_deletion_identifier_folder_is_private_when_it_is_first_made(tmp_path):
    top = tmp_path / "neu"
    root = top / "store"
    assert initialize_deletion_identity(root)
    assert (root / "deletion_identifier").is_dir()
    assert_private(top)


def test_the_deletion_identifier_folder_is_private_when_a_renewal_makes_it(tmp_path):
    top = tmp_path / "neu"
    root = top / "store"
    with deletion_lock(root, exclusive=True):
        renew_deletion_identity(root)
    assert (root / "deletion_identifier").is_dir()
    assert_private(top)


def test_the_deletion_journal_folder_is_private(tmp_path):
    top, root = new_store(tmp_path)
    original = put(root, STATEMENT, "stellungnahme.txt")
    assert not (root / "deletions").exists()
    delete_original(context(root, "fall"), EVERYTHING, original.retrieval_id, actor="tester")
    assert (root / "deletions").is_dir()
    assert_private(top)


def test_the_folder_of_a_case_store_is_private(tmp_path):
    top = tmp_path / "neu"
    CaseStore(context(top / "store", None)).create("fall-eins", title="Fall", actor="tester")
    assert (top / "store" / "cases.sqlite3").is_file()
    assert_private(top)


def test_the_folder_of_a_claim_index_is_private(tmp_path):
    top = tmp_path / "neu"
    ClaimIndex(top / "index", scope="public").rebuild([(1, "Kostendeckel")], fingerprint="f", protection=None)
    assert (top / "index").is_dir()
    assert_private(top)


def test_the_folder_of_a_document_index_is_private(tmp_path):
    top = tmp_path / "neu"
    index = DocumentIndex(top / "index", scope="public")
    index.record_abort("d" * 64, retrieval_id="a" * 32, engine="docling", code=sorted(ABORT_CODES)[0], number=1)
    assert (top / "index").is_dir()
    assert_private(top)


def test_the_folder_of_an_entity_store_is_private(tmp_path):
    top = tmp_path / "neu"
    EntityStore(top / "graph" / "graph.sqlite3", scope="public").counts()
    assert (top / "graph" / "graph.sqlite3").is_file()
    assert_private(top)


def test_the_folder_of_the_knowledge_database_is_private(tmp_path):
    top = tmp_path / "neu"
    store = KnowledgeStore(context(top / "store", None), AUTHORITY)
    store.add_claim("Der Verband fordert einen Kostendeckel.", kind="quellenaussage", rendering="sinngemaess",
                    actor="tester")
    assert (top / "store" / "wissen.sqlite3").is_file()
    assert_private(top)


def test_the_folder_of_the_research_releases_is_private(tmp_path):
    top, root = new_store(tmp_path)
    WorkspaceRegistry(root).create("anderer", actor="tester", purpose="test", protection="standard")
    until = (datetime.now(timezone.utc) + timedelta(days=30)).date().isoformat()
    ResearchReleases(root).create(["fall", "anderer"], purpose="Vergleich", valid_until=until, actor="tester")
    assert (root / "research_releases").is_dir()
    assert_private(top)


def test_the_folder_of_the_proofs_of_model_runs_is_private(tmp_path):
    top, root = new_store(tmp_path)
    original = put(root, STATEMENT, "stellungnahme.txt")
    ctx = context(root, "fall")
    proven(ctx, AUTHORITY, {}, [original.sha256])
    assert (ctx.directory / "modell-laeufe").is_dir()
    assert_private(top)


def test_the_store_root_is_private_when_an_output_comes_first(tmp_path):
    """An output (export, package) on a store path that does not exist yet is refused, but the folders it made on
    the way stay private."""
    from open_intelligence.data import output
    from open_intelligence.data.original_store import StoreError
    top = tmp_path / "neu"
    with pytest.raises(StoreError) as error:
        with output.staging(context(top / "store", None)):
            pass
    assert error.value.code == "protection"
    assert_private(top)


def test_the_store_root_is_private_when_an_export_command_comes_first(tmp_path):
    top = tmp_path / "neu"
    done = subprocess.run([sys.executable, "-m", "open_intelligence", "originals", "export", "abcdef12", "--actor", "t", "--store",
                           str(top / "store"), "--output", str(tmp_path / "f.out")],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode != 0
    assert_private(top)
