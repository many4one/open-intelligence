#!/bin/bash
# Puts a key of the Bundestag into the macOS Keychain; scripts/redaktion-starten.sh hands it to the Redaktion.
#
#     scripts/bundestag-schluessel.sh                  the Bundestag's documents (DIP)
#     scripts/bundestag-schluessel.sh lobbyregister    the Lobbyregister
#
# Run by the owner herself. The system tool /usr/bin/security asks for the key with hidden input: it is never an argument,
# a variable of this script, a file or a line printed here. To remove it: the app „Schlüsselbundverwaltung“, entry
# „open-intelligence-dip“ or „open-intelligence-lobbyregister“.
# OI_STARTER_SECURITY: another program instead of /usr/bin/security (tests).
set +x
set -uo pipefail
security="${OI_STARTER_SECURITY:-/usr/bin/security}"
case "${1:-}" in
    "") entry=open-intelligence-dip; label="Open Intelligence: Bundestag"
        echo "Den Schlüssel gibt der Bundestag heraus. Wie du ihn bekommst, steht auf https://dip.bundestag.de/über-dip/hilfe/api" ;;
    lobbyregister) entry=open-intelligence-lobbyregister; label="Open Intelligence: Lobbyregister"
        echo "Den Schlüssel für das Lobbyregister findest du beim Bundestag auf https://www.lobbyregister.bundestag.de unter „Open Data“." ;;
    *) echo "Aufruf: scripts/bundestag-schluessel.sh oder scripts/bundestag-schluessel.sh lobbyregister. Den Schlüssel selbst nie dahinter schreiben." >&2
       exit 2 ;;
esac
echo "Füge ihn jetzt ein und drücke Enter. Du siehst dabei nichts; das ist richtig so."
echo "Der Mac fragt zweimal, auf Englisch: erst „password data for new item“, dann „retype password for new item“."
if ! "$security" add-generic-password -U -s "$entry" -a "${USER:-$(id -un)}" -l "$label" -w; then
    echo "Der Schlüssel wurde nicht hinterlegt." >&2
    exit 1
fi
echo "Der Schlüssel ist hinterlegt. Starte die Redaktion neu."
