"""Bounded, safe XML processing with original byte locations.

Used by the SEC Schedule 13D importer and the case-law connector. Refuses DTDs,
entity declarations, external entities and XInclude before any parsing, never
resolves anything over the network or from files, and enforces size, depth,
element, expanded-content, location-mapping and time limits. Locations are byte
ranges in the original, so quoted evidence can point at exact original bytes.

It began as the bounded LEI-CDF 3.1 processor (``data/lei_cdf.py``) of an early
demonstration profile, which was removed; only this generic safety layer remains.
"""

from dataclasses import dataclass
import json
import re
import time
from xml.parsers import expat

from lxml import etree

NS = "http://www.gleif.org/data/schema/leidata/2016"  # LEIRecord elements count toward the record limit


@dataclass(frozen=True)
class XMLLimits:
    input_bytes: int = 64 * 1024
    records: int = 20
    depth: int = 32
    elements: int = 10000
    expanded_bytes: int = 64 * 1024
    mapping_bytes: int = 256 * 1024
    seconds: float = 10


class XMLFailure(Exception):
    """Only static safe codes cross the processing boundary."""
    def __init__(self, code):
        self.code = code


def _safe_parser():
    return etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True,
                           huge_tree=False, attribute_defaults=False, collect_ids=False)


@dataclass(frozen=True)
class NodeLocation:
    path: tuple[tuple[str, int], ...]
    start: int
    end: int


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
