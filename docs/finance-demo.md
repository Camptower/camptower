# Lokale Finanzdemo für #677

Die Ergänzung läuft nach `seed_local_test_db --realistic-demo` in derselben lokalen SQLite-Datenbank. Sie benötigt DEBUG, CAMPTOWER_LOCAL_TEST_INSTANCE und das lokale Seed-Administratorkonto. Sie bleibt in Produktion und CI ausgeschaltet. Alle Personen und Mandatsdaten sind erfunden. Konten, Sphären und Zahlarten dienen ausschließlich zum Testen und sind keine Kontierungsempfehlung.

## Separater Hook für die gemeinsame Integration

Nach dem bestehenden Seed-Aufruf in `scripts/start-testinstanz.sh` und vor dem Serverstart einfügen. Die äußere CI-Prüfung ist wichtig, weil der Launcher mit einer bereinigten Umgebung arbeitet.

```bash
if [[ -z "${CI:-}" && -z "${GITHUB_ACTIONS:-}" ]]; then
    finance_profile="$("${local_env[@]}" "$venv_python" src/manage.py seed_finance_demo)"
    local_env+=("DATEV_EXPORT_CONFIG=$finance_profile")
fi
```

Die Ausgabe gilt nur für diesen lokalen Serverprozess. Keine Konfiguration in eine Deployment-Datei kopieren. Bei erneutem Aufruf identifiziert der Helfer jedes Lager über seine Seed-Zuordnung und schreibt keine vorhandenen Fachdaten neu. Ein gleichnamiges fremdes Lager führt zum Abbruch der gesamten Transaktion. Das aktive Lager bleibt unverändert.

## Kontrolle über die App

Das inaktive Lager „Finanzdemo · Lagerwoche“ öffnen. Unter Finanzen → Abrechnungsläufe und Kostenstellen → Finanzdaten exportieren das bei der Erstanlage gültige Kalenderjahr auswählen. Excel und DATEV enthalten jeweils 13 Bewegungen.

| Vorgang | Anzahl | Summe in EUR |
| --- | ---: | ---: |
| Beiträge | 4 | 445,00 |
| Zahlungseingänge vor Korrektur | 5 | 310,00 |
| Stornierte Barzahlung | 1 | −15,00 |
| Ausgezahltes Guthaben | 1 | −20,00 |
| Material und Fahrt | 2 | −61,15 |

Nettozahlungen betragen 275,00 EUR. Auf zwei ausgeglichene Konten kommen zwei offene Beträge von 75,00 und 95,00 EUR. Die beiden Ausgaben haben getrennte Kostenstellen. Das Testprofil verwendet KOST1 mit 1 und 3 sowie KOST2 mit MAT und REISE. Im Vorjahr enthält Excel genau einen Beitrag und eine Zahlung über je 25,00 EUR. Die DATEV-Konfiguration gilt nur für das aktuelle Demowirtschaftsjahr.

„Finanzdemo · Fehlende Kontierung“ hat eine Ausgabe von 9,90 EUR ohne passende Regel. Excel bleibt verfügbar. DATEV meldet die fehlende Zuordnung und liefert keine Teildatei. Wiederholte Downloads ändern keine Bewegungen. Vor einem erneuten Import im Zielsystem auf Doppelbuchungen prüfen.

Nachweise in [Seed- und Downloadtests](../tests/test_seed_finance_demo.py) und [Exportbeschreibung](finance-export.md).
