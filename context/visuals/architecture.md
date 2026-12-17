# Architektur und Betrieb

[Visuelle Übersicht](README.md)

Referenzarchitektur aus dem Repository. Sie zeigt nicht, welche Dienste in einer konkreten Installation aktiv sind.

```mermaid
flowchart LR
    B["Browser: Verwaltung, Kiosk, Elternportal"]
    R["Reverse Proxy falls eingerichtet"]
    AU["Authelia falls konfiguriert"]
    A["App: Gunicorn, Django WSGI"]
    D[("PostgreSQL 16")]
    F[("Persistente Medien und Backups")]
    W["Separate Betriebs- und Versand-Worker"]
    N["Hinweise zu Pflichtversionen: optionales Consent-Profil"]
    S["SMTP"]
    P["Web-Push-Dienst"]
    B -->|HTTPS in der Proxy-Variante| R
    R -->|Webanfragen| A
    R -.->|optionale Anmeldung| AU
    A -->|Daten und Versandaufträge| D
    A -->|Dateizugriff| F
    W -->|Aufträge und Betriebsdaten| D
    W -->|Sicherungen aus Backup-Diensten| F
    W -->|E-Mail-Versand| S
    W -->|Push bei aktivierter Funktion| P
    N -.->|eigene Aufträge| D
    N -.->|Versand separat vom allgemeinen Worker| S
```

- **Basis:** Das bereitgestellte Image startet Django per WSGI. Compose definiert App, PostgreSQL, persistente Datenträger und seine Betriebshelfer.
- **Nebenprozesse:** Compose definiert Updater, Abrechnungssicherung, Push-, E-Mail- und Kontowiederherstellungs-Worker. Push ist in der Referenzkonfiguration standardmäßig deaktiviert. Der zusätzliche Worker für Hinweise zu neuen Pflichtversionen benötigt sein eigenes Compose-Profil.
- **Externe Dienste:** Reverse Proxy und Authelia hängen von der Installation ab. SMTP und Web Push sind keine internen Compose-Dienste. Nicht jeder E-Mail-Pfad ist eine Warteschlange: Das Elternportal kann Einladungen direkt versenden. Siehe [Fachseite Kommunikation](../domains/communication.md).

**Quellen:** [Containerstart](../../Dockerfile#L58-L62), [WSGI-Einstieg](../../src/config/wsgi.py), [Compose: Datenbank und App](../../docker-compose.yml#L20-L92), [Compose: Worker](../../docker-compose.yml#L139-L270), [Betriebsdokumentation](../../docs/operations.html).
