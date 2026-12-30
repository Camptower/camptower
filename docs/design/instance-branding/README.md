# Name und Logo für die Installation

Unter **Einstellungen → Betreiberbereich → Erscheinungsbild** können aktive
Superuser den öffentlichen Anzeigenamen (bis 40 Zeichen) und ein Logo festlegen.
Die Vorschau bleibt lokal. Zum Veröffentlichen das aktuelle lokale Passwort
eingeben und **Erscheinungsbild speichern** wählen. Ohne neue Datei bleibt das
Logo erhalten. Ein leerer Name verwendet wieder die ursprünglichen Namen.
**Standard wiederherstellen** setzt nach Eingabe des Passworts beides zurück.

Ein quadratisches, kontrastreiches Motiv ohne kleine Schrift eignet sich auch
für den Browser-Tab. Nur öffentliche Motive ohne personenbezogene Daten
verwenden. Erlaubt sind statische PNG- und JPEG-Dateien bis 2 MiB, 4.194.304
Pixel, 4096 Pixel je Seite und einem Seitenverhältnis bis 100 zu 1. Die
Vorschau zeigt das gewählte Motiv. Auf dem Gerät können sich Rand und
Zuschnitt des Symbols je nach Plattform unterscheiden.

## Was sich ändert

| Oberfläche | Beispielname | Kurzname | Manifest-ID und Start | Geltungsbereich |
| --- | --- | --- | --- | --- |
| Verwaltung | Bungalowfahrt Verwaltung | Bungalowfa Admin | /camps/ | / |
| Privater Kiosk | Bungalowfahrt | Bungalowfahrt | /kiosk/ | /kiosk/ |
| Zentralkiosk | Bungalowfahrt Zentralkiosk | Bungalowfahrt ZK | /central/kiosk/ | /central/kiosk/ |

Die Installation verwendet dieselbe Datenbank für alle Lager. Migration 0119 nach 0118
legt eine leere Tabelle an. Nur die aktuelle Einstellung und die neu erzeugten
PNG-Dateien (192, 512 und 512 mit Sicherheitsrand) werden darin gespeichert.
Die Bild-URL enthält den Hash der erzeugten Dateien. Veraltete oder fehlende
Bilder führen zum Standardsymbol. Die öffentlichen Manifeste und dynamischen
Bilder werden nicht im Service Worker abgelegt. Offline-Hinweise,
Notbetrieb, Push-Symbol, Zugangsdaten, Rechtstexte und Absender bleiben
unverändert.

Für einen Rückbau auf 0118 zuerst die Installation sichern. Ein konfiguriertes
Erscheinungsbild blockiert den Rückbau. Erst nach bewusstem Zurücksetzen auf
den Standard lässt sich die leere Konfiguration entfernen. Die Offline-Kataloge
und Belege von 0118 bleiben erhalten.

## Bereits installierte Apps und iPhone

Nach dem Speichern die Seite neu laden. Browser und Betriebssystem bestimmen,
ob und wann Name und Symbol einer bereits installierten App wechseln.

1. Die **bisherige Installation** online öffnen. In der persönlichen App mit
   demselben Konto anmelden und bei offenen Anfragen **Jetzt abgleichen** wählen.
2. Alle Ergebnisse prüfen. Unklare Vorgänge mit der Lagerleitung klären.
   Bis dahin die App behalten, keine Websitedaten löschen und nichts doppelt
   buchen. Eine neue Installation hat möglicherweise keinen Zugriff auf den
   [bisherigen Ausgangskorb](../../architecture/offline-betrieb.md).
3. Erst wenn alle Anfragen geklärt sind, bei Bedarf das alte Symbol entfernen.
   Auf dem iPhone die gewünschte Oberfläche in Safari öffnen und über
   **Teilen → Zum Home-Bildschirm** neu hinzufügen.

## Gestaltung und Prüfung

Der Abschnitt übernimmt das vorhandene Muster für die Aufbewahrung aus
[dem Betreiberbereich](../stitch-review/limits-812/README.md) im Stitch-Projekt
`10047472687122415544` mit den Vorlagen `node_17988310773919578178` und
`node_2616709339691024790`. Die Aufnahmen zeigen synthetische Daten auf
`/settings/operator/` und `/login/`. Ausgangspunkt ist `24ebcba`.

| Ansicht | Vorher | Nachher |
| --- | --- | --- |
| Betreiberbereich, 1280 px | [Standard](before-operator-1280.png) | [Beispiel](after-operator-1280.png) |
| Betreiberbereich, 390 px | [Standard](before-operator-390.png) | [Beispiel](after-operator-390.png) |
| Anmeldung, 1280 px | [Standard](before-login-1280.png) | [Beispiel](after-login-1280.png) |
| Anmeldung, 390 px | [Standard](before-login-390.png) | [Beispiel](after-login-390.png) |

Zusätzlich wurde der Betreiberbereich im dunklen Modus auf
[Desktop](after-operator-dark-1280.png) und [Mobilgerät](after-operator-dark-390.png)
geprüft. Chromium konnte alle drei Apps über die DevTools-Schnittstelle
frisch installieren und als eigene App-Fenster starten. Der Test prüft
keine Aktualisierung eines bestehenden iOS- oder Android-Startbildschirms.
