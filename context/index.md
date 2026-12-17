# CampTower: Kontext nach Fachbereich

Dieser Index ergänzt [AGENTS.md](../AGENTS.md), nicht den Code. Öffne nur den Eintrag zum aktuellen Auftrag. Folge den dort verlinkten Stellen für Verhalten und Tests. Wenn Graphify verfügbar und für den Checkout brauchbar ist, nutze eine gezielte Abfrage. Wenn es fehlt oder keinen Beleg liefert, gehe direkt zu den verlinkten Quellen.

| Frage | Einstieg |
| --- | --- |
| Einwilligungssperre, Kiosk-Wartung, Rollen und Regressionstests | [Einwilligungen und Kiosk](domains/consent-kiosk.md) |
| Abrechnungsläufe, historische Exporte, Guthaben und Zahlungs-Audit | [Finanzen und Abrechnung](domains/finance-accounting.md) |
| Admin-Rollen, Einstellungsmenü, Lagerkontext und Seitenauswahl | [Verwaltung und Navigation](domains/admin-navigation.md) |
| Testauswahl, CI-Einstiege und Betriebsdokumentation | [Betrieb und CI](operations-ci.md) |
| Vergleich der Token-Nutzung mit und ohne Kontextseiten | [Token-Messung](benchmarks.md) |

## Pflege und Übergabe

- **Context Delta:** Wenn ein PR eine hier beschriebene Fachregel, einen Einstieg oder den Nachweistest ändert, aktualisiere nur den betroffenen Eintrag im selben PR. Falls nichts betroffen ist, reicht im PR „Context Delta: keiner“.
- **Aktualität:** Jeder Fachbereich nennt den Stand seiner letzten fachlichen Prüfung. Ein Link oder ein Datum allein beweist keine Aktualität. Wenn die verlinkte Stelle spätere Änderungen hat, prüfe die relevante Aussage im aktuellen Checkout. Bei Widerspruch gelten aktueller Code und Tests; kennzeichne die abweichende Dokumentation.
- **Blocker:** Nach zwei gleichartigen Fehlschlägen erst die Hypothese oder Methode wechseln. Der dritte gleichartige Fehlschlag ist eine Obergrenze, kein Ziel. Im Draft-PR festhalten: Ziel, Pfad, bereinigte Fehlermeldung, Belege und nächster prüfbarer Schritt. Ohne zuständige Freigabe nicht erneut probieren.
- Keine Secrets, Rohtranskripte, personenbezogenen Daten oder Produktionsdaten übernehmen.
