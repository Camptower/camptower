# Architektur: Komponenten und Betrieb

[Visuelle Übersicht](README.md)

Zwei Sichten beantworten unterschiedliche Fragen. Die Trennung orientiert sich am Sichtkonzept aus [ISO/IEC/IEEE 42010:2022](https://www.iso.org/standard/74393.html). Sie ist kein Nachweis einer Normkonformität.

## Komponentensicht

Für Entwicklung und Review: Welche Bausteine haben welche Abhängigkeiten?

![UML-Komponentendiagramm für Webanwendung, Persistenz und Versand](assets/components.svg)

Gestrichelte Pfeile zeigen Abhängigkeiten und keine zeitliche Abfolge. Die E-Mail-Funktion kann auch direkt über SMTP versenden, etwa bei einer Eltern-Einladung. Der separate Worker für Pflichtversionen benötigt sein eigenes Compose-Profil. Der allgemeine E-Mail-Worker und der Push-Worker erfüllen andere Aufgaben. Einzelne Kommunikationswege stehen in der [Kommunikationsmatrix](communication.md).

[Bearbeitbare PlantUML-Quelle](assets/components.puml)

## Verteilungssicht

Für Betrieb: In welchen Laufzeitumgebungen laufen App, Datenbank und Worker? Was bleibt außerhalb des Compute-Stacks?

![UML-Verteilungsdiagramm der Compose-Referenz und externer Laufzeitumgebungen](assets/deployment.svg)

Die Sicht zeigt die Compose-Referenz, keine konkrete Produktionsinstallation. Reverse Proxy und Authelia hängen von der Installation ab. Push ist in der Referenzkonfiguration standardmäßig aus. Das Diagramm gruppiert Worker, statt jeden Container einzeln zu zeigen; Compose definiert außerdem Updater und Abrechnungssicherung. Datenbank, Medien und Sicherungen liegen auf persistentem Speicher. Rollen und Prozesse stehen im [Kontextindex](../index.md).

[Bearbeitbare PlantUML-Quelle](assets/deployment.puml)

Die SVGs sind lokale statische Vorschauen. Bei Änderungen an einer PlantUML-Quelle aktualisiere und prüfe auch ihre Vorschau.

**Repo-Quellen:** [Containerstart](../../Dockerfile#L58-L62), [WSGI-Einstieg](../../src/config/wsgi.py), [Compose: Datenbank und App](../../docker-compose.yml#L20-L92), [Compose: Worker](../../docker-compose.yml#L139-L270), [Betriebsdokumentation](../../docs/operations.html).
