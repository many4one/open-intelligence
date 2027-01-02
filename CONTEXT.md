# Open Intelligence

Beobachtet öffentliche Quellen und zeigt einer prüfenden Person, was zu ihren Themen und
Namen neu ist, mit exakter Fundstelle im gespeicherten Original. Ein Strang verfolgt, wie
Gesetze über ihre Fassungen entstehen und wer dazu Stellung genommen hat.

## Gesetzgebung

**Fassung**:
Ein vollständiger Stand eines Gesetzestextes zu einem Zeitpunkt, etwa Referentenentwurf,
Regierungsentwurf oder Gesetzesbeschluss.
_Avoid_: Version, Entwurf (wenn alle Stände gemeint sind)

**Beschlussempfehlung**:
Die Synopse des federführenden Ausschusses: Entwurf und Ausschussbeschlüsse nebeneinander,
Unverändertes nur als „unverändert“. Keine Fassung; sie zeigt, welche Vorschriften der
Ausschuss geändert hat, und ihr Bericht begründet diese Änderungen.

**Ändernder Artikel**:
Ein Artikel eines Mantelgesetzes, der ein anderes Gesetz durch Änderungen ändert. Seine
Paragrafen gehören dem geänderten Gesetz, nicht dem Mantelgesetz.

**Änderung**:
Eine nummerierte Anweisung eines ändernden Artikels („3. § 356b wird wie folgt geändert: …“), die
einen Paragrafen des geänderten Gesetzes ändert, einfügt oder streicht. Genannt mit Artikel und
Nummer („Änderung Nr. 3 in Artikel 1“), wo das Wort allein mehrdeutig wäre. Im Code: `Instruction`.
_Avoid_: Befehl, Änderungsbefehl, Änderungsanweisung, Nummer (ohne Artikel)

**Geänderte Vorschrift**:
Ein Paragraf (oder eine Anlage) eines anderen Gesetzes, den ein ändernder Artikel ändert, benannt
nach Gesetz und Nummer („BGB § 356b“). Wird wie eine Vorschrift über die Fassungen verfolgt; ihr
Inhalt sind die Änderungen, die sie betreffen, nicht ihr geltender Wortlaut.
_Avoid_: Paragraf (ohne Gesetz)

**Maßgabe**:
Eine Vorgabe, mit der der Bundestag einen Entwurf annimmt („mit beigefügten Maßgaben, im Übrigen
unverändert angenommen“). Sie ersetzt oder ergänzt Änderungen oder ändert Vorschriften der vorherigen Fassung; ein
Gesetzesbeschluss, der nur aus Maßgaben besteht, ist keine vollständige Fassung.

**Vorschrift**:
Ein Paragraf innerhalb eines Artikels einer Fassung (Artikel + §); bei Gesetzen ohne Artikel
der Paragraf allein. Absätze sind Fundstellen innerhalb der Vorschrift, keine eigene Einheit.
_Avoid_: Paragraf (ohne Artikel), Abschnitt, Norm

**Anlage**:
Ein Anhang des Gesetzes eines Artikels („Anlage 3 (zu § 23 Absatz 1)“), etwa mit Formeln,
Tabellen oder Ausnahmen. Keine Vorschrift, wird aber wie eine über die Fassungen verfolgt.
_Avoid_: Anhang, Annex

**Begründung**:
Der erläuternde Teil einer Fassung, gegliedert nach „Zu § …“. Gehört zu einer Vorschrift,
ist aber nie Teil ihres Gesetzestextes.

**Zuordnung**:
Die Feststellung, dass Vorschriften (oder Anlagen) in zwei Fassungen dieselbe Regelung sind,
trotz anderer Nummer, Teilung oder Zusammenlegung. Vom System vorgeschlagen, bei Unsicherheit von der
prüfenden Person bestätigt.
_Avoid_: Mapping, Abgleich (das ist der Textvergleich)

**Zustand**:
Wie eine Vorschrift in einer Fassung gegenüber der vorherigen dasteht: neu, geändert,
unverändert oder gestrichen. Geändert heißt: mindestens ein Wort anders, Trennung, Leerraum und
Seitenköpfe nicht gerechnet; ein Leerzeichen, das nur die Textextraktion zwischen dieselben Buchstaben
setzt oder weglässt, zählt nicht. Eine Umnummerierung allein ist keine Änderung. Redaktionell geändert
heißt: nur die Schreibweise ist anders, und zwar nach einer engen Regel (Getrennt- oder
Zusammenschreibung, die gedruckt ist, etwa „zu Grunde“ / „zugrunde“); jede andere Abweichung, auch
eine offene, macht die Vorschrift geändert. Eine geänderte
Vorschrift hat eigene Zustände: neu geändert, geändert, redaktionell geändert, unverändert,
Änderung entfallen (die Fassung ändert sie nicht mehr) und durch Maßgabe geändert; dass eine Änderung einen Paragrafen
streicht, steht in der Änderung, nicht im Zustand.
_Avoid_: gestrichen (für eine geänderte Vorschrift)

**Verlauf**:
Die Stände einer Vorschrift, Anlage oder geänderten Vorschrift über die Fassungen, je Fassung
mit Zustand und Wortvergleich gegenüber der vorherigen; Maßgaben sind darin eingearbeitet.
Eine Umnummerierung beginnt keinen neuen Verlauf; die Zuordnung verbindet die Stände. Eine
Teilung beginnt einen eigenen Verlauf mit Herkunftsangabe, eine Zusammenlegung beendet einen
Verlauf mit Verweis auf das Ziel; ein Verlauf verzweigt sich nie. Fehlt ein Stand in einer
Fassung, gilt der Zustand der nächsten trotzdem gegenüber der unmittelbar vorherigen Fassung.
_Avoid_: Historie, Kette, Entwicklung

## Stellungnahmen

**Akteur**:
Der Lobbyregister-Eintrag, der eine Stellungnahme einreicht, erkannt an seiner Register-ID.
Auftraggeber und im Dokument genannte Mitautoren gehören zum Akteur, sind aber keine eigenen
Akteure dieser Stellungnahme.
_Avoid_: Lobbyist, Interessenvertreter (wenn eine Person gemeint sein könnte)

**Stellungnahme**:
Ein Dokument, das ein Lobbyregister-Eintrag einem Regelungsvorhaben beifügt. Die Beschriftung
im Register sagt nicht, was die Datei enthält; sie kann auch eine Fassung oder deren Kopie
sein.
_Avoid_: Eingabe, Positionspapier

**Bezug**:
Dass eine Stellungnahme eine Vorschrift zitiert oder Wortlaut mit ihr teilt, eingeordnet in
deren Verlauf nach dem Datum der Stellungnahme. Oberbegriff für „zitiert“ und „Wortlaut
geteilt“; sagt nichts über Übereinstimmung oder Ursache.
_Avoid_: Treffer, Verknüpfung

**Zitiert**:
Eine Stellungnahme nennt eine Vorschrift mit ihrer Nummer. Die Nummer gilt in der Fassung,
die zum Datum der Stellungnahme die jüngste war; ist das nicht eindeutig, ist der Bezug unklar.

**Wortlaut geteilt**:
Eine Stellungnahme und eine Vorschrift enthalten dieselbe Formulierung, gefunden durch den
Textabgleich. Zeigt Übereinstimmung, nicht wer sie veranlasst hat.
_Avoid_: Übernahme (setzt eine Richtung voraus)

**Übereinstimmung**:
Eine Forderung aus einer Stellungnahme steht zeitlich vor einer passenden Änderung einer
Vorschrift, entweder mit geteiltem Wortlaut oder inhaltlich und von der prüfenden Person
bestätigt. Zeigt Reihenfolge und Passung, keine Ursache.
_Avoid_: Einfluss, maßgebliche Mitgestaltung, Übernahme

## Originale

**Quellbedingungen**:
Was mit einem gespeicherten Original geschehen darf (lesen, verarbeiten, an eine externe KI geben,
weitergeben). Es gelten die beim Speichern festgehaltenen und die heute gültigen Bedingungen der
Quelle zugleich; das Strengere gewinnt, eine heutige Regel hebt kein gespeichertes Verbot auf.
_Avoid_: Lizenz, Rechte (sagen mehr, als die Quelle zusagt)

**Amtliche Quelle**:
Eine Quelle, die amtliche Dokumente veröffentlicht (Bundestag über DIP, Referentenentwürfe der
Ministerien). Ihre Originale dürfen vollständig weitergegeben werden, solange kein Verbot gilt.

**Weitergabe**:
Ob ein Original vollständig oder nur in Auszügen weitergegeben werden darf, mit Grund. Gilt für
eines der gespeicherten Exemplare derselben Datei ein Verbot, gilt es für alle; stammt eines aus
einer amtlichen Quelle und gilt kein Verbot, darf es vollständig weitergegeben werden.
_Avoid_: Freigabe (die Freigabe ist die Entscheidung der prüfenden Person über ein Paket)

## Fälle

**Fall**:
Eine Sammlung gespeicherter Originale zu einer Frage, meist einem Gesetz, mit den Fassungen, den
Stellungnahmen und Hinweisen dazu. Dass ein Dokument im Fall ist, heißt, dass es für die Frage
gesammelt wurde, nicht dass sein Verfasser am Gesetz mitgewirkt hat.

**Fallmitglied**:
Ein Original (oder ein Textfeld darin) in einem Fall, mit Rolle, Beschriftung, Fundweg und Status.
Die **Rolle** ist Fassung, Stellungnahme oder Hinweis; nur Fassungen und Stellungnahmen werden
verglichen. Im Code heißen die Rollen `target`, `source` und `hint`.
_Avoid_: Quelle für die Rolle Stellungnahme (Quelle meint DIP, Lobbyregister und andere Herkünfte)

**Vorschlag**:
Ein Fallmitglied, das ein Sammellauf hinzugefügt hat und das noch keine Person bestätigt hat. Erst
**bestätigte** Mitglieder werden verglichen.

**Fundweg**:
Wie ein Fallmitglied in den Fall kam: die Methode (DIP-Vorgang, Lobbyregister, Referentenentwurf,
Anhörung, Verbändebeteiligung, Import, von Hand) und was sie dabei festhielt, etwa Registernummer
oder Datum.

**Prüfvermerk**:
Die festgehaltene Entscheidung einer Person über Vorschläge: bestätigt oder abgelehnt, wer, wann,
mit optionaler Notiz. Jede Bestätigung hinterlässt einen Prüfvermerk.

## Wissen und Redaktion

Entschieden in [ADR-068](docs/architecture/decisions/0068-knowledge-layer-and-editorial-workplace.md);
Zielbild: [wissensplattform.md](docs/wissensplattform.md).

**Wissenseintrag**:
Ein dauerhafter Gegenstand, über den Wissen gesammelt wird: eine Organisation, eine geänderte
Vorschrift, ein Regelungsvorhaben, ein Thema. Erkannt an einer Kennung aus einer vorhandenen Quelle
(Register-ID, Gesetz und Paragraf, DIP-Vorgang); er wird nicht je Fall dupliziert.
_Avoid_: Entität (meint den Eintrag im Entitätsspeicher), Akteur (meint den einreichenden Registereintrag)

**Aussage**:
Eine prüfbare Behauptung in einem Satz, mit Art (Registerangabe, Quellenaussage, Tatsache,
Übereinstimmung, Einordnung, Hypothese) und Herkunft (Person oder Modelllauf). Unveränderlich; eine
Korrektur ist eine neue Aussage, die die alte ersetzt. Ohne verifiziertes Zitat ist sie Hypothese oder
Einordnung.
_Avoid_: Claim, Fakt, Erkenntnis (für eine einzelne Aussage)

**Korrigierte Fassung**, **Ersetzung beenden**:
Eine korrigierte Fassung ist eine neue Aussage, die eine ältere ersetzt; die ältere ist ab dem Anlegen nicht
mehr verwendbar. Verwerfen, Sperren oder Löschen der korrigierten Fassung ändern daran nichts. Zurück geht es
nur durch die festgehaltene Entscheidung einer Person, die Ersetzung zu beenden: mit Name, Zeit und einem Grund
aus einer festen Liste (kein freier Text), einmal je Paar, nie geändert oder gelöscht (nur der Name wird beim Löschen
personenbezogener Daten ersetzt). Die ältere Aussage bekommt
damit einen neuen Belegstand und ist neu zu prüfen; frühere Prüfvermerke, Passagenprüfungen, Teilungen und
Freigaben kehren nicht von selbst zurück. Die korrigierte Fassung bleibt, wie sie ist.
_Avoid_: Rücknahme, Wiederherstellen (es wird nichts zurückgesetzt)

**Beleg**:
Eine Fundstelle in einem Original oder einer Textfassung, die eine Aussage stützt, ihr widerspricht oder
sie einordnet, mit Zitat und Ergebnis der Zitatprüfung. Ein Beleg kann ersetzt oder gesperrt werden.

**Textfassung**:
Der aus einem Original abgeleitete und dauerhaft gespeicherte Text (vor allem bei PDFs), mit Werkzeug,
Version und Seitenkarte. Belege in PDFs zeigen auf eine Textfassung, nicht auf Bytes des PDFs.

**Verlaufsreferenz**:
Der Verweis einer Aussage auf einen berechneten Befund eines Verlaufs (Zustand, Wortvergleich), mit
fachlicher Kennung, Prüfsummen der Eingaben, Verfahrensversion und Momentaufnahme des Befunds.

**Belegstand**:
Der eindeutig bestimmte Satz der aktiven Belege und Verlaufsreferenzen einer Aussage zu einem Zeitpunkt.
Jede Änderung der Belege ergibt einen neuen Belegstand.

**Prüfvermerk zur Aussage**:
Die Entscheidung einer Person über eine Aussage und genau einen Belegstand: bestätigt, korrigiert,
verworfen, unsicher oder „weitere Recherche nötig“, mit Begründung. Gilt der Belegstand nicht mehr, ist die Aussage **erneut zu
prüfen**; widersprechen sich die jüngsten Vermerke, ist sie **strittig**. Bestätigt ist sie nur, wenn
alle jüngsten Vermerke zum aktuellen Belegstand bestätigen.
_Avoid_: Prüfvermerk allein, wo der Prüfvermerk zu Fallmitgliedern gemeint sein könnte

**Thema**:
Ein Wissenseintrag `thema:<kurzname>`, dem Dokumente, Aussagen und Fälle zugeordnet werden. Zugeordnet wird
über Beziehungen, nie über Kopien; dasselbe Dokument kann zu mehreren Themen und Fällen gehören.

**Themenzuordnung**:
Die Beziehung eines Dokuments, einer Aussage oder eines Falls zu einem Thema. Entfernt wird sie nur mit
Begründung, als Vermerk; die Zeile bleibt.
_Avoid_: Zuordnung allein (meint im Strang Gesetzgebung die Zuordnung von Vorschriften über Fassungen)

**Widerspruch**:
Der Vermerk einer Person, dass zwei Aussagen einander widersprechen. Er ändert keinen Prüfstand; welche
Aussage trägt, entscheidet eine Person. Nicht dasselbe wie **strittig** (die jüngsten Prüfvermerke zu einer
Aussage widersprechen sich).

**Recherchefreigabe**:
Die ausdrückliche, zweckgebundene und widerrufbare Entscheidung der Bedienerin, dass die Rechercheansicht
einer Person mehrere Arbeitsbereiche gemeinsam durchsuchen darf, bis zu einem Datum. Sie erlaubt nur das
Lesen in der Rechercheansicht, keine Wissensübernahme und keine Veröffentlichung.
_Avoid_: Freigabe allein (meint auch die Freigabe eines Artikels, eines Exports oder eines Aussagetexts)

**Teilung**:
Die ausdrückliche, widerrufbare Entscheidung im Quellbereich, dass ein anderer Arbeitsbereich genau eine
Aussage in genau einem Belegstand für einen Zweck verwenden darf. Der Zielbereich liest die Aussage dort, wo
sie liegt; kopiert wird nichts. Ändert sich der Belegstand, gilt die Teilung nicht mehr und die Aussage ist
erneut zu teilen.
_Avoid_: Freigabe (zu vieldeutig), Wissensübernahme als Kopie, Recherchefreigabe (die lässt nur lesen)

**Geteiltes Wissen**:
Die Aussagen, die andere Arbeitsbereiche mit einem Bereich geteilt haben, als Live-Sicht im Zielbereich.

**Grundlage** (einer Aussage):
Der ausdrückliche Verweis einer eigenen Aussage auf eine Teilung an den eigenen Bereich, in dem Belegstand,
der geteilt wurde. Eine Abhängigkeit, kein Beleg: Ohne verwendbare Grundlage ist die Aussage nicht
verwendbar; belegt und geprüft wird sie wie jede andere. Eine Grundlage wird beendet, nie geändert oder
gelöscht. Das Beenden gibt die Aussage nicht frei: Erst die vermerkte Entscheidung einer Person, dass die
Aussage ohne ihre frühere Grundlage gilt, macht sie wieder verwendbar, und nur für den Belegstand, für den
sie getroffen wurde. Eine korrigierte Fassung übernimmt die Grundlagen ihrer Vorgänger, nie deren
Entscheidung.
_Avoid_: Beleg, Quelle, Übernahme

**Sammlung** (Dossier, Buch):
Eine geordnete Liste bestimmter, unveränderlicher Artikelfassungen eines Arbeitsbereichs, mit eigener Fassung
und eigener Freigabe für einen Zweck. Sie enthält keinen eigenen Text und hat nie mehr Rechte als ihre Teile.
Eine spätere Artikelfassung ändert sie nicht; sie aufzunehmen ist eine neue Fassung der Sammlung.
_Avoid_: Fall (eine Zusammenstellung von Originalen zu einer Frage), Artikel der Art „dossier“ (ein einzelner
Text), Veröffentlichung, Buchprojekt (die Gliederung eines entstehenden Buches)

**Buchprojekt**:
Die Gliederung eines entstehenden Buches in einem Arbeitsbereich: geplante Kapitel in ihrer Reihenfolge, jedes mit
Notizen, höchstens einem Fließtext fürs Buch und höchstens einer **Webfassung** (ein eigener Artikel für die Website). Es enthält keinen Kapiteltext und hat keine eigene Freigabe; wie weit ein
Kapitel ist, wird bei jedem Öffnen aus seinem Artikel errechnet.
_Avoid_: Sammlung der Art „Buch“ (fertige Artikelfassungen mit eigener Freigabe), Buchausgabe

**Buchausgabe**:
Der Ordner, mit dem ein Buchprojekt an Denkgut geht: freigegebene Fassungen in ihrer Reihenfolge, höchstens eine Fußnote je Absatz und ein
Quellenverzeichnis. Sie ist noch nicht gedruckt und keine Veröffentlichung.
_Avoid_: Buch (allein), Export einer Sammlung

**Betroffen**:
Ein Objekt (Aussage, Passage, Artikelfassung, Sammlung, Export), dessen Voraussetzung nicht mehr gilt, etwa eine
beendete Teilung oder ein geänderter Belegstand. Es bleibt gespeichert und wird nicht mehr als freigegeben
oder verwendbar ausgegeben.

**Rechercheansicht**:
Die persönliche Suche einer Person in den Originalen und den verwendbaren Aussagen ihres Bereichs, des
öffentlichen Bereichs und der Bereiche einer gültigen Recherchefreigabe. Sie liest nur und speichert in
keinem anderen Bereich.

**Aussagenindex**:
Abgeleitete, jederzeit neu erzeugbare Suchdaten über die Texte der verwendbaren Aussagen eines Bereichs. Er
schlägt Kandidaten vor; ob eine Aussage gezeigt wird, entscheidet der Wissensspeicher im Augenblick der Suche.

**Private Bibliothek**:
Ein eigener privater Arbeitsbereich für fallübergreifendes Wissen. Er erhält Aussagen aus Fällen nur
durch **Teilen**: eine ausdrückliche, zweckgebundene und widerrufbare Entscheidung über eine Aussage in
einem Belegstand. Teilen macht nichts öffentlich.
_Avoid_: Freigabe (für das Teilen), Bibliothek allein, wo die öffentliche gemeint sein könnte

**Artikel**:
Ein redaktioneller Text beliebiger Länge (auch Kapitel eines Dossiers oder Buchs) als Folge
unveränderlicher **Artikelversionen** in Markdown, mit Marken auf Aussagen, Originale und Vorschriften.
_Avoid_: Bericht (meint die Markdown-Datei eines Auswertungspakets)

**Passage**:
Ein Absatz, Listenpunkt, eine Tabellenzeile, der Titel, eine Überschrift, ein Tabellenkopf oder ein Zitatblock
einer Artikelversion, gekennzeichnet als Tatsache,
Quellenaussage, Hypothese, Meinung, Einordnung oder Überleitung. Die Kennzeichnung hebt keine
Belegpflicht auf: Wer eine prüfbare Tatsache behauptet, braucht einen Beleg oder die ausdrückliche Prüfung
„allgemein bekannt“, auch wenn die Passage anders gekennzeichnet ist.

**Passagenprüfung**:
Die Prüfung einer Passage durch eine Person. Sie gilt für den geprüften Text, die Belegstände der
verwendeten Aussagen und den bedeutungsrelevanten Kontext (Abschnittsüberschrift und Nachbarpassagen,
auf die sie sich stützt). Ändert sich eines davon, ist die Passage erneut zu prüfen, auch wenn ihr Text
gleich blieb.

**Textvorschlag**:
Eine vorgeschlagene Neufassung eines Abschnitts, von einem Modell oder einer Person. Übernehmen ergibt
eine neue Artikelversion; der bestehende Text wird nie überschrieben.

**Freigabe**:
Die Entscheidung einer Person, eine bestimmte Artikelversion (oder, wie bisher, ein Auswertungspaket)
für einen genannten Zweck herauszugeben. Sie setzt bei Artikeln voraus, dass jede Passage geprüft und jede
verwendete Aussage verwendbar ist: von einer Person bestätigt oder, bei einer wörtlichen Aussage, technisch
geprüft. Keine zitierte Aussage darf gesperrten Wortlaut wiederholen, auch wenn derselbe Satz aus einer anderen,
erlaubten Quelle stammt (Entscheidung vom 17.12.2026). Eine Freigabe ist noch kein Export und keine Veröffentlichung.

**Export**:
Die lokal erzeugten statischen Seiten einer freigegebenen Artikelversion, mit Manifest und dem Ergebnis
der Vorprüfung. Ein Export ist keine Veröffentlichung.

**Veröffentlichung**:
Die tatsächliche öffentliche Bereitstellung eines Exports, mit Ziel und
Lobbyregister-Compliance. Aktualisierung und **Rückzug** sind eigene Einträge.
_Avoid_: Freigabe (die Freigabe ist die Entscheidung über eine Version; Weitergabe die Regel eines Originals)

**Vorprüfung**:
Die erneute Prüfung vor jedem Export und jeder Veröffentlichung: heutige Quellbedingungen und Weitergabe
jedes verwendeten Originals, Gültigkeit von Teilungen und Freigaben, Status der Aussagen und
Passagenprüfungen. Schlägt sie fehl, entsteht nichts.

**Sperrung**:
Ein Inhalt wird aus einem genannten Grund nirgends mehr gezeigt, exportiert oder geteilt. Bei einer Aussage, einem
Zitat oder einem Verlaufsvergleich ist das die gesperrte Stelle; das ganze Dokument geht nur bei den Gründen
Rechtliche Anforderung, Berechtigung entzogen, Quellbedingungen geändert und Quelle zurückgezogen nicht mehr in
Fallpakete, Kopien für Dritte und Anfragen an Modelle außerhalb dieses Rechners, sonst erst mit der Sperre seiner
Textfassung. Die Sperre sagt, welche Wege danach geschlossen sind und welche offen bleiben, nach dem Stand des
Dokuments (auch frühere Sperren und solche des öffentlichen Bereichs zählen). Ein gesperrtes oder gelöschtes
Original wird für die Suche nur mit festgehaltener Erlaubnis nach Sperrgrund und Quellregeln verarbeitet, sonst
ruht die Verarbeitung (Entscheidung vom 17.12.2026, gebaut in Paket 11 des Vereinfachungsplans). Eine solche
Erlaubnis lässt sich noch nicht festhalten; `documents process`, `rebuild-index --reprocess` und die Redaktion
lehnen es also ab. Eine Sperre allein hält einen Lauf, der das Original gerade aufbereitet, nicht auf; erst
der nächste wird abgelehnt. Bei einer **Löschung** wird er entfernt; ein Grabstein ohne geschützten Inhalt bleibt,
und nach der Löschung wird nichts neu indexiert. Nur anhängen hindert beides nicht. Was jede Art genau erreicht,
steht im README
(„Deleting an original“ unter „Search and download sources“ und „Knowledge: claims, evidence and
reviews“).

**Entzug**:
Ein Beleg ist entzogen, wenn nachgewiesen ist, dass sein Original hier nicht mehr erlaubt oder nicht mehr
gespeichert ist. Das bleibt dauerhaft vermerkt. Eine technische Störung (beschädigte Angaben, fehlender
Index, nicht lesbarer Speicher) ist kein Entzug: Der Beleg ist dann vorläufig verborgen, bis eine Prüfung
wieder gelingt (Entscheidung vom 17.12.2026).

**Redaktion**:
Die lokale Arbeitsoberfläche zum Recherchieren, Prüfen, Schreiben und Exportieren
(`open-intelligence redaktion`). Die Plattform heißt Open Intelligence.

## Recherche

Angenommen in [ADR-073](docs/architecture/decisions/0073-research-projects-and-approval-gates.md) bis
[ADR-075](docs/architecture/decisions/0075-connector-catalogue-and-outbound-search-queries.md) (26.11.2026);
Konzept: [rechercheplaner.md](docs/rechercheplaner.md). **Noch nicht implementiert**; die Begriffe gelten für
die Schritte R1–R10.

**Rechercheprojekt**:
Eine Recherche zu einer Forschungsfrage mit Publikationsziel in einem Arbeitsbereich, mit Zustand,
Vereinbarung, Recherchekonzept und genau einem Fall als Dokumentensammlung.
_Avoid_: Run, Analyse-Lauf

**Planungsgespräch**:
Die gespeicherten Beiträge von Person und Assistent zu einem Rechercheprojekt; nie maßgeblich.

**Vereinbarung**:
Die von der Person bestätigte Fassung des Publikationsziels (Forschungsfrage, Format, Umfang, Abgrenzung …).
_Avoid_: Mandat

**Recherchekonzept**:
Die freigegebene Fassung von Forschungsfragen, Rechercheaufgaben, Außenfreigabe, Quellen, Kriterien, Budgets
und Gliederung. Nur eine freigegebene Fassung startet eine automatisierte Recherche.
_Avoid_: Plan (allein), Analysis Plan

**Außenfreigabe**:
Die im Recherchekonzept ausdrücklich für Anfragen nach außen freigegebenen Begriffe und Parameter. Nur sie
formt Anfragen an externe Quellen.
_Avoid_: Freigabe (allein)

**Quellzugriff**:
Jeder Netzzugriff eines Connectors (Suche, Referenzen, Abruf, Weiterleitung); ein Weg nach außen, den
die Schutzentscheidung (`data/protection.py`, ADR-079) entscheidet; noch nicht eingerichtet.

**Bestandsaufnahme**:
Die Ermittlung von Vorhandenem, Veraltetem und Lücken in der eigenen Wissensbasis vor jeder externen Recherche.

**Forschungsfrage**, **Rechercheaufgabe**, **Rechercheaktion**:
Frage des Konzepts mit Schlüssel und Kriterien; Aufgabe zu einer Frage mit erlaubten Connectoren; ein
protokollierter Schritt der Ausführung mit Aktionszustand.

**Quellenkandidat**:
Eine gefundene, noch nicht oder nicht importierte Quelle mit Zugangsstatus.

**Quellenfamilie**:
Quellen, die technische Duplikate oder Fassungen desselben Werks sind, oder deren inhaltliche Abhängigkeit
eine Person bestätigt hat. Gleiche Verfasser allein begründen keine Familie.

**Bewertungsprofil**, **Bewertungseintrag**, **Belegeignung**:
Versioniertes Schema von Qualitätskriterien je Quellentyp; Bewertung eines Kriteriums für ein Dokument oder
seine Eignung als Beleg einer bestimmten Aussage, mit Methode (technisch, KI, Person) und Grundlage. Keine
Gesamtnote; eine Bewertung bestätigt keine Aussage.
_Avoid_: Note, Score, Qualitätswert

**Prüfkorb**:
Die gesammelten Entscheidungen, die eine Person während einer laufenden Recherche treffen muss.

**Haltegrund**, **Ergebnis**:
Technischer und inhaltlicher Abschluss einer Recherche; ein erreichtes Budget ist nie ein Ergebnis.
