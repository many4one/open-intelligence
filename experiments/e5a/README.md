# E5a: Snapshot zugelassen, technischer Abbruch im ersten Bewertungsbatch

Aktueller [Ergebnis- und Kostenbericht](quality/RESULTS.md):
`gpt-5.4-mini-2026-03-17` bestand den einzigen synthetischen Inferenztest trotz
des früheren GET-404. Seine Zulassung wurde vor der regulären Bewertung separat
festgeschrieben. Der erste reguläre Batch lieferte jedoch nur 18 von 20
verlangten Bewertungen. Gemäß unveränderter Registrierung wurde die Ausführung
gestoppt: keine kostenpflichtige Reparatur, keine ergänzten Scores und kein Gold.

**Technisches No-Go für die unveränderte Ausführung; Retrievalqualität nicht
beurteilbar.** 2 tatsächliche Inferenz-HTTP-Versuche einschließlich Probe,
8754 Eingabe-/1833 Ausgabetokens, Kosten **0,01481400 USD**, Restbudget
**1,98518600 USD**. Vollständige Qualitätsläufe: **0/1**. E5b wurde nicht begonnen.

## Registrierung, neue Autorisierung und Zulassung

- [Ursprüngliche Methode](registration.json) und [Prompt](prompt.txt) bleiben bytegleich zu Commit `186a9853a948e36a4de3da4c9f2bff910d01e9f9`.
- [MODEL_AUTHORIZATION.json](MODEL_AUTHORIZATION.json), Commit `d0a13c68362480c3c1cf374276ed42b9583b3139`, dokumentiert die ausdrückliche Freigabe für einen synthetischen Snapshot-Test und ausschließlich bei expliziter Nichtverfügbarkeit den Alias. Gesamtbudget weiterhin 2 USD/24 tatsächliche HTTP-Versuche.
- [MODEL_ADMISSION.json](MODEL_ADMISSION.json), Commit `2a2c2c29f6dc06f4ee8f0ec3eee55dc3dee3a8d8`, legt den erfolgreichen Snapshot vor der ersten regulären Bewertung fest. Kein Alias oder größeres Modell verwendet.

[results/](results/) enthält den historischen Eingabe-/GET-Metadatenblocker.
Er ist durch die neue Inferenzfreigabe und erfolgreiche Probe überholt.
[quality/](quality/) enthält die aktuelle, vollständige HTTP-/Kostenprovenienz
und den technischen Abbruch. Die alten BLOCKED-Nachweise bleiben als Historie
erhalten und sind keine aktuellen Qualitätsresultate.

## Isolierte Umsetzung und Prüfung

Alle 87/160/113 E1-B-Kandidaten und Texte wurden erneut gegen die eingefrorenen
Hashes geprüft. Kandidatenbildung verwendet ausschließlich die unveränderten
reinen Funktionen aus der mitgelieferten, gepinnten E1-Quelldatei. Keine neue
Suche, Queries, Embeddings oder Dokumentkandidaten.

`budget.py` umschließt den bestehenden OpenAI-kompatiblen HTTP-Adapter.
Vor jedem POST sind Request und konservative vollständige Kostenreserve
atomar gesichert, auch für Retries und Parameter-Fallbacks. Ungeklärte Versuche
behalten ihre Reserve. Token-/Kostenlimits, exakte Evidenzprüfung, vollständige
Bewertungen und bestehende RRF-Ties werden technisch erzwungen. Der erste
unvollständige Batch wurde abgewiesen; der Terminalstatus verhindert einen
weiteren regulären Start.

26 synthetische Tests bestanden lokal und in Actions, ohne reale Modell- oder
Netzwerkaufrufe. Bereits gespeicherte erfolgreiche Antworten können ohne neue
Inferenz wiederverwendet werden. Neue Inferenz ist auch mit festem Snapshot
und Temperatur 0 nicht als byteidentisch nachgewiesen.

```sh
python3 -m unittest discover -s experiments/e5a -p 'test_*.py' -v
```

Requests, Antworten, Modellkennung, Parameter, Zeitpunkte, Systemmetadaten,
Tokenkosten und Prüfsummen sind dauerhaft im Branch gesichert, ohne Schlüssel
oder Authorization-Header. Kein Merge, keine Produktiv-/Goldänderung,
OpenSearch-Installation, neue Modellgewichte oder E5b. PR #75 bleibt Draft.
