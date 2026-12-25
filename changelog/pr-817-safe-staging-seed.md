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

Optional ergänzt `extend_staging_demo` die drei ursprünglichen Lager auf
insgesamt 2.084 Buchungen, mit Teilzahlungen, Diensten, Auslagen und
Textentwürfen für Lagerregeln und Erklärungen. Das Winterlager erhält einen
Abrechnungslauf für 58 ausgeglichene Konten. Das Herbstlager enthält zehn
Registrierungen und sechs offene Anfragen. Der Befehl verlangt eine
separate Freigabe mit Host und Rolle. `tests/test_extend_staging_demo.py`
prüft Herkunft, Konflikte, unveränderte Bestandsdaten, Abrechnung, Storno,
Rollback und Wiederholung.
