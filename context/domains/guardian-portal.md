# Elternportal und Einreichungsprüfung

**Geprüft:** 17.12.2026 gegen [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und vorhandene Testassertionen gelesen; keine Tests ausgeführt.

- **Kontakt und Einladung:** Die [Kontaktverwaltung](../../src/billing/consent_guardians.py#L56) ordnet Sorgeberechtigte einem Lager und Teilnehmenden zu. Der Zugang per [Einladungslink oder Einmalcode](../../src/billing/consent_guardian_portal.py#L75-L126) ist vom normalen App-Konto getrennt. Bestätigte E-Mail-Erreichbarkeit ist kein Nachweis der Vertretungsberechtigung.
- **Unterlagen und Prüfung:** [Portal](../../src/billing/consent_guardian_portal.py#L127), [PDF und Abgabe](../../src/billing/consent_guardian_portal.py#L351-L390) bleiben auf freigegebenen Kontakt und Nachweis beschränkt. Eingereicht ist nicht genehmigt; die Leitungsentscheidung folgt separat. Andere Kontakte dürfen Status sehen, aber nicht die fremden Antworten. [Zuordnung und Einreichungszustand](../../tests/test_consent_guardian_submissions.py#L87), [Sichtbarkeit je Kontakt](../../tests/test_consent_guardian_submissions.py#L482), [PDF-Abgabe](../../tests/test_consent_guardian_submissions.py#L758).
- **Widerruf und neue Versionen:** Bei einem Kontaktwechsel oder einer neuen veröffentlichten Pflichtversion die Gültigkeit für bestehende Zugänge erneut prüfen. Eine neu berechtigte Person darf erneut einreichen; historische Nachweise bleiben erhalten. [Widerruf und Ersatzkontakt](../../tests/test_consent_guardian_submissions.py#L652).

Für die Wirkung offener Nachweise auf Buchungen und Wartung: [Einwilligungen und Kiosk](consent-kiosk.md).

Beim Aufruf eines Einladungslinks prüft der Server dessen Gültigkeit vor dem Speichern der ausstehenden Bestätigung. Erst die Bestätigung verbraucht die Einladung. [Regressionstests](../../tests/test_consent_guardian_portal.py).
