# Technische Kompatibilitätskorrektur vor der ersten B-Goldmessung

Im ersten abgeschlossenen Extraktionslauf 41465586638 wurden A und C vollständig
gemessen. B wurde nach HTTP 400 im Fixture-Smoke blockiert (0/8 PDFs, 0/96
Goldstellen); keinerlei B-Qualitätswerte lagen vor. Diagnose 41467898339 belegt
das echte Plugin ingest-attachment 3.9.0, Apache Tika 3.2.2, und seine JAR-SHA-256.

Die ursprüngliche DSL benutzte `remove_binary=true` im attachment-Prozessor.
Die technische Wiederaufnahme prüft zuerst die originale DSL und sichert die
konkrete HTTP-Fehlermeldung. Nur wenn diese ausdrücklich `remove_binary` als
nicht unterstützten Parameter nennt, darf die Korrektur auf Gold-PDFs laufen.
Die unterstützte DSL entfernt das Binärfeld mit einem nachgeschalteten nativen
`remove`-Prozessor. PDF-Bytes, Tika-Konfiguration und `indexed_chars=-1` bleiben
identisch. Das ist eine Transport-/Ausgabekompatibilität, kein zweiter Extraktor
oder goldgesteuerter Parameterversuch.

Nur B wird nach Fixture und >100000-Zeichen-Smoke erstmals auf den acht
hashidentischen PDFs verarbeitet. A/C-Volloutputs und Modelldigests werden aus
dem bestehenden Experiment-Release übernommen; ihre vollständigen Ergebnisbytes
und bisherigen Qualitätswerte müssen unverändert bleiben. Alte Releases und
Fehlversuche werden nicht überschrieben. Keine Modelle werden neu geladen.
