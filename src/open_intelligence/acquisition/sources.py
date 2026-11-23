"""Registry of the trusted public sources: restrictions, terms of use and display names.

Only these providers may store originals in the PUBLIC area (``PUBLIC_PROVIDERS``).
The restrictions here are the operator's current trusted configuration; restrictions
stored with an original and these both apply, and neither grants anything on its own.
"""

from open_intelligence.acquisition import (bundestag_hearings, caselaw, dip, documents, fara, gleif, lda, lobbyregister,
                                          ministry_consultation, sec)
from open_intelligence.acquisition.common import public_restrictions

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
