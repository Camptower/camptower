## SMTP-Zugang an Verbindungsdaten binden

### Zusammenfassung

- Ein gespeichertes SMTP-Passwort kann nur noch bei unverändertem Host, Port, Benutzernamen und Transportmodus beibehalten werden.
- Ein neu eingegebenes Passwort erlaubt weiterhin Verbindungsänderungen; reine Absender- und Zeitlimitänderungen behalten den gespeicherten Zugang bei.

### Geänderte Dateien

- `src/billing/email_forms.py`
- `tests/test_email_delivery.py`
- `context/domains/communication.md`
- `changelog/security-smtp-credential-binding.md`

### Tests

- Regressionen decken alle gebundenen Verbindungsfelder, deaktivierte Konfigurationen, unveränderte Verbindungen und Ersatzpasswörter ab.

### Offene Punkte

- Keine.
