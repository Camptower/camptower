# Erscheinungsbild der Installation

Betreiber können unter Einstellungen → Betreiberbereich den öffentlichen
Namen und das Logo mit Vorschau ändern oder zurücksetzen. Verwaltung und
beide Kioske übernehmen das Erscheinungsbild auch für Favicon, Apple-Touch-Icon
und PWA-Manifest.

- Geändert wurden Betreiberformular, Kopfzeilen, Anmeldeseiten, PWA- und
  Icon-Ansichten. Migration 0119 ergänzt die Tabelle für die Installation.
- Tests in `tests/test_branding.py`, `tests/test_pwa.py` und
  `tests/e2e/branding.spec.js` prüfen Zugriffsrechte, Bildverarbeitung,
  Rücksetzen und die drei Oberflächen.
- Bereits installierte Symbole können eine Neuinstallation erfordern.
  Zuerst in der bisherigen App alle offenen Anfragen abgleichen.
  Die Aktualisierung auf physischen iOS-Geräten bleibt ungeprüft.
