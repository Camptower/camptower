# Staging einmalig mit synthetischen Lagerdaten befüllen

Der neue Befehl `seed_staging_demo` legt nach der Ersteinrichtung drei Lager
mit Beispielen für Familien, Kiosk, Verpflegung, Zahlungen und Einwilligungen
an. Die Rollenkonten bleiben deaktiviert. Bestehende Lager blockieren die
Erstanlage, Wiederholungen erhalten manuelle Änderungen.

- Geändert wurden der separate Django-Befehl, die Betriebsanleitung, die
  Kontext- und Testübersicht und der PostgreSQL-Job in der CI.
- `tests/test_seed_staging_demo.py` prüft Freigabe, Datenbankbindung,
  Rollen, Konflikte, Rollback, Wiederholung und ausbleibende Zustellung.
- Die manuelle Ausführung in Staging bleibt ein eigener Betriebsschritt.
