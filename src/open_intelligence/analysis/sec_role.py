"""Bounded Schedule 13D roles and optional reported purchase, not general SEC extraction.

Reuses the bounded original-XML mapper, not the LEI schema/interpretation profile.
No research references, expected names, dates, offsets or document hashes are read.
"""
from dataclasses import dataclass
from datetime import datetime
import json
import re

from lxml import etree

from open_intelligence.core.foundation import (
    ClaimProposal, ProposedEvidence, ReportedRoleProduction, ReportedPurchaseProduction, SourceLocation,
    Operation, digest, local_component,
)
from open_intelligence.data import lei_cdf as xml
from open_intelligence.analysis import sec_purchase as purchase

COMPONENT = local_component("sec13d-signature-role-producer", __file__)
PACK = local_component("sec13d-first-reported-role-pack", __file__)
NS = "http://www.sec.gov/edgar/schedule13D"
LIMITS = xml.XMLLimits(input_bytes=16384, depth=16, elements=512,
                       expanded_bytes=16384, mapping_bytes=131072, seconds=5,
                       proposal_bytes=16384)


def configuration(role_scope='first'):
    # Reuse actual XML environment conventions, not LEI schema/format claims.
    return (("profile", "sec13d-first-signature-role/v1" if role_scope == 'first'
             else "sec13d-first-two-and-purchase/v1" if role_scope == 'first-two-and-purchase'
             else "sec13d-first-two-signature-roles/v1"),) + tuple(
        (k, v) for k, v in xml.configuration(LIMITS) if k in {'python', 'lxml', 'libxml', 'expat'})


CONFIGURATION = configuration()
LIMITATIONS = (
    "dated reported signature role; not independently established business truth or current role",
    "only the first corporate signature and matching occupation clause are interpreted",
    "no SEC XSD validation or full-document semantic assessment",
    "no ownership, beneficial ownership, operational control or cross-source identity conclusion",
    "human review and independent corroboration not performed; other signatures and transactions not interpreted",
    "signature/event date equality is a supported-profile restriction, not a general SEC validity rule; publication date unverified",
    "bounded affirmative occupation/business-context grammar only; unsupported qualifications refused, not general semantic verification",
)
SECOND_LIMITATIONS = tuple(item for item in LIMITATIONS if not any(
    phrase in item for phrase in ('only the first', 'other signatures'))) + (
    'first two corporate signatures only; second role requires the joint reporting-person context and individual signature',
    'second designation grammar supports only Sole Administrator; no equivalence to director, president or owner',
    'Schedule A and other incorporated materials not acquired; no full-document contradiction detection',
    'human review and independent corroboration not performed; transactions not interpreted',
)


def limitations(role_scope):
    if role_scope == 'first-two-and-purchase':
        return tuple(item for item in SECOND_LIMITATIONS if 'transactions not interpreted' not in item) + (
            'one Item 3 reported purchase; not verified completion, legal/beneficial ownership, voting/investment power or economic control',
            'successor-in-interest is the filing qualification, not independently verified legal succession',
            'par value in USD per share is not price paid; consideration amount unavailable; no ownership percentage added',
            'closed surrounding prose profile; unrecognized context refused; not general SEC semantic validation',
            'context byte references accompany primary Evidence; no additional Claims or independent corroboration',)
    return LIMITATIONS if role_scope == 'first' else SECOND_LIMITATIONS


@dataclass(frozen=True)
class Role:
    entity: str
    signer: str
    role: str
    as_of: str
    location: SourceLocation
    occupation_location: SourceLocation | None
    ordinal: int = 1
    reporting_persons_location: SourceLocation | None = None

    def assertion(self):
        months = 'January February March April May June July August September October November December'.split()
        date = f'{months[int(self.as_of[5:7])-1]} {int(self.as_of[8:10])}, {self.as_of[:4]}'
        text = f'In a signature dated {date}, {self.signer} was reported as {self.role} of {self.entity}'
        return text if text.endswith('.') else text + '.'

    def payload(self):
        context = ({"occupation_bytes": [self.occupation_location.start, self.occupation_location.end]}
                   if self.occupation_location is not None else
                   {"reporting_persons_bytes": [self.reporting_persons_location.start, self.reporting_persons_location.end]})
        return json.dumps({"reporting_entity": self.entity, "signer": self.signer,
            "reported_role": self.role, "as_of": self.as_of,
            "date_basis": "signature date; not SEC filing/publication date",
            "signature_bytes": [self.location.start, self.location.end],
            **context,
            "identity_scope": "this source version only; no cross-source identity resolution"},
            sort_keys=True, ensure_ascii=True, separators=(",", ":"))


def interpret(processing, *, checkpoint=lambda: None):
    return interpret_roles(processing, checkpoint=checkpoint)[0]


def interpret_roles(processing, *, role_scope='first', checkpoint=lambda: None):
    if role_scope not in ('first', 'first-two', 'first-two-and-purchase'):
        raise xml.XMLFailure('unsupported_sec_role_scope')
    if not processing.complete or processing.captured is None:
        raise xml.XMLFailure("complete_original_required")
    body = processing.captured.original
    if len(body) > LIMITS.input_bytes:
        raise xml.XMLFailure("input_byte_limit")
    # Existing Expat mapper refuses declarations/entities/XInclude and bounds
    # UTF-8 input, nesting, elements, expanded text, mapping memory and wall time.
    locations, _, _, _ = xml._locations(body, LIMITS, checkpoint)
    try:
        tree = etree.fromstring(body, xml._safe_parser())
    except etree.LxmlError:
        raise xml.XMLFailure("malformed_xml") from None
    if (tree.tag != "{" + NS + "}edgarSubmission"
            or tree.getroottree().xpath('//processing-instruction()')
            or tree.xpath('//@*[namespace-uri()="http://www.w3.org/2001/XMLSchema-instance"]')):
        raise xml.XMLFailure("unsupported_sec_representation")
    ns = {"s": NS}

    def nodes(path):
        return tree.xpath(path, namespaces=ns)

    def text(path, maximum=512):
        found = nodes(path)
        if len(found) != 1 or len(found[0]) or found[0].attrib or not found[0].text:
            raise xml.XMLFailure("missing_or_ambiguous_sec_field")
        value = found[0].text.strip()
        if not value or len(value) > maximum or any(ord(c) < 32 for c in value):
            raise xml.XMLFailure("unsupported_sec_field_text")
        return value

    base = '/s:edgarSubmission'
    if any(len(nodes(base + path)) != 1 for path in ('/s:headerData', '/s:formData')):
        raise xml.XMLFailure('unsupported_sec_structure')
    if text(base + '/s:headerData/s:submissionType') != 'SCHEDULE 13D':
        raise xml.XMLFailure("unsupported_sec_submission_type")
    if text(base + '/s:headerData/s:filerInfo/s:liveTestFlag') != 'LIVE':
        raise xml.XMLFailure('unsupported_sec_submission_status')
    signatures = nodes(base + '/s:formData/s:signatureInfo/s:signaturePerson')
    reporters = nodes(base + '/s:formData/s:reportingPersons/s:reportingPersonInfo')
    if not 1 <= len(signatures) <= 16 or not 1 <= len(reporters) <= 16:
        raise xml.XMLFailure("unsupported_sec_record_count")
    signature = base + '/s:formData/s:signatureInfo/s:signaturePerson[1]'

    def structure(path, names):
        found = nodes(path)
        if (len(found) != 1 or found[0].attrib or (found[0].text or '').strip()
                or [c.tag for c in found[0]] != ['{' + NS + '}' + n for n in names]
                or any((c.tail or '').strip() for c in found[0])):
            raise xml.XMLFailure('unsupported_signature_context')
    # Only the first signature is interpreted. Unknown fields, comments,
    # duplicate containers, attributes and mixed-text qualifications in its
    # envelope are unsupported, rather than silently dropped.
    structure(base + '/s:formData/s:signatureInfo', ['signaturePerson'] * len(signatures))
    structure(signature, ['signatureReportingPerson', 'signatureDetails'])
    structure(signature + '/s:signatureDetails', ['signature', 'title', 'date'])
    entity = text(signature + '/s:signatureReportingPerson')
    reporter_names = [text(base + f'/s:formData/s:reportingPersons/s:reportingPersonInfo[{i}]/s:reportingPersonName')
                      for i in range(1, len(reporters) + 1)]
    signature_names = [text(base + f'/s:formData/s:signatureInfo/s:signaturePerson[{i}]/s:signatureReportingPerson')
                       for i in range(1, len(signatures) + 1)]
    if (reporter_names[0] != entity or len(set(reporter_names)) != len(reporter_names)
            or len(set(signature_names)) != len(signature_names)):
        raise xml.XMLFailure("ambiguous_reporting_entity")
    first = base + '/s:formData/s:reportingPersons/s:reportingPersonInfo[1]'
    if text(first + '/s:typeOfReportingPerson') != 'CO':
        raise xml.XMLFailure("first_reporter_not_corporate")
    cik = text(first + '/s:reportingPersonCIK')
    if (not re.fullmatch(r'[0-9]{10}', cik) or cik != text(base + '/s:headerData/s:filerInfo/s:filer/s:filerCredentials/s:cik')):
        raise xml.XMLFailure("inconsistent_filer_identity")
    title = text(signature + '/s:signatureDetails/s:title')
    match = re.fullmatch(r'Name: ([^,\r\n]{1,256}), Title: ([^\r\n]{1,128})', title)
    if not match:
        raise xml.XMLFailure("unsupported_signature_role_format")
    signer, role = match.groups()
    if text(signature + '/s:signatureDetails/s:signature') != '/s/ ' + signer:
        raise xml.XMLFailure("inconsistent_signer")
    date = text(signature + '/s:signatureDetails/s:date')
    try:
        parsed = datetime.strptime(date, '%m/%d/%Y')
        if parsed.strftime('%m/%d/%Y') != date:
            raise ValueError()
    except ValueError:
        raise xml.XMLFailure("invalid_signature_date") from None
    if date != text(base + '/s:formData/s:coverPageHeader/s:dateOfEvent'):
        raise xml.XMLFailure("unsupported_event_signature_date_difference")
    occupation_path = base + '/s:formData/s:items1To7/s:item2/s:principalJob'
    occupation = text(occupation_path, 4096)
    clause = f'The principal occupation of {signer} is to serve as {role} of {entity}'
    if (occupation.count('The principal occupation of ') != 1 or not occupation.endswith(clause)
            or signer in occupation[:-len(clause)]):
        raise xml.XMLFailure("inconsistent_or_unsupported_occupation")
    # A complete affirmative clause, optionally preceded by at most eight
    # descriptive reporting-company sentences of these three supported forms.
    # This excludes arbitrary prose such as "It is false that ...". Company
    # names are source-derived and escaped; no business description is asserted.
    prefix = occupation[:-len(clause)]
    company = '(?:' + '|'.join(re.escape(name) for name in reporter_names if name != signer) + ')'
    business = (rf'(?:The principal business of {company} is [^.!?]+\.|'
                rf'{company} is also involved in [^.!?]+\.|'
                rf'{company} is the holding company for [^.!?]+\.) ')
    qualified = r'\b(?:not|no|never|false|untrue|void|invalid|revoked|withdrawn|obsolete|example|hypothetical|former|previously|unless|except|disputed|conditional)\b'
    context = prefix
    for name in sorted(reporter_names, key=len, reverse=True):
        context = context.replace(name, '')
    if (not re.fullmatch(rf'(?:{business}){{0,8}}', prefix)
            or re.search(qualified, context + ' ' + role, re.I)
            or re.search(r'\b(?:occupation|signature|role|statement|title)\b', context, re.I)):
        raise xml.XMLFailure('inconsistent_or_unsupported_occupation')
    # Namespace-aware paths and ordinals bind the parsed nodes to original bytes.
    def locate(path):
        parts = tuple(('{' + NS + '}' + name, int(index or 1))
                      for name, index in re.findall(r'/s:([A-Za-z0-9]+)(?:\[([0-9]+)\])?', path))
        loc, = (loc for loc in locations if loc.path == parts)
        return SourceLocation(processing.captured.version, loc.start, loc.end)
    first_role = Role(entity, signer, role, parsed.date().isoformat(), locate(signature), locate(occupation_path))
    if role_scope == 'first':
        return (first_role,)
    # F2 has joint-reporting context, not a second occupation clause. Require
    # exactly two corporate reporters/signatures plus this signer's individual
    # signature. Never apply the F1 occupation rule to the second signature.
    if len(signatures) != 3 or len(reporters) != 3:
        raise xml.XMLFailure('unsupported_second_role_structure')
    if reporter_names != signature_names or reporter_names[2] != signer:
        raise xml.XMLFailure('inconsistent_joint_reporting_identity')
    ciks = [text(base + f'/s:formData/s:reportingPersons/s:reportingPersonInfo[{i}]/s:reportingPersonCIK')
            for i in (1, 2, 3)]
    kinds = [text(base + f'/s:formData/s:reportingPersons/s:reportingPersonInfo[{i}]/s:typeOfReportingPerson')
             for i in (1, 2, 3)]
    if (kinds != ['CO', 'CO', 'IN'] or len(set(ciks)) != 3
            or any(not re.fullmatch(r'[0-9]{10}', value) for value in ciks)):
        raise xml.XMLFailure('inconsistent_joint_reporting_identity')
    joint_path = base + '/s:formData/s:items1To7/s:item2/s:filingPersonName'
    expected = (f'This statement is being filed by {reporter_names[0]}, {reporter_names[1]} and {signer} '
        '(collectively, the "Reporting Persons"). '
        f'Certain information regarding {reporter_names[0]}, {reporter_names[1]} and their respective '
        'executive officers and directors is set forth on Schedule A attached hereto.')
    if text(joint_path, 4096) != expected:
        raise xml.XMLFailure('inconsistent_or_unsupported_joint_context')
    second = base + '/s:formData/s:signatureInfo/s:signaturePerson[2]'
    individual = base + '/s:formData/s:signatureInfo/s:signaturePerson[3]'
    for path in (second, individual):
        structure(path, ['signatureReportingPerson', 'signatureDetails'])
        structure(path + '/s:signatureDetails', ['signature', 'title', 'date'])
        if text(path + '/s:signatureDetails/s:signature') != '/s/ ' + signer:
            raise xml.XMLFailure('inconsistent_signer')
        if text(path + '/s:signatureDetails/s:date') != date:
            raise xml.XMLFailure('inconsistent_joint_signature_date')
    second_title = text(second + '/s:signatureDetails/s:title')
    match = re.fullmatch(r'Name: ([^,\r\n]{1,256}), Title: (Sole Administrator)', second_title)
    if not match:
        raise xml.XMLFailure('unsupported_second_role_designation')
    second_signer, second_role = match.groups()
    if second_signer != signer or text(individual + '/s:signatureDetails/s:title') != signer + ', individually':
        raise xml.XMLFailure('inconsistent_signer')
    roles = (first_role, Role(reporter_names[1], second_signer, second_role, parsed.date().isoformat(),
                            locate(second), None, 2, locate(joint_path)))
    if role_scope == 'first-two-and-purchase':
        return roles + (purchase.interpret(tree, locate=locate, reporters=reporter_names,
                                          ciks=ciks, first_role=first_role),)
    return roles


def propose(processing, *, context, authorization, references, checkpoint=lambda: None, role_scope='first'):
    version = processing.request.expected_version
    if (context.component != COMPONENT or context.configuration != configuration(role_scope)
            or authorization is None or not all(authorization.permits(context, op, version)
                for op in (Operation.PROPOSE, Operation.REFERENCE))):
        raise ValueError("current SEC producer authority/binding unavailable")
    roles = interpret_roles(processing, role_scope=role_scope, checkpoint=checkpoint)
    proposals = tuple(_proposal(processing, role, context, authorization, references, role_scope) for role in roles)
    return proposals[0] if role_scope == 'first' else proposals


def _proposal(processing, role, context, authorization, references, role_scope):
    version = processing.request.expected_version
    evidence = references.resolve(role.location, context=context, authorization=authorization)
    if evidence.reasons or evidence.content is None:
        raise ValueError("original signature reference unavailable")
    identity, subject, predicate, production = proposal_fields(role, version, context, role_scope)
    return ClaimProposal(identity,
        role.assertion(),
        subject, predicate, role.payload(),
        ProposedEvidence(role.location, evidence.content, 'supports'), context,
        production,
        processing.context.operation_id, authorization, limitations(role_scope))


def proposal_fields(finding, version, context, scope):
    prefix = version.source.identity + '#' + version.sha256
    mapping = digest(finding.payload().encode())
    if isinstance(finding, purchase.Purchase):
        return (context.operation_id + '/purchase', prefix + '/reporting-person/2',
                'reported-securities-purchase', ReportedPurchaseProduction(COMPONENT, mapping, pack=PACK))
    return (context.operation_id + '/role' + (f'/{finding.ordinal}' if scope != 'first' else ''),
            prefix + f'/signature/{finding.ordinal}/signer', 'reported-role-as-of',
            ReportedRoleProduction(COMPONENT, mapping, pack=PACK))
