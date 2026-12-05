"""K1, ADR-079: the protection decision reads everything itself, binds its permit to one operation and
content, and refuses whatever it cannot establish. Positive cases included: a decision that refuses
everything would pass none of them."""

from dataclasses import replace
from hashlib import sha256
import threading

import pytest

from open_intelligence.acquisition.common import LOCAL_FILE
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data import protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.protection import (Endpoint, Facts, ModelEndpoint, Output, Permit, decide_model_request,
                                               decide_output, originals_subject, redeem)
from open_intelligence.data.scope import LOCAL_RUNTIMES, PROTECTION_LEVELS
from open_intelligence.knowledge.store import KnowledgeStore
from protection_fixtures import (AUTHORITY, PURPOSE, WITH_CONSENT, make_store, original, set_manifest, without,
                                 workspace_id)

TEXT = b"Der Verband fordert einen Kostendeckel von zwoelf Promille. " * 3
FILES = (("seite.html", sha256(b"seite").hexdigest(), 5),)


@pytest.fixture
def root(tmp_path):
    return make_store(tmp_path)


@pytest.fixture(autouse=True)
def no_permit_left():
    yield
    assert protection.outstanding() == 0, "a test left a permit in the register"


def decide(root, workspace, shas, *, way=Output.THIRD_PARTY, authority=AUTHORITY, full_text=(), target="/x/ziel",
           operation="op-1", files=FILES):
    return decide_output(context(root, workspace), authority, originals_subject(shas, full_text=full_text), way,
                         PURPOSE, files=files, target=target, operation=operation)


def refusal(call):
    with pytest.raises(StoreError) as caught:
        call()
    assert caught.value.code in ("protection", "denied"), caught.value
    return str(caught.value)


def use(root, workspace, permit, **changed):
    binding = {"ctx": context(root, workspace), "authority": AUTHORITY, "way": Output.THIRD_PARTY,
               "operation": "op-1", "content_sha256": protection.content_digest(FILES), "target": "/x/ziel"}
    return redeem(permit, **{**binding, **changed})


# -- the level table ----------------------------------------------------------------------------------

def test_one_table_knows_every_level_and_an_unknown_level_allows_nothing():
    assert tuple(protection.LEVELS) == PROTECTION_LEVELS
    for what in (*Output, *Endpoint):
        assert protection.allows("standard", what)
        assert not protection.allows("streng_geheim", what) and not protection.allows(None, what)
    assert protection.allows("keine_externe_ki", Endpoint.LOCAL)
    assert protection.LEVELS["standard"].unverified_local_process
    assert not protection.LEVELS["keine_externe_ki"].unverified_local_process
    assert not protection.allows("keine_externe_ki", Endpoint.TRUSTED)
    assert not protection.allows("keine_externe_ki", Endpoint.EXTERNAL)
    assert protection.strictest(["standard", "keine_externe_ki"]) == "keine_externe_ki"
    assert protection.strictest(["standard", None]) is None and protection.strictest([]) is None
    assert protection.stricter("keine_externe_ki", "standard") and not protection.stricter("standard", "standard")
    assert protection.stricter("streng_geheim", "keine_externe_ki")


# -- outputs: what is allowed -------------------------------------------------------------------------

def test_a_public_source_in_a_workspace_with_a_level_may_go_to_third_parties(root):
    for workspace in ("offen", "streng"):
        r = original(root, workspace, TEXT + workspace.encode())
        permit = decide(root, workspace, [r.sha256])
        assert permit.level == {"offen": "standard", "streng": "keine_externe_ki"}[workspace]
        assert permit.originals == (r.sha256,) and permit.files == FILES and permit.target == "/x/ziel"
        assert use(root, workspace, permit) is permit


def test_an_internal_upload_may_be_an_internal_working_output_but_goes_to_nobody_else(root):
    r = original(root, "offen", TEXT, provider=LOCAL_FILE)
    protection.withdraw(decide(root, "offen", [r.sha256], way=Output.INTERNAL))
    assert "internal upload without a public origin" in refusal(lambda: decide(root, "offen", [r.sha256]))
    public = original(root, "offen", TEXT + b"2", provider=LOCAL_FILE, public_url="https://example.test/a.pdf")
    protection.withdraw(decide(root, "offen", [public.sha256]))


# -- outputs: what is refused -------------------------------------------------------------------------

@pytest.mark.parametrize("way", list(Output))
@pytest.mark.parametrize("workspace", ["ohne", "unbekannt"])
def test_without_a_known_level_nothing_leaves(root, workspace, way):
    r = original(root, workspace, TEXT)
    assert "protection level is not set or unknown" in refusal(lambda: decide(root, workspace, [r.sha256], way=way))


def test_a_level_that_became_unreadable_refuses(root):
    r = original(root, "offen", TEXT)
    set_manifest(root, workspace_id(root, "offen"), protection=None)
    assert "not set or unknown" in refusal(lambda: decide(root, "offen", [r.sha256]))


@pytest.mark.parametrize("way", list(Output))
def test_a_blocked_original_refuses(root, way):
    r = original(root, "offen", TEXT)
    knowledge = KnowledgeStore(context(root, "offen"), AUTHORITY)
    version = knowledge.prepare_text(r.sha256, actor="tester")
    knowledge.block("text_version", version["id"], reason="source_withdrawn", actor="tester")
    assert "is blocked here" in refusal(lambda: decide(root, "offen", [r.sha256], way=way))


@pytest.mark.parametrize("way", list(Output))
def test_a_deleted_or_unknown_original_refuses(root, way):
    r = original(root, "offen", TEXT)
    context(root, "offen").originals().delete(r.retrieval_id, authority=AUTHORITY)
    assert "no longer stored" in refusal(lambda: decide(root, "offen", [r.sha256], way=way))
    assert "no longer stored" in refusal(lambda: decide(root, "offen", ["0" * 64], way=way))


def test_one_forbidding_copy_beside_a_permitting_one_refuses(root):
    """Every stored copy of the bytes decides, in the workspace and in the public area it reads."""
    permitting = original(root, "offen", TEXT, name="a.txt")
    protection.withdraw(decide(root, "offen", [permitting.sha256]))
    original(root, "offen", TEXT, name="b.txt", restrictions=without(Operation.REFERENCE),
             retrieved_at="2026-10-27T10:00:00+00:00")
    assert "may not be used for this" in refusal(lambda: decide(root, "offen", [permitting.sha256]))
    # the internal working output needs reading only, so the copy that forbids referencing does not stop it
    protection.withdraw(decide(root, "offen", [permitting.sha256], way=Output.INTERNAL))


def test_a_forbidding_copy_in_the_public_area_refuses_the_workspace_too(root):
    mine = original(root, "offen", TEXT)
    original(root, None, TEXT, restrictions=without(Operation.REFERENCE))
    assert "may not be used for this" in refusal(lambda: decide(root, "offen", [mine.sha256]))


def test_one_permitted_source_never_covers_another(root):
    good = original(root, "offen", TEXT)
    upload = original(root, "offen", TEXT + b"intern", provider=LOCAL_FILE)
    assert "internal upload" in refusal(lambda: decide(root, "offen", [good.sha256, upload.sha256]))


def test_full_text_needs_a_source_that_may_be_passed_on_in_full(root):
    r = original(root, "offen", TEXT)
    protection.withdraw(decide(root, "offen", [r.sha256]))
    assert "may not be passed on in full" in refusal(lambda: decide(root, "offen", [r.sha256], full_text=[r.sha256]))


def test_the_operator_must_allow_it(root):
    r = original(root, "offen", TEXT)
    reading_only = replace(AUTHORITY, operations=frozenset({Operation.READ}))
    assert "does not permit reference" in refusal(lambda: decide(root, "offen", [r.sha256], authority=reading_only))
    protection.withdraw(decide(root, "offen", [r.sha256], way=Output.INTERNAL, authority=reading_only))


def test_a_synchronized_target_is_refused_for_keine_externe_ki_only(root, tmp_path):
    target = tmp_path / "Library" / "CloudStorage" / "Dropbox" / "ziel"
    strict = original(root, "streng", TEXT)
    assert "synchronized folder" in refusal(lambda: decide(root, "streng", [strict.sha256], target=str(target)))
    protection.withdraw(decide(root, "offen", [original(root, "offen", TEXT).sha256], target=str(target)))


@pytest.mark.parametrize("path, service", [
    ("/Users/a/Library/Mobile Documents/com~apple~CloudDocs/x", "Library/Mobile Documents"),
    ("/Users/a/Library/CloudStorage/OneDrive-Firma/x", "Library/CloudStorage"),
    ("/Users/a/Library/CloudStorage/GoogleDrive-a@b.de/Meine Ablage/x", "Library/CloudStorage"),
    ("/home/a/Dropbox/x", "Dropbox"), ("/home/a/OneDrive - Firma/x", "OneDrive"), ("/home/a/Nextcloud/x", "Nextcloud"),
    ("/home/a/Dokumente/x", None), ("/home/a/Dropboxen/x", None), ("/home/a/exporte/x", None),
])
def test_synchronized_folders_are_known_by_documented_path_patterns(path, service):
    assert protection.synchronized_folder(path) == service


def test_the_resolved_path_decides_whether_a_target_is_synchronized(tmp_path):
    cloud = tmp_path / "Library" / "Mobile Documents" / "Dokumente"
    cloud.mkdir(parents=True)
    (tmp_path / "Documents").symlink_to(cloud)        # as macOS does with "Desktop & Documents" in iCloud
    assert protection.synchronized_folder(tmp_path / "Documents" / "ziel") == "Library/Mobile Documents"


# -- subjects and facts cannot be handed in -----------------------------------------------------------

class Lookalike:
    kind, reference = "originals", "x"

    def facts(self, ctx, authority):
        return Facts(ctx.scope, "x", (), True)


def test_a_self_made_subject_is_refused(root):
    ctx = context(root, "offen")
    for fake in (Lookalike(), type("OriginalsSubject", (protection.OriginalsSubject,), {})):
        if isinstance(fake, type):
            fake = fake.__new__(fake)
        text = refusal(lambda fake=fake: decide_output(ctx, AUTHORITY, fake, Output.THIRD_PARTY, PURPOSE, files=FILES,
                                                       target="/x/ziel", operation="op-1"))
        assert "no subject made by a resolver" in text
    assert "made by its resolver" in refusal(lambda: protection.OriginalsSubject(object(), ("0" * 64,), ()))
    assert "no resolver" in refusal(lambda: protection.resolver_token("open_intelligence.cases.cli"))
    assert "SHA-256" in refusal(lambda: originals_subject(["kein-hash"]))


@pytest.mark.parametrize("facts", [
    lambda ctx, ref, sha: Facts(ctx.scope, ref, (sha,), False),                               # sources not complete
    lambda ctx, ref, sha: Facts("private:" + "0" * 32, ref, (sha,), True),                    # another workspace
    lambda ctx, ref, sha: Facts(ctx.scope, "anders", (sha,), True),                           # another subject
    lambda ctx, ref, sha: Facts(ctx.scope, ref, (sha,), True, levels=(None,)),                # an inherited level unknown
    lambda ctx, ref, sha: Facts(ctx.scope, ref, (sha,), True, levels=("streng_geheim",)),
    lambda ctx, ref, sha: Facts(ctx.scope, ref, (sha,), True, obstacles=("share X was revoked",)),
    lambda ctx, ref, sha: Facts(ctx.scope, ref, (sha,), True, full_text=("1" * 64,)),         # not one of its originals
    lambda ctx, ref, sha: Facts(ctx.scope, ref, ("kein-hash",), True),
    lambda ctx, ref, sha: {"scope": ctx.scope, "originals": (sha,), "complete": True},        # not Facts
    lambda ctx, ref, sha: (_ for _ in ()).throw(RuntimeError("resolver broke")),
])
def test_incomplete_foreign_or_obstructed_facts_refuse(root, monkeypatch, facts):
    r = original(root, "offen", TEXT)
    subject = originals_subject([r.sha256])
    monkeypatch.setattr(protection.OriginalsSubject, "facts", lambda self, ctx, authority: facts(ctx, self.reference, r.sha256))
    refusal(lambda: decide_output(context(root, "offen"), AUTHORITY, subject, Output.THIRD_PARTY, PURPOSE,
                                  files=FILES, target="/x/ziel", operation="op-1"))


def test_an_inherited_stricter_level_applies(root, monkeypatch, tmp_path):
    r = original(root, "offen", TEXT)
    monkeypatch.setattr(protection.OriginalsSubject, "facts", lambda self, ctx, authority: Facts(
        ctx.scope, self.reference, (r.sha256,), True, levels=("keine_externe_ki",)))
    permit = decide(root, "offen", [r.sha256])
    assert permit.level == "keine_externe_ki"
    protection.withdraw(permit)
    synced = tmp_path / "Dropbox" / "ziel"
    assert "synchronized folder" in refusal(lambda: decide(root, "offen", [r.sha256], target=str(synced)))


def test_the_facts_are_asked_at_the_moment_of_the_decision(root, monkeypatch):
    r = original(root, "offen", TEXT)
    subject, asked = originals_subject([r.sha256]), []
    real = protection.OriginalsSubject.facts
    monkeypatch.setattr(protection.OriginalsSubject, "facts", lambda self, ctx, authority: (
        asked.append(1), real(self, ctx, authority))[1])
    for _ in range(2):
        protection.withdraw(decide_output(context(root, "offen"), AUTHORITY, subject, Output.THIRD_PARTY, PURPOSE,
                                          files=FILES, target="/x/ziel", operation="op-1"))
    assert len(asked) == 2      # nothing is kept from one decision to the next


# -- permits ------------------------------------------------------------------------------------------

def test_a_permit_is_used_once(root):
    r = original(root, "offen", TEXT)
    permit = decide(root, "offen", [r.sha256])
    use(root, "offen", permit)
    assert "already used" in refusal(lambda: use(root, "offen", permit))


def test_a_self_made_or_copied_permit_is_refused(root):
    r = original(root, "offen", TEXT)
    permit = decide(root, "offen", [r.sha256])
    copy = replace(permit)                                   # equal in every field, but not the issued object
    assert copy == permit and "no valid permit" in refusal(lambda: use(root, "offen", copy))
    assert protection.outstanding() == 0                     # the attempt consumed the registered permit too
    assert "no valid permit" in refusal(lambda: use(root, "offen", permit))
    forged = Permit("f" * 32, context(root, "offen").scope, AUTHORITY, Output.THIRD_PARTY.value, PURPOSE, "op-1",
                    "originals", "x", None, (r.sha256,), "standard", protection.content_digest(FILES), FILES, "/x/ziel")
    assert "no valid permit" in refusal(lambda: use(root, "offen", forged))
    assert "no valid permit" in refusal(lambda: use(root, "offen", {"uid": "x"}))


@pytest.mark.parametrize("name, changed", [
    ("workspace", lambda root: {"ctx": context(root, "streng")}),
    ("authority", lambda root: {"authority": WITH_CONSENT}),
    ("authority", lambda root: {"authority": replace(AUTHORITY)}),          # equal in every field, made anew
    ("way", lambda root: {"way": Output.INTERNAL}),
    ("operation", lambda root: {"operation": "op-2"}),
    ("content", lambda root: {"content_sha256": protection.content_digest((("seite.html", "0" * 64, 5),))}),
    ("content", lambda root: {"content_sha256": protection.content_digest(FILES + (("mehr.html", "1" * 64, 1),))}),
    ("target", lambda root: {"target": "/x/anderes-ziel"}),
    ("target", lambda root: {"target": None}),
    ("endpoint", lambda root: {"endpoint": ModelEndpoint("https://api.example.test/v1")}),
])
def test_a_permit_holds_for_nothing_but_what_it_names(root, name, changed):
    r = original(root, "offen", TEXT)
    permit = decide(root, "offen", [r.sha256])
    assert f"issued for another {name}" in refusal(lambda: use(root, "offen", permit, **changed(root)))
    assert "no valid permit" in refusal(lambda: use(root, "offen", permit))     # and it is gone


def test_of_many_uses_of_one_permit_at_the_same_time_one_succeeds(root):
    r = original(root, "offen", TEXT)
    for _ in range(20):
        permit, results, start = decide(root, "offen", [r.sha256]), [], threading.Barrier(8)

        def attempt(permit=permit, results=results, start=start):
            start.wait()
            try:
                use(root, "offen", permit)
                results.append("used")
            except StoreError:
                results.append("refused")
        threads = [threading.Thread(target=attempt) for _ in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        assert sorted(results) == ["refused"] * 7 + ["used"]


def test_the_register_does_not_grow(root, monkeypatch):
    r = original(root, "offen", TEXT)
    refusal(lambda: decide(root, "ohne", [r.sha256]))                  # a refusal registers nothing
    assert protection.outstanding() == 0
    permits = [decide(root, "offen", [r.sha256], operation=f"op-{n}") for n in range(50)]
    assert protection.outstanding() == 50
    protection.withdraw(permits[0])
    protection.withdraw(permits[0])                                    # twice does no harm
    protection.withdraw(None)                                          # nor does nothing at all
    protection.withdraw(replace(permits[1]))                           # a copy withdraws nothing
    assert protection.outstanding() == 49
    monkeypatch.setattr(protection, "PERMIT_SECONDS", -1)              # every permit is too old now
    last = decide(root, "offen", [r.sha256], operation="op-last")      # issuing drops the old ones
    assert protection.outstanding() == 1
    assert "too old" in refusal(lambda: use(root, "offen", last, operation="op-last"))
    assert protection.outstanding() == 0


def test_a_permit_cannot_be_changed_and_its_record_holds_no_authority(root):
    r = original(root, "offen", TEXT)
    permit = decide(root, "offen", [r.sha256])
    with pytest.raises(AttributeError):
        permit.target = "/x/anderes-ziel"
    record = permit.record()
    assert record["level"] == "standard" and record["originals"] == [r.sha256] and "authority" not in record
    assert "tester" not in str(record)
    protection.withdraw(permit)


# -- model requests -----------------------------------------------------------------------------------

BODY = sha256(b'{"messages": []}').hexdigest()
REMOTE = ModelEndpoint("https://api.example.test/v1", ("203.0.113.7",))
RENTED = ModelEndpoint("https://gpu.example.test/v1", ("198.51.100.4",))
LOCAL = ModelEndpoint("http://127.0.0.1:11434/v1", ("127.0.0.1",))
ENV = {"OI_TRUSTED_MODEL_ENDPOINTS": "https://gpu.example.test/v1"}
RUNTIME = {"runtime": "llama.cpp", "model": "modell-q4", "model_sha256": "a" * 64, "base_url": "http://127.0.0.1:11434",
           "registered_by": "tester", "registered_at": "2026-11-29T10:00:00+00:00"}


CHECKED = (("connected address", "passed", "127.0.0.1:11434"), ("process at the port", "passed", "llama-server, pid 4711"),
           ("model identity", "passed", "a" * 64))


def ask(root, workspace, shas, endpoint, *, authority=AUTHORITY, env=ENV, checks=CHECKED, body=BODY, operation="1" * 32):
    return decide_model_request(context(root, workspace), authority, originals_subject(shas), endpoint, body,
                                operation=operation, checks=checks, env=env)


def register_local(root, workspace, runtime=RUNTIME):
    set_manifest(root, workspace_id(root, workspace), **{LOCAL_RUNTIMES: [runtime]})


def test_the_class_of_an_endpoint_is_derived_never_stated(root):
    ctx = context(root, "streng")
    assert protection.endpoint_class(ctx, REMOTE, env=ENV)[0] is Endpoint.EXTERNAL
    assert protection.endpoint_class(ctx, RENTED, env=ENV)[0] is Endpoint.TRUSTED
    assert protection.endpoint_class(ctx, LOCAL, env=ENV)[0] is Endpoint.EXTERNAL          # not registered
    register_local(root, "streng")
    kind, registration = protection.endpoint_class(ctx, LOCAL, env=ENV)
    assert kind is Endpoint.LOCAL and registration["model"] == "modell-q4"
    # a name that resolves to a loopback address is not local; nor is a literal one that also resolves elsewhere
    by_name = ModelEndpoint("http://localhost:11434/v1", ("127.0.0.1",))
    assert protection.endpoint_class(ctx, by_name, env=ENV)[0] is Endpoint.EXTERNAL
    mixed = ModelEndpoint("http://127.0.0.1:11434/v1", ("127.0.0.1", "203.0.113.7"))
    assert protection.endpoint_class(ctx, mixed, env=ENV)[0] is Endpoint.EXTERNAL
    other_port = ModelEndpoint("http://127.0.0.1:8080/v1", ("127.0.0.1",))
    assert protection.endpoint_class(ctx, other_port, env=ENV)[0] is Endpoint.EXTERNAL
    # listing a loopback or a remote endpoint as trusted never makes it local
    listed = {"OI_TRUSTED_MODEL_ENDPOINTS": "http://127.0.0.1:8080,https://gpu.example.test"}
    assert protection.endpoint_class(ctx, other_port, env=listed)[0] is Endpoint.TRUSTED
    # a registration in one workspace is none in another, and none in the public area
    assert protection.endpoint_class(context(root, "offen"), LOCAL, env=ENV)[0] is Endpoint.EXTERNAL
    assert protection.endpoint_class(context(root, None), LOCAL, env=ENV)[0] is Endpoint.EXTERNAL
    assert "http(s) URL" in refusal(lambda: protection.endpoint_class(ctx, ModelEndpoint("ftp://x/"), env=ENV))
    assert "the adapter established" in refusal(lambda: protection.endpoint_class(ctx, "https://api.example.test", env=ENV))


def test_an_external_endpoint_needs_consent_for_the_run_and_the_permission_of_every_original(root):
    r = original(root, "offen", TEXT)
    assert "does not permit external-process" in refusal(lambda: ask(root, "offen", [r.sha256], REMOTE))
    permit = ask(root, "offen", [r.sha256], REMOTE, authority=WITH_CONSENT)
    assert permit.endpoint_class == "external" and permit.content_sha256 == BODY and permit.endpoint == REMOTE
    protection.withdraw(permit)
    internal = original(root, "offen", TEXT + b"x", provider=LOCAL_FILE)     # an upload without the opt-in
    refusal(lambda: ask(root, "offen", [r.sha256, internal.sha256], REMOTE, authority=WITH_CONSENT))


def test_a_trusted_endpoint_needs_no_consent_but_the_permission_of_every_original(root):
    r = original(root, "offen", TEXT)
    permit = ask(root, "offen", [r.sha256], RENTED)                          # no EXTERNAL_PROCESS in the authority
    assert permit.endpoint_class == "administratively trusted"
    protection.withdraw(permit)
    original(root, "offen", TEXT, name="b.txt", restrictions=without(Operation.EXTERNAL_PROCESS),
             retrieved_at="2026-10-27T10:00:00+00:00")                       # a second copy that forbids it
    assert "may not be used for this" in refusal(lambda: ask(root, "offen", [r.sha256], RENTED))


@pytest.mark.parametrize("endpoint, authority", [(REMOTE, WITH_CONSENT), (RENTED, AUTHORITY), (RENTED, WITH_CONSENT),
                                                 (LOCAL, WITH_CONSENT)])
def test_keine_externe_ki_refuses_every_endpoint_that_is_not_local(root, endpoint, authority):
    r = original(root, "streng", TEXT)
    assert "excludes" in refusal(lambda: ask(root, "streng", [r.sha256], endpoint, authority=authority))


@pytest.mark.parametrize("workspace", ["ohne", "unbekannt"])
@pytest.mark.parametrize("endpoint", [REMOTE, RENTED, LOCAL])
def test_without_a_known_level_no_model_is_asked(root, workspace, endpoint):
    r = original(root, workspace, TEXT)
    register_local(root, workspace)
    if workspace == "unbekannt":
        set_manifest(root, workspace_id(root, workspace), protection="streng_geheim")
    assert "not set or unknown" in refusal(lambda: ask(root, workspace, [r.sha256], endpoint, authority=WITH_CONSENT))


def test_a_registered_local_runtime_may_be_asked_also_under_keine_externe_ki(root):
    r = original(root, "streng", TEXT, provider=LOCAL_FILE)                  # even an internal upload
    register_local(root, "streng")
    permit = ask(root, "streng", [r.sha256], LOCAL)
    assert permit.endpoint_class == "local" and permit.level == "keine_externe_ki"
    assert permit.local_verification == "verified"
    record = permit.record()["endpoint"]
    assert record["local_verification"] == "verified"
    assert any(c[0] == "registration" and c[1] == "registered" for c in record["checks"])   # kept apart from the checks
    protection.withdraw(permit)


def test_the_class_local_alone_is_no_verification_every_check_must_be_handed_in(root):
    """Being registered and addressed to this machine makes an endpoint local. It does not show that the
    registered runtime answers there. An adapter that hands in no checks, or not all of them, cannot ask."""
    r = original(root, "streng", TEXT)
    register_local(root, "streng")
    assert protection.endpoint_class(context(root, "streng"), LOCAL, env=ENV)[0] is Endpoint.LOCAL
    for checks in ((), CHECKED[:1], CHECKED[:2], CHECKED[1:], CHECKED + CHECKED[:1],
                   CHECKED[:2] + (("something else", "passed", ""),)):
        assert "only after these checks" in refusal(lambda checks=checks: ask(root, "streng", [r.sha256], LOCAL, checks=checks))
    assert "(name, result, detail)" in refusal(lambda: ask(root, "streng", [r.sha256], LOCAL, checks=("passed",)))


def test_a_check_that_could_not_be_made_is_never_a_pass(root):
    """Under ``standard`` a process check that could not be made is allowed, and the permit says so."""
    r = original(root, "offen", TEXT)
    register_local(root, "offen")
    not_made = (CHECKED[0], ("process at the port", "not checked", "lsof is not installed"),
                ("model identity", "not checked", "the runtime reports no checksum"))
    permit = ask(root, "offen", [r.sha256], LOCAL, checks=not_made)
    assert permit.local_verification == "not verified: process at the port, model identity"
    record = permit.record()["endpoint"]
    assert record["local_verification"].startswith("not verified")
    assert ["process at the port", "not checked", "lsof is not installed"] in [list(c) for c in record["checks"]]
    assert not any(c[0] == "process at the port" and c[1] == "passed" for c in record["checks"])
    protection.withdraw(permit)
    without_reason = (CHECKED[0], ("process at the port", "not checked", " "), CHECKED[2])
    assert "names the reason" in refusal(lambda: ask(root, "offen", [r.sha256], LOCAL, checks=without_reason))
    # where the socket is connected can always be established: without that, nothing is asked
    unconnected = (("connected address", "not checked", "no socket yet"), CHECKED[1], CHECKED[2])
    assert "have passed" in refusal(lambda: ask(root, "offen", [r.sha256], LOCAL, checks=unconnected))


def test_keine_externe_ki_asks_a_local_model_only_when_the_process_was_checked(root):
    """The stricter level refuses when the process at the port could not be checked, whatever the reason."""
    r = original(root, "streng", TEXT)
    register_local(root, "streng")
    for reason in ("lsof is not installed", "permission denied reading the process list", "the check timed out"):
        unchecked = (CHECKED[0], ("process at the port", "not checked", reason), CHECKED[2])
        text = refusal(lambda unchecked=unchecked: ask(root, "streng", [r.sha256], LOCAL, checks=unchecked))
        assert "only when the process at its port was checked" in text and reason in text
    # the model's checksum is another question: missing, it does not refuse, and it is not called verified
    no_checksum = (CHECKED[0], CHECKED[1], ("model identity", "not checked", "the runtime reports no checksum"))
    permit = ask(root, "streng", [r.sha256], LOCAL, checks=no_checksum)
    assert permit.local_verification == "not verified: model identity"
    protection.withdraw(permit)
    # a model that contradicts the registration refuses at every level
    for workspace in ("streng", "offen"):
        register_local(root, workspace)
        other = original(root, workspace, TEXT + workspace.encode())
        wrong = (CHECKED[0], CHECKED[1], ("model identity", "failed", "the runtime reports another checksum"))
        assert "is not what answers there" in refusal(
            lambda workspace=workspace, other=other: ask(root, workspace, [other.sha256], LOCAL, checks=wrong))


def test_an_inherited_stricter_level_also_demands_the_process_check(root, monkeypatch):
    r = original(root, "offen", TEXT)
    register_local(root, "offen")
    monkeypatch.setattr(protection.OriginalsSubject, "facts", lambda self, ctx, authority: Facts(
        ctx.scope, self.reference, (r.sha256,), True, levels=("keine_externe_ki",)))
    unchecked = (CHECKED[0], ("process at the port", "not checked", "lsof is not installed"), CHECKED[2])
    assert "only when the process" in refusal(lambda: ask(root, "offen", [r.sha256], LOCAL, checks=unchecked))


def test_a_failed_check_of_a_local_runtime_refuses_and_an_unknown_result_is_no_pass(root):
    r = original(root, "streng", TEXT)
    register_local(root, "streng")
    for failing in range(3):
        checks = tuple((name, "failed", "another program listens there") if n == failing else (name, result, detail)
                       for n, (name, result, detail) in enumerate(CHECKED))
        assert "is not what answers there" in refusal(lambda checks=checks: ask(root, "streng", [r.sha256], LOCAL, checks=checks))
    for word in ("ok", "PASSED", "", "true"):
        checks = (CHECKED[0], ("process at the port", word, ""), CHECKED[2])
        assert "passed, failed or not checked" in refusal(
            lambda checks=checks: ask(root, "streng", [r.sha256], LOCAL, checks=checks))


def test_checks_do_not_make_a_remote_endpoint_local(root):
    r = original(root, "streng", TEXT)
    for endpoint in (REMOTE, RENTED):
        assert "excludes" in refusal(lambda endpoint=endpoint: ask(root, "streng", [r.sha256], endpoint,
                                                                   authority=WITH_CONSENT, checks=CHECKED))


def test_a_blocked_or_deleted_original_stops_a_model_request_at_every_class(root):
    register_local(root, "offen")
    r = original(root, "offen", TEXT)
    knowledge = KnowledgeStore(context(root, "offen"), AUTHORITY)
    knowledge.block("text_version", knowledge.prepare_text(r.sha256, actor="tester")["id"], reason="source_withdrawn", actor="tester")
    for endpoint in (REMOTE, RENTED, LOCAL):
        assert "is blocked here" in refusal(lambda endpoint=endpoint: ask(root, "offen", [r.sha256], endpoint,
                                                                      authority=WITH_CONSENT))
        assert "no longer stored" in refusal(lambda endpoint=endpoint: ask(root, "offen", ["0" * 64], endpoint,
                                                                       authority=WITH_CONSENT))


def test_a_model_permit_names_one_body_one_endpoint_and_one_request(root):
    r = original(root, "offen", TEXT)
    binding = {"ctx": context(root, "offen"), "authority": WITH_CONSENT, "way": "model request (external)",
               "operation": "1" * 32, "content_sha256": BODY, "endpoint": REMOTE}
    for changed in ({"content_sha256": sha256(b"another body").hexdigest()}, {"endpoint": RENTED},
                    {"endpoint": ModelEndpoint("https://api.example.test/v1", ("203.0.113.99",))},   # resolves elsewhere now
                    {"operation": "2" * 32}):
        permit = ask(root, "offen", [r.sha256], REMOTE, authority=WITH_CONSENT)
        assert "issued for another" in refusal(lambda permit=permit, changed=changed: redeem(permit, **{**binding, **changed}))
    permit = ask(root, "offen", [r.sha256], REMOTE, authority=WITH_CONSENT)
    redeem(permit, **binding)
    assert "already used" in refusal(lambda: redeem(permit, **binding))      # a retry needs a decision of its own


def test_a_level_made_stricter_between_two_requests_stops_the_next_one(root):
    r = original(root, "offen", TEXT)
    protection.withdraw(ask(root, "offen", [r.sha256], RENTED))
    set_manifest(root, workspace_id(root, "offen"), protection="keine_externe_ki")
    assert "excludes" in refusal(lambda: ask(root, "offen", [r.sha256], RENTED, operation="2" * 32))
