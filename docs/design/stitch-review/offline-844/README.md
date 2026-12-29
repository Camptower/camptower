# Dienstwunsch bei einer Netzpause

Die folgenden Aufnahmen zeigen die laufende App aus [PR #844](https://github.com/Camptower/camptower/pull/844) mit ausschließlich synthetischen Konten und Diensten. Die Funktion ist in der normalen Konfiguration ausgeschaltet. [Ablauf, Testbefehl und Freigabegrenzen](../../../architecture/offline-betrieb.md)

## Vom Dienstplan bis zum Serverbeleg

| 1 · Online vorbereiten | 2 · Ohne Netz auswählen |
| --- | --- |
| ![Privater Dienstplan mit dem Einstieg Offline vorbereiten](dienstplan-einstieg-mobil.png) | ![Gespeicherte Zeiten, ausgewählte Küche und ausdrückliche Sendefreigabe](dienstplan-mobil.png) |
| `/kiosk/shifts/` · 390 × 844 · hell | `/kiosk/offline/` · 390 × 844 · dunkel |

| 3 · Lokal gespeichert | 4 · Vom Server bestätigt |
| --- | --- |
| ![Ergebnis offen mit Abgleich und Abbruch](dienstplan-offen.png) | ![Bestätigter Dienst nach der Wiederverbindung](dienstplan-bestaetigt.png) |
| `/kiosk/offline/` · 390 × 844 · dunkel | `/kiosk/offline/` · 390 × 844 · dunkel |

## Neustart ohne Netz

Die private Startadresse `/kiosk/` zeigt den gespeicherten Stand ohne Namen, Freitext oder persönliche Bedienelemente. Aufnahme in 1280 × 720, hell.

![Schreibgeschützter Tagesstand nach erneutem Start](dienstplan-neustart.png)

## Desktop und Sonderfälle

| Zustand | Aufnahme in Chromium, hell |
| --- | --- |
| `/kiosk/shifts/` · regulärer Einstieg, einschließlich eines für die Offline-Ansicht ausgeschlossenen Freitextdienstes | [1280 × 800](dienstplan-einstieg.png) |
| `/kiosk/offline/` · vorbereiteter Plan mit Tastaturfokus | [1280 × 800](dienstplan-desktop.png) |
| `/kiosk/offline/` · verschlüsselte Anfrage ohne Bestätigung | [1280 × 800](dienstplan-offen-desktop.png) |
| `/kiosk/offline/` · Access verlangt Anmeldung | [1280 × 720](dienstplan-anmeldung.png) |
| `/kiosk/offline/` · Platz inzwischen vergeben | [1280 × 720](dienstplan-konflikt.png) |

## Status beim Scrollen und bei Netzrückkehr

| Erhöhter Kontrast · 320 × 360 | Laufender Abgleich · 390 × 844 |
| --- | --- |
| ![Beim Scrollen sichtbar gebliebene offene Anfrage mit erzwungenen Systemfarben](dienstplan-kontrast.png) | ![Laufender Abgleich mit weiterhin offenem Vorgang nach Rückkehr derselben Sitzung](dienstplan-abgleich.png) |

Nach der erneuten Zugangsprüfung zeigt auch die private Startseite `/kiosk/` den weiterhin offenen Vorgang. Der Hinweis hat einen eigenen Platz unter der Kopfzeile. Die erste Karte und ihre Schaltflächen bleiben frei. Die Aufnahmen zeigen den laufenden Abgleich vor dem Eintreffen des Belegs.

| Desktop · 1280 × 800 · hell | Mobil · 390 × 844 · dunkel |
| --- | --- |
| ![Privater Kiosk mit noch offenem Dienstwunsch](dienstplan-kiosk.png) | ![Abgleich oberhalb der ersten Kiosk-Karte](dienstplan-kiosk-mobil.png) |

Die allgemeine Notfallkarte sperrt Eingaben in Verwaltung, Zentralkiosk und privatem Kiosk. Die Aufnahmen zeigen `/offline/?surface=kiosk` im isolierten Test. In der Standardkonfiguration fehlt der Link zum Offline-Dienstplan.

| Desktop · 1280 × 800 · hell | Mobil · 390 × 844 · dunkel |
| --- | --- |
| ![Notfallkarte mit festem Hinweis auf die Eingabesperre](notfallkarte-desktop.png) | ![Mobile Notfallkarte mit demselben Hinweis](notfallkarte-mobil.png) |

## Gestaltungs- und Prüfbasis

Das [UI-Audit](../../ui-audit.md) dokumentiert das Stitch-Projekt `10047472687122415544`. Der Einstieg verwendet den vorhandenen Dienstplan mit `node_5725111169200797267` und `node_14652323892800581734`. Die private Startseite folgt `node_7616560706951260963` und `node_9942821016988884108`. Die eigenständige Ansicht nutzt die vorhandene Offline-Karte aus `node_15405931217189857364` und `node_875968379310870993` mit den CampTower-Farben, Schriften, Schaltflächen und dem Logo. Auswahl, Abgleich und Konflikt sind Anwendungszustände dieser Karte. Für sie liegt kein separater neuer Stitch-Export vor.

[Playwright](../../../../tests/e2e/offline_shifts.spec.js) erzeugt die Bilder mit `CAMPTOWER_UI_EVIDENCE=1`. Die Tests prüfen unter anderem geladene Schriften, Tastaturwahl, den zuerst gesperrten Bestätigungsknopf, Überlauf bis 320 Pixel Breite, Fehlerzustände und das tatsächliche Serverergebnis. Die mobilen Bilder zeigen Browserfenster. Die Home-Screen-Probe auf einem realen iPhone steht aus.
