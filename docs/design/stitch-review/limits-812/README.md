# Ersteinrichtung und Betreiberbereich

Die visuelle Freigabe für den Betreiberbereich einschließlich des
Updater-Neustarts liegt vor. Die Integration der Tarifgruppen hat diese
Ansichten nicht verändert.

## Hinweise und Updater-Einstellungen

Die neuen DESIGN_V2-Entwürfe des [CampTower-Projekts](https://stitch.withgoogle.com/projects/10047472687122415544)
zeigen die geöffneten Hinweise. Export im hellen Design. Die App wurde
in Chromium über HTTPS mit einem synthetischen Erstzugang und PostgreSQL 17
bei 1280 × 1024 und 390 × 844 geprüft. Die Bilder umfassen den Seiteninhalt
über die Höhe des Viewports hinaus. Referenz für die Umsetzung ist der
Git-Baum `src` mit der ID `47382c1880a59633ac4704d8fbf598f09fd84fbc`.

| Route und Zustand | Stitch-Screen | HTML-Export als PNG | App hell | App dunkel |
| --- | --- | --- | --- | --- |
| `/settings/limits/` · Einwilligungsanhänge · desktop | `node_16384219519317620771` | [1280 × 1024](v4-limits-desktop-stitch.png) | [Hell](v4-limits-desktop-light.png) | [Dunkel](v4-limits-desktop-dark.png) |
| `/settings/limits/` · Einwilligungsanhänge · mobile | `node_12575093202591797077` | [390 × 1409](v4-limits-mobile-stitch.png) | [Hell](v4-limits-mobile-light.png) | [Dunkel](v4-limits-mobile-dark.png) |
| `/settings/operator/` · VAPID-Kontakt · desktop | `node_13404281371178053478` | [1280 × 2099](v4-operator-desktop-stitch.png) | [Hell](v4-operator-desktop-light.png) | [Dunkel](v4-operator-desktop-dark.png) |
| `/settings/operator/` · VAPID-Kontakt · mobile | `node_12929508610159472938` | [390 × 2385](v4-operator-mobile-stitch.png) | [Hell](v4-operator-mobile-light.png) | [Dunkel](v4-operator-mobile-dark.png) |
| `/deployment/update/advanced/` · Gesundheitsprüfung · desktop | `node_738372006586090357` | [1280 × 2425](v4-updater-desktop-stitch.png) | [Hell](v4-updater-desktop-light.png) | [Dunkel](v4-updater-desktop-dark.png) |
| `/deployment/update/advanced/` · Gesundheitsprüfung · mobile | `node_11315121134778132069` | [390 × 3316](v4-updater-mobile-stitch.png) | [Hell](v4-updater-mobile-light.png) | [Dunkel](v4-updater-mobile-dark.png) |

Die Umsetzung nutzt die vorhandene CampTower-Navigation. Die feste
Fußleiste der mobilen Stitch-Exporte verdeckt teils die Formularmitte.
Die App belässt diese Inhalte im Seitenfluss. Der Updater zeigt zunächst
nur die erste Gruppe geöffnet. Die Hinweise bleiben bis zur Auswahl
geschlossen. Die Browserbilder zeigen jeweils einen geöffneten Hinweis.

## Bedienbare Integrationen, Aufbewahrung und Prüfintervalle

Die vier zusätzlichen Entwürfe im [Stitch-Projekt 10047472687122415544](https://stitch.withgoogle.com/projects/10047472687122415544)
erweitern die Übersicht aus dem vorherigen Stand. Alle Zustände gehören zu
`/settings/operator/`. Die Tabelle nennt Dateinamen und Größen der gerenderten
hellen Exporte. Die verlinkten App-Bilder zeigen die Umsetzung in beiden
Farbschemata.

| Offenes Formular | Stitch-Screen und HTML | App im Browser |
| --- | --- | --- |
| Aufbewahrung, Desktop | `node_17988310773919578178` · `AdminBetreiberbereichAufbewahrungDesktop.html` · 1280 × 1315 | [Hell](retention-desktop-light.png) · [Dunkel](retention-desktop-dark.png) |
| Aufbewahrung, Mobil | `node_2616709339691024790` · `AdminBetreiberbereichAufbewahrungMobil.html` · 390 × 1375 | [Hell](retention-mobile-light.png) · [Dunkel](retention-mobile-dark.png) |
| Web Push, Desktop | `node_5407504599309987492` · `AdminBetreiberbereichWebPushDesktop.html` · 1280 × 1329 | [Hell](push-desktop-light.png) · [Dunkel](push-desktop-dark.png) |
| Web Push, Mobil | `node_9414539703873483660` · `AdminBetreiberbereichWebPushMobil.html` · 390 × 1359 | [Hell](push-mobile-light.png) · [Dunkel](push-mobile-dark.png) |

Chromium, PostgreSQL 17, synthetischer Erstzugang über `/login/` und
`/setup/`. Viewports 1280 × 1024 und 390 × 844, einschließlich des
scrollbaren Inhalts. Die Aufnahmen stammen aus der Formularintegration.
Die anschließende Korrektur der Validierung bei Wiederherstellung hat
weder Templates noch CSS verändert. Git-Baum von `src` nach Integration
`155e91e65a697a977a5e6d560279afd5bf802b44`.

Stitch zeigt auf Mobilgeräten eine feste Fußleiste im Formular. Die App
verwendet die vorhandene Navigation und lässt alle Aktionen im Seitenfluss.
Tastatur, sichtbare Labels, Maskierung, Erreichbarkeit der Schaltflächen und
horizontale Breite wurden geprüft. Das Revisionsformular verlangt nach
der Löschvorschau erneut das Passwort und eine ausdrückliche Bestätigung.
Der Browsertest prüft Speicherung über einen Reload sowie die Ablehnung
der Push-Aktivierung über lokales HTTP.

## Vorheriger Stand c30fe0c

Die folgenden beiden alten Übersichten zeigen den Vergleich vor Einführung
der Formulare. Erstzugang und Expertenlimits sind unverändert.


[Stitch-Projekt 10047472687122415544](https://stitch.withgoogle.com/projects/10047472687122415544)
verwendet DESIGN_V2. Die sechs neuen Ansichten und die zugehörigen HTML-Exporte
ergänzen die bisherigen Entwürfe. Ausgangspunkte waren das Designsystem,
die Ersteinrichtung und die bestehende Verwaltungsansicht. Die folgende
Tabelle nennt die Abmessungen der gerenderten hellen Stitch-Exporte und
verlinkt die Browserbilder der Umsetzung.

| Route und Zustand | Stitch-Screen und HTML | Umsetzung |
| --- | --- | --- |
| `/setup/`, maskierte Eingaben, Desktop | `node_10078568656566937240` · `AuthErsteinrichtungDesktop.html` · 1280 × 1024 | [Hell](setup-desktop-light.png) · [Dunkel](setup-desktop-dark.png) |
| `/setup/`, maskierte Eingaben, Mobil | `node_18432077003518549496` · `AuthErsteinrichtungMobil.html` · 390 × 884 | [Hell](setup-mobile-light.png) · [Dunkel](setup-mobile-dark.png) |
| `/settings/operator/`, Erweitert offen, Desktop | `node_16305078166634572449` · `AdminBetreiberbereichDesktop.html` · 1280 × 1024 | [Hell](operator-desktop-light.png) · [Dunkel](operator-desktop-dark.png) |
| `/settings/operator/`, Erweitert offen, Mobil | `node_16409794931343619875` · `AdminBetreiberbereichMobil.html` · 390 × 884 | [Hell](operator-mobile-light.png) · [Dunkel](operator-mobile-dark.png) |
| `/settings/limits/`, Standardwerte, Desktop | `node_5061393254799421167` · `AdminSpeicherUndKioskMibDesktop.html` · 1280 × 1024 | [Hell](admin-desktop-light.png) · [Dunkel](admin-desktop-dark.png) |
| `/settings/limits/`, Standardwerte, Mobil | `node_13727242743944213168` · `AdminSpeicherUndKioskMibMobil.html` · 390 × 1011 | [Hell](admin-mobile-light.png) · [Dunkel](admin-mobile-dark.png) |

**Browserprüfung.** Chromium mit PostgreSQL 17 und synthetischen Kontodaten.
Die Viewports messen 1280 × 1024 und 390 × 844 CSS-Pixel. Die Aufnahmen
zeigen den gesamten Hauptbereich einschließlich des scrollbaren Inhalts.
Geprüfter Git-Baum von `src` einschließlich der Konfigurationsdokumentation
`7ab5355e4448e28e7834df316929b5762e3f0254`.

Über `/login/` öffnete sich die Ersteinrichtung ohne Ressourcenlimits.
Nach der Anmeldung führte das Einstellungsmenü zum Betreiberbereich.
Die Eingabetaste öffnete die erweiterten Optionen. Der Test speicherte
24 statt 25 offener Anträge, prüfte die Fehlermeldung bei falschem Passwort
und den gesperrten Erstzugang. Keine horizontale Überbreite, Browserfehler
oder fehlgeschlagenen Anfragen in diesem Durchlauf. Weitere Tests in
Chromium, Firefox und WebKit prüfen Tastaturbedienung, Fokus, Passwortfeld
und die Erreichbarkeit der Aktion bei beiden Breiten und Farbschemata.

**Abweichungen.** Die App nutzt ihr bestehendes Kopfmenü und eine getrennte
Navigation für den Betrieb. Die Formulare und die Statuszeilen übernehmen
die Struktur der Exporte mit lokalen Komponenten. Die mobile Stitch-Ansicht
der Limits verdeckt die Aktion teilweise mit der Fußnavigation. Die App
belässt den Speichern-Button im normalen Seitenfluss und ergänzt die Historie.
Die dunklen Ansichten verwenden das vorhandene Farbschema der App.

## Kontrollierter Updater-Neustart

Die neuen DESIGN_V2-Entwürfe im [Stitch-Projekt 10047472687122415544](https://stitch.withgoogle.com/projects/10047472687122415544)
zeigen die geöffnete Bestätigung unter `/deployment/update/advanced/`.

| Ansicht | Stitch-Screen und gerenderter Export | App hell | App dunkel |
| --- | --- | --- | --- |
| Desktop | `node_13475055918634213424` · [AdminUpdatesNeustartDesktop.html als PNG](restart-desktop-stitch.png) | [1280 px](restart-desktop-light.png) | [1280 px](restart-desktop-dark.png) |
| Mobil | `node_15434333107888273789` · [AdminUpdatesNeustartMobil.html als PNG](restart-mobile-stitch.png) | [390 px](restart-mobile-light.png) | [390 px](restart-mobile-dark.png) |

Chromium über HTTPS mit synthetischem Erstzugang und isoliertem PostgreSQL 17.
Die Aufnahmen zeigen den gesamten Seiteninhalt bei 1280 × 1024 und 390 × 844.
Die App verwendet die bestehende Navigation und gruppiert die Bestätigung
auf breiten Bildschirmen in einer Zeile. Die Eingabetaste öffnete das
Formular und den Hinweis zur Gesundheitsprüfung. Vor der Bestätigung waren
180 Sekunden aktiv und 220 gespeichert. Der isolierte Testprozess nahm
die Anfrage an und lud 220 Sekunden. Danach verschwand die Neustartaktion.
Die Portainer-Anbindung war simuliert. Keine horizontale Überbreite.
Referenz ist der Git-Baum `src` mit der ID `8d418aec4845309982513f90c8a29821e65a2dc5`.
