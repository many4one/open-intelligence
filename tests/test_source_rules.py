"""Source conditions decided by the original store: kind of retrieval × rule of the source × operation.

The store applies the stored restrictions and the sources' current rules (``SourceRules``) on every
read, check and deletion; no caller passes a rule in. The real rules (``sources.RULES``) are used here,
with a website prohibition recorded after storage where the row asks for one (ADR-067).
"""

import pytest

from open_intelligence.acquisition import common as acq_common
from open_intelligence.acquisition.common import (
    LOCAL_FILE, private_file_restrictions, public_restrictions, web_source_restrictions,
)
from open_intelligence.acquisition.sources import PUBLIC_PROVIDERS, RULES
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data.original_store import (
    CREATE_ONLY, OperatorAuthority, OriginalRecord, OriginalStore, StoreError,
)
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry

from fixed_rules import NONE, FixedRules

ALL = frozenset({Operation.READ, Operation.PROCESS, Operation.REFERENCE, Operation.PERSIST,
                 Operation.DELETE, Operation.EXTERNAL_PROCESS})
AUTHORITY = OperatorAuthority("tester", "open-source-research", ALL, "test")
READ, EXTERNAL = Operation.READ, Operation.EXTERNAL_PROCESS
HEARING = "https://www.bundestag.de/resource/blob/1/stellungnahme.pdf"
EU = "https://ec.europa.eu/info/law/consultation.pdf"

# kind of retrieval: (provider, workspace or public, source URL, stored restrictions, metadata)
KINDS = {
    "connector": ("dip", False, "https://dip.bundestag.de/x.xml", public_restrictions(), {}),
    "website": ("bundestag-anhoerung", True, HEARING, web_source_restrictions(True), {}),
    "import with public URL": (LOCAL_FILE, True, EU, web_source_restrictions(True),
                               {"public_url": EU, "external_ai": {"opt_in": True}}),
    # stored before ADR-072: the address alone had set the permission, without an opt-in
    "import with public URL, no opt-in": (LOCAL_FILE, True, EU, web_source_restrictions(True), {"public_url": EU}),
    "internal file": (LOCAL_FILE, True, "file:///intern.pdf", private_file_restrictions(), {}),
    "internal file, external allowed": (LOCAL_FILE, True, "file:///intern.pdf", private_file_restrictions(True), {}),
}


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("alpha", actor="tester", purpose="open-source-research", protection="standard")
    return root


def stored(root, kind):
    provider, private, url, restrictions, metadata = KINDS[kind]
    ctx = (ScopeContext.workspace(root, "alpha", rules=RULES) if private
           else ScopeContext.public(root, rules=RULES, public_providers=PUBLIC_PROVIDERS))
    store = ctx.originals()
    record = OriginalRecord(b"%PDF-1.4 " + kind.encode(), provider, "document", kind, url, url,
                            "2026-11-24T10:00:00+00:00", "application/pdf", 200, metadata)
    return store, store.put(record, restrictions=restrictions, authority=AUTHORITY).retrieval


def forbid(monkeypatch, site):
    monkeypatch.setitem(acq_common.SITE_CHECKS, site, acq_common.TermsCheck(
        f"Nutzungsbedingungen {site}", "2026-11-24", "Vorbehalt", prohibition="„Keine Verarbeitung durch KI.“"))


def permitted(store, retrieval, operation) -> bool:
    try:
        store.check(retrieval, operation, authority=AUTHORITY)
        return True
    except StoreError as error:
        assert error.code == "restricted"
        return False


@pytest.mark.parametrize("kind, later_prohibition, operation, expected", [
    ("connector", None, READ, True),
    ("connector", None, EXTERNAL, True),
    ("website", None, EXTERNAL, True),
    ("website", "bundestag.de", EXTERNAL, False),       # a prohibition recorded after storage applies
    ("website", "bundestag.de", READ, True),            # and withdraws only external processing
    ("import with public URL", None, EXTERNAL, True),
    ("import with public URL", "europa.eu", EXTERNAL, False),  # a parent domain's prohibition counts
    ("import with public URL, no opt-in", None, EXTERNAL, False),  # an unverified address never permits it (ADR-072)
    ("import with public URL, no opt-in", None, READ, True),
    ("internal file", None, EXTERNAL, False),
    ("internal file", None, READ, True),
    ("internal file, external allowed", None, EXTERNAL, True),
    ("internal file, external allowed", "intern.example", EXTERNAL, True),  # no website: the operator decides
])
def test_store_applies_the_current_rule_of_the_source(root, monkeypatch, kind, later_prohibition, operation,
                                                      expected):
    store, retrieval = stored(root, kind)
    if later_prohibition:
        forbid(monkeypatch, later_prohibition)
    assert permitted(store, retrieval, operation) is expected


def test_read_and_delete_follow_the_same_rule(root):
    store, retrieval = stored(root, "website")
    refusing = OriginalStore(store.directory, scope=store.scope,
                             rules=FixedRules({"bundestag-anhoerung": SourceRestrictions("other-purpose", frozenset({READ}))}))
    with pytest.raises(StoreError) as error:
        refusing.read(retrieval.retrieval_id, authority=AUTHORITY)
    assert error.value.code == "restricted"
    with pytest.raises(StoreError):
        refusing.delete(retrieval.retrieval_id, authority=AUTHORITY)
    assert store.read(retrieval.retrieval_id, authority=AUTHORITY)[1].startswith(b"%PDF")


def test_a_current_rule_never_lifts_a_stored_prohibition(root):
    store, retrieval = stored(root, "internal file")
    widening = OriginalStore(store.directory, scope=store.scope, rules=FixedRules({LOCAL_FILE: public_restrictions()}))
    assert not permitted(widening, retrieval, EXTERNAL)


def test_configured_refuses_a_source_without_rules(root):
    store, retrieval = stored(root, "connector")
    bare = OriginalStore(store.directory, scope=store.scope, rules=NONE)
    assert permitted(bare, retrieval, READ)  # only the stored restrictions apply
    with pytest.raises(StoreError, match="no trusted restrictions configured for provider 'dip'"):
        bare.check(retrieval, READ, authority=AUTHORITY, configured=True)
    store.check(retrieval, READ, authority=AUTHORITY, configured=True)


def test_a_store_needs_rules(root):
    with pytest.raises(TypeError):
        OriginalStore(root, scope="public")
    _, retrieval = stored(root, "connector")
    with pytest.raises(StoreError) as error:
        OriginalStore(root, scope="public", rules=CREATE_ONLY).read(retrieval.retrieval_id, authority=AUTHORITY)
    assert error.value.code == "no_rules"


# -- Weitergabe: may an original be passed on in full? ----------------------------------------------------------

def copy(ctx, provider, url, metadata=None, content=b"%PDF-1.4 dieselbe Datei"):
    record = OriginalRecord(content, provider, "document", url, url, url, "2026-11-24T10:00:00+00:00",
                            "application/pdf", 200, metadata or {})
    return ctx.originals().put(record, restrictions=public_restrictions(), authority=AUTHORITY).retrieval


@pytest.mark.parametrize("provider, url, metadata, full, barred", [
    ("dip", "https://dip.bundestag.de/x.pdf", {}, True, False),                                # official source
    ("dip", "https://dip.bundestag.de/x.pdf", {"full_text_disclosure": False}, False, True),   # marked copy
    ("lobbyregister", "https://www.lobbyregister.bundestag.de/x.pdf", {}, False, False),       # excerpts
    ("bundestag-anhoerung", HEARING, {}, False, True),                                         # the source's terms
    (LOCAL_FILE, HEARING, {"public_url": HEARING}, False, True),                               # same, by hand
    (LOCAL_FILE, EU, {"public_url": EU}, False, False),
])
def test_disclosure_of_one_copy(root, provider, url, metadata, full, barred):
    ctx = ScopeContext.workspace(root, "alpha", rules=RULES)
    retrieval = copy(ctx, provider, url, metadata)
    decided = ctx.disclosure(retrieval.sha256, authority=AUTHORITY)
    assert (decided.full, decided.barred) == (full, barred) and decided.reason


def test_a_ban_on_any_copy_holds_for_all_copies_a_context_can_read(root):
    public = ScopeContext.public(root, rules=RULES, public_providers=PUBLIC_PROVIDERS)
    workspace = ScopeContext.workspace(root, "alpha", rules=RULES)
    official = copy(public, "dip", "https://dip.bundestag.de/x.pdf")
    copy(workspace, LOCAL_FILE, HEARING, {"public_url": HEARING})          # the same bytes, banned
    assert public.disclosure(official.sha256, authority=AUTHORITY).full  # the public area sees one copy
    seen = workspace.disclosure(official.sha256, authority=AUTHORITY)     # the workspace reads both
    assert seen.barred and not seen.full and "bundestag.de" in seen.reason


def test_disclosure_needs_a_stored_copy(root):
    ctx = ScopeContext.public(root, rules=RULES, public_providers=PUBLIC_PROVIDERS)
    with pytest.raises(StoreError) as error:
        ctx.disclosure("0" * 64, authority=AUTHORITY)
    assert error.value.code == "not_found"


@pytest.mark.parametrize("public_url, source_url, final_url", [
    ("https://example.org/x.pdf", "https://example.org/x.pdf", HEARING),   # redirected to a protected website
    ("https://example.org/x.pdf", HEARING, "https://example.org/x.pdf"),   # requested at a protected website
    (HEARING, "https://example.org/x.pdf", "https://example.org/x.pdf"),   # stated as from a protected website
])
def test_a_full_text_ban_of_any_website_of_a_hand_import_holds(root, public_url, source_url, final_url):
    """A document from a public website reached through several addresses: the full-text ban of any of
    their websites holds, as the rule for external processing does (ADR-067)."""
    ctx = ScopeContext.workspace(root, "alpha", rules=RULES)
    record = OriginalRecord(b"%PDF-1.4 weitergeleitet", LOCAL_FILE, "file", "x.pdf", source_url, final_url,
                            "2026-11-24T10:00:00+00:00", "application/pdf", 200, {"public_url": public_url})
    retrieval = ctx.originals().put(record, restrictions=web_source_restrictions(True), authority=AUTHORITY).retrieval
    decided = ctx.disclosure(retrieval.sha256, authority=AUTHORITY)
    assert decided.barred and not decided.full and "bundestag.de" in decided.reason


def test_an_official_source_on_a_subdomain_of_a_protected_website_stays_official(root):
    """DIP serves from dserver.bundestag.de; the ban of bundestag.de hearing statements is not a ban on it."""
    ctx = ScopeContext.public(root, rules=RULES, public_providers=PUBLIC_PROVIDERS)
    retrieval = copy(ctx, "dip", "https://dserver.bundestag.de/btd/21/001/2100001.pdf")
    assert ctx.disclosure(retrieval.sha256, authority=AUTHORITY).full


def test_disclosure_stays_within_the_partitions_a_context_may_read(root):
    """A ban on a copy in another workspace is not seen (nor read) from here: the SHA-256 lookup keeps
    the access boundaries of the scopes."""
    WorkspaceRegistry(root).create("beta", actor="tester", purpose="open-source-research", protection="standard")
    alpha = ScopeContext.workspace(root, "alpha", rules=RULES)
    beta = ScopeContext.workspace(root, "beta", rules=RULES)
    mine = copy(alpha, LOCAL_FILE, EU, {"public_url": EU})
    copy(beta, LOCAL_FILE, HEARING, {"public_url": HEARING})              # the same bytes, banned, elsewhere
    assert not alpha.disclosure(mine.sha256, authority=AUTHORITY).barred
    assert beta.disclosure(mine.sha256, authority=AUTHORITY).barred


def test_listing_by_sha256_is_exact_and_checked(root):
    ctx = ScopeContext.workspace(root, "alpha", rules=RULES)
    store = ctx.originals()
    one = copy(ctx, LOCAL_FILE, EU, {"public_url": EU})
    copy(ctx, LOCAL_FILE, EU, {"public_url": EU}, content=b"%PDF-1.4 eine andere Datei")
    assert [r.retrieval_id for r in store.list(authority=AUTHORITY, sha256=one.sha256)] == [one.retrieval_id]
    with pytest.raises(StoreError) as error:
        store.list(authority=AUTHORITY, sha256=one.sha256[:16])
    assert error.value.code == "invalid_digest"


# -- Amtliche Werke kept in a workspace (owner decision 25.11.2026) ----------------------------------

def _retrieval(provider, kind, url, stored_external=False):
    from types import SimpleNamespace
    operations = {Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.REFERENCE, Operation.DELETE}
    return SimpleNamespace(provider=provider, record_kind=kind, source_url=url, final_url=url, metadata={},
                           scope="private:" + "0" * 32, restrictions=SourceRestrictions(
                               "open-source-research", frozenset(operations | ({EXTERNAL} if stored_external else set()))))


@pytest.mark.parametrize("provider, kind, url", [
    ("bgbl", "bgbl-regelungstext", "https://www.recht.bund.de/bgbl/1/2026/156/regelungstext.pdf"),
    ("ministry-draft-bill", "draft-bill-pdf", "https://www.bundesfinanzministerium.de/Content/DE/1-Referentenentwurf.pdf"),
    ("ministry-draft-bill", "draft-bill-pdf", "https://www.bmas.de/SharedDocs/Downloads/ref-gesetz.pdf"),
])
def test_published_official_works_may_be_referenced_and_passed_on(provider, kind, url):
    current = RULES.current(_retrieval(provider, kind, url))
    assert Operation.REFERENCE in current.allowed_operations and EXTERNAL not in current.allowed_operations
    disclosure = RULES.disclosure(_retrieval(provider, kind, url))
    assert disclosure.full and "§ 5 Abs." in disclosure.reason
    assert (provider in PUBLIC_PROVIDERS) is (provider == "ministry-draft-bill")  # no connector fetches the Bundesgesetzblatt


@pytest.mark.parametrize("provider, kind, url", [
    ("bgbl", "bgbl-regelungstext", "https://example.org/bgbl.pdf"),                     # another website
    ("bgbl", "bgbl-anlage", "https://www.recht.bund.de/bgbl/1/2026/156/anlage.pdf"),    # another kind
    ("ministry-draft-bill", "draft-bill-attachment", "https://www.bmas.de/anlage.pdf"),  # an attachment
    ("ministry-draft-bill", "draft-bill-pdf", "http://www.bmas.de/ref-gesetz.pdf"),      # not https
    ("ministry-draft-bill", "draft-bill-pdf", "https://intranet.example.de/entwurf.pdf"),  # not a ministry
])
def test_no_blanket_rule_for_other_documents_of_these_providers(provider, kind, url):
    assert RULES.current(_retrieval(provider, kind, url)) is None
    assert not RULES.disclosure(_retrieval(provider, kind, url)).full


def test_an_official_work_rule_neither_grants_nor_removes_external_processing():
    url = "https://www.recht.bund.de/bgbl/1/2026/156/regelungstext.pdf"
    assert EXTERNAL not in RULES.current(_retrieval("bgbl", "bgbl-regelungstext", url)).allowed_operations
    assert EXTERNAL in RULES.current(_retrieval("bgbl", "bgbl-regelungstext", url, stored_external=True)).allowed_operations
