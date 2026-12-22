#!/bin/bash
# Makes a practice store: a private workspace "uebung" with the three invented documents of examples/uebung/
# and a case "musterrente" that holds them. Everything in it is invented; nothing is fetched from the network.
#
#     scripts/uebungsbestand-anlegen.sh NEW_STORE_DIR [ACTOR]
#
# Refuses a directory that already exists, so it can never touch a store that is in use.
set -euo pipefail
store="${1:?usage: uebungsbestand-anlegen.sh NEW_STORE_DIR [ACTOR]}"
actor="${2:-Jutta}"
here="$(cd "$(dirname "$0")/.." && pwd)"
if [ -e "$store" ]; then
    echo "Den Ordner $store gibt es schon. Der Übungsbestand wird nur in einem neuen Ordner angelegt." >&2
    exit 2
fi
oi() {  # OI_STARTER_PYTHON: an interpreter that has the package, instead of uv (tests)
    if [ -n "${OI_STARTER_PYTHON:-}" ]; then "$OI_STARTER_PYTHON" -m open_intelligence "$@" --store "$store" --actor "$actor"
    else uv run --project "$here" open-intelligence "$@" --store "$store" --actor "$actor"; fi
}

oi workspace create uebung --protection standard >/dev/null
add() {  # file, title, author, date, role, label
    local sha
    sha="$(oi originals import "$here/examples/uebung/$1" --workspace uebung --title "$2" --author "$3" --date "$4" \
           --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["sha256"])')"
    oi case add musterrente "$sha" --workspace uebung --role "$5" --label "$6" >/dev/null
    oi knowledge text prepare "$sha" --workspace uebung >/dev/null      # the text version quotes are checked against
}
oi case create musterrente --workspace uebung --title "Übung: Musterrente" \
    --question "Welche Forderungen der Verbände finden sich im Entwurf wieder?" >/dev/null
add 01-referentenentwurf-musterrente.md "Referentenentwurf: Gesetz zur Stärkung der Musterrente (Übung)" \
    "Ministerium für Beispielwesen des Landes Musterland" 2031-03-03 target "Referentenentwurf"
add 02-stellungnahme-versichererverband.md "Stellungnahme des Verbands Musterländischer Versicherer (Übung)" \
    "Verband Musterländischer Versicherer e. V." 2031-01-12 source "Versichererverband"
add 03-stellungnahme-verbraucherinitiative.md "Stellungnahme der Verbraucherinitiative Musterland (Übung)" \
    "Verbraucherinitiative Musterland e. V." 2031-01-20 source "Verbraucherinitiative"
oi documents process --workspace uebung --all >/dev/null
echo "Übungsbestand angelegt: $store (Arbeitsbereich „uebung“, Fall „musterrente“, drei erfundene Dokumente)."
