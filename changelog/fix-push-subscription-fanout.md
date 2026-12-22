# Push-Geräte und Benachrichtigungs-Fanout begrenzen

## Zusammenfassung

- Begrenzt registrierte Push-Geräte auf fünf pro Verwaltungs-, Teilnehmer- oder Begleitpersonen-Identität.
- Begrenzt Teilnehmer- und Familiengeräte gemeinsam auf zehn, auch bei mehreren Begleitpersonen.
- Bereits registrierte Geräte können weiterhin aktualisiert oder nach einer Deaktivierung erneut aktiviert werden.
- Begrenzt normale und manuelle Teilnehmer-Benachrichtigungen zusätzlich auf zehn Zustellungen je Hauptteilnehmer.
- Begrenzt Kontowiederherstellungs-Benachrichtigungen auf fünf Zustellungen je Eigentümer.

## Geänderte Dateien

- Push-Registrierung und Outbox-Erzeugung
- Pytest-Regressionen für das Gerätelimit und alle Fanout-Pfade
- Kommunikations-Kontextkarte
