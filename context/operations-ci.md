# Betrieb und CI

**Geprüft:** 17.12.2026 gegen [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und vorhandene Testassertionen gelesen; keine Tests ausgeführt.

- **Betriebsaufgabe:** [Betrieb und Admin-Abläufe](../docs/operations.html) ist der Einstieg für Start, Konfiguration, Backup und Wiederherstellung. Prüfe bei Änderungen die betroffenen Befehle und die im jeweiligen Checkout geltende [AGENTS.md](../AGENTS.md). Keine Produktionszugänge oder realen Daten für lokale Tests verwenden.
- **Welche Tests?** Die [Test-Landkarte](../tests/TEST_MAP.md) ordnet Fachbereiche den Testdateien zu. Bei einer Fachänderung zuerst die betroffenen Rollen und Fehlerfälle testen, bei UI-Änderungen den konkreten Browserpfad. Historische Bestandszahlen in der Landkarte nicht als heutiges CI-Ergebnis ausgeben.
- **Welche CI-Stufe?** [.github/workflows/ci.yml](../.github/workflows/ci.yml) ist die Quelle für Ausführung und Bedingungen. Python läuft parallel, Migrationstests separat. Bei PRs ist Chromium die volle UI-Basis, Firefox und WebKit prüfen markierte `@cross-browser`-Fälle. Prüfe bei einer Diagnose PR oder Branch, Ereignis, Revision und den konkreten Schritt; ein erfolgreicher Teillauf ist kein Nachweis der Gesamtprüfung.
