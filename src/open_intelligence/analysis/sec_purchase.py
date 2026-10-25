"""One affirmative Schedule 13D purchase grammar with closed surrounding context.

Called only after the two-role checks. These are supported prose templates,
not a general SEC parser or a validator of transaction/ownership truth.
"""
from dataclasses import dataclass
from datetime import datetime
import json
import re

from open_intelligence.core.foundation import SourceLocation, local_component
from open_intelligence.data.lei_cdf import XMLFailure


@dataclass(frozen=True)
class Purchase:
    buyer: str
    buyer_cik: str
    issuer: str
    issuer_cik: str
    predecessor: str
    agreement_date: str
    purchase_date: str
    shares: str
    security: str
    par_value: str
    location: SourceLocation
    contexts: tuple[tuple[str, SourceLocation], ...]

    def assertion(self):
        return (f'The filing reports that on {self.purchase_date}, {self.buyer} '
                f'(as successor in interest to {self.predecessor}) purchased {self.shares} shares '
                f'of {self.issuer} {self.security} under a Transaction Agreement dated {self.agreement_date}.')

    def payload(self):
        return json.dumps(dict(buyer=self.buyer, buyer_cik=self.buyer_cik,
            issuer=self.issuer, issuer_cik=self.issuer_cik, agreement_party=self.predecessor,
            agreement_date=self.agreement_date, purchase_date=self.purchase_date,
            successor_qualification=f'{self.buyer} as successor in interest to {self.predecessor}',
            share_count=int(self.shares.replace(',', '')), share_count_text=self.shares,
            unit='shares', share_class=self.security, par_value_usd_per_share=self.par_value,
            consideration_source='Reporting Persons used cash from working capital',
            date_basis='purchase date reported in Item 3; not present holdings or publication date',
            identity_scope='this source version only; no cross-source identity resolution',
            context_bytes={key: [loc.start, loc.end] for key, loc in self.contexts}),
            sort_keys=True, ensure_ascii=True, separators=(',', ':'))


def interpret(tree, *, locate, reporters, ciks, first_role):
    ns = 'http://www.sec.gov/edgar/schedule13D'
    common = 'http://www.sec.gov/edgar/common'
    base = '/s:edgarSubmission/s:formData'
    items = base + '/s:items1To7'

    def fail(code='unsupported_purchase_context'):
        raise XMLFailure(code)

    def node(path):
        found = tree.xpath(path, namespaces={'s': ns, 'com': common})
        if len(found) != 1:
            fail('ambiguous_purchase_field')
        return found[0]

    def text(path):
        n = node(path)
        if n.attrib or len(n) or not n.text:
            fail('ambiguous_purchase_field')
        return ' '.join(n.text.split())

    # Closed envelope: no extra fields, attributes, comments or mixed prose can
    # carry a silently ignored contradiction. The one credential comment is a
    # source-name annotation, never authority. Namespace prefixes may vary.
    shapes = {
        'edgarSubmission': ['headerData', 'formData'],
        'headerData': ['submissionType', 'filerInfo'],
        'filerInfo': ['filer', 'liveTestFlag'], 'filer': ['filerCredentials'],
        'filerCredentials': ['cik', 'ccc'],
        'formData': ['coverPageHeader', 'reportingPersons', 'items1To7', 'signatureInfo'],
        'coverPageHeader': ['securitiesClassTitle', 'dateOfEvent', 'previouslyFiledFlag', 'issuerInfo', 'authorizedPersons'],
        'issuerInfo': ['issuerCIK', 'issuerCUSIP', 'issuerName', 'address'],
        'authorizedPersons': ['notificationInfo'],
        'notificationInfo': ['personName', 'personPhoneNum', 'personAddress'],
        'reportingPersons': ['reportingPersonInfo'] * 3,
        'reportingPersonInfo': ['reportingPersonCIK', 'reportingPersonNoCIK', 'reportingPersonName', 'fundType',
            'legalProceedings', 'citizenshipOrOrganization', 'soleVotingPower', 'sharedVotingPower',
            'soleDispositivePower', 'sharedDispositivePower', 'aggregateAmountOwned', 'isAggregateExcludeShares',
            'percentOfClass', 'typeOfReportingPerson'],
        'items1To7': [f'item{i}' for i in range(1, 8)],
        'item1': ['securityTitle', 'issuerName', 'issuerPrincipalAddress', 'commentText'],
        'item2': ['filingPersonName', 'principalBusinessAddress', 'principalJob', 'hasBeenConvicted',
                  'convictionDescription', 'citizenship'],
        'item3': ['fundsSource'], 'item4': ['transactionPurpose'],
        'item5': ['percentageOfClassSecurities', 'numberOfShares', 'transactionDesc', 'listOfShareholders', 'date5PercentOwnership'],
        'item6': ['contractDescription'], 'item7': ['filedExhibits'],
        'signatureInfo': ['signaturePerson'] * 3,
        'signaturePerson': ['signatureReportingPerson', 'signatureDetails'],
        'signatureDetails': ['signature', 'title', 'date'],
        'address': ['street1', 'city', 'stateOrCountry', 'zipCode'],
        'issuerPrincipalAddress': ['street1', 'city', 'stateOrCountry', 'zipCode'],
        'personAddress': ['street1', 'street2', 'city', 'stateOrCountry', 'zipCode'],
    }
    address_fields = {'street1', 'street2', 'city', 'stateOrCountry', 'zipCode'}
    for n in tree.iter():
        if not isinstance(n.tag, str):
            if (n.getparent().tag != '{' + ns + '}filerCredentials'
                    or (n.text or '').strip() != f'Field: Pseudo-Tag; ID: Name; Data: {reporters[0]}'):
                fail()
            continue
        name = n.tag.split('}')[-1]
        if n.tag != '{' + (common if name in address_fields else ns) + '}' + name or n.attrib:
            fail()
        children = [c for c in n if isinstance(c.tag, str)]
        if name in shapes:
            if ((n.text or '').strip() or [c.tag.split('}')[-1] for c in children] != shapes[name]
                    or any((c.tail or '').strip() for c in n)):
                fail()
        elif len(n) or not n.text:
            fail()
    source = text(items + '/s:item3/s:fundsSource')
    date = r'(?:January|February|March|April|May|June|July|August|September|October|November|December) [1-9][0-9]?, [0-9]{4}'
    quantity = r'(?:[1-9][0-9]{0,2}(?:,[0-9]{3}){1,4}|[1-9][0-9]{0,14})'
    security = 'Class A Common Stock'  # only this explicit securities class is supported
    match = re.fullmatch(
        rf'On ({date}), the Issuer and ([^()";]{{1,128}}) entered into a Transaction Agreement '
        rf'\(the "Transaction Agreement"\), pursuant to which, on ({date}), '
        rf'{re.escape(reporters[1])} \(as successor in interest to \2\) purchased ({quantity}) shares of {security}\. '
        rf'The Reporting Persons used cash from working capital as consideration for such shares of {security}\.', source)
    if not match:
        fail('unsupported_reported_purchase')
    agreement, predecessor, purchased, shares = match.groups()

    def iso(value):
        try:
            return datetime.strptime(value, '%B %d, %Y').date().isoformat()
        except ValueError:
            fail('invalid_purchase_date')
    agreement_date, purchase_date = iso(agreement), iso(purchased)
    if agreement_date > purchase_date or purchase_date != first_role.as_of:
        fail('inconsistent_purchase_dates')
    if predecessor in reporters or re.search(r'\b(?:not|false|unless|hypothetical|disputed)\b', predecessor, re.I):
        fail('ambiguous_purchase_party')
    issuer_path = base + '/s:coverPageHeader/s:issuerInfo'
    issuer = text(issuer_path + '/s:issuerName')
    issuer_cik = text(issuer_path + '/s:issuerCIK')
    if (not re.fullmatch(r'[0-9]{10}', issuer_cik) or issuer_cik in ciks
            or issuer in reporters or text(items + '/s:item1/s:issuerName') != issuer):
        fail('inconsistent_purchase_issuer')
    title = text(base + '/s:coverPageHeader/s:securitiesClassTitle')
    par = re.fullmatch(re.escape(security) + r', par value \$(0\.[0-9]{1,8}) per share', title)
    if not par or set(par[1].replace('.', '')) == {'0'} or text(items + '/s:item1/s:securityTitle') != title:
        fail('unsupported_purchase_security')
    comment = text(items + '/s:item1/s:commentText')
    address = issuer_path + '/s:address/com:'
    for field in ('street1', 'city', 'stateOrCountry', 'zipCode'):
        if text(address + field) != text(items + '/s:item1/s:issuerPrincipalAddress/com:' + field):
            fail('inconsistent_purchase_issuer')
    intro = (f'This statement on Schedule 13D relates to the shares of {title} ("{security}") of {issuer}, '
             'a Delaware corporation (the "Issuer"). The address of the principal executive offices of the Issuer is ')
    if not re.fullmatch(re.escape(intro + text(address + 'street1') + ', ' + text(address + 'city') + ', ')
            + r'[A-Za-z ]{2,32} ' + re.escape(text(address + 'zipCode') + f'. The shares of {security} are listed on '
            'the Nasdaq Global Market under the ticker symbol "') + r'[A-Z]{1,10}"\.', comment):
        fail('unsupported_purchase_issuer_context')
    # Entire Items 4–7 must match recognized context, including qualification
    # by unacquired agreements. Templates never supply a purchase answer.
    for path, template in CONTEXT_TEMPLATES.items():
        pattern = re.escape(template).replace(re.escape('{security}'), re.escape(security))
        for key, value in dict(buyer=reporters[1], issuer=issuer, predecessor=predecessor,
                               agreement=agreement, shares=shares, signer=first_role.signer, role=first_role.role, holding=reporters[0]).items():
            pattern = pattern.replace(re.escape('{' + key + '}'), re.escape(value))
        for token, grammar in (('number', quantity), ('date', date), ('decimal', r'[0-9]{1,3}\.[0-9]{1,3}'),
                               ('subsidiary', r'[A-Za-z0-9 .]{1,128}')):
            pattern = pattern.replace(re.escape('{' + token + '}'), grammar)
        if not re.fullmatch(pattern, text(items + path)):
            fail('inconsistent_or_unsupported_purchase_context')
    # Fields not used as assertions are still restricted to their field grammar.
    fields = {'previouslyFiledFlag': r'false', 'issuerCUSIP': r'[A-Z0-9]{9}',
        'ccc': r'X{8}', 'personPhoneNum': r'[0-9]{7,16}', 'reportingPersonNoCIK': r'N',
        'fundType': r'(?:OO|WC)', 'legalProceedings': r'[YN]', 'citizenshipOrOrganization': r'[A-Z0-9]{2}',
        'soleVotingPower': r'0\.00', 'soleDispositivePower': r'0\.00',
        'sharedVotingPower': re.escape(shares.replace(',', '') + '.00'),
        'sharedDispositivePower': re.escape(shares.replace(',', '') + '.00'),
        'aggregateAmountOwned': re.escape(shares.replace(',', '') + '.00'),
        'isAggregateExcludeShares': r'N', 'percentOfClass': r'[0-9]{1,3}\.[0-9]{1,3}',
        'hasBeenConvicted': 'None', 'convictionDescription': 'None',
        'citizenship': re.escape('See Item 6 of the respective cover page of each Reporting Person.')}
    for field, pattern in fields.items():
        for n in tree.xpath('//s:' + field, namespaces={'s': ns}):
            if len(n) or not re.fullmatch(pattern, ' '.join((n.text or '').split())):
                fail('unsupported_purchase_field_context')
    # Uninterpreted addresses are bounded address characters, never arbitrary
    # appended narrative. They cannot establish cross-source identity.
    for n in tree.xpath('//com:* | //s:principalBusinessAddress', namespaces={'s': ns, 'com': common}):
        value = ' '.join((n.text or '').split())
        if (len(n) or not re.fullmatch(r'[A-Za-z0-9 ,./-]{1,512}', value)
                or re.search(r'\b(?:not|no|false|untrue|void|invalid|withdrawn|revoked|disputed|unless|except|'
                             r'purchase|transaction|shares|signature|role|hypothetical|contradictory)\b', value, re.I)):
            fail('unsupported_purchase_address_context')
    if text(base + '/s:coverPageHeader/s:authorizedPersons/s:notificationInfo/s:personName') != reporters[0]:
        fail('inconsistent_purchase_party_context')
    contexts = tuple((key, locate(path)) for key, path in (
        ('issuer', issuer_path), ('security', items + '/s:item1/s:commentText'),
        ('reporting_persons', items + '/s:item2/s:filingPersonName'),
        ('purpose', items + '/s:item4'), ('interests', items + '/s:item5'),
        ('agreements', items + '/s:item6'), ('exhibits', items + '/s:item7')))
    return Purchase(reporters[1], ciks[1], issuer, issuer_cik, predecessor, agreement_date,
                    purchase_date, shares, security, par[1], locate(items + '/s:item3/s:fundsSource'), contexts)


# Prose outside Item 3 is accepted only in these explicit forms. Numerical
# context placeholders retain field meaning but emit no ownership/power Claims.
CONTEXT_TEMPLATES = {
    '/s:item2/s:principalJob': (
        'The principal business of {buyer} is primarily to make strategic investments in emerging '
        'technologies, such as artificial intelligence and peer-to-peer platforms, sustainable Bitcoin mining'
        ' operations, and digital education initiatives. {buyer} is also involved in funding and supporting '
        'projects that enhance financial inclusion and build resilient financial infrastructure worldwide. '
        '{holding} is the holding company for the Tether Group. The principal occupation of {signer} is to '
        'serve as {role} of {holding}'
    ),
    '/s:item4/s:transactionPurpose': (
        'The information set forth in Item 3 and Item 6 of this Schedule 13D is incorporated by reference in '
        'its entirety into this Item 4. Subject to applicable securities laws and regulations, market '
        'conditions and other factors, the Reporting Persons may, from time to time, acquire additional '
        'shares of {security}, and/or retain and/or sell all or a portion of the shares of {security} '
        'beneficially owned by the Reporting Persons from time to time in open market transactions pursuant '
        'to Rule 144 under the Securities Act of 1933, as amended (the "Securities Act"), pursuant to '
        'registered secondary offerings or transactions exempt from the registration requirements of the '
        'Securities Act, in privately negotiated transactions or otherwise, including pursuant to Rule 10b5-1'
        ' plans, for liquidity, asset diversification, tax and estate planning and charitable giving '
        "purposes. The Reporting Persons may modify their current plans depending on the reporting persons' "
        "evaluation of various factors, including the Issuer's business prospects and financial position, "
        'other developments concerning the Issuer, the price level of the {security}, conditions in the '
        'securities markets and general economic and industry conditions and other factors deemed relevant by'
        ' the reporting persons. Furthermore, the Reporting Persons continue to reserve the right to '
        'formulate plans or make proposals, and take such action with respect thereto, including any or all '
        'of the items set forth in subsections (a) through (j) of Item 4 of Schedule 13D and any other '
        'actions, as they may determine.'
    ),
    '/s:item5/s:percentageOfClassSecurities': (
        'The Reporting Persons beneficially own an aggregate of {shares} shares of {security}, representing '
        '{decimal}% of the outstanding shares of {security}. This percentage is calculated based on {number} '
        'shares of {security}, which include (i) {number} shares of {security} issued and outstanding as of '
        '{date} (which number is inclusive of shares of {security} issuable upon exchange of any issued and '
        "outstanding exchangeable shares of the Issuer's subsidiary {subsidiary}), plus (ii) {shares} shares "
        'of Class A Common stock beneficially owned by the Reporting Persons, less (iii) {number} shares of '
        '{security} which the Issuer has accepted for tender on {date}.'
    ),
    '/s:item5/s:numberOfShares': (
        'Each of the Reporting Persons has voting and dispositive power with respect to the beneficially '
        'owned {shares} shares of {security}.'
    ),
    '/s:item5/s:transactionDesc': (
        'Except as described in Item 3, the Reporting Persons and persons described in Schedule A have not '
        "engaged in any transaction with respect to the Issuer's shares of {security} during the sixty days "
        'prior to the date of filing this Schedule 13D.'
    ),
    '/s:item5/s:listOfShareholders': (
        'None.'
    ),
    '/s:item5/s:date5PercentOwnership': (
        'Not applicable.'
    ),
    '/s:item6/s:contractDescription': (
        'The information set forth in Item 2 and Item 4 of this Schedule 13D is incorporated herein by '
        'reference. Transaction Agreement Pursuant to the Transaction Agreement, the Reporting Persons do not'
        " have the right to designate any members of the Issuer's board of directors nor have any shareholder"
        ' veto rights over Issuer actions. In connection with the Transaction Agreement, the Reporting '
        'Persons have also agreed to certain "standstill" provisions restricting its ability to engage in any'
        ' solicitation of proxies with respect to the voting of any {security} and other similar matters for '
        "the one-year period following the closing. Further, until the Reporting Persons' beneficial "
        'ownership percentage falls below {decimal}%, the Reporting Persons have agreed to certain transfer '
        'restrictions that will limit their ability to transfer any shares to competitors of the Issuer or to'
        ' holders who beneficially own, or will own upon completion of such transfer, at least 5% of the '
        '{security}. Registration Rights Agreement The Issuer and {buyer} have entered into a registration '
        'rights agreement (a form of which is attached to the Transaction Agreement) to provide the Reporting'
        ' Persons with customary registration rights, including the obligation for the Issuer to file a '
        "registration statement on Form S-3 to register the resale of the Reporting Persons' shares of "
        '{security} and to provide the Reporting Persons with certain customary demand and piggyback '
        'registration rights. The foregoing description of the Transaction Agreement and form of Registration'
        ' Rights Agreement do not purport to be complete and are qualified in their entirety by reference to '
        "the Transaction Agreement, a copy of which is attached as Exhibit {decimal} to the Issuer's Form 8-K"
        ' filed with the SEC on {date} and is incorporated herein by reference and the form of Registration '
        'Rights Agreement, which is included as Exhibit B thereto and incorporated herein by reference.'
    ),
    '/s:item7/s:filedExhibits': (
        'Schedule A Executive Officers and Directors {decimal} Agreement of filing persons relating to filing'
        ' of joint statement per Rule 13d-1(k). {decimal} Transaction Agreement, dated {agreement}, by and '
        "between {issuer} and {predecessor} (incorporated by reference to Exhibit {decimal} to the Issuer's "
        'Form 8-K filed with the SEC on {date}). {decimal} Form of Registration Rights Agreement '
        "(incorporated by reference to Exhibit {decimal} to the Issuer's Form 8-K filed with the SEC on "
        '{date} (included as Exhibit B thereto)).'
    ),
}

COMPONENT = local_component('sec13d-bounded-purchase-grammar', __file__)
