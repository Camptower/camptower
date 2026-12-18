# Angemeldete Kiosk-Übersicht im laufenden Lager

Der private Desktop-Export `node_17306389401957674012` und der zentrale Querformat-Export `node_4886366754149304610` gruppierten Getränke und Verpflegung nacheinander in einer von drei gleich breiten Spalten. Die App setzte dort zwei Getränkekacheln pro Zeile. Bei sechs Getränken wurde die Verpflegung dadurch unter drei Kachelreihen eingeordnet. Im privaten mobilen Layout standen zusätzlich Saldo und Fortschritt vor der Buchung. Die Ursache war die Spaltenzuordnung für den gesamten Buchungsbereich, nicht die Länge bestimmter Artikelnamen.

Die vervollständigten Exporte verwenden auf breitem Desktop das Verhältnis 5:4:3 für Getränke, Verpflegung und Nebenbereiche. Im zentralen Querformat sind diese drei Flächen gleich breit. Mobil folgen zuerst Getränke und Verpflegung, danach Saldo, Dokumente, Dienste und Check-in. Die App übernimmt diese Reihenfolge auch im DOM. Beide Buchungsbereiche bleiben im gemeinsamen bestehenden Buchungsformular. Pflichtdienstfortschritt und Dienstplan stehen im selben Bereich. Saldo, Dokumente und Check-in behalten die vorhandenen Funktionen und Sichtbarkeitsregeln.

| Ansicht | Stichprobe | Y-Position der Verpflegung vorher / nachher | Vergleiche |
| --- | --- | --- | --- |
| Breit 1440 × 900 | Privater Kiosk | 503 / 179 px | [Vorher](kiosk-live-dense/desktop-before.png), [Stitch](kiosk-live-dense/desktop-stitch.png), [App](kiosk-live-dense/desktop-after.png) |
| Quer 1024 × 768 | Zentraler Kiosk | 503 / 179 px | [Vorher](kiosk-live-dense/tablet-before.png), [Stitch](kiosk-live-dense/tablet-stitch.png), [App](kiosk-live-dense/tablet-after.png) |
| Schmal 390 × 844 | Privater Kiosk | 706 / 447 px | [Vorher](kiosk-live-dense/mobile-before.png), [Stitch](kiosk-live-dense/mobile-stitch.png), [App](kiosk-live-dense/mobile-after.png) |

Die App-Aufnahmen verwenden eine isolierte lokale Datenbank mit sechs Getränken, drei Schnell-Verpflegungsangeboten und Abendessen-Kalender. Unterschiedliche Status- und Beispieldaten, die Anmeldebestätigung und der vorhandene Check-in-Hinweis erklären sichtbare Unterschiede. Das private Original war weder Eingabe bei Stitch noch Bestandteil der Belege.

| Stitch-Screen im Projekt 10047472687122415544 | HTML-Export | SHA-256 |
| --- | --- | --- |
| `node_611149200005658947` | `screens/kiosk-home-dense-mob/KioskHomeDichtMob.html` | `8ccf8cb4a92679a247408d056021a525fdabb3aeda6fe630411223dadcfad9f1` |
| `node_6671429459441026653` | `screens/kiosk-home-dense-tablet/KioskTabletQuerformatDicht.html` | `dab2bc228c0f36b54cd426378ace449ef4f2c4c43075129e2b453dde870a1f08` |
| `node_2179492758670592327` | `screens/kiosk-home-dense-desktop/KioskHomeDichtDesktop.html` | `01046040e983874aa8263ce7abfdcec1a2400664f66790036ce147548e5594a5` |

Die HTML-Exporte wurden aus Stitch abgerufen und über Stitch gerendert. Die Integration verwendet das vorhandene Django-Template, lokale CSS-Regeln und CampTower-Tokens.

## Direkter Vergleich

| Ansicht | Stitch | App |
| --- | --- | --- |
| Desktop | ![Stitch Desktop](kiosk-live-dense/desktop-stitch.png) | ![App Desktop](kiosk-live-dense/desktop-after.png) |
| Tablet quer | ![Stitch Tablet](kiosk-live-dense/tablet-stitch.png) | ![App Tablet](kiosk-live-dense/tablet-after.png) |
| Mobil | ![Stitch Mobil](kiosk-live-dense/mobile-stitch.png) | ![App Mobil](kiosk-live-dense/mobile-after.png) |

Die unabhängige Sichtprüfung fand keine weitere Abweichung, die eine Korrektur erforderte. Das mobile App-Bild zeigt das sichtbare Fenster ab Seitenbeginn. Dokumente, Dienste und Check-in unterhalb dieses Ausschnitts wurden im Browser separat geprüft.
