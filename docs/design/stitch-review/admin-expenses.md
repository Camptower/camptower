# Auslagen in der Lagerverwaltung

Der Einstieg **Finanzen → Auslagen** öffnet `/camps/<camp_id>/expenses/`. Die Zahl zählt ausstehende Gemeinschaftsausgaben des ausgewählten Lagers. Sie ist nur für berechtigte Konten sichtbar und entfällt bei null. Nach Erfassung, Genehmigung oder Ablehnung führt die Oberfläche in die Auslagenliste desselben Lagers zurück. Die bestehende Camp-Übersicht bleibt über die Sidebar erreichbar.

## Stitch und Browserbelege

Die Auslagenliste folgt den HTML/CSS-Exporten aus dem [CampTower-Projekt](https://stitch.withgoogle.com/projects/10047472687122415544):

| Zustand | Stitch | App vorher | App danach |
| --- | --- | --- | --- |
| Desktop, 1280 × 1024 | [`node_16015001689181556272`](admin-expenses/stitch-desktop-1280.png), `screens/admin-expenses/AdminAuslagen.html` | [Lagerübersicht](admin-expenses/before-1280.png) | [Auslagenliste](admin-expenses/after-1280.png) |
| Mobil, 390 × 884 | [`node_15043890065285571638`](admin-expenses/stitch-mobile-390.png), `screens/admin-mobile-expenses/AdminMobilAuslagen.html` | [Lagerübersicht](admin-expenses/before-390.png) | [Auslagenliste](admin-expenses/after-390.png) |

Ausgangsrevision ist `b2ce6e39d71cdb8380efde244e3ca7375ff9cf0b`. Die App-Aufnahmen danach stammen aus Revision `681179faa78c65b94aed2877d8acc46f9bfffcfe`. Alle Aufnahmen zeigen synthetische Daten. Die Vorher-Aufnahmen zeigen `/camps/2/`, die Nachher-Aufnahmen `/camps/2/expenses/` in Chromium mit einem Konto aus der Gruppe Admin ohne Superuser-Rechte. Die Auslagenliste übernimmt Seitentitel, primäre Aktion und kompakte Tabellen- bzw. Kartenstruktur. Die vorhandenen Filter und Belegaktionen bleiben funktionsfähig.

## Auslage erfassen

Der bestätigte Desktop-Export ist [`node_16180782846871292787`](admin-expenses/stitch-dialog-desktop-1280.png), `screens/admin-expense-new/AdminAuslageErfassen.html`. Mobil gilt [`node_4121589493872088053`](admin-expenses/stitch-dialog-mobile-390.png), `screens/admin-mobile-expense-new/AdminMobilAuslageErfassen.html`. Der reale Einstieg ist der Link „Auslage erfassen“ in der Liste. Er öffnet das vorhandene Formular im gemeinsamen Dialog. [App Desktop](admin-expenses/dialog-1280.png) · [App Mobil](admin-expenses/dialog-390.png)

Die Browser-Dateiauswahl, die Platzierung der gemeinsamen Verwaltungsnavigation und vorhandene Hilfe- und Statusangaben bleiben erhalten. Der direkte Formularaufruf `/camps/<camp_id>/expenses/new/` bleibt als Ausweichweg nutzbar.

## Prüfpfade

- Admin und Bearbeitung öffnen die Seite über ihr Lager. Huebers erhält keinen Zugriff. Zwei Lager prüfen die getrennten Zähler und Listen.
- Genehmigen und Ablehnen aktualisieren den Zähler von zwei auf eins und auf ausgeblendet. Manuelles Erfassen funktioniert über Dialog und Direktformular. Bestehende Bild- und PDF-Vorschauen bleiben erreichbar.
- Die Abrechnungsläufe und die Kostenstellenauswertung bleiben auf der Übersicht. Der alte Abschnittslink führt zu einem Wegweiser auf die Auslagenseite. Für den Kiosk wurden keine Produktdateien geändert.
