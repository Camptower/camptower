# `src/billing`

CampTower bündelt hier Lagerverwaltung, Kiosk und Abrechnung. Die [Architekturübersicht](../../docs/architecture.html) beschreibt die Datenflüsse.

- `models.py`: Datenmodell fuer Lager, Nutzerprofile, Teilnehmer, Preisregeln, Kosten, Zahlungen, Auslagen, Mahlzeiten, widerrufbare Lagerzugaenge, Kiosk-PINs, Dienstplaene und Abrechnungen.
- `services.py`: Rechenlogik fuer Teilnehmer- und Lagerabrechnungen, Foerderung, automatische Lagerpauschalen-Auswahl, Kiosk-Zusammenfassung und Buchungs-Audit-Snapshots.
- `forms.py`: Django-Formulare mit deutschen Labels fuer Weboberflaeche, Nutzerverwaltung, Preisverwaltung, Mahlzeiten, Dienstvorlagen, Dienste, Kiosk, Login und Ersteinrichtung.
- `email_credentials.py`: authentifizierte Verschluesselung des im Webinterface gepflegten SMTP-Passworts.
- `email_forms.py`, `email_views.py`: Admin-Konfiguration, manuelle Empfaengerauswahl, Vorschau und Versandstatus.
- `email_delivery.py`: manuelle E-Mail-Outbox, Snapshot-PDF-Anhaenge und begrenzte SMTP-Retries.
- `views.py`: Servergerenderte Views fuer Setup, Nutzerverwaltung, Lager, Preisverwaltung, Mahlzeiten, Dienstplanung, Kiosk, Teilnehmer, Imports und Exports.
- `kiosk_access.py`, `kiosk_access_views.py`: serverseitige Lager-PIN-Grenze, signiertes Geraete-Cookie, Session-Bereinigung sowie Admin-Konfiguration und zentraler Widerruf.
- `kiosk_security.py`: datensparsame Client-Schluessel sowie persistente Drosselung von Lagerzugang und Kiosk-Selbstregistrierung.
- `urls.py`: URL-Routing der Billing-App.
- `permissions.py`: Rollenpruefung fuer `Admin` und `Bearbeiter` sowie die separate Verpflegungsrolle `Huebers`.
- `roles.py`: Gemeinsame Rollenanlage fuer Websetup und Management-Command.
- `importers.py`: CSV-/XLSX-Importvorschau, Inhaltsvalidierung fuer XLSX-Dateien und Teilnehmer-Upsert.
- `exporters.py`: Lagerabrechnung als CSV, Getraenke-CSV, Excel-Arbeitsmappe und Teilnehmer-PDF.
- `auth.py`: Login per E-Mail-Adresse oder Benutzername.
- `signals.py` registriert unter anderem die PIN-Anlage, den Wechsel des aktiven Lagers und die Belegbereinigung nach dem Commit. `BillingConfig.ready()` lädt die Empfänger.
- `secret_settings.py` liest den aktuellen Django-Schlüssel und die geordneten Ersatzschlüssel für Mail-Zugangsdaten, Importvorschauen und Belege. Die drei Formate bleiben getrennt.
- `templatetags/billing_format.py`: Template-Filter fuer Geldformatierung und rollenabhaengige Anzeige.
- `admin.py`: Django-Admin-Registrierungen.
- `management/commands/bootstrap_roles.py`: CLI-Command zum Anlegen/Aktualisieren der Rollen.
- `management/commands/run_email_worker.py`: verarbeitet ausschliesslich manuell bestaetigte E-Mail-Auftraege.
- `management/commands/run_consent_publication_notice_worker.py` verarbeitet in begrenzten Schritten Versandaufträge für neutrale Hinweise bei neuen Erklärungsfassungen. Das Compose-Profil `consent-notices` aktiviert den separaten Worker.
- `management/commands/send_consent_reminders.py`: operator-triggered, one-camp neutral reminders for currently missing required guardian declarations; invoke with `--camp-id <id>`. Batches are limited to 500 invitations; continue with `--after-invite-id <uuid>` when the command prints a cursor. No scheduler is configured.

Wichtige Modelle:

- `Camp`, `Participant`, `PriceRule`, `Charge`, `Payment` und `Expense` bilden Lager, Personen, Preise, Kosten, Zahlungen und Auslagen ab.
- `UserProfile` ergänzt Nutzerkonten um bearbeitbare Anwendungsdaten wie Telefonnummern.
- `ParticipantPin` und `ParticipantFamilyMemberPin` speichern gehashte persönliche Kiosk-PINs, Fehlversuche und zeitlich begrenzte Sperren. PIN-Hash-Modelle werden nicht im generischen Django-Admin angeboten.
- `CampKioskAccess` speichert nur den Hash des gemeinsamen Lager-PINs und eine rotierbare Generation, mit der alle ausgestellten Geraete-Cookies gleichzeitig widerrufen werden.
- `CampKioskAccessAttempt` und `CampKioskRegistrationAttempt` begrenzen PIN-Fehlversuche beziehungsweise Selbstregistrierungen persistent pro Lagerzugang und gehashtem Client-Schluessel.
- `MealSignup` unterscheidet pro Datum und Mahlzeit die Anmeldung der teilnehmenden Person von denen ihrer Familienmitglieder.
- `DrinkEntry` ist ein historisches Getraenke-Modell; aktuelle Kiosk-Getraenkebuchungen werden als `Charge` mit Art `DRINK` gespeichert.
- `BookingAuditLog` und `PaymentAuditLog` dokumentieren Änderungen an Buchungen und Zahlungen. `CreditPayout` hält ausgezahltes Guthaben fest.
- `Shift`, `DailyShiftTemplate`, `DailyShiftException` und `ShiftAssignment` bilden Dienste, tägliche Vorlagen, Tagesausnahmen, Besetzungen und Tauschangebote ab. Vorlagen und einzelne Dienste besitzen Beschreibungstexte für die Aufgabeninformation; die Generierung kopiert Vorlagentexte nur in neue Dienste und bewahrt individuelle Änderungen.
- `SettlementRun` versioniert unveränderliche Lagerabrechnungen; `Settlement` speichert darin den jeweiligen Teilnehmer-Snapshot mit Positionen und Summen.
- `EmailConfiguration`, `EmailTestLog`, `EmailBatch` und `EmailDelivery` speichern verschluesselte SMTP-Einstellungen,
  sichere Verbindungstests sowie die nachvollziehbare manuelle Versand-Outbox.

## Essenskalender

Die responsive Abendessen-Tagessteuerung trennt Status und manuelle Sperrung von den Detailtabellen. Die interne `meal_booking_cutoff_time` wird nur als unverbindliche Richtzeit für Erinnerungen verwendet. Für Abendessen entscheidet an heutigen und zukünftigen Lagertagen ausschließlich `MealBookingOverride`; Frühstück ist dort immer buch- und stornierbar. Vergangene Tage bleiben unveränderlich.
