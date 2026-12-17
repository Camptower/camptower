# Kernprozesse: Anmeldung, Pflichten und Abrechnung

[Visuelle Übersicht](README.md)

**Stand:** 17.12.2026 gegen [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und vorhandene Testassertionen gelesen; keine Tests ausgeführt. Ausgewählte Fachabläufe, keine vollständigen Zustandsmaschinen.

## Registrierung, Einwilligung und Kiosk

```mermaid
flowchart TD
    A["Lager mit freigegebener Selbstregistrierung und gültigem Lagerzugang"] --> B["Person reicht Registrierung ein"]
    B --> C["Antrag wartet auf Prüfung"]
    C -->|Zugelassene Rolle lehnt ab| D["Antrag entfernt"]
    C -->|Zugelassene Rolle gibt mit PIN und Preisangaben frei| E["Person registriert"]
    E --> K["Kioskzugang und Identität prüfen"]
    K --> M{"Wartung aktiv?"}
    M -->|Ja| N["Wartungshinweis; Kiosk gesperrt"]
    N -->|Nach manuellem Ende| K
    M -->|Nein| F{"Pflichtanforderung offen?"}
    F -->|Nein| G["Reguläre Kioskfunktionen nach den geltenden Regeln"]
    F -->|Ja| H["Normale Kioskfunktionen gesperrt; Regeln und Unterlagen erreichbar"]
    H -->|Eigene Einreichung möglich| I["Teilnehmende reichen ein"]
    H -.->|Bei Elternnachweis| P["Verifizierter Elternkontakt reicht separat im Elternportal ein"]
    I --> J["Einreichung wartet auf Fachprüfung"]
    P --> J
    J -->|Korrektur nötig| H
    J -->|Genehmigt| K
```

Der Ablauf zeigt Selbstregistrierung, nicht Verwaltungsimport. Die Eltern-Einreichung läuft im eigenen Portal; die Wartungsaussage bezieht sich nur auf den Kiosk. Eine Genehmigung hebt keine weiteren offenen Pflichten auf. [Registrierung und Entscheidung](../../src/billing/views.py#L1206-L1271), [Selbstregistrierung](../../src/billing/views.py#L2712-L2779), [Sperrreihenfolge](../../src/billing/kiosk_access.py#L138-L168), [Fachprüfung](../../src/billing/consent_admin.py#L611-L683), [Regression für beide Kiosk-Modi](../../tests/test_kiosk_maintenance.py#L117-L154).

## Gemeinschaftsauslage und Abrechnungslauf

```mermaid
flowchart LR
    X["Gemeinschaftsauslage eingereicht"] --> Y{"Berechtigte Rolle prüft"}
    Y -->|Abgelehnt| Z["Abgelehnt; keine Freigabe zur Umlage"]
    Y -->|Genehmigt| U["Auslage nach gewählter Regel zuordnen"]
    U --> V["Aktuelle Abrechnung"]
    Q["Buchungen und Zahlungen"] --> V
    V -->|Admin erstellt Abrechnungslauf| S["Versionierte Snapshots pro Person"]
    S --> T["Historischer Export"]
    S -->|Admin bestätigt Rechnungsvorschau| E["E-Mail-Aufträge mit Rechnungs-PDF"]
```

Prüfung einer Auslage, Erstellung eines Abrechnungslaufs sowie E-Mail-Freigabe sind getrennte Schritte. Ein historischer Export liest den gespeicherten Stand, nicht später geänderte Preise. [Auslagenprüfung](../../src/billing/views.py#L2368-L2417), [Abrechnungslauf](../../src/billing/services.py#L2508-L2551), [historische Exporte](../../src/billing/views.py#L1541-L1558), [Rechnungsvorschau und Versandbestätigung](../../src/billing/email_views.py#L289-L345), [Regression für Versionen und Snapshots](../../tests/test_settlement_runs.py#L18-L39).
