#!/bin/bash
# Makes a practice store: a private workspace "uebung" with the three invented documents of examples/uebung/,
# a case "musterrente" that holds them, four verbatim claims (A1 to A4) and the stub of a flowing text
# "musterrente-bericht" to try the writer and the checker on (scripts/fliesstext.sh). Everything in it is
# invented; nothing is fetched from the network.
#
#     scripts/uebungsbestand-anlegen.sh NEW_STORE_DIR [ACTOR]
#
# Refuses a directory that already exists, so it can never touch a store that is in use; to make the practice
# store anew, move the old folder away first. OI_STARTER_PYTHON: an interpreter that has the package, instead of uv.
set -euo pipefail
store="${1:?usage: uebungsbestand-anlegen.sh NEW_STORE_DIR [ACTOR]}"
actor="${2:-Jutta}"
here="$(cd "$(dirname "$0")/.." && pwd)"
if [ -e "$store" ]; then
    echo "Den Ordner $store gibt es schon. Der Übungsbestand wird nur in einem neuen Ordner angelegt." >&2
    exit 2
fi
if [ -n "${OI_STARTER_PYTHON:-}" ]; then python=("$OI_STARTER_PYTHON"); run=("$OI_STARTER_PYTHON" -m open_intelligence)
else python=(uv run --project "$here" python); run=(uv run --project "$here" open-intelligence); fi
oi() { "${run[@]}" "$@" --store "$store" --actor "$actor"; }
fl() { "${python[@]}" -m open_intelligence.redaktion.fliesstext_cli "$@" --store "$store" --workspace uebung --actor "$actor"; }
# the folder is new and ours: a step that fails takes it away again, so the next try starts clean
trap 'code=$?; [ "$code" = 0 ] || { rm -rf "$store"; echo "Der Übungsbestand wurde nicht angelegt; $store wurde wieder entfernt." >&2; }' EXIT

oi workspace create uebung --protection standard >/dev/null
add() {  # file, title, author, date, role, label
    local sha
    # --allow-external-processing: these three texts are invented, so they may go to a model outside this
    # machine; without it the guard refuses every order of the writer and the checker to such a model
    sha="$(oi originals import "$here/examples/uebung/$1" --workspace uebung --title "$2" --author "$3" --date "$4" \
           --allow-external-processing --json | "${python[@]}" -c 'import json,sys; print(json.load(sys.stdin)["sha256"])')"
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
# four verbatim claims (A1 to A4), each checked against the stored text, and the stub the writer starts from
quote() { fl zitat-anlegen --case musterrente --doc "$1" --quote "$2" >/dev/null; }
quote S1 "Die geplante Kostengrenze lehnen wir ab."
quote S1 "Ein staatlich verwalteter Vorsorgefonds ist abzulehnen."
quote S2 "Eine Garantie von 80 Prozent ist vertretbar, wenn die Kosten deutlich sinken."
quote T1 "Der Wechsel zu einem anderen Anbieter ist nach fünf Jahren kostenfrei."
fl anlegen musterrente-bericht --title "Übung: Was die Verbände zur Musterrente fordern" --form bericht >/dev/null
echo "Übungsbestand angelegt: $store (Arbeitsbereich „uebung“, Fall „musterrente“, drei erfundene Dokumente," \
     "vier wörtliche Aussagen (A1 bis A4) und der Fließtext „musterrente-bericht“, der bisher nur aus seinem Titel besteht)."
