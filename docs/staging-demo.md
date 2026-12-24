# Staging einmalig mit Beispieldaten füllen

`seed_staging_demo` ist ein manueller Django-Befehl für eine eigene, zugriffsgeschützte
PostgreSQL-Testdatenbank. Der lokale SQLite-Befehl `seed_local_test_db` bleibt für
Staging gesperrt. Kein Startskript, Deployment oder Zeitplan ruft den neuen Befehl auf.

## Vor dem ersten Lauf

1. Prüfe in der Betriebsumgebung unabhängig von der Anwendung, dass der Dienst
   ausschließlich mit der dedizierten Staging-Datenbank verbunden ist. Prüfe auch
   Server und Datenbankrolle. Eine gleichnamige Datenbank auf einem anderen Server
   kann der Namensabgleich allein nicht unterscheiden. Bei Unklarheit abbrechen.
   Verwende keine Kopie produktiver Daten. Halte externe Zustellung deaktiviert.
2. Schließe die normalen Migrationen und die separate Ersteinrichtung ab. Prüfe die
   Anmeldung mit dem bestehenden aktiven Superuser. Es dürfen noch keine Lager
   existieren. Sichere den Ausgangszustand vor dem Lauf.
3. Der Staging-Dienst muss bereits mit `DJANGO_DEBUG=0`, `CAMPTOWER_ENVIRONMENT=staging`
   und `CAMPTOWER_STAGING_DATABASE` mit dem unabhängig geprüften Datenbanknamen
   konfiguriert sein. Wenn `UPDATE_ENVIRONMENT` gesetzt ist, muss es ebenfalls
   `staging` sein. Deaktiviere alle lokalen Testmodi. Der Datenbankname darf nur
   Kleinbuchstaben (a–z), Ziffern, Bindestriche und Unterstriche enthalten.
   `staging` muss ein eigener Namensteil sein, `prod` und `production` sind
   ausgeschlossen. Bei einer Abweichung die Zuordnung prüfen und abbrechen.
   Keine Produktionsverbindung umbenennen oder umdeklarieren.

## Kennzeichnung in PostgreSQL

Die Datenbank muss unabhängig vom Anwendungsprozess als Staging gekennzeichnet
sein. Prüfe als Datenbankeigentümer in einer separat geöffneten SQL-Konsole
das Ziel und die vorhandene Kennzeichnung. Ersetze in allen Beispielen
`camptower_staging` durch den geprüften Namen.

```sql
SELECT current_database(), (
  SELECT value FROM unnest(s.setconfig) AS value
  WHERE value LIKE 'camptower.environment=%'
) AS environment
FROM pg_catalog.pg_database d
LEFT JOIN pg_catalog.pg_db_role_setting s ON s.setdatabase = d.oid AND s.setrole = 0
WHERE d.datname = current_database();
```

Nur bei einer neu bereitgestellten, zweifelsfrei zugeordneten Staging-Datenbank
ohne bestehende Umgebungskennzeichnung darf der Datenbankeigentümer die
Zuordnung einmalig hinterlegen. Bestehende, abweichende Kennzeichnungen niemals
überschreiben. Bei fehlenden Rechten abbrechen.

```sql
ALTER DATABASE "camptower_staging" SET camptower.environment = 'staging';
```

Die Kennzeichnung gilt für die Datenbank. Sie gewährt allein keine Freigabe.
Der Befehl prüft den PostgreSQL-Katalog direkt. Sitzungs- oder Rollenoptionen
reichen nicht aus.

## Einmalige Freigabe

Führe in einer privaten Shell am Projektstamm den folgenden Befehl aus.
Im Verzeichnis mit `manage.py` entfällt das Präfix `src/`. Kopiere weder eine
Verbindungs-URL noch ein Passwort in die Befehlszeile.
Setze die Freigabe nur für diesen Prozess und speichere sie nicht in der
Dienstkonfiguration oder einer Umgebungsdatei.

```sh
CAMPTOWER_ALLOW_STAGING_SEED=once python src/manage.py seed_staging_demo --confirm camptower_staging
```

Der Befehl vergleicht Bestätigung, Freigabename, Django-Konfiguration und den
von PostgreSQL gemeldeten Datenbanknamen. Er sperrt die Lager- und Benutzertabellen
kurz gegen konkurrierende Schreibvorgänge. Bereits belegte Kontonamen
`staging-editor` und `staging-huebers` stoppen die erste Anlage. Ein Fehler
rollt die Transaktion zurück. Bei Konflikten den vorhandenen Bestand prüfen
und erhalten. Es gibt keine Option zum Erzwingen oder Zurücksetzen.

## Kontrolle

- Prüfe über die normale Verwaltung das aktive Lager mit 40 Personen, das
  kommende Lager mit vier Anmeldungen und das vergangene mit vier archivierten
  Einträgen. Die Termine beziehen sich auf den Tag der ersten Ausführung.
- Prüfe beispielhaft Familie und Sorgeberechtigte, Anwesenheit, Essens- und
  Kioskbuchungen, offene, teilweise beglichene und bezahlte Beträge. Die
  Einwilligung ist ein Textentwurf ohne Datei oder abgegebene Erklärung.
- Die beiden Rollenkonten sind inaktiv und haben kein nutzbares Passwort.
  Es werden keine PINs gesetzt, keine Einladungen verschickt und keine Nachrichten
  beauftragt. Der Befehl bietet keinen Zugang zum Kiosk oder Elternportal.
- Nach dem Aufruf ist die prozessgebundene Freigabe beendet. Bei einem erneut
  bestätigten Aufruf erkennt der Befehl die drei Lager und zwei Konten über
  Besitzmarkierungen und schreibt nichts. Manuelle Änderungen und gelöschte
  Detaildaten bleiben erhalten. Unvollständige Markierungen führen zum Abbruch.
  Für einen neuen Ausgangszustand eine separate leere Testumgebung verwenden.

## Bestehende Demolager einmalig erweitern

`extend_staging_demo` ist ein separater, optionaler Schritt nach
`seed_staging_demo`. Er setzt dieselbe Staging-Kennzeichnung im Dienst und im
PostgreSQL-Katalog voraus. Die Freigabe der Erstanlage gilt dafür nicht.

Verwende ausschließlich die **ursprüngliche Datenbank des ersten Laufs**.
Die Erweiterung gleicht die Besitzmarkierungen von `staging-demo-v1` mit den
Lager- und Konto-IDs ab. Da die erste Anlage keine einzelnen Personen markiert,
prüft sie zusätzlich die PostgreSQL-Transaktionskennung `xmin` der jeweiligen
Zeilenversion, die synthetischen Stammdaten und die ursprünglichen Buchungszahlen.
Ein Restore oder ein Datenimport kann Transaktionskennungen neu vergeben und so
die Herkunft unprüfbar machen. In diesem Fall abbrechen.

Prüfe Host, Datenbank und Login-Rolle unabhängig in der Staging-Verwaltung.
Ersetze die drei Beispielwerte und bestätige den Datenbanknamen separat.
Verwende den Hostnamen der direkten Verbindung ohne Port und ohne Zugangsdaten.
Behalte die bestehende Anwendungsverbindung bei. Führe den Befehl im Projektstamm
in einem ruhigen Testfenster aus. PostgreSQL sperrt die betroffenen Tabellen
während der Transaktion kurz gegen konkurrierende Schreibzugriffe. Die Wartezeit
zum Erwerb einer Sperre ist auf drei Sekunden begrenzt.

```sh
CAMPTOWER_ALLOW_STAGING_SEED=extend-once \
CAMPTOWER_STAGING_HOST=db.example.invalid \
CAMPTOWER_STAGING_ROLE=example_role \
python src/manage.py extend_staging_demo --confirm camptower_staging
```

Die Erweiterung prüft jedes der drei Lager einzeln. Geänderte Lagerstammdaten,
manuelle Kostenstellen, Dienste, Auslagen, abweichende Preisregeln und
Unterlagen oder vorhandene Abrechnungen schließen ein Lager aus. Im Winter-
und Herbstlager müssen alle vier ursprünglichen Teilnahmen unverändert sein.
Im Sommerlager bleiben bearbeitete Personen und Konten mit zusätzlichen,
entfernten oder geänderten Buchungen außen vor. Der Befehl prüft auch
Familienzuordnungen und den unbenutzten PIN-Zustand der einbezogenen Konten.

Der Befehl speichert die Markierung `staging-demo-v2` pro ergänztem Lager und
eine gemeinsame Abschlussmarkierung in derselben Transaktion. Auch bei nur
teilweise geeigneten Lagern ist die Erweiterung damit abgeschlossen. Weitere
Aufrufe ergänzen keine ausgelassenen Lager. Bei unvollständigen Markierungen,
einer früheren Einzelmarkierung oder fehlender eindeutiger Herkunft bricht
der Befehl ab. Zur Behebung keine Einträge löschen oder zurücksetzen.

### Kontrollwerte bei unverändertem Ausgangsbestand

Die Ausgabe nennt aggregierte Beträge der einbezogenen Konten. Ausgelassene
Konten und die offenen Auslagen sind darin nicht enthalten. Die Tage beziehen
sich auf die Erstanlage. Insgesamt steigt die Zahl der Buchungspositionen von
51 auf 2.084 und die der Zahlungen von 22 auf 252.

| Lager und Stand | Teilnahmen | Positionen | Zahlungen | Gebucht | Bezahlt | Offen |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Sommer vorher | 40 | 51 | 22 | 459,00 € | 226,50 € | 232,50 € |
| Sommer nachher | 64 | 692 | 136 | 5.816,00 € | 2.771,50 € | 3.044,50 € |
| Winter vorher | 4 | 0 | 0 | 0,00 € | 0,00 € | 0,00 € |
| Winter nachher | 62 | 1.392 | 116 | 8.365,00 € | 8.365,00 € | 0,00 € |
| Herbst vorher | 4 | 0 | 0 | 0,00 € | 0,00 € | 0,00 € |
| Herbst nachher | 16 | 0 | 0 | 0,00 € | 0,00 € | 0,00 € |

- **Sommerlager** mit drei Buchungstagen, 191 Getränkepositionen, 324
  Essensanmeldungen, 174 Anwesenheiten und drei Diensten. Von 58 aktiven
  Konten sind 20 unbezahlt, 19 teilweise und 19 vollständig bezahlt. Die
  Teilzahlungen an drei Tagen ergeben 983,50 € von 1.967,00 €. Offen bleiben
  bei diesen Konten 983,50 €. Die drei Spenden sind vollständig bezahlt.
- **Winterlager** mit sieben Nächten, 406 Getränkepositionen, 812
  Essensanmeldungen, 406 Anwesenheiten und sieben Diensten. Die vier
  archivierten Teilnahmen bleiben unberührt. Für die 58 neu angelegten
  Teilnahmen erstellt `create_settlement_run` zum Ausführungszeitpunkt einen
  Abrechnungslauf ohne Benutzerzuordnung. Die beiden Zahlungen pro Person
  liegen auf An- und Abreisetag. Jeder Einzelsaldo muss null sein.
- **Herbstlager** im Vorabzugang mit zehn registrierten Teilnahmen und sechs
  offenen Anfragen. Es gibt keine finanziellen Vorgänge.

Jedes Lager erhält eine zusätzliche Frühstückspreisregel, eine Lagerordnung
und eine Erklärung zur Materialausleihe. Alle sieben Unterlagen bleiben
Textentwürfe ohne Anhänge, Veröffentlichungen, Einladungen oder Unterschriften.
Im Sommer- und Winterlager sind jeweils zwei offene Auslagen über zusammen
24,90 € ohne Erstattungsanspruch hinterlegt. Neue Teilnahmen erhalten keine
Zugangsdaten.

Der Regressionstest nimmt über den regulären Kiosk-Endpunkt am dritten
Sommertag ein Frühstück über 4,00 € zurück. Die offene Summe sinkt auf
3.040,50 €. Das Vergleichskonto bleibt unverändert. Die Erweiterung selbst
erzeugt keine Stornos oder Audit-Einträge.
