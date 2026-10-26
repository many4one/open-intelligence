"""Shared basic types that stored originals, restrictions and evidence locations rely on."""

import pytest

from open_intelligence.core.foundation import (
    Operation, SourceIdentity, SourceLocation, SourceRestrictions, SourceVersion, digest, is_digest, nonempty,
)

SHA = digest(b"original")
VERSION = SourceVersion(SourceIdentity("https://example.test/original"), SHA, 8)


def test_digest_and_text_helpers():
    assert is_digest(SHA) and not is_digest(SHA.upper()) and not is_digest(SHA[:-1]) and not is_digest(None)
    assert nonempty("x") and not nonempty("  ") and not nonempty(None)


@pytest.mark.parametrize("version,valid", [
    (VERSION, True),
    (SourceVersion(SourceIdentity(""), SHA, 8), False),
    (SourceVersion(SourceIdentity("s"), "not-a-digest", 8), False),
    (SourceVersion(SourceIdentity("s"), SHA, -1), False),
    (SourceVersion(SourceIdentity("s"), SHA, True), False),   # bool is not a length
    (SourceVersion("s", SHA, 8), False),
])
def test_source_version_validity(version, valid):
    assert version.valid() is valid


@pytest.mark.parametrize("start,end,valid", [(0, 8, True), (2, 3, True), (3, 3, False), (5, 4, False),
                                             (-1, 2, False), (0, 9, False), (0.0, 2, False)])
def test_locations_are_half_open_ranges_inside_the_original(start, end, valid):
    assert SourceLocation(VERSION, start, end).valid() is valid


def test_restrictions_bind_purpose_and_operation():
    restrictions = SourceRestrictions("open-source-research", frozenset({Operation.READ, Operation.PROCESS}))
    assert restrictions.permits("open-source-research", Operation.READ)
    assert not restrictions.permits("open-source-research", Operation.EXTERNAL_PROCESS)
    assert not restrictions.permits("other purpose", Operation.READ)


def test_stored_operation_names_stay_readable():
    # Restrictions in existing stores are stored by these names; none may disappear.
    assert {o.value for o in Operation} >= {"read", "process", "propose", "reference", "admit", "consume",
                                             "combine", "persist", "delete", "external-process"}
