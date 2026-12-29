# Buchungs- und Zahlungsprotokolle ohne Bearbeiterkonto

- Fehlende oder entfernte Bearbeiterkonten führen nicht mehr zu HTTP 500 in den Protokollen. Der Eintrag bleibt lesbar und die Bearbeiterzelle zeigt neutral „System“.
- Die Zuordnung zu vorhandenen Konten, historischen Fachdaten und Wiederherstellungsaktionen bleibt unverändert. Berechtigungen und Sichtbarkeit fremder Lagereinträge werden nicht erweitert.
- Betroffene Vorlage: `src/templates/billing/participant_detail.html`.
- Regressionstests in `tests/test_participant_sections.py` prüfen gelöschte Buchungen, gelöschte und geänderte Zahlungen mit fehlenden, entfernten und vorhandenen Bearbeiterkonten, einschließlich E-Mail-/Benutzernamen-Fallback und Zugriffsgrenzen.
