#!/bin/bash
# Starts the Redaktion on macOS without typing: asks in a dialog which area to open (the public area, one of
# the store's private workspaces, or a new workspace with its protection level) and opens the browser.
#
#     scripts/redaktion-starten.sh STORE_DIR [ACTOR]
#
# The window this runs in is the running Redaktion; closing it (or Ctrl+C) ends it. The dialogs only choose
# arguments of ``open-intelligence workspace`` and ``open-intelligence redaktion``; every rule stays there.
# OI_STARTER_ANSWERS (a file, one answer per line) replaces the dialogs, for tests and for other systems.
set -uo pipefail
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
store="${1:?usage: redaktion-starten.sh STORE_DIR [ACTOR]}"
actor="${2:-Jutta}"
here="$(cd "$(dirname "$0")/.." && pwd)"
public="Öffentlicher Bereich"
new="Neuer Arbeitsbereich …"

oi() {  # OI_STARTER_PYTHON: an interpreter that has the package, instead of uv (tests)
    if [ -n "${OI_STARTER_PYTHON:-}" ]; then "$OI_STARTER_PYTHON" -m open_intelligence "$@"
    else uv run --project "$here" open-intelligence "$@"; fi
}

answer() {  # one line of the answers file, or the given dialog; an empty answer is a cancel
    if [ -n "${OI_STARTER_ANSWERS:-}" ]; then
        IFS= read -r line <&3 || line=""
        printf '%s' "$line"
    else
        osascript -e "$1" 2>/dev/null || true
    fi
}
[ -n "${OI_STARTER_ANSWERS:-}" ] && exec 3<"$OI_STARTER_ANSWERS"

tell() {  # a message the person has to see before the window closes
    echo "$1"
    [ -n "${OI_STARTER_ANSWERS:-}" ] || osascript -e "display dialog \"$1\" buttons {\"OK\"} default button 1 with title \"Redaktion\" with icon caution" >/dev/null 2>&1
}

if [ ! -d "$store" ]; then
    tell "Den Bestand $store gibt es nicht. Die Redaktion wurde nicht gestartet."
    exit 2
fi
if ! listed="$(oi workspace list --store "$store" --actor "$actor" --json 2>&1)"; then
    tell "Der Bestand $store lässt sich nicht lesen. Die Redaktion wurde nicht gestartet."
    echo "$listed"
    exit 2
fi
labels="$(printf '%s' "$listed" | python3 -c '
import json, sys
for w in json.load(sys.stdin)["workspaces"]:
    print(w["label"] + ("  (keine externe KI)" if w["protection"] == "keine_externe_ki" else ""))')"

items="\"$public\""
while IFS= read -r label; do
    [ -n "$label" ] && items="$items, \"Arbeitsbereich: $label\""
done <<<"$labels"
items="$items, \"$new\""
choice="$(answer "choose from list {$items} with title \"Redaktion\" with prompt \"Was möchtest du öffnen?\nBestand: $store\" default items {\"$public\"} OK button name \"Öffnen\" cancel button name \"Abbrechen\"")"
if [ -z "$choice" ] || [ "$choice" = "false" ]; then
    echo "Abgebrochen. Die Redaktion wurde nicht gestartet."
    exit 0
fi

workspace=()
if [ "$choice" = "$new" ]; then
    name="$(answer 'text returned of (display dialog "Kurzer Name des neuen Arbeitsbereichs (Buchstaben, Ziffern, Bindestriche; keine Leerzeichen):" default answer "" with title "Neuer Arbeitsbereich" buttons {"Abbrechen", "Weiter"} default button 2 cancel button 1)')"
    if [ -z "$name" ]; then
        echo "Abgebrochen. Es wurde nichts angelegt."
        exit 0
    fi
    level="$(answer 'choose from list {"Standard", "Keine externe KI"} with title "Neuer Arbeitsbereich" with prompt "Schutzstufe. Sie lässt sich später nur strenger machen.\n\nStandard: Texte dürfen an eine externe KI gehen, wenn die Quelle es erlaubt und du es einschaltest.\nKeine externe KI: nichts aus diesem Arbeitsbereich geht je an eine externe KI." default items {"Keine externe KI"} OK button name "Anlegen" cancel button name "Abbrechen"')"
    case "$level" in
        "Standard") protection=standard ;;
        "Keine externe KI") protection=keine_externe_ki ;;
        *) echo "Abgebrochen. Es wurde nichts angelegt."; exit 0 ;;
    esac
    if ! made="$(oi workspace create "$name" --protection "$protection" --store "$store" --actor "$actor" 2>&1)"; then
        tell "Der Arbeitsbereich wurde nicht angelegt: $(printf '%s' "$made" | tail -1 | tr '"' "'")"
        exit 2
    fi
    workspace=(--workspace "$name")
elif [ "$choice" != "$public" ]; then
    label="${choice#Arbeitsbereich: }"
    workspace=(--workspace "${label%%  (*}")
fi

echo "Die Redaktion läuft, solange dieses Fenster offen ist. Zum Beenden das Fenster schließen."
# shellcheck disable=SC2086  # the extra arguments are meant to be split
oi redaktion ${workspace[@]+"${workspace[@]}"} --store "$store" --actor "$actor" ${OI_STARTER_REDAKTION_ARGS:-}
