# Betriebsmodell pro Verein

**Entscheidungsvorschlag · Abgleich mit Main `69fc97d` am 01.01.2027 · [ADR #713](adr-tenant-isolation.md)**
Die [lokale Probe](../../experiments/tenant-stack/README.md) ergänzt die ADR. Die Einzelinstallation bleibt unverändert. Pilot, Bestandsumstellung und Produktion erfordern eigene Freigaben.

## Zwei Container unter Bedingungen

Je eigenständigem Verein **ein fest gebundener Django-Webcontainer und ein Workercontainer mit fünf beaufsichtigten Prozessen** aus demselben Image. Camps und unselbstständige Abteilungen teilen diese Instanz. Gunicorn erledigt keine periodischen Jobs.
Gemeinsam laufen PostgreSQL 16, ein eigener Betreibercontainer und ein separat startbarer Registerdienst. Im Versuch sind das `2 × Vereine + 3` Dauerläufer. Ingress, Überwachung, Schlüsselverwaltung, Redundanz sowie kurzlebige Migrations-, Deployment- und Backupaufträge kommen im Betrieb hinzu.

[Heute](../../experiments/tenant-stack/README.md#was-die-einzelinstallation-heute-tut) laufen je Installation sieben Dienste, mit Einwilligungsnachrichten acht. Der tägliche Abrechnungsstand bleibt eine Fachaufgabe des Vereins. Seinem Archivaufruf fehlen in beiden Compose-Dateien Updater-Adresse und Token. Künftig nur einen eng berechtigten Archivauftrag auslösen.

| Workeraufteilung | Bewertung |
| --- | --- |
| Getrennte Container | Referenz und Rückfall bei unterschiedlichen Netz-, Schlüssel-, Ressourcen- oder Verfügbarkeitsanforderungen. |
| Fünf beaufsichtigte Prozesse | Empfehlung bei nachgewiesener Trennung. Eigene UID, DB-Rolle und Dienstidentität pro Familie. PID 1 begrenzt Neustarts und leitet Stopps weiter. Der Supervisor und das Ressourcenbudget bleiben gemeinsame Risiken. [Prozessaufsicht](https://docs.docker.com/engine/containers/multi-service_container/). |
| Ein Prozess mit fünf Queues | Nur für Aufgaben gleicher Vertrauensstufe. Geringerer Speicherbedarf, aber alle Zugänge im selben Adressraum. Trotz fairem Wechsel verzögert ein langsamer Versand sämtliche Familien. |

**[Erstmessung](../../experiments/tenant-stack/README.md#ergebnisse) für zwei Vereine auf Basis `24ebcba`.** Die Prozessaufsicht senkte die Zahl der Container in der normierten Referenz von 15 auf 7. Sie benötigte rund 43 MiB mehr RSS pro Verein. Die Joblatenz am 95. Perzentil lag bei rund 1,25 Sekunden, im Einprozessmodell bei 7,74 Sekunden. In der [Kontrollmessung mit Main `69fc97d`](../../experiments/tenant-stack/README.md#prüfung-mit-main-69fc97d) brauchte die Prozessaufsicht rund 41 MiB mehr RSS je Verein als die getrennten Worker. Keine Variante schloss die gesamte Last innerhalb von acht Sekunden ab. Die Messungen begründen keine Kapazitätsfreigabe.

**Die Originalbefehle heute noch getrennt lassen.** [Recovery](../../src/billing/recovery_tokens.py) lädt selbst für Benutzerkonten Teilnehmer- und Familienmodelle. Mail und Push verarbeiten Einmalnachweise, [Einwilligungsnachrichten](../../src/billing/consent_publication_notifications.py) nutzen einen eigenen Versandpfad. Zuerst Empfängerabfragen eingrenzen, Django-Geheimnis, Tokenausgabe, VAPID und Versandzugänge nach Zweck trennen. Bei offener Grenze **mindestens einen dritten Container** vorsehen, etwa für Recovery mit exklusiver Tokenausgabe. Allein Recovery auszulagern genügt bei gemeinsamem Schlüssel nicht.

## Betreiber und Vereinsdaten

- **Verein.** Eigene DB, Medien und Schlüssel. Eigentümer ohne Login, kurzlebiger Migrator, getrennte Pools und Rollen je Funktion. `PUBLIC`-Zugänge einschließlich `CONNECT` und `TEMP` überall entziehen. [PostgreSQL-Rechte](https://www.postgresql.org/docs/16/ddl-priv.html). Die [Einzelrollen](../../deploy/postgres-roles.example.sql) mit App-DDL, pauschalen Worker-Schreibrechten und `pg_read_all_data` nicht übertragen. Objektfreigaben, Netze und verifiziertes TLS erzwingen. Bindung an Umgebung, Host, Dienst, Verein, Generation, DB und Speicher beim Start und vor der ersten Sitzung prüfen.
- **Betreiber.** Eigene DB, Zone, Identitäten und MFA. Nur erforderliche Vertrags-, Rechnungs-, Nutzungs- und Betriebsdaten. Keine Teilnehmeransicht, Vereins-DSNs, Kundenschlüssel oder Host-Rechte. Bestätigte Änderungen mit Revision, Audit und Outbox. Der interne Registerdienst erkennt Aufrufer per gegenseitigem TLS und gibt nur die eigene Bindung und Freischaltung zurück. Keine freie Zielwahl. Sperre und Abgleich müssen unabhängig von der Oberfläche funktionieren.
- **Support.** Nur nach ausdrücklicher Kundenfreigabe für das eigene Profil oder durch den zuständigen Organisationsadmin für die Instanz. Identität, Fall, Zweck, Umfang, Aktionen und Ende binden. Erneute Authentisierung, unabhängige Freigabe und kundensichtbares Audit. Entzug auch in offenen Sitzungen und wartenden Jobs. Keine Identitätsübernahme oder Umgehung einer Schlüsselsperre.

## Ausfälle und Sperren

| Zustand | Lesen | Schreiben und Notbetrieb |
| --- | --- | --- |
| Nur Betreiberoberfläche ausgefallen | Anmeldung und Vereinsansichten nach normalen Rechten. | Kiosk, Buchungen und Hintergrundaufträge bei aktuell prüfbarer Zulassung und intakter Sicherung. Keine neuen Betreiberrechte ableiten. |
| Autoritativer Stand oder Bindung nicht prüfbar | Nur technische Zustandsprüfung und vorbereitete Notfallunterlagen. Keine private Online-Ansicht mit ungeprüften Rechten. | **Keine neuen digitalen Teilnehmerbuchungen**, kein Kioskzugang, keine Fachänderungen oder Zustellungen. Nur technische Prüfungen und kontrollierter Abgleich. Aufträge warten begrenzt, dann Quarantäne. |
| Ablauf oder Sperre bestätigt | Bei reinem Lizenzablauf separat berechtigte Nachbereitung und Export innerhalb der Fristen. Instanz- und Schlüsselsperren gehen vor. | Produktive Teilnahme endet sofort. Nur berechtigte Korrektur, Abrechnung und begründete Nachbuchung mit Audit. Keine automatische Löschung. |

**Keine Kulanzfrist.** Auch ein signierter alter Stand schließt einen Widerruf nicht aus. Die [Zulassung](adr-tenant-isolation.md#freischaltung-eines-camps) gilt ab Beginn einschließlich bis Ende ausschließlich. Sperre und einmalige Reservierung für Verein, Camp, Generation, Revision, Vorgang und Inhalt serialisieren. Nach Wartezeiten Uhrzeit, Rechte und Zustand unter Sperre am Schreibpunkt neu prüfen. Verlorene Bestätigung über das Journal klären. Die Statusabfrage im Labor löst das Rennen zwischen Prüfung und Commit noch nicht.

Im [manuellen Notbetrieb](tenant-verification.md#last-und-notbetrieb) geschützte Minimal-Listen für Essen, Anwesenheit und Dienste sowie unabhängigen Kontaktweg nutzen. Zulässige Vorgänge nummerieren. Nach Wiederkehr prüft die Verwaltung Gültigkeit, Doppelmeldungen und Centbeträge. Unklares bleibt gesperrt. Normale Formular-POSTs nicht automatisch erneut senden.

Der [separate PWA-Versuch](offline-betrieb.md#verarbeitung-eines-auftrags) für die persönliche App kann lokal bestätigte Anfragen speichern und später automatisch abgleichen. Zuerst den Status derselben ID klären. Eine neue Buchung erfordert eine aktuelle Autorisierung und die Zulassung für genau diesen Vorgang. Ohne prüfbare Freischaltung entsteht keine neue Buchung. Der Adapter ist standardmäßig inaktiv. Das Laborregister `/self` implementiert weder diesen Adapter noch eine Buchungsreservierung.

## Zustellung

Fachänderung und lokale Outbox gemeinsam committen. Vorgang, Zweck und Empfänger eindeutig binden, abweichenden Inhalt ablehnen. Begrenzte Chargen mit Übernahme-ID und Frist, konkurrierende Instanzen über [`SKIP LOCKED`](https://www.postgresql.org/docs/16/sql-select.html). Recht, Generation, Schlüssel und Empfänger vor der Wirkung neu prüfen. [Intervalle und Bereinigung](../../experiments/tenant-stack/README.md#was-die-einzelinstallation-heute-tut) erhalten. Temporäre Fehler mit wachsender Pause begrenzt wiederholen, permanente in die Fehlerwarteschlange. Bei unklarem Versand nur nach Abgleich oder mit idempotentem Empfänger fortsetzen. [SMTP bei verlorener Bestätigung](https://www.rfc-editor.org/rfc/rfc5321.html#section-4.5.3.2.6).

Zeitaufträge pro Camp, Aufgabe und Fälligkeit eindeutig planen. Zeitzone und Zeitumstellung berücksichtigen, nach Neustart fällige Arbeit abgleichen. Bei SIGTERM keine neue Übernahme, laufende Arbeit befristet abschließen, Ungeklärtes sichern. Zeit-, Verbindungs- und Parallelitätslimits je Familie. Letzte Prüfung auch bei Leerlauf, ältestes fälliges Element, letzter Erfolg, Versuche, Fehler und Quarantäne einzeln überwachen. Verzögerungen am jeweiligen Sollintervall messen.

## Umstieg und Rückweg

1. Nach [M1–M4](tenant-verification.md#migration-und-rückfall) Eigentum klären, gesperrtes Ziel separat migrieren, Übernahme wiederaufnehmbar proben. SQLite- und PostgreSQL-Altpfade erhalten. IDs, Rechte, Dateien, Historie, Sequenzen, Journale und Beträge abgleichen.
2. Sicherungen zentral planen. Kurzlebige Leserechte für genau einen Verein, getrennte Restore-Rolle und Freigabe. DB, versionierte Medien, Konfiguration, Schema, Journal und Schlüsselreferenzen konsistent und verschlüsselt extern sichern. Register und Audit separat. Vor Buchungsbestätigung unabhängige dauerhafte Sicherung verlangen.
3. Nur der Deployment-Dienst erhält begrenzte Infrastrukturrechte. [Release-Paar](../../.github/workflows/release.yml) einschließlich Manifest, SBOM und Digests erhalten. Zuerst synthetisch, dann nach Freigabe vereinsweise. Schreiber stoppen, Effekte klären, sichern, genau eine neue Generation aktivieren. Alte Zugänge entwerten, Web und Worker neu erstellen und prüfen.
4. **Rückfall vor der ersten Änderung im Ziel** über die geprüfte alte Kombination mit neuer Generation. **Nach der ersten Änderung** beide Seiten einfrieren, bestätigte Vorgänge aus dem unabhängigen Journal einmalig zurückführen und M4 wiederholen. Ist das nicht belegbar, gesperrt vorwärts reparieren. [Restore](../release-security.md) nur in gesperrtem Ziel ohne Versand. Für physische Cluster-Sicherung A aus separatem Wiederherstellungscluster extrahieren. Neuere Widerrufe, Löschungen und Zustellungen nachziehen. B muss weiterarbeiten.

**Schema und Altversionen.** Vor dem Wechsel neue Offline-Zulassungen stoppen, offene IDs mit dem Journal abgleichen und die Generation wechseln. Ein Rückbau ist bei [ausgestellten Katalogen](../../src/billing/migrations/0118_private_offline_catalog.py), [individuellem Erscheinungsbild](../../src/billing/migrations/0119_instance_branding.py) oder [DATEV-Verlauf](../../src/billing/migrations/0120_datev_profile_revision.py) an der jeweiligen Migration gesperrt. Ältere Webversionen kennen nur externe DATEV-Profile. Beim Rückfall die wirksame [Kontierung pro Lager](../runtime-settings.md#datev-je-lager) und die Vereinszuordnung prüfen. Keine Historie zum Entsperren löschen.

## Noch erforderliche Abnahmen

| Paket | Voraussetzung |
| --- | --- |
| [#713](https://github.com/Camptower/camptower/issues/713) | Nr. 14 liegt vor. Nr. 17 separat nach #722, #703 und #696. [I1–I12 und M1–M6](tenant-verification.md) im jeweiligen Umfang, mehrere Camps, alle Datenpfade, Rechtewechsel, konkurrierende Sperre, Schlüsseltrennung und Rückfall unabhängig prüfen. Bestand zusätzlich #719. |
| [#701](https://github.com/Camptower/camptower/issues/701) | Nach #704 minimale Portalansicht, MFA, Bestätigung und Audit kritischer Aktionen. Beide Delegationen mit und ohne Freigabe sowie nach Entzug, Ablauf und Schlüsselsperre prüfen. |
| [#715](https://github.com/Camptower/camptower/issues/715) | Mit [#698](https://github.com/Camptower/camptower/issues/698) Ausfallzeit, Datenverlust, Eskalation, Vertretung und Exit je Ablauf beschließen. Mit ADR und #705 Standort, Kosten, Netze, BYOK, Kryptoinventar, Alarmierung, externe Sicherung, Wiederanlauf und Standortwechsel belegen. [Lastplan](tenant-verification.md#last-und-notbetrieb) einschließlich einseitiger Überlast und vorgeschlagener 20 % Verbindungsreserve prüfen. Notbetrieb mit #693 üben. Reale Staging-Probe separat freigeben. |
