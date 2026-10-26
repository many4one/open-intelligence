"""Bounded safe XML processing (``data.xml_safe``), used by the SEC Schedule 13D importer
and the case-law connector. Ported from the removed LEI demonstration-profile tests."""

from dataclasses import replace
import socket

from lxml import etree
import pytest

from open_intelligence.data import xml_safe as xml

DOC = ('<?xml version="1.0" encoding="UTF-8"?>\n<root xmlns="urn:test"><a>first</a>'
       '<b note="x">Zoë &amp; partners</b><c/></root>').encode()


def locate(data, limits=xml.XMLLimits()):
    return xml._locations(data, limits, lambda: None)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(socket, "socket", lambda *a, **k: pytest.fail("XML processing opened a network socket"))


def test_locations_are_exact_original_byte_ranges():
    locations, elements, _, _ = locate(DOC)
    assert elements == 4
    spans = {loc.path[-1][0].split("}")[-1]: DOC[loc.start:loc.end] for loc in locations}
    assert spans["a"] == b"<a>first</a>"
    assert spans["b"] == '<b note="x">Zoë &amp; partners</b>'.encode()
    assert spans["c"] == b"<c/>"
    assert spans["root"].startswith(b"<root") and spans["root"].endswith(b"</root>")


@pytest.mark.parametrize("payload", [
    b'<!DOCTYPE x [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>',
    b'<!DOCTYPE x SYSTEM "https://example.invalid/private.dtd">',
    b'<!DOCTYPE x [<!ENTITY a "expanded"><!ENTITY b "&a;&a;&a;">]>',
    b'<!doctype x>',
])
def test_dtd_and_entity_declarations_are_refused_before_parsing(payload):
    data = DOC.replace(b"?>\n", b"?>\n" + payload, 1)
    with pytest.raises(xml.XMLFailure) as error:
        locate(data)
    assert error.value.code == "dtd_or_entity_forbidden"


def test_xinclude_is_refused():
    data = DOC.replace(b"<c/>", b'<xi:include xmlns:xi="http://www.w3.org/2001/XInclude" href="file:///etc/passwd"/>')
    with pytest.raises(xml.XMLFailure) as error:
        locate(data)
    assert error.value.code == "xinclude_forbidden"


def test_safe_parser_never_resolves_entities_or_schema_locations():
    # Even if the declaration scan were bypassed, the parser itself loads no DTD and resolves nothing.
    data = (b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]>'
            b'<r xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            b'xsi:schemaLocation="urn:x https://example.invalid/schema.xsd">&x;</r>')
    tree = etree.fromstring(data, xml._safe_parser())
    assert "root:" not in etree.tostring(tree).decode()


@pytest.mark.parametrize("change,code", [
    (lambda d: d.replace(b'encoding="UTF-8"', b'encoding="ISO-8859-1"'), "unsupported_encoding"),
    (lambda d: d.replace(b'version="1.0"', b'version="1.1"'), "unsupported_xml_version"),
    (lambda d: d.replace("Zoë".encode(), b"Zo\xe9"), "unsupported_encoding"),
    (lambda d: d.replace(b"</root>", b""), "malformed_xml"),
])
def test_unsupported_or_malformed_input_is_refused(change, code):
    with pytest.raises(xml.XMLFailure) as error:
        locate(change(DOC))
    assert error.value.code == code


@pytest.mark.parametrize("limits,data,code", [
    (replace(xml.XMLLimits(), depth=3), DOC.replace(b"<c/>", b"<x><y><z/></y></x>"), "nesting_limit"),
    (replace(xml.XMLLimits(), elements=3), DOC, "element_limit"),
    (replace(xml.XMLLimits(), expanded_bytes=10), DOC, "expanded_content_limit"),
    (replace(xml.XMLLimits(), mapping_bytes=200), DOC, "location_mapping_limit"),
])
def test_resource_limits_are_enforced(limits, data, code):
    with pytest.raises(xml.XMLFailure) as error:
        locate(data, limits)
    assert error.value.code == code


def test_processing_time_limit_and_cancellation_checkpoint():
    with pytest.raises(xml.XMLFailure) as error:
        xml._locations(DOC, replace(xml.XMLLimits(), seconds=0), lambda: None)
    assert error.value.code == "processing_time_limit"

    class Cancelled(Exception):
        pass

    def cancel():
        raise Cancelled()
    with pytest.raises(Cancelled):
        xml._locations(DOC, xml.XMLLimits(), cancel)


def test_failures_carry_only_static_codes():
    with pytest.raises(xml.XMLFailure) as error:
        locate(DOC.replace(b"</root>", b"<secret-diagnostic"))
    assert error.value.code == "malformed_xml" and "secret" not in str(error.value.code)
