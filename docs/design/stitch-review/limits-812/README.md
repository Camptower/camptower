# Ersteinrichtung und Betreiberbereich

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
der Push-Aktivierung über lokales HTTP. Visuelle Freigabe ausstehend.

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
Die visuelle Freigabe steht aus.
