# Paket 2 · Eingaben korrigieren und sicher zurückkehren

**A9, A12, N6, C1, K6 und N7 sind in Arbeit.** Für die Einstufung im [Maßnahmenplan](../../ui-audit.md#paket-2-validierung-und-fehlerwege) zählt die geprüfte Übernahme auf Main. Die [Bildpaare](bilder.md), die [Messungen](messungen.md) und die [Testbilanz](pruefung.md) ergänzen die ursprünglichen Belege.

Der erste Vergleich lief auf [`e97c4cb`](https://github.com/Camptower/camptower/commit/e97c4cb65235f1bfb53d6ca3fc2a91de28c3b60e). Der Branch enthält [`7462e4c`](https://github.com/Camptower/camptower/commit/7462e4c605a38d225011bf22ca5e309ee0744e5a) einschließlich #842. [Die Basis nach #843](https://github.com/Camptower/camptower/commit/24ebcba74fb72ae09b79511344e86f2c8b2b9b45) enthält zusätzlich die Ladeprüfung für Schriften im WebKit-Versandtest. Der Anwendungscode war in allen drei Ständen identisch. Die beiden Teständerungen bleiben erhalten. Für die spätere Gegenprobe der Anlage wurde ebenfalls der ursprüngliche Stand separat gestartet. Die Nachher-Aufnahmen beziehen sich auf den im PR verlinkten Code- und Teststand.

Die Beispieldaten stammen aus lokalen Testdatenbanken. Desktop zeigt 1280 × 1024 px hell und Mobil 390 × 884 px dunkel. Die Rollen Leitung und Bearbeitung entsprechen Admin und Bearbeiter. Die Nummern in den Pfaden dienen als Beispiele. Die [ursprünglichen Screenshot-Regeln](../../ui-audit.md#regeln-aus-den-screenshots) sind unabhängig von der [Stitch-Systeminstanz](../../ui-audit.md#welche-fassung-gilt) zu lesen.

## A9 · Fehler am betroffenen Vorgang

In allen vier Fällen führte der Einstieg über das Lager und die zugehörige Liste. Bei serverseitigen Gegenproben wurde die native HTML-Prüfung gezielt umgangen. Der korrigierte Versuch läuft durch die vorhandene Speicherfunktion. Die [Browserfälle](../../../../tests/e2e/validation_paths.spec.js) prüfen die POST-Folge, der [Rollentest](../../../../tests/test_view_permissions.py) die unzulässigen Direktzugriffe.

| Weg mit Bearbeitung | Auf Main | Im Entwurf und nach Korrektur |
| --- | --- | --- |
| Dienste → Vorlagen → [Anlegen](a9-dienst-neu-desktop-nachher.png) und [Bearbeiten](a9-dienst-aendern-mobil-nachher.png) · `/camps/1/shift-templates/` | Drei Leerzeichen im Namen schlossen das Fenster. Beim Bearbeiten erschien eine grüne Fehlermeldung. Trotz des Feldminimums speicherte ein direkter POST auch null Personen. | HTTP 422 mit gebundenem Formular, zwei Personen, Beschreibung und Uhrzeit. Der Name erhält Fokus. Bei null Personen führt der Fehler zur Mindestzahl eins. Nach Korrektur je ein Speicherversuch mit Weiterleitung. Beide richtigen Vorlagen sind nach Neuladen vorhanden. |
| Finanzen → Auslagen → [Ablehnen](a9-auslage-mobil-nachher.png) · `/expenses/1/reject/` | Drei Leerzeichen reichten für die Ablehnung. | Der [Dienst](../../../../src/billing/services.py#L3034) prüft den gesperrten Datensatz und den bereinigten Grund. Ohne Grund bleiben Status, Entscheider, Zeitpunkt und Benachrichtigung unverändert. Eine zwischenzeitliche Entscheidung hat Vorrang. Escape gibt den Fokus an den Auslöser zurück. Ein anderer Antrag übernimmt keine Fehler. |
| Teilnehmende → Anfragen → [Prüfen](a9-anfrage-mobil-nachher.png) · `/camps/1/participants/3/approve/` | Die Liste ersetzte die zweite Anfrage. Der falsche Satz war verloren. | HTTP 422 öffnet nur diese Anfrage. Die Auswahl, der fehlerhafte Hilfssatz 1,2 und der Berufssatz 0,375 bleiben erhalten. Tab führt nach der Korrektur zu 0,5 weiter zum Berufssatz. Erst die bestätigte Freigabe entfernt die Zeile. Die andere Anfrage bleibt offen. Bearbeitung erhält keine private Adresse. PIN und Prüfung der Preisangaben bleiben Pflicht. |
| Teilnehmende → Person → [Position buchen](a9-menge-desktop-nachher.png) · `/participants/1/charges/new/` | Bei Menge null erschien der interne Name der Datenbankbedingung. | „Die Menge muss größer als 0 sein.“ steht am Feld. Dialog und Vollseite behalten die Buchungskennung aus #837. Je ein korrigierter Versuch ergab genau eine Position mit Menge 0,25 bzw. ohne JavaScript 0,50. Die Datenbankbedingung bleibt aktiv. |

**Sitzung und Rechte.** Nach Abmeldung und erneuter Anmeldung im zweiten Tab endet der alte Speicherversuch einmalig mit [403](a9-sitzung-mobil-nachher.png). Die Antwort enthält weder Felddaten noch den technischen Grund. Sie bietet einen festen Rückweg. Der Test prüft die unveränderte Datenbank und schließt automatisches Wiederholen aus. Ein extern verwaltetes Konto erreicht von [`/account/email/`](a9-email-desktop-nachher.png) das eigene Profil. Der Betriebszugang erreicht von [`/deployment/update/advanced/`](a9-update-mobil-nachher.png) über HTTP die Lagerübersicht. Beide Sperren bleiben 403. Für Bearbeitung führt der direkte Aufruf der Lagerbearbeitung weiterhin zur Anmeldung. Die [Fehlerseitentests](../../../../tests/test_error_pages.py) trennen HTML, JSON, Gäste und tokenhaltige Pfade. Dateizugriffe und absichtlich neutrale Antworten behalten ihre eigenen Schranken.

## A12 · Der letzte Tag darf der erste sein

Leitung öffnet über die Lagerübersicht [Lager anlegen](a12-anlage-desktop-nachher.png) unter `/camps/new/` oder [Lagerdaten & Einstellungen](a12-mobil-nachher.png) unter `/camps/1/edit/`. Main speicherte das Ende vor dem Beginn. Nun erklärt der fokussierte Überblick die Reihenfolge und verlinkt auf [das Enddatum](a12-zum-feld-mobil.png). Das Feld und die Übersicht verwenden dieselbe Meldung. Lager, Aktivierung und Funktionen bleiben bei einem Fehler unverändert. Gute bestehende Werte, offene Daten und ein eintägiges Lager bleiben zulässig. Die [Gegenprobe](../../../../tests/e2e/camp_list_and_create.spec.js) überprüft die Neuanlage, die Änderung, beide Feldwerte und den Datenbankstand.

## N6 · Der Zähler bestimmt die mögliche Aktion

Leitung und Bearbeitung erreichen `/camps/1/import/` über Teilnehmende → Teilnehmer importieren. Die frühere Kurzhilfe nannte zwei Spalten. Vorname, Nachname, Anreise, Abreise, Hilfssatz und Berufssatz kommen nun aus [derselben Feldliste](../../../../src/billing/importers.py#L35) für Hilfe, Vorlage und Prüfung.

- Mit [null gültigen Zeilen](n6-null-desktop-nachher.png) fehlen Bestätigung und Vorschauwert für den Import. Auch die direkte Bestätigung einer älteren leeren Auswahl erzeugt weder Daten noch Erfolg.
- Eine [gemischte Datei](n6-gemischt-mobil-nachher.png) zeigt beide Zahlen, den Grund je Zeile und die Folge der Bestätigung. Nur die gültige Zeile gelangt in die geschützte Vorschau und nach der Bestätigung in die Datenbank. Die Zahl bezeichnet verarbeitete Zeilen. Der bestehende Abgleich nach Lager und Namen bleibt erhalten.
- [CSV und XLSX](../../../../tests/test_importers.py) decken leere Dateien, nur ungültige Zeilen, gültige und gemischte Daten ab. Zu lange Namen und Kontaktdaten, Nullzeichen, numerische Null als Datum, nicht endliche Fördersätze und Nachtzahlen außerhalb des Datenbankbereichs dürfen die gültige Teilmenge nicht verdrängen. Eine numerische Notiz bleibt auch mit einer zusätzlichen Spalte erhalten. Manipulation, Ablauf, fremde Person, fremdes Lager und verlorene Rolle bleiben gesperrt.

## C1 · Meldungen im richtigen Schritt

Die [gemeinsame Ausgabe](../../../../src/templates/includes/messages.html) gibt Fehler als `alert` und Hinweise, Warnungen und Erfolg als `status` aus. Ein Text, ein eigenes Zeichen, eine Fläche und ein Rand kennzeichnen jede Art. Der Text bleibt stehen. Fehlermeldungen gehören ins offene Formular. Bestehende fokussierte Übersichten wie die im Elternportal behalten den benannten Bereich mit Feldlink. Eine zweite Live-Region würde dieselbe Information wiederholen.

| Rolle und Einstieg | Geprüfter Zustand |
| --- | --- |
| Leitung · `/camps/14/consent/guardians/` | Main stellte beide Ausgänge grün dar. Ein lokaler Adapter lehnt die [Einladung](c1-einladung-fehler-mobil-nachher.png) ab. Die Meldung erklärt den widerrufenen Zugang. Ein getrennter [Erfolg](c1-einladung-erfolg-mobil-nachher.png) landet im Testpostfach. |
| Eingeladene Person · `/guardian/portal/submit/` | Beim leeren Kontaktnamen führt die [fokussierte Übersicht](c1-portal-mobil-nachher.png) zum Feld. Der Hinweis bleibt erhalten. Die Zustimmung war anfangs leer. Nach bewusster Abgabe und Korrektur steht die Erklärung [in Prüfung](c1-pruefung-desktop-nachher.png). |
| Kioskgast · `/kiosk/register/` | Identische An- und Abreise sowie unterschiedliche PIN-Eingaben führen zu einem [sichtbaren Fehler im aktuellen Schritt](c1-anmeldung-mobil-nachher.png). Die Zusammenfassung erscheint einmal im Formular. Die fachliche Datumsregel für die Selbstregistrierung bleibt eigenständig. |
| Leitung · `/notifications/`, `/settings/legal/`, `/passkeys/` | [Leerer Gerätename](c1-rename-desktop-nachher.png) und [leere Kategorieauswahl](c1-preferences-mobil-nachher.png) ergeben HTTP 400. Ein [zu langer Rechtstext](c1-recht-mobil-nachher.png) bleibt unveröffentlicht. Der [Passkey-Abbruch](c1-passkey-desktop-nachher.png) ist in Chromium und Firefox nach dem Abruf der Optionen simuliert. WebKit zeigte die fehlende Unterstützung. |

## K6 · Im richtigen Kiosk bleiben

Über den privaten Kiosk `/kiosk/` und das Zentralgerät `/central/kiosk/` wurden [Dienste](k6-dienste-desktop-nachher.png), Gemeinschaftsauslagen und [Begleitprofil](k6-profil-mobil-nachher.png) jeweils direkt aufgerufen. Die Ziele `shifts/`, `shared-expenses/request/` und `family-members/1/profile/` behalten 403. Die frühere Textantwort erhält einen Rückweg im selben Kiosk. Bei gültiger Sitzung kann man sich abmelden. Auf dem Zentralgerät bleibt der Timer aktiv. Ein Gast durchläuft weiter den vorgesehenen Zugang.

**[Sitzungswechsel in zwei Tabs](pruefung.md#k6--sitzungswechsel-in-zwei-tabs).** Nach einer neuen Anmeldung weist der Kiosk das alte Abmeldeformular mit 403 ab. Die [Antwort im alten Tab](k6-sitzungswechsel-mobil-nachher.png) bietet einen festen Rückweg. Sie enthält kein neues Abmeldeformular und startet keinen weiteren Countdown.

Bei ausgeschalteten Mahlzeiten erklären `?dialog=meal-calendar`, `#essen` und `#meal-calendar` die [Sperre](k6-kalender-mobil-nachher.png) auf der Startseite mit HTTP 200. Der normale Start bleibt ohne Hinweis. Fragmente erreichen nur den Browser und erfordern JavaScript. Mit aktivem Modul öffnet sich der Kalender als Dialog und lässt sich mit Escape schließen.

## N7 · Einen neuen Link anfordern

Der Gast sieht unter `/account/recovery/confirm/synthetic-invalid/` weiterhin HTTP 400. Vorher führte der einzige Link zur Anmeldung. [„Neuen Link anfordern“](n7-mobil-nachher.png) öffnet jetzt per GET das Formular `/account/recovery/`. Der Weg zur Anmeldung bleibt erhalten. Die [Browserprüfung](../../../../tests/e2e/account_recovery_csrf.spec.js) zählt null POSTs. Die [Serverprüfung](../../../../tests/test_account_recovery.py) prüft die neutrale Antwort und die ausbleibende Zustellung.
