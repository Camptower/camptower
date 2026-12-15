# Umsetzung der offenen Punkte zu #188

## Ausgangspunkt und Ziel

Aufbau auf den lokalen Commits `62671ee` und `be7d44e`, Basis `c3d5d771b13882b55175cddadb6237c5b6c212db`. Vorhanden sind versionierte Definitionen, veröffentlichte PDF-Regeln, eigene Bestätigungen/Unterschriften, Leitungsprüfung sowie Rückgabe und erneute Einreichung mit Verlauf. Dieser Plan ergänzt das vollständige Feature; er schaltet keine Sperren ein und startet keine Implementierung.

**Verbindliche Anforderung:** Minderjährige können ohne mitreisende erziehungsberechtigte Person teilnehmen. Eltern dürfen zu Hause bleiben. Ihr Mitwirken an Erklärungen erfordert weder eine Lagerbuchung noch einen Teilnehmer-, Familienmitglied- oder Kioskzugang. Die Möglichkeit zur alleinigen Teilnahme wird nicht aus fehlenden mitreisenden Eltern abgelehnt.

## Fachlicher Ablauf

1. Das Kind wird als eigener `Participant` geführt; bereits als `ParticipantFamilyMember` geführte Kinder bleiben ebenfalls unterstützt. Geburtsdatum und Lagerbeginn bestimmen die Minderjährigkeit. Bestehende `age_on()`-Methoden nutzen; fehlende Daten als ungeklärt anzeigen, nicht als volljährig behandeln.
2. Die Leitung veröffentlicht die erforderlichen Erklärungen und legt fest, welche das Kind selbst und welche eine berechtigte Person abgeben muss. Eine gegebenenfalls verlangte Erklärung zur Teilnahme ohne Begleitung wird als konfigurierbare Erklärung erfasst; keine Rechtstexte werden erfunden.
3. Eltern bearbeiten Unterlagen zu Hause. Zwei Wege stehen zur Verfügung:
   - **Ohne Elternkonto:** Eltern unterschreiben die konkrete Vorlage. Das Kind lädt sie mit seinem Zugang hoch; alternativ erfasst die Leitung einen eingereichten Papiernachweis. Einreichende und als unterzeichnend benannte Person bleiben getrennt dokumentiert. Ein Upload durch das Kind gilt nicht als eigene Eltern-Erklärung.
   - **Direkte Bearbeitung durch Eltern:** Eine Einladung öffnet einen begrenzten Bereich für das zugeordnete Kind, Camp und die konkret angeforderten Fassungen. Dort können Eltern die erlaubten Erklärungen abgeben oder Dateien hochladen. Es entstehen keine Buchung, Anwesenheit, Gebühren oder Dienstpflichten für die Eltern.
4. Die Leitung prüft die Unterlagen und die dokumentierte Vertretungsberechtigung. Der Besitz einer E-Mail-Adresse, eines Einladungslinks oder eine Familien-/Buchungsbeziehung bestätigt diese Berechtigung nicht automatisch.
5. Eine begründete Rückgabe ist für die betroffene Person sichtbar. Eltern können mit erneuertem Zugang korrigieren; das Kind kann alternativ einen neuen unterschriebenen Nachweis einreichen. Jede erneute Einreichung bleibt eine eigene Revision.
6. Sobald alle erforderlichen eigenen und Eltern-Erklärungen zur aktuellen Fassung freigegeben sind, ist die Dokumentenanforderung erfüllt. Die Eltern müssen dafür nicht vor Ort sein. Andere vorhandene Freigabevoraussetzungen bleiben bestehen.

## Datenmodell und Verträge

- `CampConsentDefinitionVersion` erweitern: Zielgruppe (alle/unter 18), erklärende Rolle (selbst/vertretungsberechtigte Person), Pflichtstatus, Eingabemodus (`online`, `upload`, `either`), begrenztes Feldschema (Text, Textarea, Datum, Checkbox) und optionale Vorlage. Keine ausführbaren Templates. Entwürfe bearbeitbar, veröffentlichte Inhalte einschließlich Schema und Vorlage unveränderlich.
- `ConsentProfile` als Bezug zur betroffenen Person weiterverwenden. Keine zweite Teilnehmer- oder Kindertabelle. Das bestehende Feld `ParticipantFamilyMember.guardian` bleibt eine fachliche Buchungszuordnung und wird nicht automatisch zur bestätigten Vertretung.
- Eine gesonderte, camp- und kindbezogene Vertretungszuordnung unterstützt Personen außerhalb der Teilnehmerliste: minimale Kontaktdaten, beantragte/bestätigte/widerrufene Zuordnung, Prüfzeitpunkt und prüfender Admin sowie Verweis auf die Prüfgrundlage. Mehrere Kinder/Vertretungsberechtigte nur über ausdrücklich geprüfte Zuordnungen; keine automatische Freigabe gleicher E-Mail-Adressen. Wie viele und welche Erklärungen notwendig sind, ist eine ausdrückliche Camp-Vorgabe; keine pauschale Annahme „immer ein Elternteil“ oder „immer beide“.
- `ConsentSubmission` erweitern statt ersetzen: strukturierte Antworten, betroffene Person, tatsächlich handelnde Identität bzw. protokollierter Einreicher, gegebenenfalls Vertretungszuordnung und getrennte Angaben zum Unterzeichner eines hochgeladenen Dokuments. Die konkrete Fassung, Revision und Prüfentscheidung bleiben erhalten. Eigene und erforderliche Vertretungserklärungen dürfen sich nicht gegenseitig erfüllen.
- Private Anhänge an eine konkrete Einreichungsrevision binden: interner Speicherbezug, validierter Typ, Größe und Prüfsumme. Ein Nachweiswechsel erzeugt eine neue Revision. Vorlagen/Regel-PDFs und persönliche Nachweise erhalten getrennte Zugriffsregeln.
- Einladung als eigener begrenzter Berechtigungsnachweis: Token nur gehasht speichern, Ablauf und Widerruf, Bindung an Zuordnung/Kind/Camp/Fassungen. Einmaliger Austausch gegen eine kurzlebige Sitzung, CSRF-Schutz, Versuchslimits, kein Token in Logs, Drittanbieterressourcen oder Referrer. Bloßes Öffnen durch E-Mail-Linkscanner verbraucht die Einladung nicht. Neue Fassung oder Widerruf verhindert weitere Einreichungen über alte Berechtigungen. Nachreichungen erhalten eine neue Einladung.
- Vorhandene Mail-/Outbox-Muster nutzen. Recovery-Tokens und deren Berechtigungen nicht für Elternzugriff zweckentfremden. E-Mail-Erreichbarkeit und Bestätigung der Vertretung bleiben getrennte Zustände.
- Zentraler Anforderungsservice berechnet den aktuellen Status je Person, Fassung und erforderlicher Rolle. Fehlende Einreichungen werden aus den Anforderungen abgeleitet; keine künstlichen leeren Einreichungen anlegen. Fehlendes Geburtsdatum/Lagerbeginn oder ungeklärte Vertretung bleiben sichtbar.
- Migrationen additiv gegen den dann tatsächlichen Migrationsgraphen. Bestehende eigene Bestätigungen bleiben eigene Bestätigungen und werden niemals rückwirkend als Elternnachweis interpretiert. Prüfung, wie bestehende Freigaben bei neuen Pflichtrollen behandelt werden, vor Aktivierung anzeigen.

## Umsetzungspakete und Abnahme

| Paket | Umfang | Abnahme und Abhängigkeit |
| --- | --- | --- |
| 1. Anforderungen und Konfiguration | Definitionen und Entwurfseditor erweitern; Zielgruppen/Rollen, Pflichtfelder, Modi und Vorlagen; zentralen Statusservice einführen. | Neue Fassung verlangt erneute Erfüllung; bisherige Belege bleiben. Volljährige/Minderjährige und unbekannte Altersdaten getrennt prüfen. Grundlage aller weiteren Pakete. |
| 2. Private Uploads | PDF/JPEG/PNG bis 10 MiB, interne Speicherung, Upload für eigene Identität sowie dokumentierte Erfassung durch Admins; bestehende Prüfung/Revisionen erweitern. | Dateiendung, Typ und tatsächlich lesbarer Inhalt validieren; Bildabmessungen/Verarbeitungsgrenzen begrenzen. Auch beschädigte, getarnte und übergroße Dateien ablehnen. Geschützte Downloads ohne öffentliche Medien-URL oder Service-Worker-Cache. Abhängig von Paket 1. |
| 3. Eltern zu Hause | Vertretungszuordnungen und Prüfung; Uploadweg für externe Eltern; begrenzte Einladung und Elternbereich mit Online-/Upload-Einreichung. | Minderjähriger als alleiniger Teilnehmer durchläuft den gesamten Prozess, ohne Eltern als Teilnehmer anzulegen. Abgelaufene/widerrufene Einladungen und Zugriff auf andere Kinder/Camps werden verweigert. Abhängig von 1 und 2. |
| 4. Vollständige Leitungsübersicht | Matrix aller relevanten Personen × Erklärungen, einschließlich noch fehlender Einreichungen; Filter für fehlend/in Prüfung/Korrektur/freigegeben/ungeklärt; Fassung und erforderliche Rolle anzeigen. | Auch ein Kind ohne Elternkontakt und ohne erste Einreichung erscheint. Historische Freigaben erfüllen keine neu veröffentlichte Fassung. Grundansicht nach 1 möglich, Elternprüfung nach 3 vervollständigen. |
| 5. Benachrichtigungen | Einladungen, Rückgaben und neue Pflichtfassungen über vorhandene Versandinfrastruktur; kontrollierte Erinnerungen. | Versand nach erfolgreichem DB-Commit; Wiederholungen deduplizieren, Fehler sichtbar machen. Keine Anhänge oder sensiblen Inhalte in Nachrichten. Empfänger ausschließlich passende Kontakt-/Vertretungszuordnung. Einladung gehört bereits zu Paket 3, weitere Nachrichten bauen auf 4 auf. |
| 6. Zugangsschutz | Gemeinsamen Statusservice an private/zentrale Seiten, Direktaufrufe und Mutationen anbinden; Aktivierung mit Auswirkungsübersicht. | Offene Pflichten sperren nur die vorgesehenen Fachfunktionen. Unterlagen, erforderliche Profil-/PIN-Verwaltung, Hilfe, Abmeldung und Legal bleiben erreichbar. Erst nach 1–4 aktivierbar; unabhängige Teilnehmer-/Anmeldesperren bleiben wirksam. |
| 7. Aufbewahrung und Betrieb | Dokumentierte Aufbewahrungsvorgabe, explizite berechtigte Löschung, Umgang mit Teilnehmerlöschung, Widerruf und Speicherfehlern. | Dateien und Metadaten konsistent behandeln, keine verwaisten Dateien oder weiter gültigen Downloads. Automatische Löschung bleibt aus, bis eine ausdrückliche Richtlinie existiert. Speicher-/Löschgrundlagen bereits in Paket 2; Betriebsabnahme vor Produktivaktivierung. |

Die Pakete werden getrennt reviewbar umgesetzt. Pakete 1–4 bilden den ersten vollständigen Unterlagenablauf für allein teilnehmende Minderjährige. Benachrichtigungen und Zugangsschutz folgen; Aufbewahrung ist eine begleitende Voraussetzung, kein nachträgliches Anhängsel.

## Zugriffsregeln

- Teilnehmende sehen und bearbeiten eigene Anforderungen. Eine Buchungsvollmacht erlaubt nicht automatisch das Lesen fremder persönlicher Nachweise oder das Abgeben einer Eltern-Erklärung.
- Der Elternbereich zeigt nur die für die konkrete Zuordnung und Erklärung erforderlichen Informationen. Kein Zugriff auf Buchungen, Finanzen, allgemeinen Kiosk, andere Kinder oder eigene Erklärungen des Kindes ohne entsprechenden Zweck.
- Die Leitung nutzt die bestehenden autorisierten Admin-Rollen; keine Berechtigung allein durch `is_staff` oder eine frei eingegebene Rollenbezeichnung.
- Bei Schreibzugriffen innerhalb der Transaktion Camp zuerst sperren und aktuelle Fassung, Vertretungsstatus sowie Berechtigung erneut prüfen. Parallel eintreffende Veröffentlichung, Widerruf oder Prüfentscheidung darf keine veraltete Freigabe erzeugen.
- Einführung standardmäßig ausgeschaltet. Vor Aktivierung bzw. neuer Pflichtfassung zeigt die Leitung die betroffenen Personen und fehlenden Voraussetzungen. Keine automatische Änderung des vorhandenen Teilnehmerstatus; bestehende Buchungen bleiben bestehen.

## Verbindlicher TDD-Ablauf

Für jedes Umsetzungspaket gilt Jans Vorgabe **Red → Green → Refactor**:

1. Vor dem Produktivcode fachliche Beispiele und Abnahmekriterien festlegen. Zuerst einen aussagekräftigen Test für den nächsten kleinen Schritt schreiben und ausführen. Er muss wegen der noch fehlenden Funktion scheitern; Import-, Infrastruktur- oder Fixturefehler zählen nicht als fachlicher Red-Nachweis.
2. Die kleinste Implementierung ergänzen, die diesen Test erfüllt. Erfolgsfall und relevante Ablehnung/Seiteneffekte prüfen; bestehende Tests nicht abschwächen, um Grün zu erreichen.
3. Bei grünen Tests gezielt refaktorieren und die betroffenen Tests erneut ausführen. Der Integrationsstand muss grün sein; keine absichtlich roten Zwischenstände als fertige Pakete abliefern.
4. Rollen-, Versions-, Vertretungs- und Sperrregeln zunächst direkt bzw. über Django-Endpunkte testen; Migrationen mit vorhandenen Datensätzen prüfen. Die wesentlichen Nutzerabläufe zusätzlich als Browser-Abnahme absichern. Nur I/O-Grenzen und Zeit kontrollieren; keine Tests, die lediglich den Implementierungscode nachbauen.
5. Pro Paket Red-/Green-Nachweis und passende Prüfbefehle festhalten. Fokussiert entwickeln; vollständige Suites nur an den vereinbarten Abschlussstellen nach Repository-Vorgaben und Testbudget starten.

Erste fachliche Testfolge: minderjähriger eigener Teilnehmer ohne mitreisende Eltern → getrennte Elternanforderung wird fällig → Upload durch das Kind erfüllt die Elternanforderung vor Prüfung noch nicht → bestätigte Vertretung und Freigabe erfüllen sie → Rückgabe/Versionswechsel erfordern eine neue Einreichung und erhalten die Historie. Direkter Elternzugang folgt mit Tests für Kind-/Camp-Grenzen, Ablauf und Widerruf, bevor entsprechende Zugangsfunktionen implementiert werden.

## Tests und Gestaltung

Verbindliche End-to-End-Abnahme: 16-jährige Person wird allein angemeldet; Eltern bleiben zu Hause; Elternnachweis wird eingereicht und geprüft; Rückgabe und Korrektur behalten den Verlauf; Kind erhält nach Erfüllung aller Pflichten Zugang. Einmal mit Upload durch das Kind, einmal mit externer Elterneinladung; außerdem Papierweg über die Leitung ohne E-Mail vorauszusetzen.

Weitere gezielte Tests: Altersgrenze genau am Lagerbeginn, fehlendes Datum, Erwachsene ohne Elternanforderung, vorhandene Familienmitglieder, ungeprüfte/widerrufene Vertretung, mehrere Kinder mit getrennten Rechten, getrennte eigene/Eltern-Erklärungen, alte Fassungen, doppelte/parallele Einreichung, abgelaufene und wiederverwendete Einladungen, unerlaubte Datei-Downloads, private/zentrale Direkt-URLs, Buchung im Namen eines anderen Kindes, vollständiger Löschpfad und Feature-Off-Verhalten. Benachrichtigungen im Test ohne echten Versand.

Bestehende Stitch-Referenzen im Projekt `10047472687122415544`: Teilnehmeransicht `node_1254069492453958641`, Einstellungen/Unterschrift `node_4322434294431513833`, Leitung `node_10419971919089171800`. Vor UI-Implementierung fehlende Eltern-/Einladungs-/Upload-/Editor-Ansichten dort prüfen und nötigenfalls entwerfen; deren Vorhandensein ist bislang nicht verifiziert. Desktop/Mobil, Hell/Dunkel, Tastatur, verständliche Rollen- und Statusangaben mit synthetischen Beispielen abnehmen. Keine Ersatzgestaltung erfinden.

Pro Paket fokussierte Tests, Migrationscheck und Diff-Prüfung; abschließend Repository-Prüfungen gemäß AGENTS und dem bestehenden Testbudget. Keine pauschalen Wiederholungen langer Suites. Vor Integration mit #679/#690 tatsächliche Migrationen und berührte Routen/Layouts vergleichen; bis dahin keine konkreten Konflikte behaupten. Keine Pushes, Merges, Rebases oder produktiven Datenänderungen im Rahmen dieser Planung.
