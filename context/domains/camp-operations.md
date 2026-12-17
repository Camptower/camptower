# Lageralltag

**Geprüft:** 17.12.2026 gegen [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und vorhandene Testassertionen gelesen; keine Tests ausgeführt.

- **Verpflegung:** [Essensübersicht](../../src/billing/views.py#L4383-L4416) und [Bestellstatus und Freigabe](../../src/billing/views.py#L4435-L4530). Frühstück und Abendessen getrennt prüfen. Richtzeit, manuelle Sperre und versandte Bestellung sind unterschiedliche Zustände. [Regression für versandte Bestellungen](../../tests/test_meal_overview.py#L288).
- **Buchung:** [Kiosk-Schnellbuchung](../../src/billing/views.py#L4702) und [Essensbuchung](../../src/billing/views.py#L5130). Buchende Person, Buchungsziel und zahlendes Konto getrennt betrachten. Bei einer Mehrfach-Essensbuchung mit gesperrtem Datum darf keine Teilbuchung entstehen. [Buchungsidentität](../../tests/test_kiosk.py#L2251), [Mehrfachbuchung](../../tests/test_kiosk.py#L2825).
- **Anwesenheit:** [Übersicht](../../src/billing/attendance_views.py#L19), [Check-in](../../src/billing/views.py#L3540-L3590) und [Anwesenheitsregeln](../../src/billing/attendance.py#L38-L130). Ein ausdrücklich erfasstes Ergebnis von null Nächten ist gültig; nicht auf alte Nachtzahlen zurückfallen. [Regression](../../tests/test_daily_attendance.py#L84).
- **Dienste und Tausch:** [Verwaltungs- und Vorlagenrouten](../../src/billing/urls.py#L314-L335) und [Kiosk-Ablauf](../../src/billing/views.py#L5716-L5760). Lager, konkrete Person und Kapazität prüfen; [Tauschangebot und Widerruf](../../src/billing/views.py#L5824-L5892) bleiben getrennte Aktionen. [Atomare Mehrfachbelegung](../../tests/test_kiosk_shifts.py#L646), [Tauschübernahme](../../tests/test_kiosk_shifts.py#L839).

Sperren, die vor diesen Abläufen gelten: [Einwilligungen und Kiosk](consent-kiosk.md).
