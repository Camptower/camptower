# Optionaler Versand über die Cloudflare Email Sending API

- Unter **Einstellungen → E-Mail** können Admins zwischen SMTP und der Cloudflare-API wählen. Bestehende Installationen bleiben bei SMTP.
- Modell und Migration 0109 ergänzen die Auswahl und das verschlüsselte API-Token. Formular, Verbindungstest, Outbox und Einwilligungsnachrichten verwenden denselben Versanddienst. Eine optionale Freigabeliste begrenzt den Versand in Staging.
- Cloudflare erhält internationale Domains in Empfänger-, Absender- und Antwortadressen als ASCII per IDNA. Die Prüfung der Freigabeliste und der API-Antwort verwendet dieselbe Domainschreibweise.
- Tests prüfen den Wechsel, bestehende SMTP-Daten, Schlüsselrotation, API-Fehler, Recovery-Links, PDF-Anhänge und die Bedienung in drei Browsern mit synthetischen Daten.
- Der Testversand läuft direkt. Für die Outbox ist weiterhin ein Worker erforderlich. Eine echte Zustellung wurde nicht geprüft.
- Migration 0113 verbindet den E-Mail-Zweig mit dem aktuellen Main-Stand. Sie bewahrt bereits angewandte Migrationen und vorhandene SMTP- beziehungsweise Cloudflare-Konfigurationen.
