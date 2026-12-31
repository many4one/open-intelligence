# ADR-084: Dokumente von einer Internetadresse einsammeln

Status: **Accepted** (angenommen von der Eigentümerin am 30.12.2026)

Anlass: Netzquellen für Artikel werden heute einzeln von Hand geladen und eingelesen (Artikel 3: rund 45). Dabei fehlten
Adressen, und Daten waren falsch. Ziel der Eigentümerin: Eine Recherche holt alle neuen Funde in den Bestand, damit jedes
Zitat am gespeicherten Original geprüft werden kann.

## Entscheidung

1. **Ein Mensch gibt den Abruf frei.** Geholt werden genau die genannten Adressen, einzeln oder als Liste. Nennt eine
   Claude-Sitzung sie, sieht die Eigentümerin vorher die vollständige Liste und gibt sie einmal im Ganzen frei. Eine Adresse
   darf keinen Text aus privaten Unterlagen enthalten. Das Programm folgt keinen Links und startet nie von selbst.
2. **Verbietet die Seite den Abruf, wird nichts geholt.** Vor jedem Abruf und jeder Weiterleitung gilt die robots.txt, auch
   die verlangte Wartezeit. Anmeldung, Bezahlschranke, Bot-Prüfung und Zustimmungsseite werden nie umgangen. Geholt wird nur
   über https und nur aus dem öffentlichen Internet, nie aus dem eigenen Netz.
3. **Der öffentliche Bereich ist der Normalfall.** Öffentlich heißt: für alle Arbeitsbereiche dieses Programms sichtbar,
   nicht im Internet veröffentlicht. Privat bleibt ein Dokument, wenn die Eigentümerin es so kennzeichnet oder wenn der
   Auftrag aus einem Arbeitsbereich mit strengerer Schutzstufe kommt. **Geändert am 30.12.2026 (Entscheidung der
   Eigentümerin: was aus dem Internet geholt wird, gilt als öffentlich):** Das gilt auch für Dokumente von bundestag.de und
   den Seiten der Ministerien. Als ganzes Dokument werden Stellungnahmen von dort weiterhin nie weitergegeben. Seit
   demselben Tag gilt es ebenso für alles, was die Anschlüsse eines Falls holen: Anhörungen, Verbändebeteiligung,
   Bundestagsdokumente, Lobbyregister und Referentenentwürfe. Im Arbeitsbereich bleibt dort außerdem, was er selbst gesperrt
   oder dessen Text er gelöscht hat, auch als neue Fassung (`cases/destination.py`). Zwei Grenzen: Gibt die Quelle einer
   neuen Fassung eine neue Nummer (Anhörungen auf bundestag.de), gilt sie als neues Dokument. Und wer ein ganzes Dokument
   löscht, sperrt es damit nicht; ein neuer Abruf legt es in den öffentlichen Bereich. Schon privat Gespeichertes bleibt
   liegen; erst ein neuer Abruf legt es auch in den öffentlichen Bereich.
4. **Weitergegeben werden Zitate.** Das ganze Dokument geht nur hinaus, wenn die Eigentümerin dafür eine Erlaubnis einträgt
   und die Quelle es nicht verbietet. Als amtliches Werk gilt ein so geholtes Dokument nicht von selbst.
5. **Claude darf es lesen, außer die Quelle verbietet es.** Als Verbot zählen ein eingetragenes Verbot (ADR-067) und ein
   maschinenlesbarer Vorbehalt, den das Programm beim Abruf findet: gegen Text- und Data-Mining oder in der robots.txt gegen
   KI-Dienste für diese Adresse. Das Programm gibt den Text dann an keine externe KI heraus, auch nicht aus früher
   gespeicherten Fassungen derselben Adresse. Ein Modell auf dem eigenen Rechner bleibt erlaubt. **Ergänzt am 30.12.2026
   (Entscheidung der Eigentümerin):** Schließt die robots.txt nur andere KI-Dienste aus und erlaubt Claude ausdrücklich (eine
   Gruppe mit Claudes Namen und einer Allow-Zeile für diese Adresse, kein Name von Claude ausgeschlossen), darf Claude den
   Text lesen, und zwar nur über die Schnittstelle von Anthropic. Andere externe Modelle bekommen ihn nicht. Ein
   Vorbehalt an anderer Stelle oder ein früher gefundener gilt weiter.
6. **Gespeichert wird, was nachweisbar ist:** gewünschte und tatsächliche Adresse, Abrufzeit, Prüfsumme und die Grundlage der
   Entscheidung aus Punkt 5. Titel, Verfasser und Datum gelten als Angabe der Seite. Fehlt das Datum, bleibt es leer; der
   Tag des Abrufs ersetzt es nie.
7. **Danach ist es lesbar.** Textfassung und Zuordnung zum Fall entstehen im selben Schritt.
8. **Was nicht klappt, steht in einer privaten Liste** beim Fall, mit Adresse und Grund, auch eine Seite ohne lesbaren Text.
9. **Holt ein neuer Auftrag dieselbe Adresse und ist die Datei anders, entsteht eine neue Fassung.** Die alte bleibt, und
   Zitate daraus gelten weiter für die alte. Das Programm beobachtet Seiten nicht von selbst.

## Was gleich bleibt

- Von Hand eingelesene Dateien bleiben privat; Claude liest sie nur mit ausdrücklicher Erlaubnis (ADR-072).
- Jede Übergabe an ein externes Modell braucht weiter die Zustimmung für den Lauf (ADR-039).
- Liegt dieselbe Datei mehrfach im Bestand, gilt für alle Kopien die strengste Regel. Ein neuer Abruf hebt eine alte Sperre
  nicht auf und kann eine neue bringen. Das Programm meldet beides für den Arbeitsbereich des Auftrags und löscht nichts.

## Folgen und Grenzen

- Jeder Arbeitsbereich sieht, welche öffentlichen Quellen gesammelt wurden. Eine Löschung oder Sperre dort wirkt überall.
- Manche Seiten lassen sich nicht holen. Sie werden weiter von Hand geladen und eingelesen.
- Manche Medien schließen KI-Dienste aus. Ihre Texte lassen sich speichern und von Hand zitieren, aber das Programm gibt sie
  Claude nicht. Dass eine Claude-Sitzung die Seite nicht selbst im Netz öffnet, ist eine Arbeitsregel, keine technische Sperre.
- Das Programm liest keine Nutzungsbedingungen. Es kennt nur eingetragene Verbote und maschinenlesbare Vorbehalte.
- Der Betreiber einer Seite sieht Netzadresse des Rechners, Zeitpunkt und abgerufene Seiten und kann daraus auf das Thema
  schließen. Genannt wird nur der Programmname, ohne Link auf das GitHub-Projekt.
- Findet ein privater Auftrag einen Vorbehalt, schützt er auch die öffentliche Kopie derselben Adresse. Liegt dort keine,
  bleibt der Vorbehalt im Arbeitsbereich, damit die Adresse nicht bekannt wird.
- In der robots.txt erkennt das Programm nur KI-Dienste, die in seiner Liste stehen. Lässt sich ein Vorbehalt nicht prüfen,
  wird nichts gespeichert.
- Berichte, die schon mit einem externen Modell entstanden sind, bleiben bestehen, wenn später ein Vorbehalt dazukommt.
- Bei Webseiten kann sich die Datei ändern, obwohl der Artikel gleich blieb.
- Die Adresse beweist, woher das Dokument stammt, nicht, dass sein Inhalt stimmt.
- Runde Klammern in einer Adresse gelten beim Vergleichen als gleich, ob sie als `(03)` oder `%2803%29` geschrieben sind: für
  Fußnoten, Sperren und Vorbehalte (31.12.2026). Abgerufen und gespeichert wird die Adresse so, wie sie angegeben war.

## Verhältnis zu früheren Entscheidungen

- **ADR-071, geändert:** Der öffentliche Bereich nimmt nicht mehr nur Dokumente eingetragener, geprüfter Quellen auf,
  sondern auch freigegebene Einzeladressen und alles, was die Anschlüsse eines Falls holen.
- **ADR-064 (geplant), Abweichung:** Er verlangt dort geklärte Rechte zur Veröffentlichung. Hier liegen auch fremde Werke,
  die nur zitiert werden dürfen.
- **ADR-067, ergänzt:** Maschinenlesbare Vorbehalte erkennt das Programm selbst, je Adresse.
- **ADR-075 (geplant), Ausnahme:** Er verlangt eine geprüfte Liste erlaubter Quellen. Hier wird stattdessen der einzelne
  Auftrag freigegeben. Beim Bau von ADR-075 bekommt dieser Weg eine eigene Erlaubnis je Arbeitsbereich.
- **ADR-039 und ADR-072:** unverändert angewendet.
