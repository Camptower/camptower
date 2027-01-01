# Navigation und gemeinsame Bedienelemente

## Zusammenfassung

- „Weitere Aktionen“ bleibt in der Personenansicht auch bei schmalem Bildschirm erreichbar. Escape schließt die aktive Menüebene. Linkschaltflächen bleiben beim Drücken lesbar und der Sprunglink erscheint bei Tastaturfokus.
- Die Lagerverwaltung nutzt bis zur breiten Seitenspalte ein gemeinsames Menü. „Kommunikation“ und „Darstellung“ behalten ihre festen Plätze. In der Verwaltung ergänzen einheitliche SVG-Symbole die Beschriftung, im persönlichen und zentralen Kiosk farbige Symbole bei Getränken, Essen und Aktivitäten.
- Beim Anlegen eines Lagers zeigen die Schalter ihren aktuellen Formularwert. Die Änderungen gelten erst mit dem Speichern. Die Seitenränder und die Anzahl der Registrierungsanfragen bleiben beim Wechsel zwischen Aufgaben zugeordnet.
- Die Tabtitel verwenden die eingerichtete Marke. Die technische Verwaltung erklärt Filter, Rechteauswahl und Löschprüfung auf Deutsch.

## Geänderte Dateien

- Vorlagen in `src/templates/` sowie Styles und Skripte in `src/static/billing/`. Projektübersetzungen in `src/locale/` und deren Einbindung in `src/config/settings.py`. Cachebasis in `src/billing/pwa_views.py`.
- Gezielte Prüfungen in `tests/` und `tests/e2e/`, [Testkarte](../tests/TEST_MAP.md), [Navigationsregeln](../context/domains/admin-navigation.md) und [Bildvergleich zum UI-Audit](../docs/design/stitch-review/navigation-bedienelemente/README.md).

## Tests

Die [Prüfwege](../docs/design/stitch-review/navigation-bedienelemente/pruefung.md) dokumentieren die betroffenen Django- und Browserfälle, den Vergleich mit Main und die Übernahme eines verschlüsselten Offline-Auftrags. Die vollständige Suite läuft in GitHub CI.

## Offene Punkte

Keine Datenmigration. Die Cachebasis steigt von 100 auf 101. Vor der Übernahme mit Main abgleichen. Die Prüfung der installierten iPhone-PWA, von VoiceOver und TalkBack steht aus.
