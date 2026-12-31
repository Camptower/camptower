# Impressum und Datenschutz

**Geprüft:** 17.12.2026 gegen [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und vorhandene Testassertionen gelesen; keine Tests ausgeführt.

- **Bearbeiten:** Die [Rechtstext-Einstellungen](../../src/billing/legal_views.py#L30-L57) sind globalen Admins vorbehalten. Vorlage und Vorschau veröffentlichen nichts automatisch. [Rollen und Vorlagen](../../tests/test_legal_pages.py#L40), [Klartextausgabe](../../tests/test_legal_pages.py#L77).
- **Anzeigen:** [Öffentliche Rechtsseiten und Kiosk-Varianten](../../src/billing/legal_views.py#L58) teilen den Inhalt, aber nicht den Zugriffskontext. Kiosk-Rechtsseiten können den Lagerzugang fordern; nicht aus der Erreichbarkeit der öffentlichen Seite auf den Kiosk schließen. [Regression für beide Kiosk-Modi](../../tests/test_legal_pages.py#L123), [Zulässige Seiten und kein Update per GET](../../tests/test_legal_pages.py#L228).
- Die App-Funktion dokumentiert Berechtigungen und Darstellung, nicht die rechtliche Eignung der Texte. Für Menü und Footer siehe [Verwaltung und Navigation](admin-navigation.md).

Die [Beispiele](../../src/billing/legal_templates.py) nennen die Software CampTower. Eine Änderung der Beispiele oder des Instanznamens lässt veröffentlichte Texte unangetastet. [Regression mit historischem Impressum](../../tests/test_visible_branding.py).
