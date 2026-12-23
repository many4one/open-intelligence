#!/bin/bash
# Sets up the model for the writer and the checker of a flowing text (scripts/fliesstext.sh): the key of the
# Anthropic API goes into the macOS Keychain, the name of the model and its prices into a small settings file.
#
#     scripts/claude-schluessel.sh
#
# Run by the owner herself, in her own terminal window. The key is asked for by the system tool
# /usr/bin/security with hidden input: it is never an argument, never in a variable of this script, never in a
# file and never printed. The settings file ($OI_MODEL_SETTINGS, default ~/.config/open-intelligence/modell.conf)
# holds the provider, the address, the model and the two prices, and nothing secret.
# To remove the key: the app „Schlüsselbundverwaltung“, entry „open-intelligence-claude“.
# OI_STARTER_SECURITY: another program instead of /usr/bin/security (tests).
set +x  # never trace: a trace would print the key
set -uo pipefail
security="${OI_STARTER_SECURITY:-/usr/bin/security}"
service="open-intelligence-claude"
account="${USER:-$(id -un)}"
settings="${OI_MODEL_SETTINGS:-$HOME/.config/open-intelligence/modell.conf}"

# -- 1. the key ----------------------------------------------------------------------------------------------
store_key=yes
# without -w or -g: asks only whether the entry exists, reads no secret
if "$security" find-generic-password -s "$service" -a "$account" >/dev/null 2>&1; then
    printf 'Es ist schon ein Schlüssel hinterlegt. Ersetzen? (j/N) '
    IFS= read -r reply || reply=""
    case "$reply" in j|J|ja|Ja) ;; *) store_key=no ;; esac
fi
if [ "$store_key" = yes ]; then
    echo "Füge jetzt den Schlüssel ein und drücke Enter. Du siehst dabei nichts; das ist richtig so."
    echo "Der Mac fragt zweimal, auf Englisch: erst „password data for new item“, dann „retype password for new item“."
    echo "Füge den Schlüssel beide Male ein."
    # -w is the last argument and has no value: security itself asks for the key, with hidden input
    if ! "$security" add-generic-password -U -s "$service" -a "$account" -l "Open Intelligence: Claude" -w; then
        echo "Der Schlüssel wurde nicht hinterlegt." >&2
        exit 1
    fi
    echo "Der Schlüssel ist hinterlegt."
fi

# -- 2. the model and its prices -----------------------------------------------------------------------------
current() {  # the value of one line NAME=value of the settings file, if there is one
    [ -f "$settings" ] || return 0
    while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in "$1="*) printf '%s' "${line#*=}"; return 0 ;; esac
    done <"$settings"
}
ask() {  # question, value so far, pattern; Enter keeps the value so far
    local value
    while true; do
        if [ -n "$2" ]; then printf '%s [bisher: %s, mit Enter behalten]: ' "$1" "$2" >&2
        else printf '%s: ' "$1" >&2; fi
        if ! IFS= read -r value; then
            echo >&2
            echo "Abgebrochen. Die Einstellungen wurden nicht geändert." >&2
            exit 1
        fi
        [ -n "$value" ] || value="$2"
        if [[ "$value" =~ ^[sS][kK]- ]]; then
            # a key pasted once more: it is not taken as an answer and not repeated
            echo "Das sieht wie ein Schlüssel aus. Hier gehört er nicht hin. Bitte noch einmal." >&2
            continue
        fi
        if [[ "$value" =~ $3 ]] && [[ "$value" =~ [1-9A-Za-z] ]]; then
            printf '%s' "$value"
            return 0
        fi
        echo "Das passt nicht. Bitte noch einmal." >&2
    done
}
number='^[0-9]+([.][0-9]+)?$'
echo "Jetzt das Modell und seine Preise. Beides steht auf der Preisseite des Anbieters."
echo "Nennt die Preisseite für lange Eingaben einen höheren Preis, trage den höheren ein:"
echo "Die Schätzung rechnet mit genau diesen beiden Preisen."
model_so_far="$(current OI_MODEL)"
case "$model_so_far" in [sS][kK]-*) model_so_far="" ;; esac     # never shown again: see ask
model="$(ask "Name des Modells" "$model_so_far" '^[A-Za-z0-9._:-]+$')" || exit 1
price_in="$(ask "Preis für eine Million Eingabe-Token in US-Dollar (mit Punkt statt Komma)" \
    "$(current OI_MODEL_PRICE_INPUT_PER_MTOK)" "$number")" || exit 1
price_out="$(ask "Preis für eine Million Ausgabe-Token in US-Dollar" \
    "$(current OI_MODEL_PRICE_OUTPUT_PER_MTOK)" "$number")" || exit 1

umask 077
folder="$(dirname "$settings")"
[ -d "$folder" ] || mkdir -p -m 700 "$folder" || { echo "Der Ordner $folder lässt sich nicht anlegen." >&2; exit 1; }
new="$(mktemp "$folder/.modell.XXXXXXXX")" || { echo "Die Einstellungen wurden nicht geschrieben." >&2; exit 1; }
if ! printf '%s\n' "OI_MODEL_PROVIDER=anthropic" "OI_MODEL_BASE_URL=https://api.anthropic.com/v1" "OI_MODEL=$model" \
        "OI_MODEL_PRICE_INPUT_PER_MTOK=$price_in" "OI_MODEL_PRICE_OUTPUT_PER_MTOK=$price_out" >"$new" \
        || ! mv "$new" "$settings"; then
    rm -f "$new"
    echo "Die Einstellungen wurden nicht geschrieben." >&2
    exit 1
fi
echo "Fertig. Der Schlüssel liegt im Schlüsselbund deines Macs; in der Datei $settings stehen nur Modell und Preise."
