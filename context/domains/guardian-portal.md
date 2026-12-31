# Elternportal und Einreichungsprüfung

Die [lokale Prüfung von Paket 4](../../docs/design/stitch-review/unterlagen-vertretung/pruefung.md) bezieht sich auf [Main nach #851](https://github.com/Camptower/camptower/commit/27375f69f01fdc1ab7222a7957f5d1c4055434ed) und die darauf aufbauende Änderung.

## Zuordnung, Prüfung und Einladung

- Die Leitung wählt in der [Kontaktverwaltung](../../src/billing/consent_guardians.py) eine Person des aktuellen Lagers. Die Namenssuche und die Liste ohne Skript übermitteln dieselbe gebundene Auswahl. Typ, Familienzuordnung und gegebenenfalls Status oder laufender Zusatz trennen Namensgleiche. Eine geänderte Suche hebt die Auswahl auf.
- Die Zuordnung beginnt ungeprüft. Der Kontakt kann zunächst ohne E-Mail-Adresse erfasst werden. Ein zweiter Kontakt ohne Adresse am selben Profil führt zur Korrektur. Eine bereits zugeordnete Adresse überschreibt keine Namen oder Prüfungen. [Auswahl und Verifikation](../../tests/test_consent_guardians.py)
- Erst die gesonderte Prüfung mit Prüfgrundlage bestätigt die Vertretungsberechtigung. E-Mail-Erreichbarkeit, Familie und Buchungsrechte belegen sie nicht. Eine [Einladung](../../src/billing/consent_guardian_delivery.py) erfordert eine eigene Aktion und die fachlichen Freigaben einschließlich aktueller Fassung und Sperrfrist. [Zustellung](../../tests/test_consent_guardian_delivery.py)

## Einmalzugang und Portal

- [Link und Einmalcode](../../src/billing/consent_guardian_portal.py) sind vom App-Konto getrennt. Vor dem Vormerken der Linkbestätigung prüft der Server die Gültigkeit. Erst die Bestätigung verbraucht den Link. Die Codeeingabe akzeptiert acht Ziffern einschließlich führender Null. Eine Ablehnung verrät keine Person. [Einlösung und Ablauf](../../tests/test_consent_guardian_portal.py)
- Portal, PDF und Einreichung bleiben an Kontakt, Profil und Fassung gebunden. Andere Kontakte sehen den Prüfstatus ohne fremde Antworten, Anhang oder Rückgabegrund. Bei einer Korrektur werden Berechtigung und letzter Stand vor der erneuten Anzeige und vor dem Speichern geprüft. Ein Konflikt führt zum aktuellen Stand. Eine Datei muss neu gewählt werden. [Sichtbarkeit, Nachweise und Korrekturen](../../tests/test_consent_guardian_submissions.py)
- Die Einreichung geht zur [gesonderten Prüfung der Leitung](../../src/billing/consent_admin.py). Ein Widerruf erfordert eine bewusste Bestätigung des angezeigten Umfangs. Ein Einzelwiderruf beendet den betroffenen Zugang einschließlich seiner Portalsitzung. Die gesamte Zuordnung umfasst alle zugehörigen Zugänge. Veränderte oder abgelaufene Bestätigungen erfordern eine neue Entscheidung. Historische Nachweise bleiben erhalten.
- Bei Kontaktwechsel oder einer neuen veröffentlichten Pflichtversion die Rechte und den aktuellen Nachweis erneut prüfen. Eine neu berechtigte Person darf erneut einreichen. [Zugangsregeln](../../tests/test_consent_guardian_access.py) und [Wirkung auf den Kiosk](consent-kiosk.md)
