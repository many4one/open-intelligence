#!/bin/bash
# The commands of a flowing text (ADR-082) for one store and workspace: the stub, the verbatim claims, the writer
# and the checker with a model, and the decision on each proposal.
#
#     scripts/fliesstext.sh STORE_DIR WORKSPACE COMMAND [ARGUMENTS…]
#
# COMMAND and ARGUMENTS are those of ``python -m open_intelligence.redaktion.fliesstext_cli`` (--help lists
# them); every rule stays there. For ``schreiben`` and ``pruefen`` the model is read from the settings file that
# scripts/claude-schluessel.sh wrote ($OI_MODEL_SETTINGS, default ~/.config/open-intelligence/modell.conf): only
# that file counts, model variables of the calling shell are dropped. The key is read from the macOS Keychain
# only when an order is really to be sent (not with --schaetzen or anything that begins like it), and only when
# the settings name the Anthropic API at its one address (the two fixed lines claude-schluessel.sh writes): the
# key of that API goes to no other address. It is handed to the one process that sends it, in its environment:
# it is never an argument, never printed and never written to a file.
# Not settled here: the calling shell chooses the settings file ($OI_MODEL_SETTINGS), and so its prices.
# What this does not protect against: while that process runs, programs of the same user can read its
# environment; and /usr/bin/security reads the Keychain entry without asking again.
# OI_STARTER_PYTHON: an interpreter that has the package, instead of uv. OI_STARTER_ACTOR: the name recorded
# (default Jutta). OI_STARTER_SECURITY: another program instead of /usr/bin/security (tests).
set +x  # never trace: a trace would print the key
set -uo pipefail
export PATH="${HOME:+$HOME/.local/bin:}/opt/homebrew/bin:/usr/local/bin:$PATH"
if [ "$#" -lt 3 ]; then
    echo "So wird es aufgerufen: scripts/fliesstext.sh ORDNER-DES-BESTANDS ARBEITSBEREICH KOMMANDO [ANGABEN …]" >&2
    echo "Die Kommandos zeigt: scripts/fliesstext.sh ORDNER-DES-BESTANDS ARBEITSBEREICH --help" >&2
    exit 2
fi
store="$1"
workspace="$2"
command="$3"
shift 3
key_provider="anthropic"
key_address="https://api.anthropic.com/v1"
actor="${OI_STARTER_ACTOR:-Jutta}"
here="$(cd "$(dirname "$0")/.." && pwd)"
security="${OI_STARTER_SECURITY:-/usr/bin/security}"
settings="${OI_MODEL_SETTINGS:-$HOME/.config/open-intelligence/modell.conf}"
# only the settings file says which model is asked, at which address and at which prices
unset OI_MODEL_API_KEY OI_TRUSTED_MODEL_ENDPOINTS OI_MODEL_PRICES OI_MODEL OI_MODEL_BASE_URL OI_MODEL_PROVIDER \
      OI_MODEL_PRICE_INPUT_PER_MTOK OI_MODEL_PRICE_OUTPUT_PER_MTOK OI_MODEL_MAX_OUTPUT_TOKENS OI_MODEL_TIMEOUT

if [ -n "${OI_STARTER_PYTHON:-}" ]; then python=("$OI_STARTER_PYTHON")
else python=(uv run --project "$here" python); fi
if [ -z "${OI_STARTER_PYTHON:-}" ] && ! command -v uv >/dev/null; then
    echo "Das Programm „uv“ wurde nicht gefunden." >&2
    exit 2
fi
if [ ! -d "$store" ]; then
    echo "Den Bestand $store gibt es nicht." >&2
    exit 2
fi

with_key=no
if [ "$command" = schreiben ] || [ "$command" = pruefen ]; then
    if [ ! -f "$settings" ]; then
        echo "Das Modell ist noch nicht eingerichtet. Rufe zuerst scripts/claude-schluessel.sh auf." >&2
        exit 2
    fi
    number=0
    # read line by line and never run as a script: a line is NAME=value with one of the names below
    while IFS= read -r line || [ -n "$line" ]; do
        number=$((number + 1))
        case "$line" in ''|'#'*) continue ;; esac
        name="${line%%=*}"
        if [ "$name" = "$line" ] || ! [[ "$name" =~ ^[A-Z][A-Z0-9_]*$ ]]; then
            # no name to say: the line itself is not repeated, it could be something secret
            echo "Zeile $number der Datei $settings ist keine Einstellung (NAME=Wert)." >&2
            exit 2
        fi
        case "$name" in
            OI_MODEL|OI_MODEL_BASE_URL|OI_MODEL_PROVIDER|OI_MODEL_PRICE_INPUT_PER_MTOK|OI_MODEL_PRICE_OUTPUT_PER_MTOK|OI_MODEL_MAX_OUTPUT_TOKENS|OI_MODEL_TIMEOUT)
                export "$name=${line#*=}" ;;
            *)
                echo "Die Zeile $name gehört nicht in diese Datei ($settings)." >&2
                exit 2 ;;
        esac
    done <"$settings"
    case "${OI_MODEL:-}" in [sS][kK]-*)
        # a key pasted where the name of the model belongs: never repeated, never handed on as a name
        echo "In der Datei $settings steht als Name des Modells etwas, das wie ein Schlüssel aussieht." >&2
        echo "Rufe scripts/claude-schluessel.sh auf und trage den Namen des Modells ein." >&2
        exit 2 ;;
    esac
    with_key=yes
    for argument in "$@"; do
        # an estimate sends nothing and needs no key; whatever begins like --schaetzen is no order with a key
        case "$argument" in --sch*) with_key=no ;; esac
    done
    if [ "$with_key" = yes ] && { [ "${OI_MODEL_PROVIDER:-}" != "$key_provider" ] \
            || [ "${OI_MODEL_BASE_URL:-}" != "$key_address" ]; }; then
        # the key of the Anthropic API goes to that API only
        with_key=no
        echo "Hinweis: Der Schlüssel wird nur an $key_address gegeben. In der Datei $settings steht ein anderer" >&2
        echo "Anbieter oder eine andere Adresse; dieser Auftrag läuft ohne Schlüssel." >&2
    fi
fi

run=("${python[@]}" -m open_intelligence.redaktion.fliesstext_cli "$command" "$@" --store "$store"
     --workspace "$workspace" --actor "$actor")
if [ "$with_key" = yes ]; then
    account="${USER:-$(id -un)}"
    # the key goes from the Keychain into the environment of the one process below, and nowhere else
    if key="$("$security" find-generic-password -s open-intelligence-claude -a "$account" -w 2>/dev/null)" \
            && [ -n "$key" ]; then
        OI_MODEL_API_KEY="$key" exec "${run[@]}"
    fi
fi
# without a key the program itself says that none is set up, and sends nothing
exec "${run[@]}"
