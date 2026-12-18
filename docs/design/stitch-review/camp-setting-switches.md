# Schalter für Lagerdaten und Einstellungen

Die Ansicht `/camps/<camp_id>/edit/` enthielt vor der Änderung zwei boolesche Felder des Lagerdatensatzes und zwölf boolesche Nutzerfunktionen. Alle 14 stehen auf derselben Seite als unabhängig speichernde Schalter. Die bestehende Erlaubnis für die Lagerverwaltung, die Camp-Zuordnung und der CSRF-Schutz gelten auch für jeden einzelnen POST.

| Bereich | Schalter | Bestätigung bzw. bestehende Regel |
| --- | --- | --- |
| Lager-Stammdaten | Aktiv | Vor Aktivierung den Wechsel des aktiven Lagers bestätigen. Direktes Ausschalten eines aktiven Lagers bleibt serverseitig gesperrt. |
| Kiosk- und Verpflegungsregeln | Rechnungen im Kiosk anzeigen | Vor dem Freigeben des Abrechnungszugriffs bestätigen. |
| Nutzerfunktionen | Lagerregeln und Unterlagen | Beide Richtungen bestätigen, da sie die Pflichtsperre betreffen. Vorhandene Hinweise und Link zur Regelübersicht bleiben erreichbar. |
| Nutzerfunktionen | Profil bearbeiten | Freigabe der Bearbeitung bestätigen. |
| Nutzerfunktionen | Familienmitglieder verwalten | Freigabe der Verwaltung bestätigen. |
| Nutzerfunktionen | Partnerfunktionen | Freigabe bestätigen. Beim Ausschalten vorhandene optionale Benachrichtigungen wie bisher verwerfen, nach Bestätigung. |
| Nutzerfunktionen | Essen buchen | Ausschalten mit Bestätigung wegen geplanter optionaler Benachrichtigungen. |
| Nutzerfunktionen | Getränke buchen | Direkt speichern. |
| Nutzerfunktionen | Anwesenheit melden | Direkt speichern. |
| Nutzerfunktionen | Dienste verwalten | Ausschalten mit Bestätigung wegen geplanter optionaler Benachrichtigungen. |
| Nutzerfunktionen | Spenden buchen | Direkt speichern. |
| Nutzerfunktionen | Auslagen einreichen | Ausschalten mit Bestätigung wegen geplanter optionaler Benachrichtigungen. |
| Nutzerfunktionen | Selbstregistrierung | Freigabe der Registrierung bestätigen. |
| Nutzerfunktionen | Optionale Benachrichtigungen | Ausschalten und Verwerfen der Warteschlange bestätigen. |

Name, Jahr, Daten, Richtzeit, Dienstverhältnis, IBAN, PayPal-Link und Notizen bleiben im Stammdatenformular. Die vier Schalter für Essensvorbestellung und Erinnerungen liegen auf der separaten Vorbestellungsseite. Wartungsmodus und zugehörige Felder liegen in der separaten Lagerzugangsverwaltung. Individuelle Einwilligungen und Auswahlfelder gehören nicht zu dieser Seite. Der Regelschalter steuert die Pflichtprüfung des Lagers und ändert keine individuelle Einwilligung.

## Stitch und Abnahme im Browser

Im [CampTower-Stitch-Projekt](https://stitch.withgoogle.com/projects/10047472687122415544) wurden die vorhandenen Lagerdaten-Ansichten um die vollständige Schalterliste, die drei Rückmeldungszustände und die geöffnete Bestätigung ergänzt. Der gemeinsame Schalter übernimmt die Ausrichtung mit Beschriftung, Zustand und Schiene. Die Bestätigung verwendet das bestehende Dialogmuster. Die im Export zusammen gezeigten Statusvarianten erscheinen in der App einzeln in einer gemeinsamen, beim Scrollen sichtbaren Live-Region. Die Prüfungen verwenden ausschließlich synthetische Daten.

| Format | Stitch-HTML und Bild | App bei `/camps/2/edit/` |
| --- | --- | --- |
| Desktop, 1280 × 900 | [`node_17130183001438189400`](camp-setting-switches/stitch-all-switches-desktop-1280.png) · `screens/admin-camp-settings-switches/AdminLagerdatenSchalterDesktop.html` | [Übersicht](camp-setting-switches/app-1280.png) · [Bestätigung](camp-setting-switches/confirm-1280.png) · [Bestätigte Speicherung](camp-setting-switches/saved-1280.png) |
| Mobil, 390 × 844 | [`node_8313197843602980617`](camp-setting-switches/stitch-all-switches-mobile-390.png) · `screens/admin-mobile-camp-settings-switches/AdminMobilLagerdatenSchalter.html` | [Übersicht](camp-setting-switches/app-390.png) · [Bestätigung](camp-setting-switches/confirm-390.png) · [Fehlgeschlagene Speicherung](camp-setting-switches/error-390.png) |

Vier gezielte Chromium-Fälle prüfen alle 14 Schalter über die Lagerverwaltung bei beiden Breiten. Die Matrix verknüpft jeden Schalter mit bestätigtem POST, verzögerter Antwort, gesperrter Doppelauslösung und HTTP-500-Rückmeldung. Der Test hält den letzten bestätigten Zustand bis zur Antwort sichtbar, prüft die gespeicherten Werte nach Neuladen und führt Änderungen zurück. „Aktiv“ wechselt in beiden Ansichten auf ein anderes synthetisches Lager. Direktes Ausschalten bleibt serverseitig gesperrt und der zuletzt bestätigte Zustand bleibt sichtbar. Django prüft außerdem Rollen, CSRF, getrennte Lager, native Bestätigung ohne JS, unverändertes Stammdatenformular und bestehende Warteschlangenregeln.

Die beiden Dienstplan-Regressionstests gehören zum getrennten Integrationsschritt und sind kein Nachweis für die Schalter.
