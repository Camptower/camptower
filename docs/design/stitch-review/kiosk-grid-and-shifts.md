# Buchungsraster und Dienstplan im Teilnehmer-Kiosk

Projekt 10047472687122415544. Ausgangspunkt war der lokale Stand 9b1ba55 mit beiden CI-Korrekturen. Die Vorher-/Nachher-Aufnahmen verwenden dieselben synthetischen Lagerdaten. Die privaten Feedbackbilder wurden nicht an Stitch übergeben.

| Ansicht | Stammreferenz | Ergänzter Stitch-Screen und verwendeter Export |
| --- | --- | --- |
| Übersicht im laufenden Lager | `node_2179492758670592327`, `node_611149200005658947` | `node_7616560706951260963`, `screens/kiosk-home-dense-responsive/KioskHomeDichtResponsive.html`, SHA-256 `52dde8c1271b49eb43215a19493e74fbc9f04613e7966255283a5740f472ea73` |
| Dienstplan | `node_5725111169200797267` | `node_14652323892800581734`, `screens/kiosk-shifts-responsive/KioskDienstplanResponsive.html`, SHA-256 `b67ad534822dd4040593483102c143a066a7810c1822ddce788c0673b8515b06` |

## Abnahmeliste

- [x] Übersicht, Logos und Buchungsraster. Der neue Export setzt das Logo neben die Identität und beide Buchungsüberschriften auf dieselbe 44-px-Zeile. Die App integriert dieses Maß und die bestehende 5:4:3-Anordnung bei breitem Privatkiosk. Bei 1280 px starten beide Kachelreihen auf Y=231 px, zuvor auf 231 und 223 px. Die äußeren Buchungsbereiche und die Saldo-Karte beginnen auf Y=179 px. Die Buchungshilfe bleibt ein eigener Dialog mit Tastaturbedienung und Fokus-Rückgabe.
- [x] Dienstplan, gemeinsamer Rand und kompakter Kopf. Der ergänzte Export verwendet einen Rückpfeil links vom Logo, eine einzelne Fortschrittszeile mit 8-px-Leiste und einen Filter zwischen Fortschritt und Listen. Diese Struktur wird in Django mit nativen Details und einem GET-Formular integriert. Bei 1280 px beginnen beide privaten Inhalte bei X=16 px. Der Fortschritt ist in der App-Stichprobe 70 statt 106 px hoch. Die Filter-Zielfläche ist mindestens 44 px hoch.
- [x] Dienste und Leerzustand. Die breite Ansicht stellt Tauschangebote und offene Dienste links und eigene Dienste rechts dar. Schmal folgen Angebote, offene und eigene Dienste untereinander. Kein Sammel-Übernehmen ohne auswählbaren Dienst, auch bei einem vollen Dienst oder leerem Filterresultat. Im Dienstplan erscheint kein Installieren-Einstieg.
- [x] Chromium über die tatsächliche Lager- und Teilnehmer-PIN bei 1280 × 900, 390 × 844 und 844 × 390, privat und zentral. Stichproben für offene, volle, eigene und zum Tausch angebotene Dienste sowie geöffneter Filter ohne Treffer. Rückweg und Buchungshilfe mit Escape geprüft. Django-Tests decken zusätzlich Mutation, Rollen- und Sperrverhalten ab.
- [x] Unabhängige visuelle Nachprüfung der korrigierten Desktop-Spalten und des mobilen Rückwegs.

Der reale Kiosk zeigt die vorhandenen Zusatzinformationen, etwa die zentrale Restzeit, Formularaktionen, Anmelderückmeldung und Beleg-Links. Die App behält das bestehende schmale Buchungs- und Navigationsverhalten. Die Vorschau enthält weitere Texte und Beispielzustände. Der leere Filterzustand zeigt die real unterstützte Ergebnisdarstellung mit einem Rückweg zum ungefilterten Dienstplan.

## Bildbelege

| Ansicht | Breite | Vorher | Stitch | Nachher |
| --- | --- | --- | --- | --- |
| Übersicht | Desktop 1280 | [App](kiosk-grid-and-shifts/before-home-1280.png) | [Stitch](kiosk-grid-and-shifts/stitch-new-home-1280.png) | [App](kiosk-grid-and-shifts/after-home-1280.png) |
| Übersicht | Hochformat 390 | [App](kiosk-grid-and-shifts/before-home-390.png) | [Stitch](kiosk-grid-and-shifts/stitch-new-home-390.png) | [App](kiosk-grid-and-shifts/after-home-390.png) |
| Übersicht | Querformat 844 | [App](kiosk-grid-and-shifts/before-home-844.png) | [Stitch](kiosk-grid-and-shifts/stitch-new-home-844.png) | [App](kiosk-grid-and-shifts/after-home-844.png) |
| Dienstplan | Desktop 1280 | [App](kiosk-grid-and-shifts/before-shifts-1280.png) | [Stitch](kiosk-grid-and-shifts/stitch-new-shifts-1280.png) | [App](kiosk-grid-and-shifts/after-shifts-1280.png) |
| Dienstplan | Hochformat 390 | [App](kiosk-grid-and-shifts/before-shifts-390.png) | [Stitch](kiosk-grid-and-shifts/stitch-new-shifts-390.png) | [App](kiosk-grid-and-shifts/after-shifts-390.png) |
| Dienstplan | Querformat 844 | [App](kiosk-grid-and-shifts/before-shifts-844.png) | [Stitch](kiosk-grid-and-shifts/stitch-new-shifts-844.png) | [App](kiosk-grid-and-shifts/after-shifts-844.png) |

[Geöffneter Filter ohne Treffer, App bei 390 px](kiosk-grid-and-shifts/after-shifts-empty-390.png)
