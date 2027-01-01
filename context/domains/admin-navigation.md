# Verwaltung und Navigation

**Geprüft:** 17.12.2026 gegen [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und vorhandene Testassertionen gelesen; keine Tests ausgeführt.

- **Zugriff am Server prüfen.** [`is_admin`, `is_editor`, `admin_required`](../../src/billing/permissions.py#L4-L32) trennen Admin-Rechte von Bearbeiter-Rechten. Ein nicht sichtbarer Menüeintrag ersetzt die serverseitige Prüfung nicht. [`test_settings_sidebar_does_not_replace_camp_or_leak_into_kiosk_public_or_editor_views`](../../tests/test_global_settings_navigation.py#L42-L71) prüft sowohl die Navigation als auch den direkten Aufruf einer Admin-Seite als Bearbeiter.
- **Routen und Lagerkontext prüfen.** Das [Basistemplate](../../src/templates/base.html#L77-L91) wählt die Lager-Seitenleiste bei vorhandenem Lager- oder Teilnehmerkontext. Die [Einstellungs-Navigation](../../src/billing/templatetags/settings_navigation.py#L7-L43) ordnet E-Mail, Rechtliches und Nutzer einschließlich Nutzer-Unterseiten den aktiven Bereichen zu. Für diese Einstellungsseiten verwendet das Basistemplate bei vorhandenem aktivem Lager die vollständige Lager-Seitenleiste, sonst das allgemeine Einstellungsmenü. Die Unterseiten markieren den übergeordneten Eintrag. [Tests für Nutzer-Unterseiten und aktives Lager](../../tests/test_global_settings_navigation.py#L9-L26), [Prüfung der kompletten Leiste](../../tests/test_global_settings_navigation.py#L94-L121).
- **Öffentlicher Bereich bleibt getrennt.** Öffentliche Rechtsseiten und zentrale Kiosk-Rechtsseiten zeigen kein Einstellungsmenü. Der Verwaltungslink für Rechtliches steht im Einstellungsbereich; Impressum und Datenschutz bleiben im Footer. [Regressionschecks](../../tests/test_global_settings_navigation.py#L58-L91).

Geht es um die Frage, wer den Wartungsmodus ändern darf, beginne mit dem direkt verlinkten Handler in [Einwilligungen und Kiosk](consent-kiosk.md).

### Gemeinsame Navigation und Seitentitel

- Die [Lageraufgaben](../../src/templates/includes/camp_task_nav.html) stehen einmal im Dokument. [Die Menüsteuerung](../../src/static/billing/admin-mobile-menu.js) verschiebt dieselbe Gruppe unter 1101 CSS-Pixeln ins Kopfmenü. „Mehr“ öffnet dieses Menü von unten. Beim Breitenwechsel bleiben Auswahl und Fokus erreichbar. Ohne JavaScript bleibt die native Seitenleiste zugänglich. Der technische Django-Admin hat eine eigene Navigation.
- Unterseiten liefern im Block `title` den Aufgabennamen. Die jeweilige Basisvorlage ergänzt `brand.name`. Fehlende Texte der technischen Verwaltung stehen in [den deutschen Katalogen](../../src/locale/de/LC_MESSAGES/). Nach Änderungen an den PO-Dateien unter `src/` mit `python manage.py compilemessages -l de` beide MO-Dateien neu erzeugen. Bei Django-Updates die ergänzten Originaltexte mit den mitgelieferten Übersetzungen abgleichen.
- [Prüfwege für Menüs, Schalter und technischen Admin](../../docs/design/stitch-review/navigation-bedienelemente/pruefung.md)

### Lagerübersicht im Redesign-Draft

Die [Übersicht](../../src/templates/billing/camp_detail.html) unter `/camps/<id>/` wechselt nach dem lokalen Datum vor, während und nach dem Lager. Ein fehlender Zeitraum bleibt als „Zeitraum offen“ erkennbar. Für dieselben Rechte und Funktionen bleibt die [Seitennavigation](../../src/templates/includes/camp_task_nav.html) identisch. „Dienste“ enthält Dienstpläne und Teilnehmer-Ranking. Die Teilnehmerliste bietet den Filter „Archiviert“. Die Wiederherstellung bleibt auf Admins beschränkt. [Browserprüfung](../../tests/e2e/dashboard.spec.js) und [Bildvergleiche](../../docs/design/stitch-review/README.md#lagerübersicht-nach-lagerphase).

### Personen und Schalter im Redesign-Draft

Die [Teilnehmerliste](../../src/templates/includes/camp_task_nav.html) führt über den Namen zur [Personenübersicht](../../src/templates/billing/participant_detail.html). Unter `/participants/<id>/` wählt `?section=` die Unterseite. Die [Personennavigation](../../src/templates/includes/person_links.html) erscheint nur im Detailkontext. Die serverseitige Abschnittsliste in [views.py](../../src/billing/views.py) begrenzt Stammdaten und Anwesenheit auf die bisher berechtigte Rolle. Nach Aktionen erzeugt der Server den Rückweg aus der betroffenen Person und dem zulässigen Abschnitt. Die Archivierung führt weiterhin zur Archivliste.

Unter „Lager“ führen eigene Einträge zu den Lagerdaten, den vier Gruppen der Nutzerfunktionen und den Vorbestellungen. Die [Vorbestellungen](../../src/templates/billing/preorder_settings.html) verwenden für Frühstück und Abendessen je einen eigenen POST an `camp-quick-feature` des ausgewählten Lagers. [Regressionstests](../../tests/test_participant_sections.py) prüfen getrennte Inhalte und Rückwege, [Browsertests](../../tests/e2e/camp_setting_switches.spec.js) die Bestätigung und Rücknahme eines Schalterzustands.

### Speicher und Kiosk

Der [vorhandene Assistent](../../src/billing/views.py) speichert die fünf
Grenzen automatisch zusammen mit dem ersten Konto. Die Übersicht unter
Einstellungen → Betreiberbereich zeigt Integrationsschalter, verlinkt die
bestehende Wartungsseite und führt über Erweitert zu [Speicher und Kiosk](../../src/billing/limit_settings.py)
für aktive Superuser. Jede Änderung erfordert das aktuelle
lokale Passwort. Die Admin-Gruppe reicht nicht aus. [Webtests](../../tests/test_limit_settings.py)
prüfen Erstzugang, Rollen, SSO, CSRF und veraltete Formulare. Die
[Betriebsanleitung](../../docs/runtime-settings.md) beschreibt den Übergang von
der Umgebung zu versionierten Werten und die weiterhin externen Einstellungen.

### Betreiberbereich

Der [Betreiberbereich](../../src/billing/operator_views.py) erlaubt aktiven
Superusern pro Abschnitt einen eigenen POST mit lokaler Passwortbestätigung.
[Die effektive Konfiguration](../../src/billing/operator_policy.py) wird von
App und Workern aufgelöst. Die allgemeinen Nutzer-, SMTP- und Lagerrechte
bleiben unverändert. [Tests](../../tests/test_operator_policy.py) prüfen
den Direktzugriff, Identitätsbindung, Löschvorschau, Wiederherstellung und
Parallelität.

Unter **Erscheinungsbild** verwalten Betreiber [Name und Logo der Installation](../../docs/design/instance-branding/README.md).
Die [Bildverarbeitung](../../src/billing/branding.py) speichert nur abgeleitete
PNGs. Einstellungen gelten für alle Lager dieser Datenbank. [Tests](../../tests/test_branding.py)
prüfen öffentliche Assets, Revisionsschutz und Rücksetzen.

Unter **Updates und Sicherungen → Erweitert** führt
[`updater-advanced`](../../src/billing/urls.py) zur dienstspezifischen
Konfiguration. Die [Zugriffstests](../../tests/test_updater_settings.py)
prüfen direkte Aufrufe, HTTPS, CSRF, Passwort und Betreiberrolle.
