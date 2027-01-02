#!/bin/bash
# Starts the Redaktion on macOS without typing: asks in a dialog which area to open (the public area, one of
# the store's private workspaces, or a new workspace with its protection level) and opens the browser.
#
#     scripts/redaktion-starten.sh STORE_DIR [ACTOR]
#
# For a double click, put a two-line file NAME.command on the desktop that calls this script with the store.
# The window this runs in is the running Redaktion; closing it (or Ctrl+C) ends it. The dialogs only choose
# arguments of ``open-intelligence workspace`` and ``open-intelligence redaktion``; every rule stays there.
# OI_STARTER_ANSWERS (a file, one answer per line) replaces the dialogs and prints what they would offer,
# for tests and for other systems. OI_STARTER_PYTHON: an interpreter that has the package, instead of uv.
# If scripts/claude-schluessel.sh was used, the key of the model goes from the Keychain to the Redaktion through a pipe
# (OI_MODEL_KEY_FD names its descriptor): never an argument, an environment variable, a file or a line printed here.
# OI_STARTER_SECURITY: another program instead of /usr/bin/security (tests).
set +x
set -uo pipefail
export PATH="${HOME:+$HOME/.local/bin:}/opt/homebrew/bin:/usr/local/bin:$PATH"
store="${1:?usage: redaktion-starten.sh STORE_DIR [ACTOR]}"
actor="${2:-Jutta}"
here="$(cd "$(dirname "$0")/.." && pwd)"
public="Öffentlicher Bereich"
new="Neuer Arbeitsbereich …"
strict="  (keine externe KI)"
plain() { printf '%s' "$1" | tr '"\\' "'/"; }      # a text as a dialog shows it: no quote ends the dialog's text

if [ -n "${OI_STARTER_PYTHON:-}" ]; then python=("$OI_STARTER_PYTHON"); oi=("$OI_STARTER_PYTHON" -m open_intelligence)
else python=(uv run --project "$here" python); oi=(uv run --project "$here" open-intelligence); fi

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
    [ -n "${OI_STARTER_ANSWERS:-}" ] || osascript -e "display dialog \"$(plain "$1")\" buttons {\"OK\"} default button 1 with title \"Redaktion\" with icon caution" >/dev/null 2>&1
}

if [ -z "${OI_STARTER_PYTHON:-}" ] && ! command -v uv >/dev/null; then
    tell "Das Programm „uv“ wurde nicht gefunden. Die Redaktion wurde nicht gestartet."
    exit 2
fi
if [ ! -d "$store" ]; then
    tell "Den Bestand $store gibt es nicht. Die Redaktion wurde nicht gestartet."
    exit 2
fi
# ``workspace list`` ends with 1 when there is no workspace yet; what counts is that it answers with its list.
listed="$("${oi[@]}" workspace list --store "$store" --actor "$actor" --json 2>/dev/null)"
if ! labels="$(printf '%s' "$listed" | "${python[@]}" -c '
import json, sys
for w in json.load(sys.stdin)["workspaces"]:
    print(w["label"] + (sys.argv[1] if w["protection"] == "keine_externe_ki" else ""))' "$strict" 2>/dev/null)"; then
    tell "Der Bestand $store lässt sich nicht lesen. Die Redaktion wurde nicht gestartet."
    "${oi[@]}" workspace list --store "$store" --actor "$actor" || true      # says why, in this window
    exit 2
fi

items="\"$public\""
offered="$public"
while IFS= read -r label; do
    [ -n "$label" ] || continue
    items="$items, \"Arbeitsbereich: $label\""
    offered="$offered|Arbeitsbereich: $label"
done <<<"$labels"
items="$items, \"$new\""
[ -n "${OI_STARTER_ANSWERS:-}" ] && echo "Auswahl: $offered|$new"
choice="$(answer "choose from list {$items} with title \"Redaktion\" with prompt \"Was möchtest du öffnen?\nBestand: $(plain "$store")\" default items {\"$public\"} OK button name \"Öffnen\" cancel button name \"Abbrechen\"")"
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
    case "$name" in -*)
        tell "Der Arbeitsbereich wurde nicht angelegt: Der Name beginnt mit einem Buchstaben oder einer Ziffer."
        exit 2 ;;
    esac
    level="$(answer 'choose from list {"Standard", "Keine externe KI"} with title "Neuer Arbeitsbereich" with prompt "Schutzstufe. Sie lässt sich später nur strenger machen.\n\nStandard: Texte dürfen an eine externe KI gehen, wenn die Quelle es erlaubt und du es einschaltest.\nKeine externe KI: nichts aus diesem Arbeitsbereich geht je an eine externe KI." default items {"Keine externe KI"} OK button name "Anlegen" cancel button name "Abbrechen"')"
    case "$level" in
        "Standard") protection=standard ;;
        "Keine externe KI") protection=keine_externe_ki ;;
        *) echo "Abgebrochen. Es wurde nichts angelegt."; exit 0 ;;
    esac
    if ! made="$("${oi[@]}" workspace create "$name" --protection "$protection" --store "$store" --actor "$actor" 2>&1)"; then
        tell "Der Arbeitsbereich wurde nicht angelegt: $(printf '%s' "$made" | tail -1)"
        exit 2
    fi
    workspace=(--workspace "$name")
elif [ "$choice" != "$public" ]; then
    label="${choice#Arbeitsbereich: }"
    workspace=(--workspace "${label%"$strict"}")
fi

echo "Die Redaktion läuft, solange dieses Fenster offen ist. Zum Beenden das Fenster schließen."
security="${OI_STARTER_SECURITY:-/usr/bin/security}"
account="${USER:-$(id -un)}"
unset OI_MODEL_KEY_FD
if [ -f "${OI_MODEL_SETTINGS:-$HOME/.config/open-intelligence/modell.conf}" ] \
        && "$security" find-generic-password -s open-intelligence-claude -a "$account" >/dev/null 2>&1; then
    exec 4< <("$security" find-generic-password -s open-intelligence-claude -a "$account" -w 2>/dev/null)
    export OI_MODEL_KEY_FD=4
fi
# the key of the Bundestag's interface, for the page „Gesetze“, the same way (scripts/bundestag-schluessel.sh)
unset OI_DIP_KEY_FD
if "$security" find-generic-password -s open-intelligence-dip -a "$account" >/dev/null 2>&1; then
    exec 5< <("$security" find-generic-password -s open-intelligence-dip -a "$account" -w 2>/dev/null)
    export OI_DIP_KEY_FD=5
fi
# the key of the Lobbyregister, for the new documents of a case (scripts/bundestag-schluessel.sh lobbyregister)
unset OI_REGISTER_KEY_FD
if "$security" find-generic-password -s open-intelligence-lobbyregister -a "$account" >/dev/null 2>&1; then
    exec 6< <("$security" find-generic-password -s open-intelligence-lobbyregister -a "$account" -w 2>/dev/null)
    export OI_REGISTER_KEY_FD=6
fi
# exec: this window's process is the Redaktion itself, so whatever ends the one ends the other
# shellcheck disable=SC2086  # the extra arguments are meant to be split
exec "${oi[@]}" redaktion ${workspace[@]+"${workspace[@]}"} --store "$store" --actor "$actor" ${OI_STARTER_REDAKTION_ARGS:-}
