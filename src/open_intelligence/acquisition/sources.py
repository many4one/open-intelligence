"""Registry of the trusted public sources: restrictions, terms of use and display names.

Only these providers may store originals in the PUBLIC area (``PUBLIC_PROVIDERS``).
The restrictions here are the operator's current trusted configuration; restrictions
stored with an original and these both apply, and neither grants anything on its own.
``RULES`` hands them to the original store (``original_store.SourceRules``), which applies
them on every read, check and deletion.
"""

from open_intelligence.acquisition import (bundestag_hearings, caselaw, dip, documents, fara, gleif, lda, lobbyregister,
                                          ministry_consultation, sec)
from open_intelligence.acquisition.common import (
    LOCAL_FILE, external_ai_for_urls, on_site, public_restrictions, site_of, web_source_restrictions,
)
from open_intelligence.data.original_store import Disclosure
from open_intelligence.data.scope import is_private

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
# Official sources (Amtliche Quelle): their originals may be passed on in full unless a ban applies.
OFFICIAL_PROVIDERS = frozenset({dip.PROVIDER, "ministry-draft-bill"})  # cases.collect.DRAFT_PROVIDER
# Connectors that read public websites: provider -> the hosts it reads. Their current restrictions follow
# the current rule for the document's website (ADR-067), so a prohibition recorded later also applies to
# originals stored before; the restrictions stored with an original apply as well.
WEB_SOURCES = {bundestag_hearings.PROVIDER: bundestag_hearings.HOSTS, ministry_consultation.PROVIDER: ministry_consultation.HOSTS}


def web_restrictions_for_urls(*urls: str):
    """Current restrictions of a document from a public website, from the address it was requested at and
    the one that served it (a redirect, e.g. bmj.de to bmjv.de): a prohibition of either website withdraws
    external processing (ADR-067)."""
    return web_source_restrictions(external_ai_for_urls(urls)["permitted"])


def _web_urls(retrieval) -> tuple[str, ...]:
    """The addresses of a document from a public website (a web connector, or a file imported with
    ``--public-url``): the address stated at import, the one requested and the one that served it after a
    redirect. Empty for every other retrieval (a register, DIP, an internal file)."""
    if retrieval.provider in WEB_SOURCES or (retrieval.provider == LOCAL_FILE and retrieval.metadata.get("public_url")):
        return tuple(dict.fromkeys(u for u in (retrieval.metadata.get("public_url"), retrieval.source_url,
                                               retrieval.final_url) if u))
    return ()


def no_full_text_for_url(url: str) -> tuple[str, str] | None:
    """(provider, reason) if documents from the website of ``url`` must not be passed on in full
    (``NO_FULL_TEXT``), e.g. a hearing statement downloaded by hand from bundestag.de."""
    site = site_of(url)
    for provider, hosts in WEB_SOURCES.items():
        if provider in NO_FULL_TEXT and on_site(site, hosts):
            return provider, NO_FULL_TEXT[provider]
    return None


class Rules:
    """The sources' current rules for the original store (``original_store.SourceRules``)."""

    def current(self, retrieval):
        """Current trusted restrictions of a stored retrieval (None = none configured). For a
        file the operator imported into a workspace, the restrictions set at import are the
        operator's decision; they can only narrow what the operator authority permits. For a document
        from a public website (a web connector, or a file imported with ``--public-url``) the current
        rule applies (ADR-067) to every address stored with it: the one stated at import, the one it was
        requested at and the one that served it after a redirect (e.g. bmj.de to bmjv.de). A prohibition of either website, also
        one recorded later, withdraws external processing. Since the stored restrictions apply too, a
        current rule never lifts a stored prohibition."""
        urls = _web_urls(retrieval)
        if urls:  # a document from a public website: the current rule of each of its websites
            return web_restrictions_for_urls(*urls)
        if retrieval.provider == LOCAL_FILE and is_private(retrieval.scope):
            return retrieval.restrictions
        return TRUSTED_RESTRICTIONS.get(retrieval.provider)

    def disclosure(self, retrieval):
        """Whether the original of a retrieval may be passed on in full: never if the source's terms
        forbid it (``NO_FULL_TEXT``, also for a file downloaded by hand from such a website) or the stored
        original is marked ``full_text_disclosure: false``; in full if it comes from an official source.
        For a document from a public website, the ban of any of its websites holds (stated, requested
        and redirected-to address alike); other sources are judged by provider, so DIP on
        dserver.bundestag.de is not caught by the ban on bundestag.de hearing statements."""
        if retrieval.provider in NO_FULL_TEXT:
            return Disclosure(False, True, NO_FULL_TEXT[retrieval.provider])
        if retrieval.metadata.get("full_text_disclosure") is False:
            return Disclosure(False, True, "the stored original is marked as not to be passed on in full")
        ban = next(filter(None, map(no_full_text_for_url, _web_urls(retrieval))), None)
        if ban:
            return Disclosure(False, True, ban[1])
        if retrieval.provider in OFFICIAL_PROVIDERS:
            return Disclosure(True, False, "official source")
        return Disclosure(False, False, "not an official source")


RULES = Rules()
