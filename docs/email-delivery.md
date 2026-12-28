# E-Mail-Versand

Admins wählen unter **Einstellungen → E-Mail** (`/settings/email/`) den Versanddienst. Die
Migration belässt bestehende Installationen bei SMTP. Für den Wechsel sind gültige
Verbindungsdaten und eine Absenderadresse nötig, auch bei deaktiviertem Versand.
Absendername, Absenderadresse und optionale Antwortadresse gelten für beide Dienste.

## Konfiguration

- **SMTP** bleibt die Vorauswahl. Host, Port, Benutzername, Passwort, STARTTLS oder SSL/TLS und
  Zeitlimit bleiben beim Wechsel zu Cloudflare erhalten. Nach Änderungen an Host, Port,
  Benutzernamen oder Transportmodus das SMTP-Passwort neu eingeben.
- **Cloudflare Email Sending API** benötigt eine zum Versand eingerichtete Absenderdomain,
  die 32-stellige hexadezimale Account ID und ein auf das Konto beschränktes Token mit
  Senderecht. Beim Kontowechsel das Token neu eingeben. Die App verwendet ausschließlich
  [Cloudflares HTTPS-Endpunkt](https://developers.cloudflare.com/email-service/api/send-emails/rest-api/)
  mit Zertifikatsprüfung, ohne Weiterleitungen, mit acht Sekunden Zeitlimit pro Netzwerkoperation.
  Im [Workers-Free-Tarif](https://developers.cloudflare.com/email-service/platform/pricing/) sind nur
  im Konto [separat verifizierte Zieladressen](https://developers.cloudflare.com/email-service/configuration/destination-addresses/)
  erlaubt. Eine Mitgliedschaft in Cloudflare Access genügt dafür nicht.

Beide Zugangsdaten werden in der Datenbank verschlüsselt gespeichert und im Formular nie
zurückgegeben. Für die Providerwahl sind keine zusätzlichen Umgebungsvariablen erforderlich.
Bei einer Rotation von `DJANGO_SECRET_KEY` den bisherigen Schlüssel vorübergehend als
`DJANGO_SECRET_KEY_FALLBACKS` behalten. Erst `python manage.py reencrypt_email_credentials --dry-run`,
dann `python manage.py reencrypt_email_credentials` ausführen und das Ergebnis vor dem Entfernen
des alten Schlüssels prüfen. Der Befehl berücksichtigt auch den inaktiven Dienst. Datenbank-Backups
und Schlüssel getrennt schützen.

**Speichern und Test-E-Mail senden** speichert die gültige Auswahl und sendet direkt im Webprozess.
Ein fehlgeschlagener Test macht das Speichern nicht rückgängig. Das Testprotokoll enthält Zeitpunkt,
Admin, Ergebnis und ggf. Fehlercode. Bei SMTP bleibt die bisherige Zieladresse im Audit erhalten.
Die API protokolliert weder Zieladresse noch Antworttext. Ein erfolgreicher API-Test bestätigt die
Annahme der Nachricht. Den endgültigen Zustellstatus zeigt das Cloudflare-Aktivitätsprotokoll.

## Staging

Vor Aktivierung eines externen Versands auf allen beteiligten Web- und Worker-Prozessen
`CAMPTOWER_EMAIL_STAGING=1` setzen. Ohne `CAMPTOWER_EMAIL_ALLOWLIST` blockiert dieser Modus jede
Zustellung. Die optionale Liste enthält ausschließlich ausdrücklich freigegebene, zuvor verifizierte
eigene Adressen, durch Kommas getrennt. Auch eine explizit leere Liste sperrt den Versand.
Die App prüft die normalisierte Zieladresse vor jedem Versand über beide Dienste, einschließlich
Verbindungstest, Einwilligungen und Outbox. Sie ersetzt keine Adresse durch eine andere.
Die Liste selbst überprüft weder Eigentum noch den Verifizierungsstatus beim Provider.
Keine synthetischen Teilnehmeradressen eintragen. Lokale Testinstanzen verwenden weiterhin das
Speicher-Backend von Django.

## Informationsmails

Leitung und Bearbeitung öffnen im Lager **Kommunikation → Information versenden**.
Die Essensverwaltung erreicht dasselbe Formular über **Benachrichtigung senden** in der Essensübersicht.

1. **Nur E-Mail**, **Nur Push** oder **E-Mail & Push** wählen. Der zusätzliche Kiosk-Aushang gilt für das gesamte Lager, unabhängig von der Personenauswahl.
2. Betreff und Nachricht erfassen. Personen einzeln oder über **Alle Personen** auswählen. **Auswahl aufheben** lässt den Entwurf stehen.
3. **Versandvorschau anzeigen** und die Reichweite prüfen. Mehrere Personen mit derselben normalisierten Adresse erhalten zusammen eine E-Mail. Nur die Leitung sieht die Adressen. Jede E-Mail hat genau einen Empfänger, ohne CC oder BCC.
4. Push kann auch Personen ohne E-Mail-Adresse erreichen. Die Vorschau zählt geeignete Geräte der ausgewählten Personen und ihrer Begleitpersonen. Sie zeigt fehlende Geräte und gegebenenfalls den gekürzten Push-Text.
5. **Versand verbindlich bestätigen** merkt die geprüften Ziele in den Warteschlangen vor. Ein gewählter Aushang wird dabei veröffentlicht. Eine Vormerkung belegt noch keine Zustellung.

## Rechnungen

Die Leitung öffnet **Finanzen → Abrechnungsläufe & Kostenstellen**, wählt die Laufversion und dann
**Rechnungen versenden**. Rechnungen ohne gültige Adresse sind von der Auswahl ausgeschlossen.
Die Vorschau zeigt für jede Rechnung Adresse, Name, PDF-Dateiname und bisherigen Versandstatus.
Auch bei gemeinsamer Adresse wird pro Rechnung eine eigene E-Mail vorgemerkt. Die Bestätigung
friert den Anhang aus dem gespeicherten Abrechnungsstand ein. Eine vorgemerkte Rechnung sperrt
die gesamte Auswahl. Bereits versendete Rechnungen benötigen eine zusätzliche Bestätigung.

## Vorschau ändern oder verwerfen

Beide Formulare starten ohne ausgewählte Empfänger. Enter im Betreff öffnet höchstens die
Vorschau. **Zurück zur Auswahl** übernimmt den Entwurf und verwirft die Freigabe. Eine neue
Vorschau ersetzt die bisherige für dasselbe Formular in dieser Sitzung. Eine Bestätigung
gilt einmalig und höchstens eine Stunde. Nach Änderungen an Inhalt, Kanal, Aushang oder
Zuordnung die Auswahl erneut prüfen. Das gilt auch bei ausgeschaltetem JavaScript.

## Zustellung und Fehler

Bei E-Mail-Versand erzeugt die Bestätigung einen `EmailBatch` mit empfängerbezogenen `EmailDelivery`-Einträgen. Diese Aufträge sowie
Kontowiederherstellung und Änderungen der Anmelde-E-Mail erfordern einen laufenden
`email-worker`. Ein erfolgreicher Verbindungstest gibt keine Auskunft über den Worker.
Bei einem reinen Webdienst ohne Worker bleiben Aufträge in der Outbox.

```bash
python manage.py run_email_worker --loop
```

Temporäre SMTP-Fehler werden mit begrenztem Backoff erneut versucht. Permanente Fehler bleiben im Versandauftrag
sichtbar und können nur durch eine Admin-Aktion erneut eingeplant werden. Logs enthalten Zustellungs-IDs,
Versuchszähler und sichere Fehlercodes, aber keine Adressen, Nachrichten, Rechnungsdaten oder SMTP-Zugangsdaten.

SMTP kann nicht garantieren, dass eine vom Server angenommene Nachricht nach einem unmittelbar folgenden
Prozessabbruch nie doppelt zugestellt wird. Die Outbox verhindert doppelte Aufträge und parallele Verarbeitung,
kann diese Transportgrenze aber nicht vollständig aufheben.


Cloudflare erhält pro Anfrage genau eine Nachricht für eine Zieladresse. Nur HTTP 200 mit
`success: true`, ohne Fehler und einer eindeutigen Zuordnung zu `delivered` oder `queued`
gilt als angenommen. `permanent_bounces` und `suppressed_recipients` sind endgültige Ablehnungen.
HTTP 409 und 429 sowie der dokumentierte temporäre Authentifizierungsfehler 503/10100 führen zu
begrenzten Wiederholungen. Andere 4xx-Fehler erfordern eine Korrektur. Bei unklarem Ausgang nach dem
POST, etwa nach einem Verbindungsabbruch, stoppt die Outbox automatische Wiederholungen für
diese Nachricht, auch nach einem Wechsel zu SMTP. Vor einem manuellen Neuversand zuerst den
Status bei Cloudflare prüfen.
