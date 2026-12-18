# Lagerdaten und Einstellungen

Vergleich der Ansicht `/camps/<camp_id>/edit/` über die Lagernavigation mit einem synthetischen Lager und einem Konto in der Gruppe Admin ohne Superuser-Rechte. Ausgangsstand `b2ce6e39`, App danach auf dem lokalen Korrekturstand. Chromium mit 1280 × 900 und 390 × 844 CSS-Pixeln. Die PNGs zeigen jeweils die ganze Seite.

| Zustand | App vorher | Stitch aus HTML-Export | App danach |
| --- | --- | --- | --- |
| Desktop, Stammdaten | [Vorher](camp-settings-1812/before-1280.png) | [Stitch](camp-settings-1812/stitch-desktop-1280.png) | [Danach](camp-settings-1812/after-1280.png) |
| Mobil, Stammdaten | [Vorher](camp-settings-1812/before-390.png) | [Stitch](camp-settings-1812/stitch-mobile-390.png) | [Danach](camp-settings-1812/after-390.png) |
| Mobil, abgelehnte Stammdaten | | [Stitch](camp-settings-1812/stitch-error-390.png) | [Danach](camp-settings-1812/error-390.png) |
| Mobil, Fehler beim Sofortschalter | | [Stitch](camp-settings-1812/stitch-drinks-switch-390.png) | [Danach](camp-settings-1812/switch-error-390.png) |

Im [Stitch-Projekt](https://stitch.withgoogle.com/projects/10047472687122415544) stammt das Desktop-Raster aus `node_8529695568829523054` (`screens/admin-camp-settings/AdminLagerdaten.html`). Die mobile Anordnung folgt `node_4327539066545838110` (`screens/admin-mobile-camp-settings/AdminMobilLagerdaten.html`), die Fehlerdarstellung `node_15104336996565092472` aus `screens/admin-mobile-camp-settings-error/AdminMobilLagerdatenValidierungsfehler.html`. Die Zustandszeile des Schalters folgt `node_6445015845781455004` (`screens/admin-mobile-switch-states/AdminMobilGetraenkeSwitchZustaende.html`). Die Django-Ansicht verwendet die Gliederung, Abstände und Zustandsdarstellung der HTML/CSS-Exporte mit CampTower-Komponenten und -Tokens. Die App zeigt den tatsächlichen Lagerstatus und behält die bestehenden Felder und Fehlermeldungen. Die Lager-PIN bleibt in ihrem bestehenden Verwaltungsablauf. Standortfeld und Archivierungskarte aus dem Desktop-Entwurf entsprechen keinen Feldern oder Aktionen dieses Formulars. Die Navigation stammt weiterhin aus der gemeinsamen Verwaltungsvorlage.

„Getränke buchen“ ist separat und sofort umkehrbar. Der Schalter zeigt den bestätigten Zustand bis zur Serverantwort. Während der Anfrage bleibt der Tastaturfokus am Schalter, weitere Eingaben lösen keine zweite Anfrage aus. Der Erfolgsstatus erscheint erst nach der Antwort. Im Fehlerfall bleibt der bestätigte Zustand erhalten und die Statuszeile meldet die fehlgeschlagene Speicherung. Stammdaten, Einstellungen mit Abhängigkeiten und Optionen, die Zugriff oder Einwilligungen beeinflussen, bleiben beim bestehenden Formular.

Geprüft wurden der reale Menüweg, Beschriftungen, Stammdaten speichern und nach erneutem Öffnen sehen, serverseitige Ablehnung, Tastaturfokus, blockierter Doppelversuch, bestätigtes Speichern, Persistenz nach Reload und Fehlerrückmeldung. Python prüft zusätzlich CSRF, Rollen, Lagergrenzen, zulässige Werte und dass das Stammdatenformular eine neuere Schaltereinstellung beibehält.
