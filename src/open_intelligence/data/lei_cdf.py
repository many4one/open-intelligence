"""Bounded LEI-CDF 3.1 processing; no acquisition network or general XML API.

Original bytes and namespace-aware byte mappings precede extraction. Full XSD
validation precedes record usability. This module cannot admit Claims.
"""

from dataclasses import dataclass
from pathlib import Path
import json
import re
import platform
import time
from xml.parsers import expat

from lxml import etree

from open_intelligence.core.foundation import (
    ExecutionContext, Operation, SourceLocation, SourceVersion, TestAuthorization,
    digest, local_component,
)
from open_intelligence.data.local_sources import SourceRequest

COMPONENT = local_component("lei-cdf-3.1-xml-processor", __file__)
NS = "http://www.gleif.org/data/schema/leidata/2016"
XML_NS = "http://www.w3.org/XML/1998/namespace"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
ASSETS = Path(__file__).resolve().parents[1] / "lei_assets"
SCHEMA_HASH = "eb2c187fe8f6fc1a45acde4dc03a9ec3467cb08bdfb573af2c6c7796356eedd2"
DEPENDENCY_HASH = "61960fb3131e38022caad5360e2f33a3382578ab3c80cd58bd74320ede61b20c"
ORIGINAL_HASH = "1674348de1c5641cfa621c336fa6c3411aec946309f753245371ce2d4ccee528"
ARCHIVE_HASH = "d16cdb555b2476a76d3b36a165394b0e8de1f5bbc5b7a73f5534aca879a243b3"
SCHEMA_URL = "http://www.w3.org/2001/xml.xsd"
LIMITATIONS = (
    "official 2021 testing examples; not a current authoritative entity snapshot",
    "whole-document XSD validation is structural, not complete GLEIF business-rule compliance",
    "only LEI checksum and header record count are additional business checks",
    "semantic support unassessed; human review and acceptance not performed",
    "one GLEIF publication does not establish independent corroboration",
    "unselected and unsupported fields are not negative factual assertions",
    "local permitted inspection only; source content grants no processing or disclosure rights",
)


@dataclass(frozen=True)
class XMLLimits:
    input_bytes: int = 64 * 1024
    records: int = 20
    depth: int = 32
    elements: int = 10000
    expanded_bytes: int = 64 * 1024
    mapping_bytes: int = 256 * 1024
    seconds: float = 10
    proposal_bytes: int = 64 * 1024

    def valid(self):
        return (all(type(v) is int and 0 < v <= m for v, m in (
            (self.input_bytes, 65536), (self.records, 20), (self.depth, 32),
            (self.elements, 10000), (self.expanded_bytes, 65536),
            (self.mapping_bytes, 262144),
            (self.proposal_bytes, 65536)))
            and type(self.seconds) in (int, float) and 0 < self.seconds <= 10)


def configuration(limits=XMLLimits()):
    return (("format", "LEI-CDF 3.1"), ("schema_sha256", SCHEMA_HASH),
            ("xml_namespace_schema_sha256", DEPENDENCY_HASH),
            ("lxml", etree.LXML_VERSION.__str__()), ("libxml", etree.LIBXML_VERSION.__str__()),
            ("expat", expat.EXPAT_VERSION), ("python", platform.python_version()),
            *((name, str(getattr(limits, name))) for name in limits.__dataclass_fields__),
            ("external_resolution", "pinned-in-memory-import-only"),
            ("location_mapping", "namespace-aware-expat-original-byte-ranges/v1"))


class XMLFailure(Exception):
    """Only static safe codes cross the processing boundary."""
    def __init__(self, code):
        self.code = code


def _authority(request, context, authorization, operations):
    return (isinstance(authorization, TestAuthorization) and context.valid()
            and all(authorization.permits(context, op, request.expected_version)
                    and request.restrictions.permits(context.purpose, op) for op in operations))


@dataclass(frozen=True)
class Capture:
    request: SourceRequest
    original: bytes
    resolved_path: str
    context: ExecutionContext
    authorization: TestAuthorization


def capture(request, *, root, context, authorization, limits, reader, checkpoint):
    if not limits.valid() or context.component != COMPONENT or context.configuration != configuration(limits):
        raise XMLFailure("invalid_processing_bindings")
    if not _authority(request, context, authorization, (Operation.READ, Operation.PROCESS)):
        raise XMLFailure("acquisition_authorization_denied")
    path = request.path
    if (path != root / "GoldenCopy_lei.xml" or path.is_symlink()
            or not path.resolve().is_relative_to(root.resolve())):
        raise XMLFailure("source_path_not_permitted")
    checkpoint()
    try:
        data = reader(path, limits.input_bytes + 1)
    except FileNotFoundError:
        raise XMLFailure("missing_source") from None
    except PermissionError:
        raise XMLFailure("inaccessible_source") from None
    except OSError:
        raise XMLFailure("source_io_unavailable") from None
    checkpoint()
    if not isinstance(data, bytes):
        raise XMLFailure("unsupported_source_representation")
    if len(data) > limits.input_bytes:
        raise XMLFailure("input_byte_limit")
    expected = request.expected_version
    if digest(data) != expected.sha256 or len(data) != expected.byte_length:
        raise XMLFailure("source_version_mismatch")
    return Capture(request, data, str(path.resolve()), context, authorization)


def pinned_assets():
    """No supplied paths or schemaLocation can select schema bytes."""
    try:
        contents = []
        for name, maximum in (("lei-cdf-3.1.xsd", 106183), ("xml.xsd", 8836)):
            path = ASSETS / name
            if path.is_symlink() or not path.is_file():
                raise XMLFailure("pinned_schema_unavailable")
            with path.open("rb") as stream:
                contents.append(stream.read(maximum + 1))
        schema, dependency = contents
    except OSError:
        raise XMLFailure("pinned_schema_unavailable") from None
    if digest(schema) != SCHEMA_HASH or digest(dependency) != DEPENDENCY_HASH:
        raise XMLFailure("pinned_schema_version_mismatch")
    return schema, dependency


class _PinnedImport(etree.Resolver):
    def __init__(self, dependency):
        self.dependency = dependency

    def resolve(self, url, public_id, context):
        if url != SCHEMA_URL:
            raise XMLFailure("unapproved_schema_resource")
        return self.resolve_string(self.dependency, context)


def _safe_parser():
    return etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True,
                           huge_tree=False, attribute_defaults=False, collect_ids=False)


@dataclass(frozen=True)
class NodeLocation:
    path: tuple[tuple[str, int], ...]
    start: int
    end: int


def xpath(path):
    def name(n):
        return "lei:" + n[len(NS) + 2:] if n.startswith("{" + NS + "}") else n
    return "/" + "/".join(f"{name(n)}[{i}]" for n, i in path)


def _tag_end(data, start):
    quote = None
    for i in range(start, len(data)):
        b = data[i]
        if quote is not None:
            if b == quote:
                quote = None
        elif b in (34, 39):
            quote = b
        elif b == 62:
            return i + 1
    raise XMLFailure("malformed_xml")


def _locations(data, limits, checkpoint):
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        raise XMLFailure("unsupported_encoding") from None
    decl = re.match(br"(?:\xef\xbb\xbf)?<\?xml\s+([^?]*)\?>", data)
    encoding = re.search(br"encoding\s*=\s*['\"]([^'\"]+)", decl[1], re.I) if decl else None
    version = re.search(br"version\s*=\s*['\"]([^'\"]+)", decl[1]) if decl else None
    if version and version[1] != b"1.0":
        raise XMLFailure("unsupported_xml_version")
    if encoding and encoding[1].lower() != b"utf-8":
        raise XMLFailure("unsupported_encoding")
    upper_data = data.upper()
    if b"<!DOCTYPE" in upper_data or b"<!ENTITY" in upper_data:
        raise XMLFailure("dtd_or_entity_forbidden")
    parser = expat.ParserCreate(namespace_separator="}")
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    stack, locations = [], []
    elements = expanded = records = mapping_bytes = 0
    start_time = time.monotonic()

    def check():
        checkpoint()
        if time.monotonic() - start_time >= limits.seconds:
            raise XMLFailure("processing_time_limit")

    def qname(n):
        return "{" + n if "}" in n else n

    def start(n, attrs):
        nonlocal elements, records, expanded, mapping_bytes
        check()
        n = qname(n)
        elements += 1
        expanded += sum(len(v.encode("utf-8")) for v in attrs.values())
        if expanded > limits.expanded_bytes:
            raise XMLFailure("expanded_content_limit")
        if len(stack) >= limits.depth:
            raise XMLFailure("nesting_limit")
        if elements > limits.elements:
            raise XMLFailure("element_limit")
        if n.startswith("{http://www.w3.org/2001/XInclude}"):
            raise XMLFailure("xinclude_forbidden")
        if n == "{" + NS + "}LEIRecord":
            records += 1
            if records > limits.records:
                raise XMLFailure("record_limit")
        siblings = stack[-1][3] if stack else {}
        siblings[n] = siblings.get(n, 0) + 1
        # Bound repeated namespace-expanded paths before allocating the mapping.
        # This overestimates canonical JSON, including escaped names and indices.
        path_cost = (stack[-1][4] if stack else 0) + len(json.dumps(n, ensure_ascii=True)) + 24
        mapping_bytes += 64 + path_cost
        if mapping_bytes > limits.mapping_bytes:
            raise XMLFailure("location_mapping_limit")
        path = (stack[-1][0] if stack else ()) + ((n, siblings[n]),)
        offset = parser.CurrentByteIndex
        end = _tag_end(data, offset)
        stack.append((path, offset, end if data[offset:end].rstrip().endswith(b"/>") else None, {}, path_cost))

    def end(n):
        path, start, empty_end, _, _ = stack.pop()
        locations.append(NodeLocation(path, start, empty_end or _tag_end(data, parser.CurrentByteIndex)))

    def content(text):
        nonlocal expanded
        expanded += len(text.encode("utf-8"))
        if expanded > limits.expanded_bytes:
            raise XMLFailure("expanded_content_limit")
        check()

    def forbidden(*args):
        raise XMLFailure("dtd_or_entity_forbidden")

    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.CharacterDataHandler = content
    parser.StartDoctypeDeclHandler = forbidden
    parser.EntityDeclHandler = forbidden
    parser.ExternalEntityRefHandler = forbidden
    try:
        parser.Parse(data, True)
    except expat.ExpatError:
        raise XMLFailure("malformed_xml") from None
    return tuple(locations), elements, expanded, records


@dataclass(frozen=True)
class Validation:
    version: SourceVersion
    context: ExecutionContext
    authorization: TestAuthorization
    capture_operation: str
    limits: XMLLimits
    locations: tuple[NodeLocation, ...]
    elements: int
    expanded_bytes: int
    records: int
    content_date: str
    schema_sha256: str = SCHEMA_HASH
    dependency_sha256: str = DEPENDENCY_HASH
    whole_document_xsd_valid: bool = True
    limitations: tuple[str, ...] = LIMITATIONS


def validate(captured, *, context, authorization, limits, checkpoint=lambda: None):
    if (not isinstance(captured, Capture) or not limits.valid()
            or context.component != COMPONENT or context.configuration != configuration(limits)):
        raise XMLFailure("invalid_validation_bindings")
    if not _authority(captured.request, context, authorization, (Operation.PROCESS, Operation.REFERENCE)):
        raise XMLFailure("validation_authorization_denied")
    data = captured.original
    if len(data) > limits.input_bytes:
        raise XMLFailure("input_byte_limit")
    locations, elements, expanded, count = _locations(data, limits, checkpoint)
    schema_bytes, dependency = pinned_assets()
    parser = _safe_parser()
    parser.resolvers.add(_PinnedImport(dependency))
    try:
        schema = etree.XMLSchema(etree.fromstring(schema_bytes, parser))
        tree = etree.fromstring(data, _safe_parser())
        if tree.tag != "{" + NS + "}LEIData":
            raise XMLFailure("unsupported_schema_version")
        # The 2016 namespace is shared with CDF 2.1. Namespace alone is no
        # version proof: trusted source/version/format binding is also required.
        supplied = tree.get("{" + XSI + "}schemaLocation", "")
        if supplied:
            values = supplied.split()
            allowed = (NS, "https://www.gleif.org/lei-data/gleif-data-quality-management/xml-schema/2021-03-04_lei-cdf-v3-1.xsd")
            if tuple(values) != allowed:
                raise XMLFailure("unsupported_schema_version")
        if tree.get("{" + XSI + "}noNamespaceSchemaLocation") or tree.get("version"):
            raise XMLFailure("unsupported_schema_version")
        checkpoint()
        if not schema.validate(tree):
            raise XMLFailure("invalid_xsd_structure")
        checkpoint()
        header = tree.find("{" + NS + "}LEIHeader")
        if int(header.findtext("{" + NS + "}RecordCount")) != count:
            raise XMLFailure("header_record_count_mismatch")
        content_date = header.findtext("{" + NS + "}ContentDate")
    except (etree.LxmlError, ValueError, TypeError):
        raise XMLFailure("invalid_xsd_structure") from None
    return Validation(captured.request.expected_version, context, authorization,
                      captured.context.operation_id, limits, locations, elements, expanded, count, content_date)


@dataclass(frozen=True)
class Resolved:
    content: bytes | None
    reasons: tuple[str, ...]
    limitations: tuple[str, ...]
    processing_context: ExecutionContext | None
    complete_processing: bool


class References:
    """Exact retained originals, with current authority/restrictions per lookup."""
    def __init__(self, captured, validated, restrictions):
        self.captured, self.validated, self.restrictions = captured, validated, restrictions

    def resolve(self, location, *, context, authorization, operation=Operation.REFERENCE):
        c, v = self.captured, self.validated
        def refused(reason):
            return Resolved(None, (reason,), LIMITATIONS, None, False)
        if (not isinstance(location, SourceLocation) or not location.valid()
                or not isinstance(c, Capture) or not isinstance(v, Validation)):
            return refused("validated_source_unavailable")
        if (not _authority(c.request, context, authorization, (operation,))
                or not self.restrictions.permits(context.purpose, operation)):
            return refused("current_source_use_denied")
        if (c.request.expected_version != location.version or v.version != location.version
                or digest(c.original) != location.version.sha256
                or len(c.original) != location.version.byte_length
                or not v.whole_document_xsd_valid or v.schema_sha256 != SCHEMA_HASH
                or v.dependency_sha256 != DEPENDENCY_HASH or not v.limits.valid()
                or v.capture_operation != c.context.operation_id
                or c.context.component != COMPONENT or v.context.component != COMPONENT
                or c.context.configuration != v.context.configuration
                or v.context.configuration != configuration(v.limits)
                or not _authority(c.request, c.context, c.authorization, (Operation.READ, Operation.PROCESS))
                or not _authority(c.request, v.context, v.authorization, (Operation.PROCESS, Operation.REFERENCE))):
            return refused("inconsistent_xml_processing_lineage")
        return Resolved(c.original[location.start:location.end], (), LIMITATIONS, c.context, True)
