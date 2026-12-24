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
