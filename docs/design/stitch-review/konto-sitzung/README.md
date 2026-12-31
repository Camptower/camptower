# Konto und Sitzung

Die lokale Korrektur zu [Paket 3](../../ui-audit.md#paket-3-konto-und-sitzung) betrifft sieben Befunde. Der [Bildvergleich](bilder.md) zeigt die Einstiege mit synthetischen Daten vor und nach der Änderung. [Prüfprotokoll und Revisionen](pruefung.md) und [Messwerte](messungen.csv) ergänzen die Bilder. Maßgeblich bleiben die ursprünglichen Befunde bis zur geprüften Übernahme auf Main.

## Zuordnung der Vorlagen

Für Projekt `10047472687122415544` wurden 24 HTML-Vorlagen mit den SHA-256-Werten im [Inventar](../../ui-audit/nachaudit/inventar.csv) verglichen. Die folgenden Nummern sind Screen-IDs mit dem Präfix `node_`. Die [Regeln der ursprünglichen Screenshots](../../ui-audit.md#regeln-aus-den-screenshots) gelten unabhängig davon.

| Befund | Bildschirm und Bezugsgröße | Getrennte Screenshot-Regeln |
| --- | --- | --- |
| K13 | Tagesdetail 4476347352726241374, Tablet 6104304352916636253, Storno 9483487582109652059 | 1.12 Name und Wirkung, 1.16 Zuordnung, 6.6 Fokus, 7.5 keine flüchtige Rücknahme |
| A4 | 8313197843602980617 als verwandte Folgenbestätigung. Stammdaten 12010117055182903422 und 12123744653334236292 für den Einstieg | 1.12 Vorher und Nachher, 2.11 Fokusring, 6.6 Übergabe |
| K5 | Tablet 8474225942062131429, Check-in 10085656941139113751, schmaler Kopf 13620202267998688864 | 1.8 Warnung im aktiven Schritt, 2.14 Frist in Worten, 1.15 keine zusätzliche Zeitgrenze |
| K4 | Saldo 9942821016988884108, Detail 16235806973779013210 und dunkel 17823686359009139821 | 1.16 Zeilenbezug, 2.12 Breite, 4.3 unmittelbarer Wert, 7.16 Beträge |
| K7 | Schnellbuchung 13990773485673246973 und Storno 9483487582109652059 | 1.12, 1.16, 2.11, 2.12, 7.16 |
| K12 | Breit 8013740817810683368 und schmal 13620202267998688864 | 1.16 Gruppen, 2.11 und 2.12 erreichbare Ziele |
| N8 | PDF-Rahmen 2394405213725881337 und 4915787434970913159. Die Zahlenkonvention kommt aus der Webabrechnung | 1.16, 2.11, 4.3 und 7.16 für die getesteten Beträge |

## K13 · Status und Storno

Im [privaten und zentralen Kiosk](../../../../src/templates/billing/kiosk_home.html) nach der jeweiligen PIN-Anmeldung über **Abendessen → Kalender → Tag** und **Menü → Letzte Schnellbuchungen → Stornieren** geprüft. Bei freigegebener Partnerbuchung erschien vorher „Ungebucht“ über einer Buchung für ein Kind des Partnerkontos. Die Rückfrage sprach auch dann von der eigenen Abrechnung.

Im [Tagesdetail](k13-tag-mobil-nachher.png) bleibt das eigene Konto ungebucht. Daneben steht die Anzahl aktiver Buchungen verknüpfter Konten. Auf dem [Kalendertag](k13-kalender-mobil-nachher.png) erscheinen beide Zustände auch im zugänglichen Namen. Das [Storno](k13-storno-mobil-nachher.png) trennt Leni als Ziel von Nico als Zahlungskonto. Artikel, zweimal Apfelschorle, 3,00 € und die Wirkung sind zusammen lesbar. Die zweite Buchung hat denselben Artikel und Betrag auf Adas Konto. Bei Abbruch beider Rückfragen bleiben +7,00 € und −3,00 € stehen. Nach Bestätigung bleibt Ada bei +7,00 €, Nico ist ausgeglichen. Die Datenbankprobe kontrolliert die konkrete Buchung und das Protokoll.

Die Angaben kommen aus der geladenen Buchung. Für ältere Buchungen ohne direktes Familienziel wird der Name aus dem Erstellungsprotokoll nur bei passendem Lager, Konto und zugehörigem Familienmitglied genutzt. Bei widersprüchlicher Zuordnung wird keine Stornoaktion mit fremdem Namen ausgegeben. Die Beschriftungen erteilen keine Berechtigung. Der POST prüft weiterhin Identität, Freigabe, Ziel und Frist unter den bestehenden Sperren. Entzug, Begleitperson, manipulierte Angaben, Mahlzeiten und die 15-Minuten-Grenze sind Gegenproben.

Die [Desktoprückfrage](k13-storno-desktop-nachher.png) nutzt 520 px Breite. Bei 320 px bleiben durch den bestehenden kompakten Rahmen 294,4 px. Die Aktionen haben 8 px Abstand statt 20 px und umbrechen untereinander. Die Daten stehen auf der vorhandenen Hinweisfläche. Die Folge steht im Kopf, die destruktive Aktion bleibt farblich und durch „Jetzt stornieren“ hervorgehoben. Damit konkurriert keine zweite Warnfläche mit der Abmeldefrist. Escape führt vom Tagesdetail zum auslösenden Tag, Abbrechen zur richtigen Listenzeile.

## A4 · Familienentscheidung

Mit Adminrechten über **Teilnehmende → Person → Familie → Mitglied bearbeiten**. Die Route `/participants/{person}/family/{mitglied}/edit/` zeigte zuvor einen offenen Dialog ohne Modalität. Der Fokus lag beim Sprunglink. Die beiden Aktionen grenzten aneinander.

Jetzt erhält [Zurück](a4-confirm-desktop-nachher.png) den Fokus im benannten nativen Dialog. Tab geht zur Bestätigung, Umschalt-Tab zurück und weiter zum X. Zurück, X und Escape geben den Fokus an Speichern. Die eingetragenen Änderungen bleiben im Formular. Vorheriger Name, Zahlungskonto und bisheriger sowie neuer Wert der abrechnungswirksamen Felder sind sichtbar. Der Server liest die alten Werte aus dem Formularanfangsstand. Das verhindert einen Vergleich des bereits validierten Modells mit sich selbst.

[Ohne JavaScript](a4-ohne-js-390-nachher.png) steht die Entscheidung als eigener beschrifteter Abschnitt vor der Rückkehr zum gebundenen Formular. Beide Aktionen sind im 390-px-Fenster erreichbar. Zurück speichert nichts. Im Test ändern sich Name und Aktivstatus erst nach ausdrücklicher Bestätigung. Weitere Fälle prüfen Rolle, Zeitraum und Jugendgruppe zusammen sowie den abgewiesenen direkten Zugriff mit Bearbeiterrechten.

Die [mobile Rückfrage](a4-confirm-mobil-nachher.png) misst 358 px bei 390 px Fensterbreite, am Desktop 576 px. Außen bleiben mobil 16 px je Seite. Zwischen Feldgruppen liegen 16 px, zwischen Bezeichnung und bisherigem/neuem Wert 4 px, zwischen den beiden Werten und den Aktionen jeweils 8 px. Das X hat 44 × 44 px. Die Variante übersetzt die Folgenbestätigung aus den Einstellungen auf eine konkrete Person und ihr Konto. In erzwungenen Systemfarben nutzt nur diese Entscheidung die Systemtextfarbe für den Fokusring.

## K5 · Inaktivität im zentralen Kiosk

Über `/central/kiosk/login/` zur [Anwesenheit](k5-kritisch-mobil-nachher.png), ins Menü und zur eigenen PIN. Zuvor lag die Uhr im inaktiven Kopf. Das Mausrad im langen Formular konnte die Frist verstreichen lassen. Jetzt wechselt dieselbe Uhr samt Ansagebereich in den jeweils aktiven Dialog. Zeit, Folge und mögliche Reaktion bleiben beim [Scrollen](k5-check-mobil-nachher.png) sichtbar. Im [PIN-Dialog quer](k5-editor-844-nachher.png) haben Uhr, Kopf und scrollender Inhalt eigene Zeilen.

Die kontrollierte Uhr prüft bei 120 s Laufzeit die Warnungen bei 30 und 10 s. Eingaben per Mausrad, Touch und Tastatur setzen die Frist zurück. Ein programmatischer Fokuswechsel, Scrollen im Skript, ein künstliches Radereignis, Sichtbarkeitswechsel und ein Dialogwechsel ohne Eingabe verlängern sie nicht. Bei Ablauf folgt die bestehende Abmeldung. Zurück zeigt keine geschützten Inhalte. Der private Kiosk behält seine abweichende Sitzungsregel. Der Zwei-Tab-Fall mit altem CSRF-Token bleibt abgedeckt.

Der Check-in behält 12 px zwischen seinen Aktionsgruppen. Uhr und Inhalt liegen ebenfalls 12 px auseinander. Beim [Wischen bis Speichern](k5-nach-swipe-nachher.png) scrollt das X mit dem Kopf heraus. Der feste Dialogkopf gehört zu K3. Hier bleibt die Frist sichtbar, ohne dass die Warnstufe eine Schaltfläche verschiebt. Die bestehende Größe der Übernachtungsfelder, PIN-Regeln und weitere Kioskschritte sind unverändert.

## K4 · Startsaldo und Abrechnung

Privat und zentral über **Details öffnen → Einzelpositionen anzeigen**. Der vorherige feste Detailtext „Noch offen“ widersprach dem Startsaldo. Die beiden Ansichten verwenden nun dieselbe Zuordnung.

| Gespeicherter Rest | Sichtbarer Betrag | Text |
| --- | --- | --- |
| 3,00 € | −3,00 € | Offener Betrag |
| 0,00 € | 0,00 € | Ausgeglichen |
| −7,00 € | +7,00 € | Guthaben |

Bei 320 px hatte die Tabelle 457 px Inhalt auf 232 px Innenbreite. Am rechten Ende lag die Beschreibung bei x = −181 px. Jetzt bleiben [Bezeichnung und Endbetrag](k4-betrag-mobil-nachher.png) bei x = 46 px, Inhalt und Innenbreite betragen jeweils 254 px. Bis 40 rem **verfügbarer Tabellenbreite** steht jede Position für sich. Die Namen der Zahlenspalten bleiben sichtbar, der Tabellenkopf und die Zellrollen für assistive Technik erhalten. Die [breite Tabelle](k4-bill-desktop-nachher.png) bleibt bestehen. Mit [vier Positionen und langen Wörtern](k4-lange-position-nachher.png) umbrechen auch große Beträge mit ihrem Label. Keine Animation zwischen Werten.

## K7 · Schnellbuchungen

Privat und zentral über **Menü → Letzte Schnellbuchungen**. Die erste [Zeile vorher](k7-liste-mobil-vorher.png) enthielt den Kontonamen bei y = 411,5–452 px und die Menge bei y = 422,8–440,8 px im selben horizontalen Bereich. [Nachher](k7-liste-mobil-nachher.png) endet der Name bei y = 398,5 px. Die Zahlen beginnen bei 429,5 px. Die Zeilen bleiben bei 320, 368, 369, 390, 1024 und 1280 px mit der zugehörigen Aktion verbunden.

Das Konto erhält eine eigene Zeile. Menge, Einzelpreis und Summe haben jeweils eine Beschriftung. Die Werte stehen in der zugänglichen Beschreibung der Stornoaktion. Die Karten haben 12 px Radius, die Angaben 8 px Abstand. Das benannte X ersetzt den überlaufenden Schließtext. Desktop und Mobil behalten dieselbe Reihenfolge und dieselben Rechte.

## K12 · Name und Bediengruppe

Im angemeldeten zentralen Kiosk blieben Name und Lager beim Wechsel von [368](k12-368-vorher.png) auf [369 px](k12-369-vorher.png) früher auf zu wenig Platz. Die Kopfhöhe stieg mit der hiesigen Testperson von 106,3 auf 140,8 px. Das entspricht der Richtung des historischen Sprungs, dessen 76 px vom längeren Inhalt abhingen.

[368](k12-368-nachher.png) und [369 px](k12-369-nachher.png) ergeben jetzt beide 106,3 px. Unterhalb der vollständigen Beschriftung bis einschließlich 550 px stehen die Gruppen mit 4 px Zeilenabstand untereinander. Danach bestimmt die tatsächliche Breite von Lager, Name, Frist und Bedienelementen den Umbruch. Bei [1280 px](k12-1280-nachher.png) bleibt eine 64-px-Zeile. Drei Namenslängen an jeweils 57 Breiten zwischen 320 und 1280 px zeigten beim Verbreitern keinen Anstieg mehr. Das eigene Schichtlayout bleibt ausgenommen.

## N8 · Einzelabrechnung und gespeicherter Lauf

Mit Adminrechten über **Teilnehmende → archivierte Person → Weitere Aktionen → Einzelabrechnung als PDF öffnen**. Die derzeitige Webansicht und der [helle](n8-rahmen-desktop-nachher.png), [dunkle](n8-rahmen-dunkel-nachher.png) sowie [mobil geöffnete Rahmen](n8-rahmen-mobil-nachher.png) sind getrennt vom [gerenderten Dokument](n8-summen-nachher.png) geprüft. Eine archivierte Person mit 0,00 € zeigte im PDF vorher 0.00 €. Auch Positionen, Forderungen und Guthaben verwenden nun das gemeinsame Euroformat.

Die Routen `/participants/{person}/export/settlement.pdf` und `/settlements/{abrechnung}/export.pdf` lesen wie bisher den aktuellen bzw. gespeicherten Stand. Bei [großen Beträgen](n8-positionen-nachher.png) trennt eine versetzte Mengenspalte die letzte Ziffer vom Minus. Die Positionsbezeichnung nutzt die verfügbare Breite, kann bis 8 pt verkleinert und bei Bedarf mit Auslassungspunkten gekürzt werden. Die Begrenzung auf 80 Zeichen bestand bereits. Mengen, Rechenwege, Vorzeichenlogik, gespeicherte Abrechnungen und maschinenlesbare Exporte bleiben unverändert.

Der vorhandene 960-px-Rahmen lässt das Papier weiß. Er behält seinen 12-px-Radius, 16 px Innenabstand auf dem Desktop und 12 px mobil. Der 8-px-Außenrand bietet bei 390 px noch 374 px für die Vorschau. Der Rahmen dient hier dem Abgleich der Ausgabe. Die Korrektur betrifft das Papier im Rahmen.
