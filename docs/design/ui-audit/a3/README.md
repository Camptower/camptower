# A3: Zeilenbezug beim horizontalen Scrollen

Bildbelege sind ausschließlich synthetische Playwright-Testdaten, Chromium 158 auf Linux. PNGs sind ohne Bildänderung in SVG eingebettet (der GitHub-Upload dieser Sitzung ist textbasiert). Produktrevision `1654f5dfe9c472af919f2a384deb45acf6312211`, Ausgangsrevision `fdd46f23f826c0b398a5e1f84c449fe957291ef4`.

Stitch-Referenzen aus dem archivierten [UI-Audit](../../ui-audit.md), Projekt `10047472687122415544`: `node_15944085785313958254`, `node_6392835323097415294`. Kein neuer Abruf aus einem fremden Stitch-Konto.

| Ansicht | Mobil | Desktop |
| --- | --- | --- |
| Teilnehmerabrechnung, rechter Scroll-Endpunkt | [Vorher/Nachher 390×844, hell](teilnehmer-vorher-nachher.svg) | [Abrechnungslauf 1440×900, hell](abrechnung-desktop.svg) |
| Kostenstelle plus Ergebnis | [320×844, dunkel](kostenstelle-mobil.svg) | – |
| Gleichnamige Dienste und Bearbeiten | [320×844, dunkel](dienste-mobil.svg) | [1440×900, hell](dienste-desktop.svg) |
| Gesperrtes Nutzerkonto | [320×844, dunkel](konto-mobil.svg) | [1440×900, hell](konto-desktop.svg) |
| Versandempfänger | [390×844, hell](versand-mobil.svg) | [1440×900, hell](versand-desktop.svg) |
| Artikelvergleich | – | [1440×900, hell](artikel-desktop.svg) |

### Nachprüfung: tatsächlicher Tablet-Überlauf

[Vorher/Nachher 1024 × 844 – zwei gleichnamige Dienste](dienste-tablet-vorher-nachher.svg): synthetischer 100-stelliger Nachname, Chromium 151. Der Screenshot links zeigt den rechten Scroll-Anschlag vor der Korrektur des Zusatzkontexts (Head `079892f5`); rechts sind Datum und Uhrzeit auch bei horizontalem Überlauf über 54 rem sichtbar. Die Vergleichs-JPEG wurde ohne weitere Bildänderung in SVG eingebettet. 970, 1024, 1060 und 1440 px, Firefox und WebKit zusätzlich fokussiert geprüft.
