# Tarifgruppen und Förderberechnung pro Lager

Die Lagerleitung mit der Rolle „Admin“ kann unter „Finanzen → Abrechnungsläufe & Kostenstellen“ Tarifgruppen anlegen und Mitgliedern der Jugendgruppe zuordnen. Für jedes Lager wählt sie die Berechnung separat.

- „Persönliche Sätze“ ist der Standard. Die bisherige Rechnung mit Hilfssatz und Berufssatz bleibt auch bei gespeicherter Zuordnung erhalten.
- „Gruppenfaktor“ ersetzt die beiden persönlichen Faktoren für zugeordnete Mitglieder. Ohne Zuordnung gelten weiterhin die persönlichen Sätze.

Ein Wechsel wirkt auf die gesamte laufende Abrechnung. Gespeicherte Läufe behalten ihren Stand. Deaktivierte Gruppen bleiben für bestehende Zuordnungen gültig. „Zuordnung entfernen“ hebt die Zuordnung auf.

Die Migrationen 0109 und 0110 ergänzen Tarifgruppen, Zuordnungen und den Lagermodus. Neue Abrechnungsläufe speichern den Modus und die angewandte Gruppe. Die Excel-Übersicht zeigt Name und Faktor bei angewandten Gruppen. KJFP-Kategorien bleiben unverändert.

## Tarifbeispiele in der lokalen Testinstanz

Beim ersten Start mit einer neuen lokalen Testdatenbank zeigt das aktive Demolager drei Tarifgruppen und vier Kletterkurs-Buchungen. Zwei Gruppen sind aktiv. Die deaktivierte Gruppe zeigt, dass bestehende Zuordnungen wirksam bleiben. Eine Person rechnet mit persönlichen Sätzen ab. Die übrigen Lager behalten ihre Berechnungsweise.

Bestehende Demolager behalten ihren Modus und ihre persönlichen Sätze. Wiederholte Starts setzen Änderungen an den Tarifbeispielen nicht zurück. Die Beispiele benötigen die lokale SQLite-Testinstanz mit DEBUG und die Option `--realistic-demo`. Es gibt keine zusätzlichen Anmeldewege.

## Geänderte Bereiche und Prüfung

- Django-Modelle und Migrationen, Abrechnungsdienste, Excel-Export, Finanzverwaltung, Teilnehmer- und Kiosk-Profil, lokaler Seed sowie die zugehörigen Tests und Kontextseiten.
- Tests decken Berechnungswechsel, Rollen, Lagergrenzen, gespeicherte Abrechnungen, KJFP, Migrationen und wiederholte Demo-Starts ab. Der Ablauf über das Finanzmenü wurde in Chromium, Firefox und WebKit geprüft.
- Die bestehende Admin-Rolle gilt weiterhin installationsweit. Die Einstellung pro Lager begrenzt den Geltungsbereich der Berechnung. Eine eigene Leitungsberechtigung je Lager bleibt außerhalb dieses Umfangs.
