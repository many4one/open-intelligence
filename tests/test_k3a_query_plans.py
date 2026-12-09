"""K3a (#198, version 2.1), acceptance test T3 (criterion P4a): the query plans of single checks, red on the
starting point ``e65bf29``.

Every test runs a public entry point of the domain modules on a store that was filled through them, takes down
the statements that entry point really sends to SQLite with their plans (``k3a_plans.recording``:
``EXPLAIN QUERY PLAN`` of the same statement, with the same parameters, on the same connection, immediately before
it runs) and asserts that none of them goes through a whole table that grows with the holdings.

- **T3a** (check point 2): the nine lookups that have no index today (#198 section 3, „B-05, Indizes“), and
  ``find_by_sha`` with a full SHA-256 (B-04). Each test looks only at the statements that make the lookup it
  names, so it turns green with the index of schema step 15 (or the indexed search of ``find_by_sha``) alone,
  whatever the statements beside it still do.
- **T3b** (check point 3): the complete T3. Every single check of #198 sections 4.3 and 4.4 is asked for targets
  that are free and for targets behind a **real** block of a text version (``KnowledgeStore.block``), set in the
  scope itself and set in the public area and seen from a workspace. Two assertions, each over every knowledge
  database the check reads (its own and the public area's):

  - it goes through none of the large tables as a whole (the criterion P4a), and through no other table that is
    not on the reasoned list ``ALLOWED``;
  - its effort does not grow with the holdings (4.3, „jede punktuelle Prüfung fragt nach ihrem Schlüssel“): the
    same check for the same target takes the same number of steps of SQLite's virtual machine on a store that
    holds ``ADDED`` more originals, text versions, claims, shares and blocks which the target has nothing to do
    with (``k3a_plans.counting``). The plans alone do not hold this once the index on
    ``blocks(target_kind, target_id)`` exists: the join of all blocks with all text versions is then planned as
    a search of that index for ``target_kind = 'text_version'``, which is every block of a text version and no
    whole table. The steps show it.

On ``e65bf29`` every test marked ``not_yet`` fails at its last assertion, which names the statements and their
plans (never at an import or in the set-up: what the entry point answers is asserted first, and holds today);
``xfail(strict=True)`` records that while K3a is built, and a mark goes with the commit that makes its test pass.
The tests without a mark hold already and must keep holding: the search by a prefix of a SHA-256, the state of a
share in the workspace that gave it (``share_record``), the check whether an original may be passed on, which
reads no knowledge database at all, and the few cases listed at ``NO_WHOLE_TABLE_ALREADY`` and
``SAME_EFFORT_ALREADY``.
"""

from dataclasses import dataclass
import hashlib
import shutil

import pytest

from k3a_plans import counting, recording
from open_intelligence.acquisition.common import LOCAL_FILE
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.data.original_store import OriginalStore, StoreError
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents import source_text
from open_intelligence.knowledge import shared
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import Exporter
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from protection_fixtures import AUTHORITY, original, workspace_id

not_yet = pytest.mark.xfail(strict=True, reason="K3a: this guarantee does not hold yet")

WORKSPACE, LIBRARY, CASE = "fall", "bibliothek", "reform"
KNOWLEDGE_DATABASE = "wissen.sqlite3"
# The large tables of a knowledge database that grow with the holdings (#198 section 6, T3).
LARGE = ("blocks", "text_versions", "invalidations", "evidence", "claims", "verifications", "text_releases",
         "shares")
# Tables of a knowledge database a single check may go through as a whole, each with the reason why its size does
# not depend on the holdings. Anything that is neither here nor in ``LARGE`` fails the test as well: a table is
# allowed by a reason written down here, never by not having been thought of.
ALLOWED = {
    "sqlite_master": "the schema catalogue: one row per table, index and trigger, so its size is set by the "
                     "schema version alone; ``data.shares.addressed_to`` asks it whether a workspace's database "
                     "has a table of shares at all",
}


def sentence(number: int) -> str:
    return f"Der Verband Nummer {number} fordert einen Kostendeckel von {number} Promille im Standarddepot."


def quote(number: int) -> str:
    return f"Kostendeckel von {number} Promille"


# The four originals: (stored in, number). The text version of each ``blocked`` one is blocked where it is stored.
ORIGINALS = {"own_free": (WORKSPACE, 1), "own_blocked": (WORKSPACE, 2), "public_free": (None, 3),
             "public_blocked": (None, 4)}


# The holdings a grown store has beyond the plain one: this many more originals (half of them the workspace's own,
# half public), each with its text versions, confirmed claims and a share, and the text version of every second
# one blocked where it is stored. None of them has anything to do with the four originals the checks ask for.
ADDED = 24


def build(root, added: int = 0) -> dict:
    """A store filled through the domain modules. The workspace ``fall`` holds two originals of its own and
    reads two of the public area; of each it has a text version, a confirmed claim of the case ``reform`` that
    quotes it, and a share of that claim with the workspace ``bibliothek`` (which has a knowledge database of its
    own). The public area has a text version and a confirmed claim of its own for its two originals. Then two
    text versions are blocked, each by ``KnowledgeStore.block``: one of the workspace's own originals in the
    workspace, and one of the public originals in the public area (which the workspace has not looked at since).
    Besides: an article and a collection of the workspace, for the lookups of their status events."""
    registry = WorkspaceRegistry(root)
    for name in (WORKSPACE, LIBRARY):
        registry.create(name, actor="tester", purpose="open-source-research", protection="standard")
    here, public = KnowledgeStore(context(root, WORKSPACE), AUTHORITY), KnowledgeStore(context(root, None), AUTHORITY)
    cases = CaseStore(context(root, WORKSPACE))
    cases.create(CASE, title="Reform", actor="tester")

    def claim(knowledge, sha256: str, number: int, case: str = "") -> dict:
        made = knowledge.add_claim_with_quote(f"Aussage {number} zum Kostendeckel.", kind="quellenaussage",
                                              rendering="sinngemaess", actor="tester", sha256=sha256,
                                              quote=quote(number), case=case)
        assert made["status"] == "verified"
        knowledge.assess(made["claim"], decision="confirmed", note="belegt", actor="tester",
                         state=knowledge.status(made["claim"])["state"])
        [evidence] = knowledge.evidence(made["claim"])
        return {"claim": made["claim"], "text_version": evidence["text_version"]}

    made = {}
    for key, (where, number) in ORIGINALS.items():
        retrieval = original(root, where, sentence(number).encode(), name=f"papier-{number}.txt",
                             provider=LOCAL_FILE if where else "sec")
        cases.add(CASE, retrieval.sha256, role="source", label=f"Papier {number}", authority=AUTHORITY,
                  actor="tester", found_by=FoundBy.of("manual"))
        made[key] = {"sha256": retrieval.sha256, "retrieval_id": retrieval.retrieval_id,
                     WORKSPACE: claim(here, retrieval.sha256, number, CASE)}
        if where is None:
            made[key]["public"] = claim(public, retrieval.sha256, number)
        [record] = here.share([made[key][WORKSPACE]["claim"]], LIBRARY, purpose="Positionen zusammenführen",
                              actor="tester")
        made[key]["share"] = {"id": record["id"], "uid": record["uid"]}
    # the holdings of a grown store, after the four originals (so those have the same ids in both stores)
    more = []
    for n in range(added):
        where, number = (WORKSPACE if n % 2 == 0 else None), 100 + n
        retrieval = original(root, where, sentence(number).encode(), name=f"papier-{number}.txt",
                             provider=LOCAL_FILE if where else "sec")
        cases.add(CASE, retrieval.sha256, role="source", label=f"Papier {number}", authority=AUTHORITY,
                  actor="tester", found_by=FoundBy.of("manual"))
        own = claim(here, retrieval.sha256, number, CASE)
        theirs = claim(public, retrieval.sha256, number) if where is None else None
        here.share([own["claim"]], LIBRARY, purpose="Positionen zusammenführen", actor="tester")
        if n % 4 < 2:
            more.append((here, own) if where else (public, theirs))
    articles = Articles(here)
    articles.create("notiz", title="Notiz", actor="tester")
    articles.save("notiz", "# Notiz\n\nDas war eine deutliche Ansage. {: .einordnung}\n", actor="tester")
    articles.set_status("notiz", "in_review", actor="tester")
    collections = Collections(articles)
    collections.create("band", title="Band", kind="dossier", actor="tester")
    collections.save("band", [("notiz", None)], actor="tester")
    # the workspace the shares are given to has a knowledge database of its own, so its blocks are asked as well
    KnowledgeStore(context(root, LIBRARY), AUTHORITY).add_topic("kostendeckel", title="Kostendeckel", actor="tester")
    # the real blocks of text versions, last: one in the workspace itself, one in the public area
    here.block("text_version", made["own_blocked"][WORKSPACE]["text_version"], reason="privacy", actor="tester")
    public.block("text_version", made["public_blocked"]["public"]["text_version"], reason="source_withdrawn",
                 actor="tester")
    for knowledge, item in more:
        knowledge.block("text_version", item["text_version"], reason="privacy", actor="tester")
    return made


@dataclass
class Store:
    root: object
    made: dict

    def ctx(self, scope: str):
        return context(self.root, None if scope == "public" else scope)

    def knowledge(self, scope: str) -> KnowledgeStore:
        """A knowledge store built anew, as every request and every command builds its own."""
        return KnowledgeStore(self.ctx(scope), AUTHORITY)


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    """The store of ``build``, made once for this module and copied for every test."""
    root = tmp_path_factory.mktemp("k3a-plaene") / "store"
    return root, build(root)


@pytest.fixture
def store(tmp_path, prepared) -> Store:
    template, made = prepared
    root = tmp_path / "store"
    shutil.copytree(template, root)
    return Store(root, made)


@pytest.fixture(scope="module")
def prepared_grown(tmp_path_factory, prepared):
    """The same store with ``ADDED`` more holdings, built in the same order (the four originals first, the
    blocks last), so the four originals, their claims, text versions and shares have the same ids."""
    root = tmp_path_factory.mktemp("k3a-plaene-gewachsen") / "store"
    made = build(root, ADDED)
    plain = {key: {k: v for k, v in item.items() if k not in ("sha256", "retrieval_id", "share")}
             for key, item in prepared[1].items()}
    assert {key: {k: v for k, v in item.items() if k not in ("sha256", "retrieval_id", "share")}
            for key, item in made.items()} == plain
    assert all(made[key]["sha256"] == prepared[1][key]["sha256"] for key in made)
    return root, made


@pytest.fixture
def grown(tmp_path, prepared_grown) -> Store:
    template, made = prepared_grown
    root = tmp_path / "gewachsen"
    shutil.copytree(template, root)
    return Store(root, made)


def in_knowledge(log) -> list:
    """The recorded statements that ran in a knowledge database (of any scope)."""
    return [statement for statement in log if statement.database.endswith(KNOWLEDGE_DATABASE)]


def shown(statements) -> str:
    return "\n".join(dict.fromkeys(statement.shown() for statement in statements))


# == T3a: the nine lookups without an index, and find_by_sha ==========================================

# Per lookup (#198 section 3, „B-05, Indizes“): the table, the columns it is looked up by, and a public entry
# point that makes this lookup today.
LOOKUPS = {
    "blocks(target_kind, target_id)": (
        "blocks", ("target_kind", "target_id"),
        lambda s: s.knowledge(WORKSPACE).status(s.made["own_free"][WORKSPACE]["claim"])),
    "text_releases(claim)": (
        "text_releases", ("claim",),
        lambda s: s.knowledge(WORKSPACE).status(s.made["own_free"][WORKSPACE]["claim"])),
    "verifications(evidence)": (
        "verifications", ("evidence",),
        lambda s: s.knowledge(WORKSPACE).status(s.made["own_free"][WORKSPACE]["claim"])),
    "claims(supersedes)": (
        "claims", ("supersedes",),
        lambda s: s.knowledge(WORKSPACE).status(s.made["own_free"][WORKSPACE]["claim"])),
    "text_versions(original_sha256)": (
        "text_versions", ("original_sha256",),
        lambda s: s.knowledge(WORKSPACE).text_versions_of(s.made["own_free"]["sha256"])),
    "article_events(version)": (
        "article_events", ("version",), lambda s: Articles(s.knowledge(WORKSPACE)).version("notiz")),
    "collection_events(version)": (
        "collection_events", ("version",),
        lambda s: Collections(Articles(s.knowledge(WORKSPACE))).version("band")),
    "shares(claim)": (
        "shares", ("claim",), lambda s: s.knowledge(WORKSPACE).shares(s.made["own_free"][WORKSPACE]["claim"])),
    "claims(case_name)": (
        "claims", ("case_name",), lambda s: s.knowledge(WORKSPACE).claims(case=CASE)),
}


@pytest.mark.parametrize("lookup", list(LOOKUPS))
def test_t3a_a_lookup_by_this_key_goes_through_an_index_not_through_the_table(store, monkeypatch, lookup):
    table, columns, entry_point = LOOKUPS[lookup]
    with recording(monkeypatch, store.root) as log:
        answer = entry_point(store)
    assert answer is not None
    made = [statement for statement in in_knowledge(log)
            if all(statement.looks_up(table, column) for column in columns)]
    assert made, f"the entry point no longer looks {table} up by {', '.join(columns)}; name one that does"
    whole = [statement for statement in made if statement.passes_of({table})]
    assert not whole, f"{lookup}: the lookup goes through the whole table\n{shown(whole)}"


@pytest.mark.parametrize("key", ["own_free", "public_free"])
def test_t3a_find_by_sha_with_a_full_sha256_does_not_go_through_all_retrievals(store, monkeypatch, key):
    """B-04: the stored retrievals of an original are found through the index on their SHA-256, in the
    workspace's own partition and in the public one it reads."""
    sha256 = store.made[key]["sha256"]
    with recording(monkeypatch, store.root) as log:
        _, found = source_text.find_by_sha(store.ctx(WORKSPACE), AUTHORITY, sha256)
    assert (found.sha256, found.retrieval_id) == (sha256, store.made[key]["retrieval_id"])
    read = [statement for statement in log if statement.reads("retrievals")]
    assert read, "find_by_sha read no retrievals at all"
    whole = [statement for statement in read if statement.passes_of({"retrievals"})]
    assert not whole, f"find_by_sha goes through every retrieval of a partition\n{shown(whole)}"


def test_t3a_find_by_sha_with_a_full_sha256_never_lists_a_partition_without_the_sha256(store, monkeypatch):
    """B-04: no ``OriginalStore.list()`` over every retrieval of a partition (and no comparison in Python)
    when the whole SHA-256 is given."""
    sha256, calls, listing = store.made["own_free"]["sha256"], [], OriginalStore.list

    def spy(self, *args, **options):
        calls.append((self.scope, options.get("provider"), options.get("sha256")))
        return listing(self, *args, **options)
    monkeypatch.setattr(OriginalStore, "list", spy)
    _, found = source_text.find_by_sha(store.ctx(WORKSPACE), AUTHORITY, sha256)
    assert found.sha256 == sha256
    unfiltered = [call for call in calls if call[2] is None]
    assert unfiltered == [], f"partitions listed as a whole (scope, provider, sha256): {unfiltered}"


# -- holds already: the search by a prefix, and which retrieval is chosen (must keep holding) ----------

def test_t3a_a_prefix_of_a_sha256_still_finds_the_original(store):
    sha256 = store.made["own_free"]["sha256"]
    for digest in (sha256[:12], sha256[:40], sha256):
        _, found = source_text.find_by_sha(store.ctx(WORKSPACE), AUTHORITY, digest)
        assert (found.sha256, found.retrieval_id) == (sha256, store.made["own_free"]["retrieval_id"])
    _, found = source_text.find_by_sha(store.ctx(WORKSPACE), AUTHORITY, store.made["public_free"]["sha256"][:12])
    assert found.retrieval_id == store.made["public_free"]["retrieval_id"]  # in the public partition it reads
    with pytest.raises(source_text.OriginalError, match="no stored original"):
        source_text.find_by_sha(store.ctx(WORKSPACE), AUTHORITY, "0" * 64 if sha256[0] != "0" else "f" * 64)


def test_t3a_the_newest_retrieval_is_chosen_for_a_prefix_and_for_the_full_sha256(store):
    number = ORIGINALS["own_free"][1]
    sha256 = store.made["own_free"]["sha256"]
    later = original(store.root, WORKSPACE, sentence(number).encode(), name="papier-1-erneut.txt",
                     provider=LOCAL_FILE, retrieved_at="2026-12-01T10:00:00+00:00")
    assert later.sha256 == sha256 and later.retrieval_id != store.made["own_free"]["retrieval_id"]
    for digest in (sha256[:12], sha256):
        _, found = source_text.find_by_sha(store.ctx(WORKSPACE), AUTHORITY, digest)
        assert found.retrieval_id == later.retrieval_id


def test_t3a_a_prefix_that_matches_several_originals_is_still_refused(store):
    sha256 = store.made["own_free"]["sha256"]
    other = next(text for text in (f"Ein anderes Papier, Fassung {n}." for n in range(10_000))
                 if hashlib.sha256(text.encode()).hexdigest()[0] == sha256[0])
    second = original(store.root, WORKSPACE, other.encode(), name="anderes.txt", provider=LOCAL_FILE)
    assert second.sha256 != sha256 and second.sha256[0] == sha256[0]
    with pytest.raises(source_text.OriginalError, match="matches several originals"):
        source_text.find_by_sha(store.ctx(WORKSPACE), AUTHORITY, sha256[0])
    _, found = source_text.find_by_sha(store.ctx(WORKSPACE), AUTHORITY, sha256)   # the full SHA-256 is one original
    assert found.sha256 == sha256


def test_t1_the_newest_retrieval_of_all_readable_partitions_is_chosen_whichever_holds_it(store):
    """T1, same selection as today: the copies of one original in the workspace's own partition and in the
    public one are compared by the time of their retrieval, for a prefix and for the full SHA-256 alike."""
    content = b"Ein Papier, das im Arbeitsbereich und im oeffentlichen Bereich gespeichert ist."
    own = original(store.root, WORKSPACE, content, name="beides.txt", provider=LOCAL_FILE,
                   retrieved_at="2026-11-01T10:00:00+00:00")
    public = original(store.root, None, content, name="beides.txt", retrieved_at="2026-11-02T10:00:00+00:00")
    assert own.sha256 == public.sha256 and own.retrieval_id != public.retrieval_id
    for digest in (own.sha256[:12], own.sha256):
        holder, found = source_text.find_by_sha(store.ctx(WORKSPACE), AUTHORITY, digest)
        assert (found.retrieval_id, holder.scope) == (public.retrieval_id, "public")
    newest = original(store.root, WORKSPACE, content, name="beides-erneut.txt", provider=LOCAL_FILE,
                      retrieved_at="2026-11-03T10:00:00+00:00")
    for digest in (own.sha256[:12], own.sha256):
        holder, found = source_text.find_by_sha(store.ctx(WORKSPACE), AUTHORITY, digest)
        assert (found.retrieval_id, holder.scope) == (newest.retrieval_id, store.ctx(WORKSPACE).scope)
    # the public area reads its own partition only: its copy, not the newer one of the workspace
    for digest in (own.sha256[:12], own.sha256):
        _, found = source_text.find_by_sha(store.ctx("public"), AUTHORITY, digest)
        assert found.retrieval_id == public.retrieval_id


def test_t1_a_full_sha256_finds_nothing_outside_the_readable_partitions_and_other_digests_are_answered_as_today(store):
    """T1: the full SHA-256 of an original of another workspace is not found; and 64 characters that are no
    SHA-256 as the store writes it (upper case, no hex digits) go the way of a prefix and find nothing,
    with the same error as today."""
    sha256 = store.made["own_free"]["sha256"]
    for ctx, digest in ((store.ctx(LIBRARY), sha256), (store.ctx(LIBRARY), sha256[:12]),
                        (store.ctx(WORKSPACE), sha256.upper()), (store.ctx(WORKSPACE), "g" * 64),
                        (store.ctx(WORKSPACE), sha256 + "0")):
        with pytest.raises(source_text.OriginalError, match="no stored original"):
            source_text.find_by_sha(ctx, AUTHORITY, digest)


# == T3b: every single check, with real blocks of text versions =========================================

# Where a check is asked, and for which original: (scope, original, whether its text is blocked for that scope).
SCENES = {
    "own-free": (WORKSPACE, "own_free", False),
    "own-blocked": (WORKSPACE, "own_blocked", True),                      # blocked in the workspace itself
    "public-free-from-workspace": (WORKSPACE, "public_free", False),
    "public-blocked-from-workspace": (WORKSPACE, "public_blocked", True),  # blocked in the public area
    "public-free-in-public": ("public", "public_free", False),
    "public-blocked-in-public": ("public", "public_blocked", True),        # the public area's own block
}
FROM_WORKSPACE = tuple(scene for scene, (scope, _, _) in SCENES.items() if scope == WORKSPACE)


def status_of_a_claim(s: Store, scope, item, blocked):
    """4.4: ``status()`` of one claim (``_sweep`` of that claim, then ``_status_now``)."""
    status = s.knowledge(scope).status(item[scope]["claim"])
    assert status["usable"] is (not blocked) and status["evidenced"] is (not blocked)


def active_evidence_of_a_claim(s: Store, scope, item, blocked):
    """4.3, ``_active`` (is a piece of evidence invalid, is its original blocked): through ``rests_on``."""
    found = s.knowledge(scope).rests_on([item[scope]["claim"]])[item[scope]["claim"]]
    assert found["originals"] == ([] if blocked else [item["sha256"]])


def original_blocked_read_permitted(s: Store, scope, item, blocked):
    """4.3, „is this original blocked“ and ``read_permitted``: every reader of an original as text."""
    if blocked:
        with pytest.raises(source_text.OriginalError, match="blocked here"):
            source_text.read_permitted(s.ctx(scope), AUTHORITY, item["sha256"])
    else:
        retrieval, content = source_text.read_permitted(s.ctx(scope), AUTHORITY, item["sha256"])
        assert retrieval.sha256 == item["sha256"] and content


def original_blocked_read_original(s: Store, scope, item, blocked):
    """4.3, „is this original blocked“ where the original itself is shown (``read_original``)."""
    if blocked:
        with pytest.raises(StoreError) as refused:
            s.knowledge(scope).read_original(item["retrieval_id"])
        assert refused.value.code == "blocked"
    else:
        retrieval, _ = s.knowledge(scope).read_original(item["retrieval_id"])
        assert retrieval.sha256 == item["sha256"]


def original_blocked_knowledge_layer(s: Store, scope, item, blocked):
    """4.3, „is this original blocked“ as the knowledge layer asks before it reads an original (``_original``):
    through ``reextract``, which reads and stores nothing else."""
    if blocked:
        with pytest.raises(KnowledgeError, match="blocked here"):
            s.knowledge(scope).reextract(item[scope]["text_version"])
    else:
        assert s.knowledge(scope).reextract(item[scope]["text_version"])["same"] is True


def block_of_a_text_version(s: Store, scope, item, blocked):
    """4.3, ``_block`` of one text version: the scope's own block and, from a workspace, the public area's."""
    assert s.knowledge(scope).text_version(item[scope]["text_version"])["blocked"] == ("blocked" if blocked else None)


def share_in_its_own_workspace(s: Store, scope, item, blocked):
    """The state of a share where it was given (``share_record``: revoked, or bound to another evidence state
    than the claim has now; it reads what is recorded and brings nothing up to date)."""
    record = s.knowledge(scope).share_record(item["share"]["id"])
    assert record["uid"] == item["share"]["uid"] and record["status"] in ("active", "changed")
    assert blocked or record["status"] == "active"


def share_seen_by_its_target(s: Store, scope, item, blocked):
    """The state of a share where it is used: ``shared.standing`` in the workspace it was given to."""
    uid = item["share"]["uid"]
    found = shared.standing(s.ctx(LIBRARY), AUTHORITY, [uid])[uid]
    assert found["known"] is True and (found["status"] == "active") is (not blocked)


def share_content_for_its_target(s: Store, scope, item, blocked):
    """The state of a share as the sharing workspace answers its target (``shared_content``)."""
    found = s.knowledge(scope).shared_content(item["share"]["uid"], target=workspace_id(s.root, LIBRARY))
    assert (found["status"] == "active") is (not blocked)


def passing_an_original_on(s: Store, scope, item, blocked):
    """The check whether excerpts of an original may be passed on, as the measurement of P4 names it
    (``Exporter._passable``; ``scripts/audit/measure.py``). It asks the original stores only."""
    obstacle, description = Exporter(Articles(s.knowledge(scope)))._passable(item["sha256"])
    if item is s.made["own_free"] or item is s.made["own_blocked"]:
        assert "internal upload" in obstacle and description is None
    else:
        assert obstacle is None and description["sha256"] == item["sha256"]


CHECKS = {
    "status": (status_of_a_claim, tuple(SCENES)),
    "active-evidence": (active_evidence_of_a_claim, tuple(SCENES)),
    "original-blocked-read_permitted": (original_blocked_read_permitted, tuple(SCENES)),
    "original-blocked-read_original": (original_blocked_read_original, tuple(SCENES)),
    "original-blocked-knowledge": (original_blocked_knowledge_layer, tuple(SCENES)),
    "block-of-a-text-version": (block_of_a_text_version, tuple(SCENES)),
    "share-in-its-workspace": (share_in_its_own_workspace, FROM_WORKSPACE),
    "share-seen-by-its-target": (share_seen_by_its_target, FROM_WORKSPACE),
    "share-content-for-its-target": (share_content_for_its_target, FROM_WORKSPACE),
    "passing-an-original-on": (passing_an_original_on, tuple(SCENES)),
}
# What holds on ``e65bf29`` already (no mark; it must keep passing): the two checks that ask no block at all, and
# the content of a share whose claim got a new evidence state when its text version was blocked in its own
# workspace (the answer is ``changed`` before anything of the claim is read).
NO_WHOLE_TABLE_ALREADY = ({("share-in-its-workspace", scene) for scene in FROM_WORKSPACE}
                          | {("passing-an-original-on", scene) for scene in SCENES}
                          | {("share-content-for-its-target", "own-blocked")})
# The same cases held the second assertion on ``e65bf29``: what they read, they read by a key.
SAME_EFFORT_ALREADY = set(NO_WHOLE_TABLE_ALREADY)
# What holds since the indexes of schema step 15 (work package 2), without any change of the reading ways: with
# the index on ``blocks(target_kind, target_id)`` SQLite plans the join of all blocks with all text versions as
# a search of that index, so these checks go through no whole table any more. Their **effort** still grows with
# the holdings in all but three cases (the second assertion), which is what the key-based queries of work
# package 3 are for.
NO_WHOLE_TABLE_ALREADY |= (
    {("status", scene) for scene in ("own-free", "public-free-from-workspace", "public-free-in-public")}
    | {(check, scene) for check in ("original-blocked-read_permitted", "original-blocked-read_original",
                                    "original-blocked-knowledge", "block-of-a-text-version") for scene in SCENES}
    | {("share-seen-by-its-target", scene) for scene in ("own-blocked", "public-blocked-from-workspace")})
SAME_EFFORT_ALREADY |= {("block-of-a-text-version", scene)
                        for scene in ("own-blocked", "public-free-in-public", "public-blocked-in-public")}


def single_checks(holds_already):
    """Every single check in every scene. ``holds_already`` is what held before the key-based queries of work
    package 3 (kept as the record of the starting point); since step 3.1 all of them hold, so none is marked."""
    return pytest.mark.parametrize("check, scene", [
        pytest.param(check, scene, id=f"{check}:{scene}")
        for check, (_, scenes) in CHECKS.items() for scene in scenes])


def whole_tables(log) -> list[str]:
    """Every statement of a knowledge database that goes through a whole table which is large, or which is not
    on the list of allowed small tables, each with its plan."""
    found = []
    for statement in in_knowledge(log):
        passes = [(table, line) for table, line in statement.full_passes() if table not in ALLOWED]
        if passes:
            kinds = ", ".join(sorted({f"{table} ({'large' if table in LARGE else 'not on the allowed list'})"
                                      for table, _ in passes}))
            found.append(f"{kinds}:\n   {statement.shown()}")
    return list(dict.fromkeys(found))


@single_checks(NO_WHOLE_TABLE_ALREADY)
def test_t3b_a_single_check_goes_through_no_large_table(store, monkeypatch, check, scene):
    """T3 in full (P4a): asked for a free target and for one behind a real block of a text version (in the scope
    itself; in the public area, seen from a workspace), a single check sends no statement to any knowledge
    database that goes through one of the large tables, or through any table that is not on the reasoned list
    ``ALLOWED``."""
    scope, key, blocked = SCENES[scene]
    with recording(monkeypatch, store.root) as log:
        CHECKS[check][0](store, scope, store.made[key], blocked)
    found = whole_tables(log)
    assert not found, f"{check}, {scene}: statements that go through a whole table\n" + "\n".join(found)


def steps_of(monkeypatch, s: Store, check: str, scene: str) -> dict:
    scope, key, blocked = SCENES[scene]
    with counting(monkeypatch, s.root, KNOWLEDGE_DATABASE) as steps:
        CHECKS[check][0](s, scope, s.made[key], blocked)
    # a workspace has another id in every store: name its database by the label
    names = {f"workspaces/{workspace_id(s.root, label)}/{KNOWLEDGE_DATABASE}": f"{label}/{KNOWLEDGE_DATABASE}"
             for label in (WORKSPACE, LIBRARY)}
    return {names.get(database, f"public/{database}"): count for database, count in steps.items()}


@single_checks(SAME_EFFORT_ALREADY)
def test_t3b_the_effort_of_a_single_check_does_not_grow_with_the_holdings(store, grown, monkeypatch, check, scene):
    """#198 section 4.3 („jede punktuelle Prüfung fragt nach ihrem Schlüssel“), measured and not read off the
    statement: the check for one target takes no more steps in the knowledge databases of a store with
    ``ADDED`` more holdings than in the plain store. What the check answers is the same in both (asserted by
    the check itself). The steps are exact, so the bound is strict: fewer than one step for every added
    holding, where a pass over them takes several for each."""
    small, large = steps_of(monkeypatch, store, check, scene), steps_of(monkeypatch, grown, check, scene)
    grew = {database: (small.get(database, 0), steps) for database, steps in large.items()
            if steps - small.get(database, 0) >= ADDED}
    assert not grew, (f"{check}, {scene}: steps of SQLite grow with the holdings "
                      f"(database: (plain store, with {ADDED} more holdings)): {grew}")


def test_t3b_the_blocks_of_the_set_up_are_real_blocks_of_text_versions(store):
    """What T3b is asked on: rows of ``blocks`` for text versions, written by ``KnowledgeStore.block`` in the
    workspace and in the public area, and the public one holds for the workspace without a row of its own."""
    import sqlite3
    own, public = store.knowledge(WORKSPACE), store.knowledge("public")
    rows = {}
    for name, knowledge in (("own", own), ("public", public)):
        with sqlite3.connect(knowledge.path) as db:
            rows[name] = db.execute("SELECT target_kind, target_id, mode FROM blocks ORDER BY id").fetchall()
    assert rows["own"] == [("text_version", store.made["own_blocked"][WORKSPACE]["text_version"], "blocked")]
    assert rows["public"] == [("text_version", store.made["public_blocked"]["public"]["text_version"], "blocked")]
    assert store.ctx(WORKSPACE).blocked_originals() == {store.made["own_blocked"]["sha256"],
                                                        store.made["public_blocked"]["sha256"]}
    assert store.ctx("public").blocked_originals() == {store.made["public_blocked"]["sha256"]}
    assert store.ctx(LIBRARY).blocked_originals() == {store.made["public_blocked"]["sha256"]}
