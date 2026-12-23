# Ersteinrichtung und Betreiberbereich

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
