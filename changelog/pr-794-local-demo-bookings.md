Die lokale Demo zeigt bei aktiven Teilnehmenden Buchungen für Getränke, Material und Verpflegung sowie unterschiedliche Anzahlungen. Wiederholte Starts behalten die Zuordnungen bei.

- `src/billing/management/commands/seed_local_test_db.py` ergänzt ausschließlich die lokalen Beispiele für `--realistic-demo`.
- `tests/test_seed_local_test_db.py` prüft die Buchungen, unveränderte fremde Einträge, den Jahreswechsel und den ausbleibenden E-Mail-Versand.
- Geprüft mit den fokussierten Tests für `realistic_demo` und `rolling_seed` sowie Ruff. Die vollständige Abnahme erfolgt in der CI.
