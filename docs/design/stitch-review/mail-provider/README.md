# E-Mail-Einstellungen

Die Aufnahmen zeigen die echte CampTower-Route `/settings/email/` mit synthetischen Testdaten in Chromium.
Die Desktop-Ansicht verwendet 1440 × 960 CSS-Pixel, die Mobilansicht 390 × 844. Die Bilder zeigen jeweils
die vollständige Seite. Der PR nennt den zugehörigen App-Commit.

| Auswahl | Desktop | Mobil |
| --- | --- | --- |
| SMTP, Standard | [Hell](smtp-light-1440.png) | [Hell](smtp-light-390.png) |
| Cloudflare Email Sending API | [Hell](cloudflare-light-1440.png) · [Dunkel](cloudflare-dark-1440.png) | [Hell](cloudflare-light-390.png) · [Dunkel](cloudflare-dark-390.png) |

Im [Stitch-Projekt](https://stitch.withgoogle.com/projects/10047472687122415544) vom Typ `DESIGN_V2`
dienen die bestehenden E-Mail-Einstellungen `node_12691118945870223961` und die dunkle Variante
`node_15955098822240217958` als Referenz. Die neue Auswahl verwendet die vorhandenen Formularfelder,
Abstände und responsiven Spalten der App. Der HTML-Export der bestehenden hellen Vorlage war abrufbar.
Für die neue API-Auswahl meldeten `edit_screens` und `generate_screen_from_text` bei Desktop und Mobil
jeweils `Precondition check failed.` Die Aufnahmen dokumentieren die Umsetzung in der App.
Ein Abgleich mit neu generierten API-Zuständen steht aus.
