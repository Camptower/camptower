# Bildvergleich für Paket 5

Die Aufnahmen zeigen die Oberfläche auf [Main nach #860](https://github.com/Camptower/camptower/commit/07a97df29e82860a5994facc3db083d1c56a418d) und mit der lokalen Korrektur. Ausgangszustand, Rolle, Ausschnitt und Darstellung sind paarweise zugeordnet. Alle Angaben sind synthetisch. Die anonymen Kundenmeldungen dienen nur zur Auswahl der Prüfwege. Es wurden keine Kundenbilder übernommen.

Alle 40 Bildpaare sind unveränderte Chromium-Aufnahmen in CSS-Pixeln. Ein Klick auf ein Bild öffnet die Datei. [Vorlagen und ursprüngliche Regeln](README.md) · [Messwerte](messungen.csv) · [Abläufe und Grenzen](pruefung.md)

<details>
<summary>Einstieg · Erster Tipp und Lesbarkeit</summary>

Gast am persönlichen PIN-Bildschirm. Die Aufnahme zeigt die gedrückt gehaltene Schaltfläche vor dem Öffnen. Den frühen Tipp während der Übertragung belegen separat die Zustands- und Request-Prüfungen.

| Zustand | Main | Paket 5 |
|---|---|---|
| Privat, „Selbst registrieren“ gedrückt · 390 × 844 dunkel | ![Privat, „Selbst registrieren“ gedrückt · 390 × 844 dunkel vorher](bilder/tipp-privat-vorher.png) | ![Privat, „Selbst registrieren“ gedrückt · 390 × 844 dunkel nachher](bilder/tipp-privat-nachher.png) |
| Zentral, „Selbst registrieren“ gedrückt · 390 × 844 dunkel | ![Zentral, „Selbst registrieren“ gedrückt · 390 × 844 dunkel vorher](bilder/tipp-zentral-vorher.png) | ![Zentral, „Selbst registrieren“ gedrückt · 390 × 844 dunkel nachher](bilder/tipp-zentral-nachher.png) |
| Privat, „Selbst registrieren“ gedrückt · 1440 × 960 hell | ![Privat, „Selbst registrieren“ gedrückt · 1440 × 960 hell vorher](bilder/tipp-desktop-vorher.png) | ![Privat, „Selbst registrieren“ gedrückt · 1440 × 960 hell nachher](bilder/tipp-desktop-nachher.png) |

</details>

<details>
<summary>K1 · Ungleiche PINs erneut eingeben</summary>

Gast, Selbstregistrierung → PIN festlegen → Absenden. Die Antwort enthält nur den Fehler und die erlaubten Entwurfswerte. Die Modalität und das Tab-Verhalten werden zusätzlich im Browser geprüft.

| Zustand | Main | Paket 5 |
|---|---|---|
| Privat, Wiederholung nach HTTP 400 · 390 × 844 dunkel | ![Privat, Wiederholung nach HTTP 400 · 390 × 844 dunkel vorher](bilder/k1-privat-vorher.png) | ![Privat, Wiederholung nach HTTP 400 · 390 × 844 dunkel nachher](bilder/k1-privat-nachher.png) |
| Zentral, Wiederholung nach HTTP 400 · 390 × 844 dunkel | ![Zentral, Wiederholung nach HTTP 400 · 390 × 844 dunkel vorher](bilder/k1-zentral-vorher.png) | ![Zentral, Wiederholung nach HTTP 400 · 390 × 844 dunkel nachher](bilder/k1-zentral-nachher.png) |
| Privat, PIN-Hilfe und Fokus nach dem Fehler · 1440 × 960 hell | ![Privat, PIN-Hilfe und Fokus nach dem Fehler · 1440 × 960 hell vorher](bilder/k1-desktop-vorher.png) | ![Privat, PIN-Hilfe und Fokus nach dem Fehler · 1440 × 960 hell nachher](bilder/k1-desktop-nachher.png) |

</details>

<details>
<summary>K2 und K14 · Notiz, Tarif und Fortschritt</summary>

Gast im privaten Kiosk. Die dritte Stufe zeigt den erhaltenen aktiven Schritt und die Häkchen aus #854. Die PIN-Länge ist auch auf den Bildern bei K1 zu sehen.

| Zustand | Main | Paket 5 |
|---|---|---|
| Aufenthalt, Notiz · 390 × 844 dunkel | ![Aufenthalt, Notiz · 390 × 844 dunkel vorher](bilder/k2-notiz-vorher.png) | ![Aufenthalt, Notiz · 390 × 844 dunkel nachher](bilder/k2-notiz-nachher.png) |
| Tarif, dritte Stufe · 390 × 844 dunkel | ![Tarif, dritte Stufe · 390 × 844 dunkel vorher](bilder/k2-k14-tarif-vorher.png) | ![Tarif, dritte Stufe · 390 × 844 dunkel nachher](bilder/k2-k14-tarif-nachher.png) |
| Tarif, dritte Stufe · 1440 × 960 hell | ![Tarif, dritte Stufe · 1440 × 960 hell vorher](bilder/k2-k14-desktop-vorher.png) | ![Tarif, dritte Stufe · 1440 × 960 hell nachher](bilder/k2-k14-desktop-nachher.png) |

</details>

<details>
<summary>K3 · Schließen während des Scrollens</summary>

Angemeldete Hauptperson im privaten Kiosk. Am Ende des Inhalts kann angeschnittener Text oben aus dem Ausschnitt scrollen. Die Schaltfläche zum Schließen bleibt im Kopf.

| Zustand | Main | Paket 5 |
|---|---|---|
| Saldo → Spende · 390 × 844 hell | ![Saldo → Spende · 390 × 844 hell vorher](bilder/k3-spende-vorher.png) | ![Saldo → Spende · 390 × 844 hell nachher](bilder/k3-spende-nachher.png) |
| Mehr → Auslagen, letzte Zeile · 390 × 844 hell | ![Mehr → Auslagen, letzte Zeile · 390 × 844 hell vorher](bilder/k3-auslagen-vorher.png) | ![Mehr → Auslagen, letzte Zeile · 390 × 844 hell nachher](bilder/k3-auslagen-nachher.png) |
| Mehr, letzte Zeile · 568 × 320 dunkel | ![Mehr, letzte Zeile · 568 × 320 dunkel vorher](bilder/k3-menue-vorher.png) | ![Mehr, letzte Zeile · 568 × 320 dunkel nachher](bilder/k3-menue-nachher.png) |
| Saldo → Spende, Aktionen · 1440 × 960 dunkel | ![Saldo → Spende, Aktionen · 1440 × 960 dunkel vorher](bilder/k3-spende-desktop-vorher.png) | ![Saldo → Spende, Aktionen · 1440 × 960 dunkel nachher](bilder/k3-spende-desktop-nachher.png) |
| Mehr → Auslagen, letzte Zeile · 1440 × 960 dunkel | ![Mehr → Auslagen, letzte Zeile · 1440 × 960 dunkel vorher](bilder/k3-desktop-vorher.png) | ![Mehr → Auslagen, letzte Zeile · 1440 × 960 dunkel nachher](bilder/k3-desktop-nachher.png) |

</details>

<details>
<summary>A5 · Dienstvorlagen und Kostenstellen</summary>

Leitung, Dienstpläne → Vorlagen sowie Abrechnungsläufe & Kostenstellen → Details. Bei genügend Höhe bleibt der Dialog in der Mitte.

| Zustand | Main | Paket 5 |
|---|---|---|
| Neue Dienstvorlage, letzte Zeile · 844 × 390 dunkel | ![Neue Dienstvorlage, letzte Zeile · 844 × 390 dunkel vorher](bilder/a5-vorlage-vorher.png) | ![Neue Dienstvorlage, letzte Zeile · 844 × 390 dunkel nachher](bilder/a5-vorlage-nachher.png) |
| Lange Kostenstelle, letzte Zeile · 844 × 390 dunkel | ![Lange Kostenstelle, letzte Zeile · 844 × 390 dunkel vorher](bilder/a5-kostenstelle-vorher.png) | ![Lange Kostenstelle, letzte Zeile · 844 × 390 dunkel nachher](bilder/a5-kostenstelle-nachher.png) |
| Dienstvorlage, Start · 1440 × 960 hell | ![Dienstvorlage, Start · 1440 × 960 hell vorher](bilder/a5-desktop-vorher.png) | ![Dienstvorlage, Start · 1440 × 960 hell nachher](bilder/a5-desktop-nachher.png) |

</details>

<details>
<summary>K10 · Rückkehr und getrennte Trefferflächen</summary>

Angemeldete Hauptperson im privaten Kiosk. Die Lage des Fokus und die Scrollposition beim Wechsel werden zusätzlich im DOM gemessen.

| Zustand | Main | Paket 5 |
|---|---|---|
| Dienste → Mehr → Escape · 390 × 844 hell | ![Dienste → Mehr → Escape · 390 × 844 hell vorher](bilder/k10-rueckkehr-vorher.png) | ![Dienste → Mehr → Escape · 390 × 844 hell nachher](bilder/k10-rueckkehr-nachher.png) |
| Essen → Tag → Weiter · 390 × 844 hell | ![Essen → Tag → Weiter · 390 × 844 hell vorher](bilder/k10-person-vorher.png) | ![Essen → Tag → Weiter · 390 × 844 hell nachher](bilder/k10-person-nachher.png) |
| Abrechnung → Archiv, zwei frühere Abrechnungen · 390 × 844 hell | ![Abrechnung → Archiv, zwei frühere Abrechnungen · 390 × 844 hell vorher](bilder/k10-archiv-vorher.png) | ![Abrechnung → Archiv, zwei frühere Abrechnungen · 390 × 844 hell nachher](bilder/k10-archiv-nachher.png) |
| Essen → Tag → Weiter · 1440 × 960 dunkel | ![Essen → Tag → Weiter · 1440 × 960 dunkel vorher](bilder/k10-desktop-vorher.png) | ![Essen → Tag → Weiter · 1440 × 960 dunkel nachher](bilder/k10-desktop-nachher.png) |

</details>

<details>
<summary>K8 · Kalender mit freiem Platz für die Navigation</summary>

Angemeldete Hauptperson im privaten Kiosk. Der Tag mit zurückgenommener eigener Buchung hat eine verknüpfte Person. Die Messungen der Randabstände und die Auswahl beider äußerer Tage ergänzen die Bilder.

| Zustand | Main | Paket 5 |
|---|---|---|
| Essen, Anfang und Status · 390 × 844 hell | ![Essen, Anfang und Status · 390 × 844 hell vorher](bilder/k8-kalender-vorher.png) | ![Essen, Anfang und Status · 390 × 844 hell nachher](bilder/k8-kalender-nachher.png) |
| Essen, letzter Tag · 390 × 844 hell | ![Essen, letzter Tag · 390 × 844 hell vorher](bilder/k8-ende-vorher.png) | ![Essen, letzter Tag · 390 × 844 hell nachher](bilder/k8-ende-nachher.png) |
| Essen, Anfang und Status · 1440 × 960 dunkel | ![Essen, Anfang und Status · 1440 × 960 dunkel vorher](bilder/k8-desktop-vorher.png) | ![Essen, Anfang und Status · 1440 × 960 dunkel nachher](bilder/k8-desktop-nachher.png) |

</details>

<details>
<summary>C10 · Installation nach der Einladung</summary>

Gast, Einmalcode-Seite → Installieren. Die erste Aufnahme zeigt die für iOS bestimmte Anleitung in einem simulierten Profil. Kein Zugriff auf ein echtes iPhone.

| Zustand | Main | Paket 5 |
|---|---|---|
| iOS-Anleitung, letzte Zeile · 568 × 320 hell | ![iOS-Anleitung, letzte Zeile · 568 × 320 hell vorher](bilder/c10-ios-vorher.png) | ![iOS-Anleitung, letzte Zeile · 568 × 320 hell nachher](bilder/c10-ios-nachher.png) |
| Desktop-Anleitung · 1440 × 960 dunkel | ![Desktop-Anleitung · 1440 × 960 dunkel vorher](bilder/c10-desktop-vorher.png) | ![Desktop-Anleitung · 1440 × 960 dunkel nachher](bilder/c10-desktop-nachher.png) |

</details>

<details>
<summary>A10 · Preis, Benutzerkonto, Einstellungen und Geräte</summary>

Leitung in der Verwaltung und angemeldete Hauptperson in der privaten Geräteliste. Die Markierung wird getrennt von der wirksamen Trefferfläche gemessen.

| Zustand | Main | Paket 5 |
|---|---|---|
| Preisregeln → Preis anlegen · 390 × 844 hell | ![Preisregeln → Preis anlegen · 390 × 844 hell vorher](bilder/a10-preis-vorher.png) | ![Preisregeln → Preis anlegen · 390 × 844 hell nachher](bilder/a10-preis-nachher.png) |
| Benutzer bearbeiten → Aktiv · 390 × 844 hell | ![Benutzer bearbeiten → Aktiv · 390 × 844 hell vorher](bilder/a10-benutzer-vorher.png) | ![Benutzer bearbeiten → Aktiv · 390 × 844 hell nachher](bilder/a10-benutzer-nachher.png) |
| Essensübersicht → Essenseinstellungen ändern · 390 × 844 hell | ![Essensübersicht → Essenseinstellungen ändern · 390 × 844 hell vorher](bilder/a10-essen-vorher.png) | ![Essensübersicht → Essenseinstellungen ändern · 390 × 844 hell nachher](bilder/a10-essen-nachher.png) |
| Benutzer bearbeiten, Fokus auf „Aktiv“ · 1440 × 960 hell | ![Benutzer bearbeiten, Fokus auf „Aktiv“ · 1440 × 960 hell vorher](bilder/a10-desktop-vorher.png) | ![Benutzer bearbeiten, Fokus auf „Aktiv“ · 1440 × 960 hell nachher](bilder/a10-desktop-nachher.png) |
| Artikel buchen, Fokus auf der ersten Person · 390 × 844 dunkel | ![Artikel buchen, Fokus auf der ersten Person · 390 × 844 dunkel vorher](bilder/a10-artikel-vorher.png) | ![Artikel buchen, Fokus auf der ersten Person · 390 × 844 dunkel nachher](bilder/a10-artikel-nachher.png) |
| Benachrichtigungen → Gerät umbenennen · 390 × 844 hell | ![Benachrichtigungen → Gerät umbenennen · 390 × 844 hell vorher](bilder/a10-geraet-vorher.png) | ![Benachrichtigungen → Gerät umbenennen · 390 × 844 hell nachher](bilder/a10-geraet-nachher.png) |
| Benachrichtigungen → Nachrichten auswählen · 1440 × 960 dunkel | ![Benachrichtigungen → Nachrichten auswählen · 1440 × 960 dunkel vorher](bilder/a10-nachrichten-vorher.png) | ![Benachrichtigungen → Nachrichten auswählen · 1440 × 960 dunkel nachher](bilder/a10-nachrichten-nachher.png) |

</details>

<details>
<summary>K9 · Leere Zustände</summary>

Gast vor der Anmeldung und angemeldete Hauptperson ohne registriertes Gerät. Die gefüllte Gegenprobe steht bei A10.

| Zustand | Main | Paket 5 |
|---|---|---|
| Privater Lagerzugang, ohne Aktion · 390 × 844 dunkel | ![Privater Lagerzugang, ohne Aktion · 390 × 844 dunkel vorher](bilder/k9-zugang-vorher.png) | ![Privater Lagerzugang, ohne Aktion · 390 × 844 dunkel nachher](bilder/k9-zugang-nachher.png) |
| Benachrichtigungen, leere Liste · 390 × 844 hell | ![Benachrichtigungen, leere Liste · 390 × 844 hell vorher](bilder/k9-leer-vorher.png) | ![Benachrichtigungen, leere Liste · 390 × 844 hell nachher](bilder/k9-leer-nachher.png) |
| Benachrichtigungen, leere Liste · 820 × 1024 dunkel | ![Benachrichtigungen, leere Liste · 820 × 1024 dunkel vorher](bilder/k9-tablet-vorher.png) | ![Benachrichtigungen, leere Liste · 820 × 1024 dunkel nachher](bilder/k9-tablet-nachher.png) |
| Benachrichtigungen, leere Liste · 1440 × 960 hell | ![Benachrichtigungen, leere Liste · 1440 × 960 hell vorher](bilder/k9-desktop-vorher.png) | ![Benachrichtigungen, leere Liste · 1440 × 960 hell nachher](bilder/k9-desktop-nachher.png) |

</details>

<details>
<summary>K11 · Partnerverlauf und Dienstkarten</summary>

Angemeldete Hauptperson im privaten Kiosk. Die Zeitstempel der Testvorgänge werden jeweils beim Anlegen erzeugt. Die gespeicherten Zustände bleiben erhalten.

| Zustand | Main | Paket 5 |
|---|---|---|
| Mehr → Partner & Aktivitäten · 390 × 844 hell | ![Mehr → Partner & Aktivitäten · 390 × 844 hell vorher](bilder/k11-partner-vorher.png) | ![Mehr → Partner & Aktivitäten · 390 × 844 hell nachher](bilder/k11-partner-nachher.png) |
| Dienste → Angebote und Besetzung · 390 × 844 hell | ![Dienste → Angebote und Besetzung · 390 × 844 hell vorher](bilder/k11-dienste-vorher.png) | ![Dienste → Angebote und Besetzung · 390 × 844 hell nachher](bilder/k11-dienste-nachher.png) |
| Mehr → Partner & Aktivitäten · 1440 × 960 dunkel | ![Mehr → Partner & Aktivitäten · 1440 × 960 dunkel vorher](bilder/k11-desktop-vorher.png) | ![Mehr → Partner & Aktivitäten · 1440 × 960 dunkel nachher](bilder/k11-desktop-nachher.png) |

</details>
