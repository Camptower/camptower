# Finanzdaten für einen Zeitraum exportieren

Unter „Finanzen → Abrechnungsläufe und Kostenstellen → Finanzdaten exportieren“ können Admins und Bearbeiter die Bewegungen eines Lagers als Excel-Datei herunterladen. Admins können mit hinterlegter Kontierung zusätzlich einen DATEV-Buchungsstapel erzeugen. Die bestehenden Exporte und gespeicherten Abrechnungen bleiben unverändert.

Der Export berücksichtigt auch Kiosk-Stornos und zurückgenommene Essensanmeldungen. Namenskorrekturen bei Familienmitgliedern unterbrechen die Prüfung der Buchungshistorie nicht. Zahlungen über 0 Euro und ihre Nullkorrekturen bleiben in Excel sichtbar und entfallen im DATEV-Stapel.

Nach der Wiederherstellung einer selbst stornierten Kiosk-Buchung bleibt der ursprüngliche Stornotag erhalten. Für Zahlungskorrekturen verwenden Excel und DATEV die zum jeweiligen Vorgang gespeicherte Zahlungsart, auch wenn sie später geändert wurde.

Erneute Essensanmeldungen nach einer Wiederherstellung behalten erforderliche Stornos und Preisänderungen. Django-Admin-Änderungen an Buchungen werden atomar protokolliert. DATEV meldet eine erforderliche Trennung am 31. Dezember; Excel unterstützt weiterhin jahresübergreifende Zeiträume.

Maschinell erzeugte Kiosk-Bezeichnungen für Familienmitglieder und verknüpfte Teilnehmer enthalten im Finanzexport keine automatisch angehängten Personennamen. Historische kanonische Bezeichnungen bleiben erhalten; nicht sicher auflösbare alte Beschreibungen werden gemeldet. Manuelle Freitexte werden nicht umgeschrieben.

Änderungen an Zahlungen werden auch nach einer Wiederherstellung atomar protokolliert. Betrag, Zahltag und Zahlungsart bleiben historisch nachvollziehbar; Excel und DATEV erfassen Storno und Neuansatz am Änderungstag. Reine Notiz- und Teilnehmeränderungen innerhalb desselben Lagers erzeugen keine Zahlungsbewegung. Widersprüchliche lagerübergreifende Zuordnungen erfordern eine manuelle Abstimmung. Fördergruppen werden ohne zusätzliche Abfragen pro Buchung geladen.
