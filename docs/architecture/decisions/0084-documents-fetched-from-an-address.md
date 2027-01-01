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
   Dieselbe Regel gilt für Dokumente, die über ihre Adresse geholt werden: Hat der Arbeitsbereich etwas unter dieser Adresse
   gesperrt oder dessen Text gelöscht, bleibt auch der neue Abruf dort. Die Liste vor der Freigabe zeigt das noch nicht, das
   Ergebnis nennt es.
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

## Nachtrag vom 31.12.2026: bisheriges Recht

- Mit der Rolle `recht` holt derselbe Weg den Gesetzestext vor einer Änderung: nur Seiten von gesetze-im-internet.de und ihre
  Kopien im Web-Archiv (`web.archive.org`). Der Name des Gesetzes gehört zur freigegebenen Liste.
- Im Fall ist es ein Hinweis, dessen Fundweg Gesetz, Tag der Archivkopie und Abruftag nennt; kein Schritt am
  Datenbankschema. Es zählt nicht als Stellungnahme oder Fassung, nicht im Fallvergleich und nicht als Quellenmarke. Sein
  Inhalt steht nicht im Fallpaket. Es gehört aber zum Fall: Ist es als Ganzes gesperrt, entsteht kein Paket, bis die Sperre aufgehoben oder es aus
  dem Fall genommen ist.
  Der Abruftag ist kein Datum des Dokuments.
- Der Stand, den ein Gesetz von sich nennt, ist Wortlaut des Dokuments. Er steht weder im Fall noch in der Ausgabe von `holen`,
  `datei` und `liste`, sondern wird beim Anzeigen aus der Fassung gelesen, die dann gezeigt werden darf. Sperre und Löschung treffen ihn so
  wie jeden anderen Satz. Ist er nicht sicher ganz lesbar, wird keiner genannt.
- Vom Web-Archiv wird die unveränderte Kopie geholt (`id_` in der Adresse). Eine Seite mit Zusätzen des Archivs und eine andere
  Seite als die gewünschte werden nicht gespeichert. Der Tag der Kopie stammt aus der Adresse, die das Archiv wirklich geliefert hat.
- Beide Schreibweisen einer Archivadresse gelten beim Vergleichen als gleich: für Fußnoten, Sperren und Vorbehalte.
- Ein Vorbehalt gegen KI, den das Programm in diesem Arbeitsbereich oder im öffentlichen Bereich gespeichert hat, gilt auch für
  Archivkopien der Seite, die unter ihrer Archivadresse gespeichert sind, gleich was zuerst da war. Für gesetze-im-internet.de gilt er
  mit und ohne `www`, auch für die Seite selbst. Umgekehrt gilt ein Vorbehalt der Kopie nicht für die Seite selbst. Das Programm nutzt dafür nur, was es schon
  gespeichert hat, und fragt die Originalseite nicht zusätzlich ab.
- Eine von Hand gespeicherte Seite kommt nach den Regeln für Dateien (ADR-072) hinein: privat, für Claude nur mit ausdrücklichem
  Ja; das Kommando verlangt diese Entscheidung vor dem Speichern, weil sie für die Datei nicht nachgeholt werden
  kann. Liegt die Datei schon im Bestand, gelten ihre Regeln weiter; darf Claude sie trotz eines Neins lesen, sagt das Kommando es.
  Ist für die angegebene Seite ein Vorbehalt gespeichert, der bei der vorhandenen Datei nicht wirken würde, lehnt das Kommando sie ab.
  Ihre Adresse ist eine Angabe und nicht geprüft; ein Zitat daraus nennt deshalb keinen Tag.
- **Grenzen:** Das Programm prüft nicht, ob die Kopie vor dem Inkrafttreten liegt oder ob ein anderes Gesetz die Vorschrift
  dazwischen geändert hat. Der Text ist nicht die amtliche Verkündung. Wurde die Originalseite nie abgerufen, kennt das
  Programm deren Vorbehalt nicht; dann zählt nur, was es bei der Archivkopie findet. Dasselbe gilt, wenn der Vorbehalt nur in einem anderen
  Arbeitsbereich privat gefunden wurde. War eine von Hand gespeicherte Datei schon ohne ihre Adresse im Bestand und wird der
  Vorbehalt erst gefunden, nachdem sie in den Fall kam, wirkt er für diese Datei nicht.

## Verhältnis zu früheren Entscheidungen

- **ADR-071, geändert:** Der öffentliche Bereich nimmt nicht mehr nur Dokumente eingetragener, geprüfter Quellen auf,
  sondern auch freigegebene Einzeladressen und alles, was die Anschlüsse eines Falls holen.
- **ADR-064 (geplant), Abweichung:** Er verlangt dort geklärte Rechte zur Veröffentlichung. Hier liegen auch fremde Werke,
  die nur zitiert werden dürfen.
- **ADR-067, ergänzt:** Maschinenlesbare Vorbehalte erkennt das Programm selbst, je Adresse.
- **ADR-075 (geplant), Ausnahme:** Er verlangt eine geprüfte Liste erlaubter Quellen. Hier wird stattdessen der einzelne
  Auftrag freigegeben. Beim Bau von ADR-075 bekommt dieser Weg eine eigene Erlaubnis je Arbeitsbereich.
- **ADR-039 und ADR-072:** unverändert angewendet.
