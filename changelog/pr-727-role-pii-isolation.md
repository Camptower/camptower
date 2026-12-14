# Rollen-PII-Isolation für Arbeitsmappe, Registrierungsprüfung und Informationsversand

## Zusammenfassung

- `camp_workbook_response` und `export_workbook` blenden die Spalten und Werte für `E-Mail` und `Telefon` im Tabellenblatt `Teilnehmer` für `Bearbeiter` (`include_contact_pii=False`) aus und behalten sie ausschließlich für `Admin`-Rollen (`is_admin`).
- `camp_detail` übergibt `can_view_profile_pii` (`is_admin(request.user)`), sodass offene Registrierungsanfragen (`PENDING_APPROVAL`) bei `Bearbeiter`-Zugriff zwar den Namen und die Freigabeaktion zeigen, aber keine E-Mail-Adressen oder Telefonnummern rendern.
- `InformationEmailForm` und `information_email_compose` erhalten den `@meal_manager_required`-Zugriff für `Bearbeiter` und `Huebers`, blenden aber rohe E-Mail-Adressen sowohl in den Empfänger-Checkboxen (`(E-Mail hinterlegt)`) als auch in der Versandvorschau (`Empfängerstatus`: `E-Mail-Adresse geschützt`) aus, während `confirm` weiterhin regulär `EmailDelivery`-Aufträge einreiht.

## Geaenderte Dateien

- `src/billing/exporters.py`
- `src/billing/views.py`
- `src/billing/email_forms.py`
- `src/billing/email_views.py`
- `src/templates/billing/camp_detail.html`
- `src/templates/billing/information_email_compose.html`
- `tests/test_exporters.py`
- `tests/test_view_permissions.py`
- `tests/test_email_delivery.py`
- `tests/test_notifications.py`
- `changelog/pr-727-role-pii-isolation.md`

## Tests

- `tests/test_exporters.py`: Rollenbasierte Arbeitsmappen-Tests für `SuperUser`, `Admin`-Gruppe und `Bearbeiter` sowie direkte Prüfung von `include_contact_pii`.
- `tests/test_view_permissions.py`: Regressions-Tests für `export-workbook`, `camp-detail` (`PENDING_APPROVAL`) und `information-email-compose` über `Admin`, `Bearbeiter` und `Huebers`.
- `tests/test_email_delivery.py`: Unit-Test für `InformationEmailForm`-Standardverhalten sowie End-to-End-Vorschau, Bestätigung und Zustellung für `Bearbeiter` und `Huebers` ohne E-Mail-Leak im HTML.
- `tests/test_notifications.py`: Aktualisierte Rollenprüfung für `Bearbeiter` ohne Klartext-E-Mail-Adresse sowie Admin-Gegenprobe im Informationsversand.
