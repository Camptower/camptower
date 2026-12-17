# Visuelle Übersicht

[Zurück zum Kontextindex](../index.md)

| Frage | Ansicht |
| --- | --- |
| Welche Komponenten und Worker arbeiten zusammen? | [Architektur und Betrieb](architecture.md) |
| Welche Modelle hängen zusammen? | [Datenbankstruktur in drei Fachausschnitten](database.md) |
| Wer sendet was, an wen und wann? | [Kommunikationsmatrix und Nachrichtenflüsse](communication.md) |
| Wie laufen Anmeldung, Pflichten und Abrechnung ab? | [Kernprozesse](processes.md) |

Die Diagramme sind Ausschnitte aus dem Repository, keine vollständige Bestandsaufnahme einer Installation. Wenn sich eine gezeigte Fachregel oder Verbindung ändert, aktualisiere nur das betroffene Diagramm mit dem PR. Verbindlich bleiben Code, Modelle und die zugehörigen Tests.

## Notation

- **Architektur:** Komponenten und Betriebsdienste. Die Ansicht ist kein formales C4-Modell.
- **Datenbankstruktur:** ER-Diagramme mit Crow’s-Foot für Kardinalitäten.
- **Kommunikation:** Matrix nach Akteur, Auslöser, Kanal und Empfänger, ergänzt durch einen Nachrichtenfluss.
- **Prozesse:** Nicht ausführbare Modelle nach [OMG BPMN 2.0.2](https://www.omg.org/spec/BPMN/2.0.2/) mit SVG-Vorschau. Die [Abdeckung](processes.md#abdeckung) nennt die noch nicht modellierten Abläufe.
