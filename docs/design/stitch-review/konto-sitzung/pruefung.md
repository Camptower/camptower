# Prüfung von Konto und Sitzung

[Zum Vergleich je Befund](README.md) · [Bildpaare](bilder.md) · [Messwerte](messungen.csv)

## Stand vom 30.12.2026

| Stand | Referenz |
| --- | --- |
| Reproduktion und Ausgangsrevision | [`c3e517eaf0c9a73567189d8bbf6c457f33717907`](https://github.com/Camptower/camptower/commit/c3e517eaf0c9a73567189d8bbf6c457f33717907) |
| Lokaler Branch | `fix/paket-3-konto-sitzung` |
| Git-Baum `src/` | `b258850758b8081870d6d8eccd964b4a4f8b9be5` |
| Git-Baum `tests/` zum ersten lokalen Nachweis | `a0714a38195a28a0160582ec360c474b6ebef5d5` |
| Git-Baum `tests/` nach Korrektur des Cache-Tests | `f899dd29b7a4fcdfbd8b93b3713f24bfcb49ec00` |
| Späterer Main-Abgleich | `4937a7211b4329adaabe3d2aa31c43143958f0ff` aktualisiert ausschließlich die Ruff-Mindestversion in `requirements-dev.txt`. Lokal läuft Ruff 0.17.8. |

Der [Branding-Entwurf #848](https://github.com/Camptower/camptower/pull/848) auf `cf55494d3caf7e52d5d4e5ce6e19148512d4ed65` berührt ebenfalls `kiosk_home.html`, `kiosk_base.html`, `pwa_views.py` und `test_pwa.py`. [#849](https://github.com/Camptower/camptower/pull/849) auf `8b6f408a1e5f0b577495298a70d4707b65eb7c0e` berührt `tests/TEST_MAP.md`. Eine isolierte Dreiwegeprüfung der fünf Dateien mit `git merge-file --stdout` ergab keine Textkonflikte. Die beiden fremden Arbeitsstände wurden dabei weder verändert noch gemeinsam ausgeführt. Vor einer späteren Integration den tatsächlich freien Cache-Stand prüfen. Die globalen Kontrast- und Bewegungsregeln, der Teilnehmerimport und die Screenshot-Lösung aus #842 bleiben unverändert.

Nur lokale Testdaten, isolierte Testdatenbanken, lokaler Mailadapter und lokale Browser. Es gab keinen externen Versand, keine Änderung auf Staging und keinen lokalen Gesamtlauf. Gemäß Auftrag bleiben die vollständigen Prüfungen der GitHub-Pipeline vorbehalten. Die Ergebnisse unten sind gezielte, teils überlappende Prüfungen. Ihre Fallzahlen sind nicht addierbar.

## Reproduktion und Korrekturen

- Die ersten zwölf gezielten Django-Fälle scheiterten vor der Korrektur bei Familienentscheidung, Kontostatus, Tagesdetail, Storno und exakten Cache-Namen. Dieselben zwölf bestanden danach. Die Gegenprobe mit einem älteren Buchungssatz ohne direktes Familienziel scheiterte separat. Der Name war nur beim protokollierten Ziel vorhanden. Die anschließenden fünf Fälle zu Anzeige, Zuordnung, Entzug und Rechten bestanden. Für die negative Zuordnungsprobe musste zuerst eine doppelte Namensangabe in der Fixture bereinigt werden. Danach belegte sie die unerwünschte Namensausgabe tatsächlich. Nun sind Name und Aktion in diesem Fall ausgeschlossen.
- Im ersten Chromium-Lauf scheiterten sieben Prüfungen. Eine Abfrage griff bei A4 auch auf verdeckten Inhalt zu. Mit dem sichtbaren, benannten Dialog fehlte auf Main weiterhin das betroffene Konto. Die acht Kernfälle bestanden nach der Korrektur. Die gesonderten K12-Messungen zeigten auch den Sprung bei 550 → 551 px mit einem mittellangen Namen in einer Zwischenfassung.
- WebKit hielt nach dem Breitenwechsel 1280 → 1024 px teilweise noch die vorherigen Tabellenmaße. Der äußere Scrollbereich wurde für diesen Tabellenaufbau korrigiert. Privat und zentral bestanden anschließend je neun Größenproben. Zwei weitere Fälle mit langen Positionsnamen und großem Betrag erforderten einen Umbruch zwischen Feldname und Wert. Eine Kontrollmessung am Desktop ergab zu kleine Ziele von 34 bzw. 36 px. Drei von vier gezielten Tests scheiterten vor der Begrenzung auf mindestens 44 px.
- Beim kontrollierten Dialogwechsel wartet der Test auf das native Schließen, bevor die simulierte Uhr weiterläuft. Die Positionsprüfung deckte auch die unpassende X-Spalte in der Familienentscheidung auf. Beide Korrekturen bestanden in sechs Browserfällen. Die Uhr erhält im PIN-Editor eine eigene Rasterzeile, damit der Titel das erste Feld im Querformat nicht verdeckt.
- Der zusätzliche Test für den Systemfarbmodus scheiterte in Firefox am Fokusring von Zurück. `rgb(51, 153, 255)` auf Weiß ergab 2,94066 ∶ 1. Mit `CanvasText` in genau dieser Entscheidung beträgt das gemessene Verhältnis in den drei Testprofilen 21 ∶ 1. Der Test vergleicht den berechneten Umriss mit der Dialogfläche und prüft Breite und Stil.
- N8 begann mit neun fehlgeschlagenen PDF-Prüfungen. Allein die Formatkorrektur ließ drei Fälle mit zu geringem Spaltenabstand offen. Mit der angepassten Mengenspalte bestanden alle neun. Der anschließende PDF-Schwerpunkt mit Berechtigungen, Laufdaten, Auszahlung, Anhang im Testpostfach und Datei-Exporten bestand mit 43 Fällen.

## Serverseite

In [Lauf 52792220167](https://github.com/Camptower/camptower/actions/runs/52792220167/job/163408797775) erwartete der Test der anonymen Offline-Schichtseite noch `fliegerlager-kiosk-v98-private-v2`. Die Schichtseite verwendet dieselbe Kioskversion 99 wie der Service Worker und ergänzt `-private-v2`. Die Abweichung war lokal reproduzierbar. Nach Anpassung des exakten Vergleichswerts in `test_offline_shifts.py` bestanden zusätzlich je 13 gezielte Prüfungen mit SQLite und PostgreSQL 17.12. Die Tests zu CSRF, fehlender Freigabe, ausgeschalteter Funktion, Anonymität und Trennung der drei Bereiche blieben erhalten. Der Anwendungscode änderte sich dabei nicht.

| Prüfung | Ergebnis |
| --- | --- |
| Dieselben fachlichen Filter auf Main und im Paket, SQLite | 115 ausgewählte Funktionen mit 176 Fällen auf Main. 119 Funktionen mit 185 Fällen im Paket. Alle bestanden. |
| Gegenproben A7 und N2 | Alle 21 bestanden. Zwölf Fälle mit optionalem Akteur und neun zu wiederholten Anfragen, gelöschtem Eintrag, Rechteentzug und späterer Änderung. |
| PostgreSQL 17.12 über lokalen Socket | 37 bestanden, darunter sieben Konkurrenzproben zu Abschluss, Wiederholung, Mahlzeitensperre und Bestellversand. Testserver danach beendet. |
| Statische Prüfungen | Django-Systemprüfung ohne Beanstandung. Ruff und Format für neun geänderte Python-Dateien sowie `node --check` für beide Browserdateien bestanden. MyPy ohne Fehler in den drei geänderten Python-Modulen. Zwei bestehende Hinweise auf untypisierte Funktionskörper in `importers.py` und `views.py`. |

Die SQLite-Auswahl umfasst Familienabrechnung, privates und zentrales Konto, Vollmacht, Begleitung, Frühstück, Lagerphasen, Schichten, Bewegung, Einzel- und Lauf-PDF, Versandanhänge im Testadapter, Auszahlung sowie den Service Worker. Die Hinweise beim Lauf betreffen das lokal fehlende Verzeichnis `src/staticfiles` und zwei Django-Abkündigungen des bestehenden Mailtests. Auf Main gab es 151, im Paket 157, bei A7/N2 21 und bei PostgreSQL 31 Hinweise.

### Testbestand und Abdeckung

Der Vergleich zählt deklarierte Tests und Prüfungen statisch. Parametrisierungen und Schleifen erzeugen zusätzlich Laufzeitfälle. Die Abdeckung für `src/billing` gilt ausschließlich für die fokussierte SQLite-Auswahl.

| Zählung | Main | Paket |
| --- | ---: | ---: |
| Python-Testmodule / Testfunktionen | 179 / 2743 | 179 / 2747 |
| Python-`assert` / `pytest.raises` | 12320 / 464 | 12371 / 464 |
| Playwright-Dateien / Testdeklarationen | 43 / 240 | 43 / 245 |
| `expect` einschließlich `soft` und `poll` | 2951 | 3049 |
| Aufgelistete Fälle der zwei geänderten Browserdateien in Chromium | 72 | 80 |
| Ausgeführte Anweisungen | 8097 / 20590 | 8111 / 20604 |
| Ausgeführte Zweige | 1183 / 6522 | 1185 / 6524 |

Der Abgleich auf unveränderten Zeilen ergab keinen Verlust ausgeführter Anweisungen oder Zweige. Im umgebauten Teil stehen 39 statt 25 ausgeführte Anweisungen und 21 statt 19 ausgeführte Zweige. Die Views gewinnen 13 Anweisungen und sechs Zweige. Der Exporter gewinnt eine Anweisung und fasst vier doppelte Vorzeichenzweige zusammen. Die PWA-Datei bleibt bei gleicher Abdeckung. Alle früheren Python-Assertions und Browser-Erwartungen sind enthalten. Die Cache-Werte wurden von der bisherigen Basis 96 auf 97 fortgeschrieben. Die erwarteten Oberflächenversionen sind 101 für Verwaltung, 99 für Privatkiosk und 98 für Zentralkiosk. Keine neuen Skips, Filter, Lockerungen oder längeren Zeitlimits.

## Browser und Navigation

Playwright 1.66.0 mit Chromium 160.0.8195.19, Firefox 162 und WebKit 27.2. Jeder Lauf verwendete einen Worker mit lokaler Datenbank. Für den Frühstücksweg war `CAMPTOWER_UI_EVIDENCE=1` gesetzt.

| Auswahl | Ergebnis und Einordnung |
| --- | --- |
| 23 Fälle je Engine | Im ersten Durchgang dieser Auswahl bestanden 68 von 69. Beim privaten WebKit-Tagesdetail kam Escape laut Trace vor `showModal()`. Der Text war schon im unsichtbaren DOM. Die Prüfung wartet jetzt auf `:modal`, Titel- und Rückgabefokus. |
| Betroffene Dialoge, Salden, Kopf und Touchziele | 27 von 27 bestanden einschließlich des zuvor fehlgeschlagenen Falls. In allen drei Engines wurden privater und zentraler Weg nachgeprüft. |
| Letzter Stand mit Fokusring und explizitem Tab zum X | 12 von 12 bestanden. Je Engine Familienentscheidung mit und ohne JavaScript sowie Schnellstorno privat und zentral. Die beiden bisherigen Aufrufer der Kontrastprüfung bestanden zusätzlich in Chromium. Damit hat jeder der 69 ausgewählten Browserfälle einen grünen Nachweis. |
| Zusätzliche Kalenderprobe K13 | 3 von 3 bestanden. Der zugängliche Name enthält beide Statusangaben. Je Engine waren bei 320, 368, 369, 390, 844, 1024 und 1280 px alle sieben Mittelpunkte erreichbar. Kleinste Tageshöhe 74,75 px, Spaltenabstand rund 12 px, keine horizontale Überbreite. Enter und Escape führten zum Detail und zurück zum Auslöser. |
| Offline und schnelle Mehrfachbetätigung | 6 von 6 in Chromium. Getränke und Snack erzeugen je eine Buchung. Bei Antwortverlust nach dem Speichern wird der Verlauf geprüft. Verbindungsausfall, Gateway-Fehler und sicherer GET-Rückweg der Verwaltung sind abgedeckt. |
| Gegenproben im ersten Durchgang | Frühstück während und vor dem Lager, Rückgabe der Scrollsteuerung, Login und Buchung, Kontowechsel, Abmeldung nach Inaktivität, alter Ablehnungstab, beide PWA-Bereiche und PDF-Rahmen bestanden je Engine. |

Die Zeitprobe verwendet reale Maus-, Touch- und Tastatureingaben und eine kontrollierte Uhr. Nach einem Zeitsprung über eine Warnschwelle nennt die Ansage die echte Restzeit. Die gesamte Folge im Test war 30, 10, 28, 30 und 10 Sekunden über mehrere neue Fristen. Weiterlaufen und Dialogwechsel erhöhen die Zahl der Ansagen nicht. Ein ergänzender Chromium-Versuch mit 21 Touch-Bewegungen scrollte bis zur Speichern-Aktion und setzte von zehn Sekunden auf zwei Minuten zurück.

### Messbedingungen

Die [CSV](messungen.csv) enthält 270 Stichproben mit insgesamt 5217 erfassten Elementen. Je Engine sind es 84 Zustände bei 100 % und sechs bei 200 %. Die Messungen stammen aus den jeweiligen Korrekturschritten. Die Normalansichten blieben beim abschließenden Wechsel der Systemfarbe unverändert. Die Spalten `Mehr_Kontrast`, `Systemfarben` und `Bewegung_reduziert` stehen für die tatsächlich zutreffenden Media Queries, die Spalte `Kontrast` für die Anwendungseinstellung. 1 bedeutet aktiv. Fehlende Werte bei Kontur oder Fokus bedeuten, dass kein entsprechendes Element gemessen wurde.

- Die Auswahl reicht von 320 px bis 1280 × 1024 px und enthält 390 × 844, 844 × 390, 768 × 1024 und 1024 × 768. Für den echten Seitenzoom wurde ein 1280 × 1024 großes Fenster auf 200 % gestellt. Chromium nutzte die lokale Browser-Zoomfunktion, Firefox und WebKit das jeweilige Browserprotokoll. Ergebnis in allen drei Engines war 640 × 512 CSS-Pixel bei DPR 2. Ein erster WebKit-Versuch startete mit doppelter Pixeldichte und wurde mit Ausgangsdichte 1 korrigiert. Beim raschen Verlassen der Übersicht wurden in der Zusatzprobe zwei Schriften abgebrochen. Mit der bestehenden Wartefunktion für Seitenlayout und Schriften waren die Requests vollständig. Der reguläre Familienfall bestand in allen drei Engines.
- Die kleinste Buttonseite maß 44 px. Von 630 Schaltflächen lag der Mittelpunkt in 558 Fällen innerhalb des geprüften Ausschnitts. Alle 558 Mittelpunkte trafen das korrekte Element. Die übrigen lagen außerhalb des sichtbaren Bereichs. Für Menü, Abmeldung und Tages-X wurden zusätzlich Punkte 5 px von beiden Seiten entfernt geprüft. Der Inhalt scrollt vertikal. Seite und geprüfter Rahmen hatten jeweils 0 px horizontale Überbreite. Firefox meldete für den Inline-Text der Uhr 42 px Scrollbreite bei 0 px Clientbreite. Das Textrechteck selbst maß rund 41,6 px und blieb innerhalb der Uhr.
- Die Werte beruhen auf berechneten Farben, über dem jeweiligen Hintergrund zusammengesetzt, und relativer sRGB-Leuchtdichte. Niedrigster Textkontrast 5,14 ∶ 1. Bei gemessenen gerahmten Bedienelementen betrug der größere Kontrast von Rand oder Fläche zur Umgebung mindestens 3,96 ∶ 1. Die gemessenen Fokusumrisse erreichten mindestens 9,79 ∶ 1. Mit hohem Anwendungskontrast ohne erzwungene Systemfarben lagen die Minima bei 6,58, 8,49 und 20,03 ∶ 1. In der separaten [Tastaturprobe mit Systemfarben](a4-systemfarben-nachher.png) wurden die Ziele über Tab und Umschalt-Tab erreicht. In allen gemessenen Zuständen mit reduzierter Bewegung dauerte der CSS-Übergang der untersuchten Elemente 0 s. Hover und gedrückte Hauptaktionen wurden vor dem Loslassen getrennt erfasst.
- Der Sprungtest von K12 umfasste je 57 Breiten pro Name. Bei den drei Testnamen wurden die Gruppen erstmals bei 551, 580 bzw. 767 px einzeilig. Die absoluten Grenzen hängen vom Inhalt ab. Das Raster der angefassten Tages-, Storno-, Listen-, Abrechnungs- und Check-in-Dialoge hat statt 26 px Innenabstand und 8 px Radius nun 16 px innen auf kleinen und 24 px auf breiten Fenstern sowie 16 px Radius. Die Schaltflächen verwenden 8 px Radius.

### Abweichende Diagnosen

Ein zusätzlicher 25-Schritte-Tab-Test verlangte den DOM-Fokus durchgängig innerhalb des Check-ins. Er scheiterte in WebKit beim 21. Schritt sowohl auf Main als auch mit der Änderung. Das Dokument verlor den Fokus, `activeElement` war `BODY`, `:modal` blieb wahr. Ein Fokusversuch auf ein Element hinter dem Dialog schlug fehl. Der nächste Tab führte zurück in den Dialog. Die strikte Zusatzprobe bleibt als Abweichung ausgewiesen. Die Anwendung erhält keine eigene Fokusfalle. Bei der separaten Tastaturprobe für das X der Schnellbuchung war zunächst der Fokuswechsel zum Titel noch ausstehend. Nach abgewartetem Titelfokus bestanden Tab, Umschalt-Tab und der sichtbare Ring.

Zu [#836](https://github.com/Camptower/camptower/issues/836) war bis zum Ende der Interaktion keine CSP-Verletzung im beobachteten WebKit-Dokument vorhanden. Die instrumentierte Messung erfasste erst bei der temporären Testaufnahme das Einfügen von `<style>body {}</style>` ohne Nonce und die folgenden `style-src-elem`-Meldungen im Dokument und in `about:blank`. Playwright 1.66 nimmt bei `only-on-failure` vor dem Schließen vorläufige Bilder auf. Auch ein gezielter direkter Screenshot reproduzierte die Meldung auf Main. Der Screencast-Pfad aus #842 blieb unverändert. Keine Konsolenfilterung und keine Ausnahme in der CSP.

## PDF und Grenzen

Webansicht, PDF-Zeichenoperationen, extrahierter Text und gerendertes Papier wurden getrennt geprüft. Neun Dokumentpaare mit insgesamt 13 Seiten je Stand enthielten 125 unveränderte Beträge samt Vorzeichen. Der Textvergleich glich Erstellungszeit und die ursprünglich durch Überlappung fehlende Leerstelle zwischen Menge und Minus an. Beim größten Betrag von 99.999.999,99 € liegen laut Poppler 11,61 pt zwischen Menge und Minus. Die Bilder zeigen unveränderte Ausschnitte der mit 108 dpi gerenderten Seiten. Die Web-Gegenprobe umfasste vier aktive Personen und eine archivierte Person ohne Aufnahme in den neuen Lauf.

Der Browser prüfte Inline-Antwort, PDF-Download einschließlich Dateianfang und -ende, weiße Papierfläche, Schließen und Fokusrückgabe. Beim nativen Chromium-Betrachter kam zusätzlich auf beiden Ständen ein abgebrochener interner `chrome-extension`-Request vor. Der Dokument-GET antwortete mit 200 und das PDF war sichtbar. Nachträgliches Verkleinern einer bereits geöffneten Desktopansicht kann das native Papier anschneiden. Der mobile Beleg zeigt deshalb die direkt im kleinen Fenster geöffnete Vorschau.

Die Prüfung belegt weder physischen Druck noch andere native Betrachter, reale iOS- oder Android-Hardware, Bildschirmtastatur, Vorleseverhalten oder Installation auf einem Gerät. Statusansagen sind über DOM und Ereignisse geprüft. Die Zahlenproben erlauben keine Aussage über sämtliche Belege oder die vollständige Barrierefreiheit der Anwendung.

<details>
<summary>Auswahl für die wiederholbare Browserprüfung</summary>

Aus dem Projektverzeichnis mit der lokalen E2E-Testkonfiguration, ohne produktive Datenbank oder externe Versandadapter. Die ersten zwei Aufrufe enthalten die oben genannten 69 und sechs Fälle. Der dritte prüft die weiteren Aufrufer der gemeinsamen Kontrastberechnung.

```bash
export CAMPTOWER_UI_EVIDENCE=1
node_modules/.bin/playwright test --workers=1 tests/e2e/kiosk_mobile_balance_session.spec.js tests/e2e/fliegerlager.spec.js tests/e2e/kiosk_profile_stammdaten.spec.js tests/e2e/pwa.spec.js \
  --grep 'meal status and quick cancellation|settlement change returns|the clock leaves|real input resets|long account header|PWA PDF preview|announces only the two|denial cannot restart logout|mobile kiosk balance follows|Private kiosk installs|Central kiosk exposes|Kiosk login and basic booking|Breakfast bookings can be managed|Closing breakfast dialogs|Mobile Kiosk: summary invoice|Mobile Kiosk: check-in date|Kiosk meal calendar saves'
node_modules/.bin/playwright test --workers=1 tests/e2e/kiosk_mobile_balance_session.spec.js tests/e2e/fliegerlager.spec.js tests/e2e/kiosk_profile_stammdaten.spec.js tests/e2e/pwa.spec.js --project=chromium \
  --grep 'Open kiosk stops on disconnect|Gateway outage while online|Administration offline card|Kiosk quick booking becomes busy|Kiosk food quick booking shows|Kiosk lost response after commit'
node_modules/.bin/playwright test --workers=1 tests/e2e/fliegerlager.spec.js --project=chromium \
  --grep 'Admin creates and edits a manual booking and sees the change log|Dark theme keeps contextual surfaces readable and responsive'
```

Die zusätzlichen Messungen zu Umbrüchen, Systemfarben, Seitenzoom, Papier und nativen Browsergrenzen stammen aus lokalen Einzelproben und sind getrennt von den dauerhaften Tests ausgewiesen.

</details>
