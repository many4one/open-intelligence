#!/bin/bash
# Puts the key of the Bundestag's interface (DIP) into the macOS Keychain; scripts/redaktion-starten.sh hands it to the Redaktion.
#
#     scripts/bundestag-schluessel.sh
#
# Run by the owner herself. The system tool /usr/bin/security asks for the key with hidden input: it is never an argument,
# a variable of this script, a file or a line printed here. To remove it: the app „Schlüsselbundverwaltung“, entry „open-intelligence-dip“.
# OI_STARTER_SECURITY: another program instead of /usr/bin/security (tests).
set +x
set -uo pipefail
security="${OI_STARTER_SECURITY:-/usr/bin/security}"
echo "Den Schlüssel gibt der Bundestag heraus. Wie du ihn bekommst, steht auf https://dip.bundestag.de/über-dip/hilfe/api"
echo "Füge ihn jetzt ein und drücke Enter. Du siehst dabei nichts; das ist richtig so."
echo "Der Mac fragt zweimal, auf Englisch: erst „password data for new item“, dann „retype password for new item“."
if ! "$security" add-generic-password -U -s open-intelligence-dip -a "${USER:-$(id -un)}" -l "Open Intelligence: Bundestag" -w; then
    echo "Der Schlüssel wurde nicht hinterlegt." >&2
    exit 1
fi
echo "Der Schlüssel ist hinterlegt. Starte die Redaktion neu."
