"""Registry of the trusted public sources: restrictions, terms of use and display names.

Only these providers may store originals in the PUBLIC area (``PUBLIC_PROVIDERS``).
The restrictions here are the operator's current trusted configuration; restrictions
stored with an original and these both apply, and neither grants anything on its own.
"""

from open_intelligence.acquisition import (bundestag_hearings, caselaw, dip, documents, fara, gleif, lda, lobbyregister,
                                          ministry_consultation, sec)
from open_intelligence.acquisition.common import (
    external_ai_for_urls, on_site, public_restrictions, site_of, web_source_restrictions,
)

TRUSTED_RESTRICTIONS = {gleif.PROVIDER: public_restrictions(), sec.PROVIDER: public_restrictions(),
                        **documents.RESTRICTIONS}
TERMS = {gleif.PROVIDER: gleif.TERMS, sec.PROVIDER: sec.TERMS, dip.PROVIDER: dip.TERMS, **caselaw.TERMS,
         lobbyregister.PROVIDER: lobbyregister.TERMS, bundestag_hearings.PROVIDER: bundestag_hearings.TERMS,
         ministry_consultation.PROVIDER: ministry_consultation.TERMS, lda.PROVIDER: lda.TERMS, fara.PROVIDER: fara.TERMS}
PROVIDER_NAMES = {gleif.PROVIDER: "GLEIF", sec.PROVIDER: "SEC EDGAR", **documents.LABELS}
# The only providers that may write into the PUBLIC area.
PUBLIC_PROVIDERS = frozenset(TRUSTED_RESTRICTIONS)
# Providers whose terms do not allow passing a document on in full: a package shows excerpts and
# quotes only, whatever permission is entered for it (``case package --full-text`` is refused).
NO_FULL_TEXT = {bundestag_hearings.PROVIDER: "schriftliche Stellungnahmen aus Bundestagsanhörungen sind Werke ihrer "
                                             "Verfasser; bundestag.de erlaubt Downloads nur zum privaten Gebrauch",
                ministry_consultation.PROVIDER: "Stellungnahmen aus der Verbändebeteiligung sind Werke ihrer Verfasser; "
                                                "das Ministerium untersagt Vervielfältigung und Verbreitung ohne "
                                                "Zustimmung"}
# Connectors that read public websites: provider -> the hosts it reads. Their current restrictions follow
# the current rule for the document's website (ADR-067), so a prohibition recorded later also applies to
# originals stored before; the restrictions stored with an original apply as well.
WEB_SOURCES = {bundestag_hearings.PROVIDER: bundestag_hearings.HOSTS, ministry_consultation.PROVIDER: ministry_consultation.HOSTS}


def web_restrictions_for_urls(*urls: str):
    """Current restrictions of a document from a public website, from the address it was requested at and
    the one that served it (a redirect, e.g. bmj.de to bmjv.de): a prohibition of either website withdraws
    external processing (ADR-067)."""
    return web_source_restrictions(external_ai_for_urls(urls)["permitted"])


def no_full_text_for_url(url: str) -> tuple[str, str] | None:
    """(provider, reason) if documents from the website of ``url`` must not be passed on in full
    (``NO_FULL_TEXT``), e.g. a hearing statement downloaded by hand from bundestag.de."""
    site = site_of(url)
    for provider, hosts in WEB_SOURCES.items():
        if provider in NO_FULL_TEXT and on_site(site, hosts):
            return provider, NO_FULL_TEXT[provider]
    return None
