# Kiosk-Stammdaten · Stitch-Abgleich

Die Familienreferenz `node_9361864154535287890` wurde im [CampTower-Projekt](https://stitch.withgoogle.com/projects/10047472687122415544) um fünf Zustände ergänzt. Das gemeinsame Django-Template übernimmt aus den HTML-Exporten die Feldgruppen, das responsive Raster, die Aktionszeile sowie die Hinweise für Fehler und Lesemodus. Felder, Speicherung und Berechtigungen folgen weiterhin den vorhandenen Django-Formularen. Das bestehende CampTower-Kiosk-Layout liefert Kopf, Navigation, Darstellung und Fußzeile.

| Zustand | Stitch-Screen · HTML-Export | App-Route | Viewport |
| --- | --- | --- | --- |
| Eigenes Profil | `node_11264921325780023954` · `KioskFamilienprofilEigenesMobil.html` | `/kiosk/profile/<id>/` | 390 × 844 |
| Kind aus Sicht der erziehungsberechtigten Person | `node_5634303803992371958` · `KioskFamilienprofilKindZentralDesktop.html` | `/central/kiosk/family-members/<id>/profile/` | 1280 × 900 |
| Eigener Datensatz als Begleitperson | `node_1355466874726232260` · `KioskFamilienprofilBegleitpersonTablet.html` | `/kiosk/family-members/<id>/profile/` | 1024 × 768 |
| Lesemodus bei deaktivierter Profilbearbeitung | `node_13560003857261036030` · `KioskFamilienprofilLesemodusMobil.html` | `/central/kiosk/profile/<id>/` | 390 × 844 |
| Validierungsfehler Geburtsdatum | `node_1139998551486738502` · `KioskFamilienprofilFehlerMobil.html` | `/kiosk/profile/<id>/` | 390 × 844 |

Stitch und App wurden in Chromium aus den Exporten beziehungsweise dem Profilpaket dieses Commits gerendert. Die Aufnahmen zeigen ausschließlich synthetische Testdaten. Beispiele und sekundäre Karten variieren mit den tatsächlich verfügbaren Familien- und Förderdaten. Die App behält die gemeinsame Kiosk-Kopfzeile und die Fußzeile. Der Browser verwendet für das Geburtsdatum sein natives Eingabefeld.

<details>
<summary>Eigenes Profil · Privat-Kiosk · Mobil</summary>

![Stitch, eigenes Profil](kiosk-stammdaten/own-stitch.png)
![App, eigenes Profil](kiosk-stammdaten/own-app.png)

</details>

<details>
<summary>Kind im Familienprofil · Zentral-Kiosk · Desktop</summary>

![Stitch, Kind im Familienprofil](kiosk-stammdaten/child-stitch.png)
![App, Kind im Familienprofil](kiosk-stammdaten/child-app.png)

</details>

<details>
<summary>Begleitperson · Privat-Kiosk · Tablet quer</summary>

![Stitch, eigener Datensatz als Begleitperson](kiosk-stammdaten/companion-stitch.png)
![App, eigener Datensatz als Begleitperson](kiosk-stammdaten/companion-app.png)

</details>

<details>
<summary>Lesemodus · Zentral-Kiosk · Mobil</summary>

![Stitch, Lesemodus](kiosk-stammdaten/readonly-stitch.png)
![App, Lesemodus](kiosk-stammdaten/readonly-app.png)

</details>

<details>
<summary>Validierungsfehler · Privat-Kiosk · Mobil</summary>

![Stitch, Fehler am Geburtsdatum](kiosk-stammdaten/error-stitch.png)
![App, Fehler am Geburtsdatum](kiosk-stammdaten/error-app.png)

</details>
