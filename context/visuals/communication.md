# Kommunikation: Dienste und Nachrichten

[Visuelle Übersicht](README.md)

**Stand:** 17.12.2026 gegen [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und vorhandene Testassertionen gelesen; keine Tests ausgeführt. Pfeile zeigen Datenflüsse, nicht garantierte Zustellung. Externe Dienste sind nur relevant, wenn sie konfiguriert sind.

```mermaid
flowchart LR
    R["Browser: Verwaltung, Kiosk, Elternportal"] -->|Webanfragen| A["Django-Webdienst"]
    A -->|ORM| DB[("Anwendungsdatenbank")]
    DB -->|Ausstehende Versandaufträge| E["E-Mail-Worker"]
    DB -->|Ausstehende Push-Nachrichten| P["Push-Worker"]
    DB -->|Aufträge für neue Pflichtversionen| C["Separater Einwilligungs-Worker, optional"]
    DB -->|Anfragen zur Wiederherstellung| W["Wiederherstellungs-Worker"]
    W -->|Kanalabhängige Aufträge| DB
    E -->|SMTP| S["Mailserver"]
    C -->|SMTP| S
    A -->|Einladung und Rückgabehinweis nach Commit| S
    P -->|Web Push| B["Browser-Push-Dienst"]
```

| Auslöser | Sender und Empfänger | Kanal und Zeitpunkt |
| --- | --- | --- |
| Information oder Rechnung nach Vorschau und Bestätigung | Berechtigte Lagerrolle für Information bzw. Admin für Rechnung → ausgewählte Empfänger im Lager bzw. Abrechnungslauf | E-Mail-Outbox; allgemeiner Worker versendet asynchron. [Information](../../src/billing/email_views.py#L139-L163), [Rechnung](../../src/billing/email_views.py#L289-L345) |
| Einladung zum Elternportal | Lagerverwaltung → zugeordneter Kontakt | E-Mail nach erfolgreichem Commit; kein allgemeiner Worker. [Einladungsversand](../../src/billing/consent_guardian_delivery.py#L288-L315) |
| Einreichung mit Korrekturbedarf | Fachprüfung → aktuell verifizierter, ursprünglich einreichender Kontakt bei unveränderter Adressbindung | Hinweis per E-Mail nach Commit; keine Benachrichtigung einer anderen Person und keine Zustellgarantie. [Rückgabe](../../src/billing/consent_review_notifications.py#L19-L48) |
| Fehlende Ersteinreichung oder neu veröffentlichte Pflichtversion | Erinnerungsbefehl bzw. separater Worker → jeweils zulässige gebundene Kontakte | Erinnerung nur manuell; neue Pflichtversion über ein optionales Compose-Profil. [Erinnerung](../../src/billing/management/commands/send_consent_reminders.py#L10-L24), [Versionshinweise](../../src/billing/consent_publication_notifications.py#L412), [Compose-Profil](../../docker-compose.yml#L252-L267) |
| Konto oder PIN wiederherstellen | Wiederherstellungsverarbeitung → aktives Konto bzw. berechtigte Person | Je nach nutzbarem Kanal E-Mail-Outbox oder Push; eigener Worker verarbeitet ausstehende Wiederherstellungsanfragen. [Kanalauswahl](../../src/billing/account_recovery.py#L194-L259), [Worker](../../docker-compose.yml#L222-L242) |
| Anmeldung eingereicht, Auslage eingereicht oder entschieden, Dienst oder Essensfrist | Fachereignis bzw. Erinnerungsroutine → betroffene berechtigte Verwaltungsrollen oder Teilnehmende | Asynchroner Web Push für passende registrierte Geräte und Kategorien. Der zentrale Kiosk hat keine Einstellungs- oder Registrierungsendpunkte für Push. [Fachereignisse](../../src/billing/notifications.py#L397-L449), [Fristen](../../src/billing/notifications.py#L581-L685), [Privat-/Zentral-Test](../../tests/test_notifications.py#L606-L625) |

Betrieb und Empfängerschutz: [Fachkarte Kommunikation](../domains/communication.md), [E-Mail](../../docs/email-delivery.md) und [PWA/Push](../../docs/pwa-push.md). Für Tests Zustellung simulieren. Keine SMTP-Zugänge, echten Empfängerdaten oder Gerätekennungen in Diagramme übernehmen.
