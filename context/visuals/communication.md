# Kommunikation: Dienste und Nachrichten

[Visuelle Übersicht](README.md)

**Stand:** 17.12.2026 gegen [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und vorhandene Testassertionen gelesen; keine Tests ausgeführt. Pfeile zeigen Datenflüsse, nicht garantierte Zustellung. Externe Dienste sind nur relevant, wenn sie konfiguriert sind.

| Auslöser | Sender und Empfänger | Kanal und Zeitpunkt |
| --- | --- | --- |
| Information oder Rechnung nach Vorschau und Bestätigung | Berechtigte Lagerrolle für Information bzw. Admin für Rechnung → ausgewählte Empfänger im Lager bzw. Abrechnungslauf | Je nach Auswahl E-Mail-Outbox (allgemeiner Worker), Push (Push-Worker) und/oder Kiosk-Ankündigung; [Information](../../src/billing/email_views.py#L139-L163), [Rechnung](../../src/billing/email_views.py#L289-L345) |
| Einladung zum Elternportal | Lagerverwaltung → zugeordneter Kontakt | E-Mail nach erfolgreichem Commit; kein allgemeiner Worker. [Einladungsversand](../../src/billing/consent_guardian_delivery.py#L288-L315) |
| Einreichung mit Korrekturbedarf | Fachprüfung → aktuell verifizierter, ursprünglich einreichender Kontakt bei unveränderter Adressbindung | Hinweis per E-Mail nach Commit; keine Benachrichtigung einer anderen Person und keine Zustellgarantie. [Rückgabe](../../src/billing/consent_review_notifications.py#L19-L48) |
| Fehlende Ersteinreichung oder neu veröffentlichte Pflichtversion | Erinnerungsbefehl bzw. separater Worker → jeweils zulässige gebundene Kontakte | Erinnerung nur manuell; neue Pflichtversion über ein optionales Compose-Profil. [Erinnerung](../../src/billing/management/commands/send_consent_reminders.py#L10-L24), [Versionshinweise](../../src/billing/consent_publication_notifications.py#L412), [Compose-Profil](../../docker-compose.yml#L252-L267) |
| Konto oder PIN wiederherstellen | Wiederherstellungsverarbeitung → aktives Konto bzw. berechtigte Person | Je nach nutzbarem Kanal E-Mail-Outbox oder Push; eigener Worker verarbeitet ausstehende Wiederherstellungsanfragen. [Kanalauswahl](../../src/billing/account_recovery.py#L194-L259), [Worker](../../docker-compose.yml#L222-L242) |
| Anmeldung eingereicht, Auslage eingereicht oder entschieden, Dienst oder Essensfrist | Fachereignis bzw. Erinnerungsroutine → betroffene berechtigte Verwaltungsrollen oder Teilnehmende | Asynchroner Web Push für passende registrierte Geräte und Kategorien. Der zentrale Kiosk hat keine Einstellungs- oder Registrierungsendpunkte für Push. [Fachereignisse](../../src/billing/notifications.py#L397-L449), [Fristen](../../src/billing/notifications.py#L581-L685), [Privat-/Zentral-Test](../../tests/test_notifications.py#L606-L625) |

## UML-Sequenz: Rechnung freigeben und versenden

Durchgezogene Pfeile zeigen synchrone Aufrufe, gestrichelte Pfeile Antworten. Die Verarbeitung nach der Webantwort läuft asynchron: Der Worker fragt die Datenbank ab. Der Webdienst startet keinen direkten Worker-Aufruf.

```mermaid
sequenceDiagram
    actor Admin as Admin im Browser
    participant App as Django-Webdienst
    participant DB as Datenbank / E-Mail-Outbox
    participant Worker as E-Mail-Worker
    participant SMTP as Mailserver
    Admin->>App: Vorschau für ausgewählte Rechnungen anfordern
    App->>DB: Abrechnungslauf und Empfänger ermitteln
    DB-->>App: Abrechnungen und Empfängerstatus
    App-->>Admin: Vorschau anzeigen
    Admin->>App: Versand bestätigen
    App->>App: Auswahl, Inhalt und Empfänger erneut prüfen
    alt Bestätigung gültig, Versand zulässig
        App->>DB: Versandaufträge mit fest gespeicherten PDFs ablegen
        DB-->>App: Versandaufträge gespeichert
        App-->>Admin: Zum Versand vorgemerkt
        Note over DB,Worker: Später im unabhängigen Worker-Lauf
        opt E-Mail-Versand aktiv, Auftrag fällig und übernommen
            Worker->>DB: Fälligen Auftrag abfragen und übernehmen
            DB-->>Worker: Gespeicherter Auftrag
            alt Gespeichertes PDF vorhanden
                Worker->>SMTP: E-Mail mit PDF übergeben
                SMTP-->>Worker: Ergebnis der Übergabe
                Worker->>DB: Gesendet, erneut vorgemerkt oder fehlgeschlagen speichern
            else Gespeichertes PDF fehlt
                Worker->>DB: Fehlgeschlagen speichern, ohne Versand
            end
        end
    else Vorschau geändert oder Versand nicht zulässig
        App-->>Admin: Kein Auftrag. Vorschau oder Hinweise anzeigen
    end
```

„Gesendet“ bezeichnet die erfolgreiche Übergabe an den Mailserver, nicht die Zustellung im Postfach. Quellen: [Vorschau und Bestätigung](../../src/billing/email_views.py#L289-L359), [Outbox und PDF](../../src/billing/email_delivery.py#L297-L357), [SMTP und Versandstatus](../../src/billing/email_delivery.py#L464-L674), [Worker-Schleife](../../src/billing/management/commands/run_email_worker.py#L21-L44).

## UML-Sequenz: Hinweis auf eine neue Pflichtfassung

```mermaid
sequenceDiagram
    actor Leitung as Berechtigte Lagerverwaltung
    participant App as Django-Webdienst
    participant DB as Datenbank / Versionshinweise
    participant Worker as Optionaler Einwilligungs-Worker
    participant SMTP as Mailserver
    Leitung->>App: Fassung veröffentlichen
    App->>DB: Fassung in einer Transaktion veröffentlichen
    opt Verpflichtende Sorgeberechtigten-Erklärung mit Vorgänger
        App->>DB: Auftrag für Versionshinweise in derselben Transaktion anlegen
    end
    DB-->>App: Veröffentlichung gespeichert
    App-->>Leitung: Veröffentlichung bestätigt
    opt Optionaler Worker läuft und findet einen Auftrag
        Note over DB,Worker: Später im unabhängigen Worker-Lauf
        Worker->>DB: Auftrag abfragen und gebundene Kontakte ermitteln
        DB-->>Worker: Vorgemerkte Kontakte
        Worker->>DB: Gültigkeit und Kontaktbindung erneut prüfen
        DB-->>Worker: Aktueller Prüfstand
        alt Kontakt weiterhin zulässig
            alt SMTP nutzbar
                Worker->>SMTP: Neutralen Hinweis übergeben
                SMTP-->>Worker: Ergebnis der Übergabe
                Worker->>DB: Gesendet oder fehlgeschlagen speichern
            else SMTP nicht nutzbar
                Worker->>DB: Fehlgeschlagen speichern, ohne Versand
            end
        else Kontakt nicht mehr zulässig
            Worker->>DB: Übersprungen speichern, ohne Versand
        end
    end
```

Das Compose-Profil `consent-notices` steuert die Verarbeitung, nicht die Erstellung des Auftrags. Dieser Ablauf nutzt nicht den allgemeinen E-Mail-Worker. Quellen: [Veröffentlichung](../../src/billing/models.py#L745-L779), [Prüfung und Versand](../../src/billing/consent_publication_notifications.py#L243-L409), [Worker-Verarbeitung](../../src/billing/consent_publication_notifications.py#L412-L458), [Compose-Profil](../../docker-compose.yml#L252-L267).

Betrieb und Empfängerschutz: [Fachkarte Kommunikation](../domains/communication.md), [E-Mail](../../docs/email-delivery.md) und [PWA/Push](../../docs/pwa-push.md). Für Tests Zustellung simulieren. Keine SMTP-Zugänge, echten Empfängerdaten oder Gerätekennungen in Diagramme übernehmen.
