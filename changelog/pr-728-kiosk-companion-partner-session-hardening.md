# Härtung von Kiosk-Begleitpersonen, Partner-Feature-Gate, Session-Fixation und Debug-Endpunkt

## Zusammenfassung

- Begleitpersonen (`ParticipantFamilyMember.Role.COMPANION`) dürfen in Kiosk-Sessions weder den Anmeldezeitraum des Hauptkontos (`update_attendance_dates`) ändern noch eigene, Partner- oder Archiv-Abrechnungs-PDFs abrufen oder Abrechnungs-/Beleg-Download-Links im Kiosk sehen.
- Der Beleg-Download (`expense-receipt`) sowie Stornierungen (`quick_cancel`) und die Liste der letzten Schnellbuchungen (`recent_quick_charges`) sind für Begleitpersonen strikt auf eigene Schnellbuchungen beschränkt; Buchungen des Hauptkontos, von Kindern, anderen Begleitpersonen oder verknüpften Partnern sind ausgeschlossen.
- Die Partner-Helfer (`_accepted_booking_links`, `_accepted_booking_link_between`) erzwingen nun das Lager-Feature-Gate `partners`, sodass bei deaktiviertem Feature bestehende Verknüpfungen weder Partner-PDFs, Partner-Abrechnungen noch stornierbare Partnerbuchungen freigeben.
- `kiosk_login` rotiert bei erfolgreicher Anmeldung die Session-ID via `request.session.cycle_key()`, um Session-Fixation für Hauptteilnehmer- und Begleitpersonen-Logins zu verhindern.
- `/api/debug/ip/` ist über `@superuser_required` ausschließlich aktiven Superusern vorbehalten.

## Geaenderte Dateien

- `src/billing/views.py`
- `src/templates/billing/kiosk_home.html`
- `tests/test_kiosk.py`
- `tests/test_kiosk_companion_session_hardening.py`
- `changelog/pr-728-kiosk-companion-partner-session-hardening.md`

## Tests

- `.venv/bin/python -m ruff check tests/test_kiosk_companion_session_hardening.py tests/test_kiosk.py`
- `.venv/bin/python -m ruff format --check tests/test_kiosk_companion_session_hardening.py tests/test_kiosk.py`
- `.venv/bin/python -m pytest tests/test_kiosk_companion_session_hardening.py`
- `.venv/bin/python -m pytest tests/test_kiosk.py -k test_companion_pin_change_revokes_participant_only_kiosk_routes`
