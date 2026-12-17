# Einwilligungen und Kiosk

**Geprüft:** 17.12.2026 gegen [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und Testassertionen gelesen; Tests für diesen Dokumentationspilot nicht ausgeführt.

| Zustand / Rolle | Sichtbar oder nutzbar |
| --- | --- |
| Teilnehmende, Pflichtanforderung offen, privater oder zentraler Kiosk | Anmeldung und eigene Einwilligungs-/Regelseite bleiben erreichbar, veröffentlichte Regel-PDFs und das eigene Profil ebenso. Normale Kiosk-Seiten wie die Buchungsstartseite leiten auf die Einwilligungsseite um; gesperrte Schreibaktionen ergeben 403. Die eigene PIN-Änderung ist für den sonst gesperrten Home-POST ausdrücklich ausgenommen. Eine zurückgegebene oder noch nicht genehmigte Einreichung hebt die Sperre nicht auf. Die Fachlogik gilt nur bei aktivierter Funktion und einer offenen erforderlichen Anforderung. |
| Gäste bzw. Teilnehmende, aktiver Wartungsmodus | Im privaten und zentralen Kiosk ersetzt der Wartungshinweis die Anmeldung. Auch bestehende Sitzungen, Einwilligungsansicht, deren Einstellungen und Regel-PDF bleiben gesperrt: 503, Hinweis mit `no-store`, auch schreibende Einwilligungsaktionen sind blockiert. Die angezeigte Endzeit entsperrt nicht automatisch. Nach manuellem Ende gilt eine weiterhin offene Pflichtanforderung wieder. |
| Berechtigte Verwaltung | Die Verwaltung zum Ändern der Kiosk-Einstellungen bleibt erreichbar. Ein allgemeiner Bearbeiter kann den Wartungsmodus nicht aktivieren. Verwaltung nicht mit Sichtrechten eines Teilnehmenden gleichsetzen. |

**Wo prüfen:** In [KioskAccessMiddleware.process_view](../../src/billing/kiosk_access.py) steht die Reihenfolge: Wartung vor Einwilligungssperre. [restricted_kiosk_response](../../src/billing/consent_access_gate.py) und `CONSENT_ACCESS_ROUTES` definieren die Ausnahmen und den Umgang mit gesperrten Lese-/Schreibzugriffen. [maintenance_response](../../src/billing/kiosk_maintenance.py) rendert den Wartungshinweis.

**Regression:** [test_maintenance_overrides_pending_consent_in_both_kiosk_modes](../../tests/test_kiosk_maintenance.py) deckt beide Kiosk-Modi, Vorrang, Einwilligungsseite/-PDF und Rückkehr zur vorherigen Sperre gemeinsam ab. [test_consent_access_gates.py](../../tests/test_consent_access_gates.py) deckt Umleitung, blockierte Buchung und Ausnahmen ab. [consent_locked_navigation.spec.js](../../tests/e2e/consent_locked_navigation.spec.js) prüft den Weg zur veröffentlichten Regel und PDF in beiden Modi auf schmalen und breiten Ansichten.
