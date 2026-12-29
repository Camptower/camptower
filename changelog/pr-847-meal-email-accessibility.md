# Lesbare Mahlzeiten-E-Mails

- Der Informationsversand in `src/billing/email_delivery.py` ergänzt den unveränderten Klartext um eine deutsch ausgezeichnete HTML-Alternative mit Überschrift, Absätzen und mobiler Darstellung in `src/templates/billing/information_email.html`.
- `tests/test_email_delivery.py` prüft Vorschau, Bestätigung und MIME-Inhalt. `tests/e2e/information_email_layout.spec.js` prüft helle, dunkle und eingeschränkt formatierte Ansichten.
- [Darstellungsbelege](../docs/design/information-email/README.md) und [Versandkontext](../context/domains/communication.md) dokumentieren die Reichweite. Physische Mailclients wurden nicht geprüft. Die Formularfehler aus #523 bleiben separat offen.
