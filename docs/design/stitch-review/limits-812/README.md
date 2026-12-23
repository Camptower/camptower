# Ersteinrichtung und Speichergrenzen

[Stitch-Projekt 10047472687122415544](https://stitch.withgoogle.com/projects/10047472687122415544)
verwendet DESIGN_V2. Die vier zusätzlichen Entwürfe basieren auf dem Projekt-
Designsystem, der Ersteinrichtung `node_2837921004550265924` und der
E-Mail-Verwaltung `node_12691118945870223961`. Vorhandene Screens blieben erhalten.
Die Tabelle verbindet die gerenderten hellen Stitch-Exporte und die zugehörigen
HTML-Dateien im Projekt mit den Aufnahmen der App. Für Dunkel wurde das
vorhandene CampTower-Farbschema der App geprüft.

| Route und Zustand | Stitch-Screen und gerenderter Export | App im Browser |
| --- | --- | --- |
| `/setup/`, Grenzen aufgeklappt, Desktop | `node_14476265148164742805` · `AuthErsteinrichtungSpeicherDesktop.html` · 1280 × 1024 | [Hell](setup-desktop-light.png) · [Dunkel](setup-desktop-dark.png) |
| `/setup/`, Grenzen aufgeklappt, Mobil | `node_9132699333228653555` · `AuthErsteinrichtungSpeicherMobil.html` · 390 × 1235 | [Hell](setup-mobile-light.png) · [Dunkel](setup-mobile-dark.png) |
| `/settings/limits/`, Superuser, Desktop | `node_17345126885887347656` · `AdminSpeicherUndKioskDesktop.html` · 1280 × 1024 | [Hell](admin-desktop-light.png) · [Dunkel](admin-desktop-dark.png) |
| `/settings/limits/`, Superuser, Mobil | `node_13601336293307480535` · `AdminSpeicherUndKioskMobil.html` · 390 × 979 | [Hell](admin-mobile-light.png) · [Dunkel](admin-mobile-dark.png) |

**Browserprüfung.** Chromium mit PostgreSQL 17 und synthetischen Kontodaten.
Die Viewports messen 1280 × 1024 und 390 × 844 CSS-Pixel. Die Aufnahmen zeigen
den gesamten Formularbereich einschließlich des scrollbaren Inhalts. Der
`src`-Baum des geprüften Stands hat die Git-ID
`733ba6d2d30ca9f7c45e89df99cd677ad8fadde2`.

Der Einstieg über `/login/` führte zur Ersteinrichtung. Der Abschnitt ließ
sich mit der Eingabetaste schließen und öffnen. Nach dem Anlegen des Kontos
führte das Einstellungsmenü zu den gespeicherten Werten. Die Änderung von 25
auf 24 offene Anträge blieb gespeichert. Ein falsches Passwort führte zu
einer Feldmeldung und einem leeren Passwortfeld. `/setup/` war danach gesperrt.
Keine horizontale Überbreite, Browserfehler oder fehlgeschlagenen Requests
in diesem Durchlauf.

**Umsetzung.** Das zweispaltige Raster der HTML-Exporte, der ausklappbare
Bereich und die Bestätigungskarte verwenden die lokalen Schriften, Farben und
Django-Felder. Mobil stehen die Eingaben untereinander. Der Einrichtungscode
bleibt auch während der Eingabe maskiert. Die Verwaltung behält das vorhandene
Menü und ergänzt die letzten fünf Änderungen. Im mobilen Stitch-Export
überlagert die feste Fußnavigation einen Teil der Aktion. In der App liegt
der Speichern-Button im normalen Seitenfluss. Die visuelle Freigabe steht aus.
