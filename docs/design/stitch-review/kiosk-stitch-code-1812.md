# Kiosk-Codeabgleich mit Stitch

Die 18 Varianten wurden im bestehenden Stitch-Projekt `10047472687122415544` aus vorhandenen Referenzen ergänzt. Für jede Variante wurde die HTML-Datei mit `file_get` gelesen und mit `file_render` gerendert. Der HTML-Export enthält Tailwind- und Font-CDN-Verweise. Die Umsetzung überträgt die Komponentenstruktur in Django und verwendet lokale CampTower-Klassen, Tokens und Symbole. Die Exportdateien dienen der Überprüfung der Herkunft.

| Ansicht | Übernommene Struktur und verbleibende Unterschiede |
| --- | --- |
| Lager-PIN | Kompakte Zugangskarte, Feld, Fehler und Weiter. Der Export vermischt den gemeinsamen Lagerzugang mit persönlichem PIN-Pad und Teilnehmerauswahl. Im Lagerzugang bleibt das reale gemeinsame PIN-Feld. |
| Wiederherstellung | Eigene kompakte Karten für Anforderung, neutralen Status, gültige Änderung und ungültigen Link. Auswahl oder E-Mail folgen dem tatsächlichen Formular. Gültigkeit und Modus werden serverseitig entschieden. |
| Vorlager | Badge und Startdatum vor der Countdown-Zahl, Vorab-Check-in in eigener Karte und sichtbare optionale Links zu Regeln, Stammdaten, Vollmachten und Hilfe. Die App zeigt nur aktivierte Vorbereitungsschritte; reservierte Zeiten aus Beispieldaten wurden nicht übernommen. |
| Wartung und leer | Neutrale Statuskarte mit erneutem Prüfen und erlaubtem Anmeldungseinstieg; die Wartungsantwort bleibt 503. Der Leerzustand bei Schnellbuchungen erklärt an der Liste, wann Inhalte erscheinen. Andere leere Funktionen behalten ihre vorhandene eigene Meldung. |
| Check-in | Kompakter Dialogkopf mit ×, optisch erkennbare Übernachtungswahl und primäre Speichern-Aktion. Namen bleiben schreibgeschützt; Serverfehler erscheinen als App-Meldung. Die exportierte editierbare Namenszeile und Feldfehler im Dialog wurden nicht übernommen. |
| Schnellbuchungsmenge und Storno | Kopf, getrennte Produktinformation, Zielauswahl und Mengenaktionen. Der Stornodialog zeigt Produkt und Preis vor der Bestätigung. Schnellauswahl und zusätzliche Bestätigung folgen weiter der tatsächlichen Buchungslogik. |
| Gemeinschaftsauslage | Kiosk-Rahmen, strukturierte Formularfelder, primäres Speichern, sekundäres Abbrechen und bestehende Statusliste. Formular und Antragsliste bleiben getrennte Einstiege. |
| Familienprofil | Beschrifteter Formularbereich mit Familienprofil-Kennung und deutscher Feldsprache. Die Felder des tatsächlichen Kontaktprofils bleiben erhalten. |
| Essenskalender und Tagesdetail | Hervorgehobene Tageszeilen für Heute und Morgen, freigegebene Personen, Varianten und explizite Rücknahme bleiben sichtbar in den jeweiligen Dialogen. Das Detail nutzt das gemeinsame Schließsymbol. Der Export zeigt Kalender und geöffnete Details in einer Fläche; der Kiosk verwendet dafür seine Fokus-separierten Dialoge. |
| Vertretungs-Linkbestätigung | Neutrale Karte mit Hinweis und primärem Bestätigen. Der sekundäre Weg führt zum vorhandenen Einmalcode-Einstieg. Ohne Bestätigung werden keine persönlichen Daten angezeigt. |

## Exporte

| Stitch-Screen | Exportdatei | SHA-256 des abgerufenen HTML |
| --- | --- | --- |
| `node_6104304352916636253` Kiosk — Essenskalender Tablet Querformat (Variante) | `screens/kiosk-meals-tablet-landscape/KioskEssenskalenderTabletQuerformat.html` | `c363f9baf35ddd285951306f9d4f0b90cafbc6bda0e76b7315b194617f298dad` |
| `node_12960244758194846935` Kiosk — Essenskalender & Tagesdetail (Variante Dark) | `screens/kiosk-meals-detail-dark/KioskEssenskalenderTagesdetailDark.html` | `6a25b6db317b39d81bbfe2fb556560528fe1f09cdc65bec13ed5ab98b9eff935` |
| `node_11836845025541068044` Kiosk — Essenskalender & Tagesdetail (Variante Light) | `screens/kiosk-meals-detail/KioskEssenskalenderTagesdetail.html` | `d4dc50621a6d74fbab2f2aa1731f95cc935814cd988c59c7d660f2b604e1d320` |
| `node_9361864154535287890` Kiosk — Familienprofil | `screens/kiosk-family-profile/KioskFamilienprofil.html` | `181c3b400d482bb961854d5874a05fc2b7f623643cc4f379e3f626c04b0a98d1` |
| `node_4770443470142041528` Kiosk — Vertretungs-Linkbestätigung | `screens/kiosk-proxy-link-confirm/KioskVertretungsLinkBestaetigung.html` | `495bb84e7130c2df76a88525c26510cb0115128ca936561e9e0f0cebd86a9d16` |
| `node_10821369593454351215` Kiosk — Gemeinschaftsauslagen | `screens/kiosk-shared-expenses/KioskGemeinschaftsauslagen.html` | `99a49766ac6985d119c9deeeb83c4d2ed9c91f522bc9c72b012ef5d795bfda2a` |
| `node_16812979618033750335` Kiosk — Leerzustand (Keine Dienste & Buchungen) | `screens/kiosk-empty-state-mob/KioskLeerzustandMob.html` | `e33d2f6291ed9c9c392f3b97ae13f8ce18ab0dd7fd32ac3119c51cf84dd2e30f` |
| `node_4442015004459912451` Kiosk — Wartung (Gesperrte Ansicht) | `screens/kiosk-maintenance-mob/KioskWartungMob.html` | `195dd8a7f9dc37666edb762887435320da94ff4e21b516e88fd023176a3daad2` |
| `node_17202159709884474366` Kiosk — Vorlager (Countdown & Check-in) | `screens/kiosk-pre-camp-mob/KioskVorlagerMob.html` | `f414d31d920180a1b4b79d303ef7f8cdb408ace0c4aceae3c62b655fe91a94ac` |
| `node_13990773485673246973` Kiosk — Schnellbuchung & Mengenwahl | `screens/kiosk-quickbook-qty/KioskSchnellbuchungMenge.html` | `80065638dabc1881042e00ffdd964915432ffa07f5a54337a1d712d2a1e2b0bc` |
| `node_9483487582109652059` Kiosk — Storno-Bestätigung | `screens/kiosk-cancel-booking/KioskStornoDialog.html` | `00cd11d2b242d2220f0014ec898a4349dbaad96dab284bd896a0d97c9b359b9a` |
| `node_3585355482333266958` Kiosk — Check-in Dialog & Validierung | `screens/kiosk-checkin-dialog/KioskCheckInDialog.html` | `19a8da51fac0f4bf1a0c96b9a3915082f8a8fa902d77558b8193d64efb06c9e0` |
| `node_12848238334024344838` Kiosk — PIN-Wiederherstellung (Link ungültig) | `screens/kiosk-pin-recovery-invalid/KioskPinWiederherstellungUngueltig.html` | `f68b5d352e114b6817c8d3a314c4663c5aff8381557d8c7f6332da7a3e42848d` |
| `node_5944567689354394974` Kiosk — PIN-Wiederherstellung (Neue PIN) | `screens/kiosk-pin-recovery-new/KioskPinWiederherstellungNeu.html` | `dca2f4f2cbac5d381bb52a05388623f3669f49136f43ee9c03aa3acd5c56787c` |
| `node_14967820863938712909` Kiosk — PIN-Wiederherstellung (Bestätigung) | `screens/kiosk-pin-recovery-sent/KioskPinWiederherstellungBestaetigt.html` | `c63fac914d8b16bbde2942da9daab677691f385453ee8a2ca4adc31b9d3266b7` |
| `node_8186721498304609972` Kiosk — PIN-Wiederherstellung (Anfordern) | `screens/kiosk-pin-recovery/KioskPinWiederherstellung.html` | `77260880376347f976dd99222cb54f45a1ca3a9ebf8d46696c7b8cf0f69f59f2` |
| `node_11569550914788626337` Kiosk — Lager-PIN-Zugang (Falscher PIN) | `screens/auth-kiosk-pin-6-error/KioskPinZugangFehler.html` | `c6a54ea08ee2fe9823c8308714ebbfff1f7128a9904c350ecfb293ca0fe01d43` |
| `node_9256563777426212313` Kiosk — Lager-PIN-Zugang (6-stellig) | `screens/auth-kiosk-pin-6/KioskPinZugang.html` | `8527a3da28a7292608358c379b5961e48810f231a27c4d0f6e7386b4c0e54ed1` |

## Gerenderte Gegenüberstellung

- **Zugang** [Stitch](kiosk-stitch-code-1812/zugang-stitch.png), [App](kiosk-stitch-code-1812/zugang-app.png).
- **Zugang fehler** [Stitch](kiosk-stitch-code-1812/zugang-fehler-stitch.png), [App](kiosk-stitch-code-1812/zugang-fehler-app.png).
- **Pin anfordern** [Stitch](kiosk-stitch-code-1812/pin-anfordern-stitch.png), [App](kiosk-stitch-code-1812/pin-anfordern-app.png).
- **Pin status** [Stitch](kiosk-stitch-code-1812/pin-status-stitch.png), [App](kiosk-stitch-code-1812/pin-status-app.png).
- **Pin neu** [Stitch](kiosk-stitch-code-1812/pin-neu-stitch.png), [App](kiosk-stitch-code-1812/pin-neu-app.png).
- **Pin abgelaufen** [Stitch](kiosk-stitch-code-1812/pin-abgelaufen-stitch.png), [App](kiosk-stitch-code-1812/pin-abgelaufen-app.png).
- **Vorlager** [Stitch](kiosk-stitch-code-1812/vorlager-stitch.png), [App](kiosk-stitch-code-1812/vorlager-app.png).
- **Wartung** [Stitch](kiosk-stitch-code-1812/wartung-stitch.png), [App](kiosk-stitch-code-1812/wartung-app.png).
- **Check in** [Stitch](kiosk-stitch-code-1812/check-in-stitch.png), [App](kiosk-stitch-code-1812/check-in-app.png).
- **Menge** [Stitch](kiosk-stitch-code-1812/menge-stitch.png), [App](kiosk-stitch-code-1812/menge-app.png).
- **Storno** [Stitch](kiosk-stitch-code-1812/storno-stitch.png), [App](kiosk-stitch-code-1812/storno-app.png).
- **Leer** [Stitch](kiosk-stitch-code-1812/leer-stitch.png), [App](kiosk-stitch-code-1812/leer-app.png).
- **Auslage** [Stitch](kiosk-stitch-code-1812/auslage-stitch.png), [App](kiosk-stitch-code-1812/auslage-app.png).
- **Familie** [Stitch](kiosk-stitch-code-1812/familie-stitch.png), [App](kiosk-stitch-code-1812/familie-app.png).
- **Vertretung** [Stitch](kiosk-stitch-code-1812/vertretung-stitch.png), [App](kiosk-stitch-code-1812/vertretung-app.png).
- **Essen detail** [Stitch](kiosk-stitch-code-1812/essen-detail-stitch.png), [App](kiosk-stitch-code-1812/essen-detail-app.png).
- **Essen tablet** [Stitch](kiosk-stitch-code-1812/essen-tablet-stitch.png), [App](kiosk-stitch-code-1812/essen-tablet-app.png).

Die Aufnahme von gültigem, abgelaufenem und neutral bestätigtem PIN-Link entstand vor der Wiederaufnahme der kleinen CampTower-Kiosk-Kennung. Desktop und Querformat wurden für den zentralen PIN-Ablauf separat per Browser geprüft. Die Restabweichung beim Essenskalender ist dokumentiert; ein separater Browser-Test zur Partner-Rücknahme scheiterte an der erwarteten Überschrift „Grace Hopper“ beim Anlegen der zweiten Testperson, bevor der Kiosk-Ablauf begann.

Ergänzende Querformat-Belege: [Vorlager](kiosk-stitch-code-1812/vorlager-tablet-app.png), [Wartung](kiosk-stitch-code-1812/wartung-tablet-app.png), [Check-in](kiosk-stitch-code-1812/check-in-tablet-app.png).

## Drei abschließend korrigierte Varianten

Stitch hat diese drei Varianten im selben Projekt erzeugt und in einem zweiten gezielten Schritt in denselben HTML-Dateien auf die tatsächlichen Formulare korrigiert. Der HTML-Export wurde danach erneut abgerufen und gerendert. Die App nutzt für die Umsetzung Django-Komponenten, lokale Tokens und ihre bestehenden Steuerelemente.

| Bereich | Stitch und aktueller HTML-Export | Integration und App-Nachweis |
| --- | --- | --- |
| Lager-PIN | `node_13480959153368497197`, `screens/auth-camp-pin-corrected/KioskLagerPinZugang.html`, SHA-256 `94921432b76d748ec1beedac7b4d156fc821a58bc7a864463f9f8f5dbcbe114d`, [Stitch-Render](kiosk-final-three-1812/access-stitch.png) | Ein maskiertes numerisches Feld für 6–12 Stellen mit Hilfetext und verknüpfter Fehlermeldung. Der fehlerhafte PIN-Wert wird leer gerendert. [Privat mobil mit Fehler](kiosk-final-three-1812/access-private-mobile.png), [privat Desktop](kiosk-final-three-1812/access-private-desktop.png), [zentral Tablet](kiosk-final-three-1812/access-central-tablet.png), [zentral mobil](kiosk-final-three-1812/access-central-mobile.png). |
| Check-in | `node_10085656941139113751`, `screens/kiosk-checkin-corrected/KioskCheckInKorrigiert.html`, SHA-256 `76b6a0f0de0cdf4b79aa984286042f409deddb521b4fc148f1b859a7c20a9530`, [Stitch-Render](kiosk-final-three-1812/checkin-stitch.png) | Schreibgeschützte Namens- und Rollenanzeige. Übernachtungen bleiben Tagescheckboxen. Ein Validierungs- oder Konflikthinweis erscheint als roter Alert auf der Kioskseite bei geschlossenem Dialog. [Privat mobil](kiosk-final-three-1812/checkin-private-mobile.png), [privat Desktop](kiosk-final-three-1812/checkin-private-desktop.png), [zentral Tablet](kiosk-final-three-1812/checkin-central-tablet.png), [zentral mobil](kiosk-final-three-1812/checkin-central-mobile.png), [Fehler privat](kiosk-final-three-1812/checkin-error-private.png), [Fehler zentral](kiosk-final-three-1812/checkin-error-central.png). |
| Essenskalender | `node_4476347352726241374`, `screens/kiosk-meals-dialog-corrected/KioskEssenskalenderDialogKorrigiert.html`, SHA-256 `6ce7f7affa8a64bef20f2d99a2e10b5c53e343c1dd9ac9522e2c9a252b84ce6e`, [Stitch-Render](kiosk-final-three-1812/meal-stitch.png) | Kalender, Tagesdetail, Auswahl von Personen und Varianten sowie die gegebenenfalls notwendige Rücknahmebestätigung bleiben einzelne bedienbare Zustände. Der sichtbare Fokus kehrt nach Escape zum auslösenden Lagertag und anschließend zum Kalender-Auslöser zurück. [Kalender](kiosk-final-three-1812/meal-calendar-private.png), [Detail privat mobil](kiosk-final-three-1812/meal-detail-private.png), [privat Desktop](kiosk-final-three-1812/meal-detail-private-desktop.png), [zentral Tablet](kiosk-final-three-1812/meal-detail-central.png), [zentral mobil](kiosk-final-three-1812/meal-detail-central-mobile.png), [Personenauswahl privat](kiosk-final-three-1812/meal-people-private.png), [Personenauswahl zentral](kiosk-final-three-1812/meal-people-central.png), [gebuchte Variante](kiosk-final-three-1812/meal-booked-private.png). |

Die Stitch-Datei zeigt die Mahlzeitenzustände zu Demonstrationszwecken in einer gemeinsamen Ansicht. In der App bleibt nur der aktive native Dialog im Vordergrund. Die Testdaten für App und Stitch sind synthetisch.
