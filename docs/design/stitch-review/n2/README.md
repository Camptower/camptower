# Einmal speichern trotz zweiter Eingabe

Beim [Befund N2 aus dem Nachaudit zu #833](https://github.com/Camptower/camptower/blob/d7db7d391b28d074b3535e2310455cf6b5d62755/docs/design/ui-audit.md#doppelte-eintr%C3%A4ge) führte ein zweiter Tastendruck auf der Formularseite zu einer zweiten internen Buchung. Der Fehler ließ sich auf dem [Ausgangsstand 6b403f1](https://github.com/Camptower/camptower/commit/6b403f1dafc982cc88723c82613f43deec391c3c) in allen fünf Fällen reproduzieren. Nach dem Rebase habe ich dieselben Schritte auf Main und mit dem Fix wiederholt. Der Vergleich zeigt, was nach zweimaligem Antippen bei einer Zahlung von 5 € auf der Personenseite steht. Alle Daten sind synthetisch. Es floss kein Geld.

| [Main @ 7d1ce53](https://github.com/Camptower/camptower/commit/7d1ce53c8ad59f187a4900099b232d55d1690dd5) · zweimal gespeichert | [N2 @ b74ebee](https://github.com/Camptower/camptower/commit/b74ebeed0bdba1a916027aac67c3400d7d0f885e) · einmal gespeichert |
| --- | --- |
| ![Zwei Bestätigungen und 10 €](vorher-mobil.png) | ![Eine Bestätigung mit Nummer und 5 €](nachher-mobil.png) |

## Den Versuch wiederholen

1. Mit Vollzugriff (V) oder Bearbeitungsrechten (B) eine eigene synthetische Person unter `/participants/<id>/` öffnen. „Zahlung erfassen“ führt zu `payments/new/`, „Position buchen“ zu `charges/new/`. Der normale Klick öffnet den Dialog, Strg-Klick die Seite in einem eigenen Tab. Für den direkten Einstieg das Linkziel aufrufen.
2. Eine Zahlung über 5 € oder eine Einheit „Sonstige Kosten“ zu 5 € erfassen. Pro Fall eine eigene Markierung in Notiz oder Beschreibung verwenden. Die lokale WSGI-Testumgebung hält die fertige POST-Antwort vor dem Versand 1.650 ms zurück. Zweimal im Abstand von rund 400 ms „Speichern“ betätigen.
3. Auf der Personenseite die Bestätigungen zählen. Unabhängig davon in der Datenbank unterschiedliche IDs für Person und Markierung mit `deleted_at IS NULL` zählen. Ein abgebrochener Seitenwechsel kann im Browser die erste Antwort verdecken. Daher zählt für die POSTs der Eingang am Server.

| Fall aus den [Originalmessungen](https://github.com/Camptower/camptower/blob/d7db7d391b28d074b3535e2310455cf6b5d62755/docs/design/ui-audit/nachaudit/zweite-eingabe.csv) | POSTs Main → N2 | Aktive Einträge Main → N2 |
| --- | ---: | ---: |
| 1 · V · Zahlung direkt · Enter | 2 → 1 | 2 → 1 |
| 2 · V · Zahlung direkt · Touch | 2 → 1 | 2 → 1 |
| 3 · B · Zahlung im neuen Tab · Enter | 2 → 1 | 2 → 1 |
| 4 · B · Kostenposition im neuen Tab · Enter | 2 → 1 | 2 → 1 |
| 5 · B · Zahlung ohne JavaScript · Touch | 2 → 2 | 2 → 1 |
| 6 · V · Zahlung im Dialog · Touch | 1 → 1 | 1 → 1 |
| 7 · B · Kostenposition im Dialog · Enter | 1 → 1 | 1 → 1 |

Die [neue Messreihe](messungen.csv) enthält pro POST eine Zeile. Für Enter war das Browserfenster 1280 × 1024 px groß, für Touch 390 × 884 px. Einträge und Bestätigungen gelten je Versuch. Die Fälle 8–12 ergänzen Kostenpositionen ohne JavaScript und vier dunkle Ansichten. Alle zwölf Fälle endeten mit genau einer Bestätigung und einem aktiven Eintrag. In allen zehn JavaScript-Fällen war der Speicherstatus sichtbar. Die Formulare meldeten `aria-busy="true"` und „Speichern“ war deaktiviert. Keine unerwarteten Anfragen, Konsolenfehler oder horizontalen Überläufe.

## Was bei einer Störung passiert

- **Keine Bestätigung.** Die Testumgebung schloss nach dem Datenbank-Commit die Verbindung, bevor der Browser die Antwort erhielt. Mit aktivem Service Worker blieben auf Desktop und Mobil die Eingaben erhalten. In Chromium, Firefox und WebKit ergab das erneute Senden jeweils einen aktiven Datensatz. In Chromium löste auch eine um 35 Sekunden verzögerte Antwort nach 30 Sekunden denselben Hinweis aus. Der Fokus lag wieder auf „Speichern“. [Zahlung im eigenen Formular, 1280 × 1024](antwort-fehlt-desktop.png) · [Kostenposition im Dialog, 390 × 884](antwort-fehlt.png)
- **Ungültige oder abgelaufene Kennung.** Speichern bleibt gesperrt. Die gefüllte Schaltfläche „Einträge prüfen“ führt zu den Zahlungen oder Buchungen der Person. Die umrandete Schaltfläche „Neues Formular öffnen“ beginnt eine neue Eingabe mit eigener Kennung. Die Schaltflächen blieben bei 320 × 568 und im [Querformat mit 844 × 300](formular-querformat.png) sichtbar. [Dialog, 1280 × 1024](formular-ungueltig-desktop.png) · [Seite im Dunkelmodus, 390 × 884](formular-ungueltig-mobil.png)
- **Ohne JavaScript.** Während der Navigation zeigt der Browser den Ladezustand. Der Hinweis vor dem Absenden erklärt die Wiederholung. Auch wenn beide POSTs den Server erreichen, bleibt nur eine Buchung. Bei ungültiger Kennung liefert der Server den Fehler und beide Schaltflächen direkt im HTML. [Zahlung, 1280 × 1024](ohne-js.png) · [Kostenposition, 390 × 884](ohne-js-mobil.png). Beide Ziele wurden für beide Buchungsarten geöffnet.
- **Bewusst zweimal.** Ein neuer Tab und ein neu geöffneter Dialog für dieselbe Person erhielten unterschiedliche Kennungen. Bei identischen Werten entstanden für jede Buchungsart zwei Datensätze mit zwei unterschiedlichen Nummern. Eine bereits verwendete Kennung mit geänderten Angaben erzeugt dagegen einen Konflikt. Frühere Doppelbuchungen bleiben unangetastet.

## Vergleich mit Stitch

Die vorhandenen HTML-Exporte aus [Projekt 10047472687122415544](https://stitch.withgoogle.com/projects/10047472687122415544) wurden lokal in Chromium mit den Projektschriften gerendert. Die Screenshots zeigen die laufende Django-Anwendung. Für die Warte- und Wiederholungszustände wurden die vorhandenen Formulare und Schaltflächen verwendet.

| Referenz | Prüfung in der Anwendung |
| --- | --- |
| `node_14915605020221833707` · Personengebundene Erfassung · 1280 × 1024 | [Zahlung im eigenen Tab](zahlung-desktop.png). Die Karte ist wie im Entwurf 672 px breit. Betrag und Datum stehen nebeneinander mit 16 px Abstand. Die Verwaltung behält 24 statt 32 px Innenabstand, ihre Feldgrößen und die Angaben zu Lager und Person. |
| `node_7326177765683021776` · Teilnehmerdetail · 1440 × 1024 | Der gemeinsame native Dialog bleibt am Desktop 576 px breit. Die Referenz zeigt 480 px. Auf Mobil sind es bei 390 px Fensterbreite 366 px. Kurze Ansichten scrollen im Dialog, Aktionen bleiben erreichbar. |
| `node_7644217041665680256` · Mobile Verwaltungsnavigation · 390 × 884 | Die vier Navigationsziele bleiben unten. Der [Status der Kostenposition](kostenposition-mobil.png) liegt darüber. Geprüft wurden die tatsächlichen Elementgrenzen und die Sichtbarkeit am Mittelpunkt. |
| CampTower-Designsystem · `components/button.html` und Aktionsgruppe der Erfassung | Beide Navigationsziele verwenden die Schaltflächen der Anwendung mit mindestens 44 px Höhe, 8 px Radius und 8 px Abstand. Sie bleiben echte Links, die sich auch in einem neuen Tab öffnen lassen. Bei unklarer Antwort bleibt „Speichern“ die Hauptaktion. Bei gesperrtem Formular übernimmt „Einträge prüfen“ den Fokus und die Hauptfarbe. |

In zwölf Varianten mit ungültiger Kennung erreichte die Tabulatortaste von „Einträge prüfen“ aus immer „Neues Formular öffnen“. Die Mittelpunkte beider Schaltflächen waren frei anklickbar. Bei 390 px Breite standen die Aktionen im Statusfeld untereinander mit jeweils 304 × 44 px. Ohne JavaScript hatten sie nebeneinander 164 × 54 px, der längere Text brach um. Der geringste gemessene Kontrast zwischen Beschriftung und Schaltfläche betrug 7,69∶1 im Ruhezustand und 5,98∶1 beim Überfahren mit der Maus.

## Technischer Nachweis

Die ersten [Wiederholungstests](../../../../tests/test_participant_entries.py) zeigten auf Main in vier Fällen zwei IDs. Bei [parallelen Anfragen](../../../../tests/test_security_concurrency.py) auf PostgreSQL schlugen beide Tests mit demselben Formular fehl. Beide Kontrollen mit getrennten Formularen bestanden. Die [Browserprüfungen](../../../../tests/e2e/participant_entries.spec.js) zeigten zuerst die fehlende Sperre auf der Seite und das fehlende Attribut `aria-busy` im Dialog.

- Jedes neue Formular erhält eine signierte Kennung. Sie gilt eine Stunde für die jeweilige Sitzung, das Konto, das Lager, die Person und die Buchungsart. Die Transaktion prüft die aktive Person, die Berechtigung sowie gegebenenfalls das Familienziel erneut. Die Datenbank lässt jede Kennung nur einmal zu. Auch nach einer Korrektur oder Stornierung bleibt sie an dieselbe Nummer gebunden. Ein Rollback gibt die Kennung wieder frei.
- PostgreSQL 16.16 sperrt die Person mit `FOR NO KEY UPDATE`. Der Regressionstest zur gleichzeitigen Löschung prüft, dass der Fremdschlüssel des Protokolls die Transaktion abschließen kann. SQLite reserviert vor der Abfrage den Schreibzugriff. Die [Migration 0115](../../../../src/billing/migrations/0115_participant_entry_nonce.py) wurde mit Altdaten und vorhandener Kiosk-Kennung in beide Richtungen geprüft.
- Auf PostgreSQL bestanden alle 33 gezielten Tests. Mit einer SQLite-Datei bestanden 32, der PostgreSQL-Sperrtest entfiel dort. Im erweiterten PostgreSQL-Lauf bestanden 338 Tests. Elf Fälle betrafen andere Datenbanken. Im separaten HTTP-Test gegen PostgreSQL ergaben sechs gleichzeitige POSTs je Art eine Buchung. Vier neue Formulare mit gleichen Angaben ergaben vier weitere. Zusammen mit der wiederholten Anfrage nach einem Verbindungsabbruch waren es je sechs Buchungen zu 5 €. Die Salden betrugen −30 € für Zahlungen und +30 € für Kostenpositionen. Ein fehlendes CSRF-Token und entzogene Rechte verhinderten weitere Einträge.
- In sechs weiteren Versuchen bestätigte `pg_locks`, dass die zweite Verbindung bereits auf die erste wartete. Für beide Buchungsarten speicherte der wartende POST nach einem Rollback genau einmal (HTTP 200). Bei abweichenden Angaben nach dem Commit blieb der erste Betrag erhalten (422). Wurden die Bearbeitungsrechte während der Wartezeit entzogen, blieb das Konto ohne Buchung (403).
- `npm run test:local` bestand alle sechs Schritte mit 3.849 regulären Python-Tests, 33 seriellen Migrationstests und 651 Playwright-Fällen (je 217 in Chromium, Firefox und WebKit, ohne Wiederholung). Die 70 im SQLite-Lauf ausgelassenen Fälle liefen separat auf PostgreSQL oder als Benchmark. Ruff, Django und mypy für 254 Quelldateien waren grün.
- Die Abdeckung von `src/billing` im gleichen regulären pytest-Lauf (SQLite, zwei Worker, Migrationen separat) stieg von 89,3744 % auf 89,4047 %. Bei den Anweisungen waren es 91,6784 % → 91,6981 %, bei den Verzweigungen 82,0767 % → 82,1440 %. Keine zuvor ausgeführte unveränderte Anweisung oder Verzweigung ging verloren. Nur die Zeilensperre in `create_participant_entry` erfordert den separaten PostgreSQL-Lauf. Dort wurden sowohl die Anweisung als auch die Verzweigung ausgeführt.
- Bei 100.000 Positionen blieb der Positionsbericht innerhalb der Grenzwerte. Die Mediane betrugen 0,50 s auf PostgreSQL und 0,67 s auf SQLite.

Die Browserprüfungen verwendeten Playwright 1.66.0 mit emulierten Ansichtsgrößen. Der automatisierte Verbindungsabbruch blockiert den Service Worker zur gezielten Antwortsteuerung. Die unabhängige Prüfung mit aktivem Worker trennte die Verbindung am lokalen Server. Tastatur, Fokus, Statusregionen, Touch und Hell- und Dunkelmodus wurden geprüft. Physische Geräte und ein Screenreader waren nicht Teil des Versuchs.
