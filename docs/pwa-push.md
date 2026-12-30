# PWA und Push-Benachrichtigungen

## Gerätemodi

- `/kiosk/` ist für private Geräte. Die persönliche PIN-Anmeldung kann nach dem Schließen von Browser oder PWA
  fortbestehen. Vor der Weitergabe ausdrücklich abmelden und den Erfolg prüfen. Push lässt sich nach einer
  ausdrücklichen Browserfreigabe aktivieren.
- `/central/kiosk/` ist für gemeinsam verwendete Tablets. Dieser Modus meldet nach 120 Sekunden Inaktivität ab und
  stellt keine Push-Endpunkte bereit.
- Verwaltungsseiten, privater Kiosk und zentraler Kiosk besitzen getrennte Manifeste, Service-Worker-Scopes und Caches.

Vor beiden Kiosk-Modi steht der gemeinsame Lager-PIN. Nach erfolgreicher Eingabe erhält das Gerät ein 30 Tage gültiges,
signiertes `HttpOnly`-Cookie mit `SameSite=Lax`; es enthält weder PIN noch Teilnehmerdaten. Jede geschützte Anfrage
prüft zusätzlich das aktive Lager und dessen aktuelle Widerrufsgeneration in der Datenbank. Ein Admin kann in der
Lagerübersicht den PIN ändern oder alle ausgestellten Lagerzugänge gleichzeitig widerrufen. Danach erscheint auf
jedem Gerät erneut die Lager-PIN-Abfrage, während der persönliche Teilnehmer-PIN unverändert bleibt.

Zentrale Geräte müssen den vollständigen Pfad als Lesezeichen oder PWA-Startseite verwenden. Der Pfad ist kein Secret;
Lager-PIN, persönlicher PIN und die kurze zentrale Teilnehmer-Session bilden gemeinsam die Sicherheitsgrenze.

## Offline-Grenzen

Der Service Worker speichert statische Dateien und ausdrücklich gekennzeichnete anonyme Seiten.
Beim Installieren prüft er Antworten und Dateitypen. Er speichert keine persönlichen Seiten, API-Antworten,
Formulare, Uploads oder Exporte und wiederholt keine POST-Anfragen. Auf der Notfallkarte in
Verwaltung, privatem und zentralem Kiosk bleibt **Offline · Eingaben gesperrt** auch beim
Scrollen sichtbar. Eine Netzmeldung des Browsers hebt den Stopp nicht auf. Nach Prüfung des
letzten Vorgangs die jeweilige Oberfläche über den angebotenen Link frisch öffnen.

Im isolierten [Test der persönlichen PWA](architecture/offline-betrieb.md) lädt die installierte App
nach der Anmeldung automatisch Angebote. **Buchungen · Offline bereit** zeigt den erfolgreichen ersten
Abgleich an. Volljährige Hauptpersonen können für sich Getränke, Mahlzeiten und Dienste auswählen.
Jede ausdrückliche Bestätigung speichert eine eigene Anfrage verschlüsselt in IndexedDB. Kosten und
Dienstvergabe entstehen erst bei erfolgreicher Serverprüfung. **Offline · 2 Anfragen offen** bleibt
beim Scrollen sichtbar. Bei unklarem Ausgang dieselbe Anfrage nicht neu stellen. Die geöffnete App
versucht den Abgleich bei Netzrückkehr und nach einer Wartezeit auch bei weiterhin aktivem WLAN.
Bei **Zugang prüfen** erneut mit demselben Konto anmelden oder die Leitung kontaktieren.
Die Standardkonfiguration bleibt gesperrt. Das folgende Papierverfahren gilt unabhängig davon weiter.

Manifest, Service Worker und statische Assets bleiben als technische PWA-Ressourcen erreichbar. Ohne gültigen
Lagerzugang liefern Geschäftsrouten keine Daten und nehmen keine schreibenden Requests an.

### Manuelles Ersatzverfahren für das Campteam (#693, Übergabe an #706)

[Notfallkarte und getrennte Tagesblätter zum Druck](notbetrieb.pdf) · [Textfassung](notbetrieb.txt).
Bei Ausfall fehlen verlässliche Freigaben, aktuelle Einwilligungen und der letzte Buchungsstand.
Deshalb gibt es keine Ersatzkasse und keinen automatischen Import. Die Nummer auf der Karte
ordnet Meldungen zu. Sie berechtigt weder zur Ausgabe noch zur Nachbuchung.

**Vor jeder Schicht.** Die Leitung benennt Vertretung und Treffpunkte, übt den Meldeweg zu Fuß
auch ohne Strom und Mobilfunk und prüft im Pilot zusätzlich die eingetragene Telefonnummer.
Fehlt die Rückmeldung, bleibt der Start gesperrt. Ein leerer Vordruck belegt keine Erreichbarkeit.
Blatt 1 pro Station und Reserve für einzelne Vorfälle drucken. Blatt 2 einseitig so oft
**leer** drucken, wie Abschnitte benötigt werden. Vor dem Ausfüllen trennen. Eine Seite
des Rollensatzes ist ein abgetrennter Abschnitt. Die PDF-Blattnummer zählt dafür nicht.
Berechtigte übertragen im Vieraugenprinzip nur die folgenden Felder aus dem richtigen Lager.
Keine Arbeitsmappen, Fotos, Personenlisten oder Downloads auf dem Kiosk ablegen.

| Bereich | Vorbereiten und bei Ausfall fortführen | Bis zum Abgleich sperren |
| --- | --- | --- |
| Kiosk | Uhrzeit, Station und ggf. vorhandene Belegnummer melden | Verkauf, Ausgabe auf Konto, Storno und erneutes Absenden |
| Essen | Essensübersicht je Tag, getrennte aktive Mengen je Mahlzeit und Variante, extern bestätigte Bestellung gegenprüfen. Nur bestätigte Versorgung fortführen | Änderungen, neue Bestellung, Markierung als versandt, kostenpflichtige Zusatzportionen |
| Anwesenheit | Admin überträgt aus der Anwesenheitsübersicht Tageskürzel und Soll. Leitung prüft vor Ort. Übernachtungsplan ersetzt keine Personenkontrolle | Check-in und Übernahme ungeprüfter Nächte |
| Dienste | Dienstverwaltung für die aktuelle Schicht nach Zeit, Aufgabe und Kürzel. Vertretung vor Ort durch Leitung regeln | Tausch, digitale Zuordnung oder Gutschrift |
| Verwaltung | Notfallhilfe, Geräte sichern, Meldungen zentral nummerieren | Stammdaten, Rollen, Freischaltungen und Einwilligungen ändern oder aus alten Ansichten ableiten |
| Abrechnung | Originalbelege unter Verschluss halten | Geld annehmen oder auszahlen, Nachtrag, Korrektur, Abschluss und Versand |

Kürzel müssen vor Ort eindeutig und der jeweiligen Leitung bekannt sein. Keine Zuordnungsliste
auf gemeinsam genutzten Geräten. Bei Verwechslung, Planänderung oder fehlendem Stand sofort
an die Leitung geben.

**Je Rolle ein Originalsatz.** Für Küche und Dienste passen je vier Einträge auf einen
Abschnitt, für Anwesenheit sechs. Auf allen Seiten eines Satzes dieselbe Rolle, Lager und Tag,
Stand, Satznummer und Ablauf verwenden. Fortlaufend von 1 bis zur Gesamtzahl nummerieren.
Höchstens bis Schichtende gültig, bei früherer lokaler Frist entsprechend kürzer.
Jedes Kürzel genau einmal eintragen, Begleitpersonen separat. Leere Zeilen streichen.
Keine ausgefüllten Seiten kopieren. Die Leitung behält pro Satz einen Kontrollabschnitt,
vermerkt Gesamtzahl, Empfängerkürzel und Uhrzeit und übergibt den Satz einmal verschlossen.

**Rücknahme und Abschluss.** Die Leitung prüft zu zweit alle Seitenkennungen gegen den
Kontrollabschnitt. Jede erwartete Seite muss genau einmal vorliegen. Rückgabe, fehlende
Nummern und nach dem Abgleich die tatsächlich vernichteten Seiten mit Uhrzeit und Kürzel
eintragen. Bereiche wie „1–3“ erst nach Einzelprüfung verwenden. Bei Lücken, Doppelnummern,
abweichenden Angaben oder fehlender Vernichtung bleibt der Satz offen und die Freigabe
gesperrt. Bei Verlust sofort melden. Ersatz aus neu geprüftem Stand mit neuer Nummer
schließt den alten Satz nicht. Alte Seiten sofort einziehen. Alle verfügbaren Seiten
spätestens bei Ablauf schreddern, auch bei offenem Fall. Vorher offene Fälle und den
Verlustnachweis geschützt an die Leitung übergeben. Kontrollabschnitt nach Dokumentation
ebenfalls fristgerecht vernichten. Originalbelege und erforderliche Nachweise getrennt nach
Vereinsvorgabe führen.

**Papierprobe mit synthetischen Kürzeln (Version 2).** Die Anwesenheitsleitung erhält
Satz A17 einmal mit zwei Seiten und gemeinsamer Frist bis 18 Uhr. J01 bis J06 stehen
auf Seite 1 von 2. Auf Seite 2 von 2 stehen J07 und die erwachsene Begleitperson B01
in getrennten Zeilen. Fehlt Seite 2, kommt Seite 1 doppelt zurück oder wurde nur Seite 1
vernichtet, bleibt A17 offen. Erst nach Rückgabe, Abgleich und dokumentierter Vernichtung beider
Seiten ist A17 vollständig. Die übrigen Freigabebedingungen gelten weiterhin.

**Gerät oder Blatt fehlt.** Verlust persönlich melden, Station schließen, Uhrzeit und betroffene
Ausgaben festhalten. Gerät sperren lassen. Über ein sicheres Gerät Lagerzugänge widerrufen,
bei möglicher Kenntnis der Lager-PIN diese wechseln und betroffene Konten und Sitzungen durch
die zuständige Administration sperren lassen. Datenschutzvorfall prüfen. Kein Fernlöschnachweis.
Widerruf wirkt bei der nächsten Serverprüfung. Eine offline angezeigte Karte meldet niemanden ab.

**Wiederanlauf.** Auch beim Teilnetz und bei ausbleibender Antwort stoppen. Ein Netzsymbol
genügt nicht. Über den Kartenlink frisch öffnen, eigene Identität prüfen und neu anmelden.
Auf gemeinsamem Gerät erst nach kontrollierter Abmeldung wieder übergeben. Pro Verein und
Lager führt eine berechtigte Person mit Gegenprüfung den Abgleich durch.

1. Fortlaufende Nummern, Rückläufer und doppelte Meldungen abgleichen. Station, Zeit, Kürzel,
   Beleg und tatsächliche Ausgabe vergleichen. Bei zwei ähnlichen Buchungen nie allein nach
   Betrag oder Zeit zusammenfassen. Konflikt oder fehlender Beleg bleibt offen.
2. Im Kiosk unter „Weitere Bereiche“ die letzten Schnellbuchungen prüfen. Verwaltung kontrolliert
   das richtige Zahlungskonto, Ziel, ursprüngliche Buchung und Verlauf einschließlich Stornos.
   Essen mit Bestellstatus und Küche, Dienste mit aktueller Zuordnung und Kapazität, Anwesenheit
   mit dem tatsächlichen Aufenthalt vergleichen. Alte Formulare verwerfen.
3. Je Referenz Original und Gegenbuchungen im Finanzexport für den betroffenen Zeitraum
   gegen die Teilnehmerabrechnung prüfen. Forderungen, Zahlungen, Auslagen und Auszahlungen
   getrennt summieren. Historische Läufe unverändert lassen. Bei fehlender Wirkung ohne Ausgabe
   Fall ohne Eintrag abschließen. Bereits bestätigte Wirkung einmal abhaken. Bei unklarer Wirkung,
   erfolgter Ausgabe ohne Nachweis oder jeder Centdifferenz sperren und an die Finanzleitung geben.
4. Freigabe, Lagerzeit, Rolle, Modul und Einwilligung aktuell prüfen. Bei Ablauf oder fehlender
   Prüfung keine Buchung. Nur zulässige Korrekturen über den regulären autorisierten Ablauf
   mit Grund und Audit. Erst nach erneuter Prüfung und Gegenzeichnung bei null Differenz freigeben.

**Synthetische Probe.** Im Chromium-Test „Kiosk lost response“ geht die Antwort nach dem
erfolgreichen POST verloren. Beispiel für den Papierabgleich im Testlager, Meldung 01 und
Rückfrage zur 01, ein Getränk, eine Buchungsreferenz, eine Exportzeile über 150 Cent,
Differenz 0 Cent. Keine Zahlung daraus ableiten. Bei abweichender Menge bleibt 01 offen.
Mit „Open kiosk stops“, „Gateway outage“, „Administration offline“ und „Private kiosk installs“
auch Widerruf, HTTP 502, Tastatur und Offline-Navigation prüfen. Für Ablauf und Doppelversuch
zusätzlich die Tests in `test_kiosk_access.py`, `test_kiosk.py` und `test_participant_entries.py` ausführen.

**Grenzen.** Die Karte greift in geladenen Basisseiten bei erkanntem Netzausfall sowie mit
installiertem Service Worker bei fehlgeschlagener GET-/POST-Navigation und Serverfehlern.
Geplante Kiosksperren bleiben sichtbar. Die Karte ist keine Erreichbarkeitsprüfung. Ohne
Worker, bei hängender Verbindung, leerem Cache oder in separaten Dialogen kann die Meldung
fehlen. Browser-Zurück und manuelles Wiederholen vermeiden. Es gilt das Papierverfahren.
Die Sperre ungeklärter Fälle und die Fristen sind organisatorisch. Vor Pilot fehlen der
unabhängige Kontakt- und Schichttest mit Team, Verlust- und Vernichtungsprotokoll,
beschlossene Ausfallziele (#698), isolierter Restore unter Last (#715), echte Freischaltungsprüfung
einschließlich Ablauf während der Störung (#704) und der vollständige I11-Abgleich je Verein
(#718). Die [Abnahmeprobe](architecture/tenant-verification.md#last-und-notbetrieb) separat dokumentieren.

## Push-Betrieb

Push verwendet `pywebpush`, VAPID und eine Datenbank-Outbox. Der Browser fragt die Berechtigung erst nach Betätigung
von „Benachrichtigungen aktivieren“ an. Endpoints und Browser-Schlüssel werden gespeichert, aber weder angezeigt noch
geloggt. Benachrichtigungen enthalten keine PINs, Belege oder Secrets.

Konfiguration:

```dotenv
WEB_PUSH_ENABLED=1
WEB_PUSH_VAPID_PUBLIC_KEY=
WEB_PUSH_VAPID_PRIVATE_KEY=
WEB_PUSH_VAPID_SUBJECT=mailto:admin@example.org
WEB_PUSH_WORKER_INTERVAL_SECONDS=60
```

Bei leerem Schlüsselpaar erzeugt der App-Container einmalig VAPID-Schlüssel in
`PERSISTENCE_DIR/secrets/webpush/`. Der Push-Worker liest dieselben Dateien schreibgeschützt. Vorhandene explizite
Umgebungswerte haben Vorrang; ist nur ein Wert gesetzt oder nur eine Schlüsseldatei vorhanden, bricht der Start ab,
statt unbemerkt neue Subscriptions ungültig zu machen.

Außerhalb von `localhost` setzen PWA und Push einen vertrauenswürdigen HTTPS-Origin voraus. Der Compose-Service
`push-worker` führt `python manage.py run_push_worker --loop` aus. Temporäre Versandfehler werden höchstens fünfmal
wiederholt; nicht mehr vorhandene Browser-Subscriptions werden bei HTTP 404/410 gelöscht. Abgeschlossene
Outbox-Metadaten werden nach 30 Tagen entfernt.
