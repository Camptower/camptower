# CampTower: Kontext nach Fachbereich

Dieser Index ergänzt [AGENTS.md](../AGENTS.md), nicht den Code. Öffne nur den Eintrag zum aktuellen Auftrag. Folge den dort verlinkten Stellen für Verhalten und Tests. Wenn Graphify verfügbar und für den Checkout brauchbar ist, nutze eine gezielte Abfrage. Wenn es fehlt oder keinen Beleg liefert, gehe direkt zu den verlinkten Quellen.

| Frage | Einstieg |
| --- | --- |
| Einwilligungssperre, Kiosk-Wartung, Rollen und Regressionstests | [Einwilligungen und Kiosk](domains/consent-kiosk.md) |
| Abrechnungsläufe, historische Exporte, Guthaben und Zahlungs-Audit | [Finanzen und Abrechnung](domains/finance-accounting.md) |
| Admin-Rollen, Einstellungsmenü, Lagerkontext und Seitenauswahl | [Verwaltung und Navigation](domains/admin-navigation.md) |
| Lager, Registrierung, Familien, Archiv und CSV/XLSX-Import | [Lager und Teilnehmende](domains/camps-participants.md) |
| Verpflegung, Buchungen, Anwesenheit, Dienste und Tausch | [Lageralltag](domains/camp-operations.md) |
| Preisregeln, Förderung, Auslagen, Downloads und KJFP | [Preise, Förderung, Auslagen und Exporte](domains/pricing-subsidy-expenses.md) |
| Elternzugang, Einwilligungen von Sorgeberechtigten und Leitungsprüfung | [Elternportal und Einreichungsprüfung](domains/guardian-portal.md) |
| Impressum, Datenschutz, Vorschau und Zugriff | [Impressum und Datenschutz](domains/legal-pages.md) |
| Verwaltungslogin, eigenes Profil, Passkeys und Kiosk-PIN | [Anmeldung und Konto](domains/authentication-account.md) |
| Information, Rechnungsversand, Einwilligungsnachrichten und Push | [E-Mail, Einwilligungsnachrichten und Push](domains/communication.md) |
| Testauswahl, CI-Einstiege und Betriebsdokumentation | [Betrieb und CI](operations-ci.md) |
| Vergleich der Token-Nutzung mit und ohne Kontextseiten | [Token-Messung](benchmarks.md) |

## Visuelle Übersicht

[Architektur, Datenbankstruktur, Kommunikationsmatrix und Kernprozesse](visuals/README.md).

## Pflege und Übergabe

- **Context Delta:** Wenn ein PR eine hier beschriebene Fachregel, einen Einstieg oder den Nachweistest ändert, aktualisiere nur den betroffenen Eintrag im selben PR. Falls nichts betroffen ist, reicht im PR „Context Delta: keiner“.
- **Aktualität:** Jeder Fachbereich nennt den Stand seiner letzten fachlichen Prüfung. Ein Link oder ein Datum allein beweist keine Aktualität. Wenn die verlinkte Stelle spätere Änderungen hat, prüfe die relevante Aussage im aktuellen Checkout. Bei Widerspruch gelten aktueller Code und Tests; kennzeichne die abweichende Dokumentation.
- **Blocker:** Nach zwei gleichartigen Fehlschlägen erst die Hypothese oder Methode wechseln. Der dritte gleichartige Fehlschlag ist eine Obergrenze, kein Ziel. Im Draft-PR festhalten: Ziel, Pfad, bereinigte Fehlermeldung, Belege und nächster prüfbarer Schritt. Ohne zuständige Freigabe nicht erneut probieren.
- Keine Secrets, Rohtranskripte, personenbezogenen Daten oder Produktionsdaten übernehmen.
