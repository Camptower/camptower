# Kernprozesse: Anmeldung, Pflichten und Abrechnung

[Visuelle Übersicht](README.md)

**Stand:** 17.12.2026 gegen [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und vorhandene Testassertionen gelesen; keine App-Tests ausgeführt.

Notation: [OMG BPMN 2.0.2](https://www.omg.org/spec/BPMN/2.0.2/). Die Modelle sind nicht ausführbar und bilden ausgewählte Abläufe ab, keine vollständigen Zustandsmaschinen. Die durchgezogenen Pfeile zeigen die Reihenfolge innerhalb eines Pools. Der gestrichelte Pfeil zeigt eine Nachricht zwischen zwei Pools. Eine Raute mit X zeigt eine Entscheidung.

## Lageranmeldung

![BPMN: Selbstregistrierung und Freigabe](bpmn/registration.svg)

[Bearbeitbares BPMN-Modell](bpmn/registration.bpmn)

Bei freigeschalteter Selbstregistrierung und gültigem Lagerzugang reicht die Person einen Antrag ein. Die Bearbeitung prüft ihn. Die Freigabe setzt eine gesetzte PIN und bestätigte Preisangaben voraus. Eine Ablehnung entfernt den Antrag. Das Diagramm zeigt keinen Verwaltungsimport.

[Registrierung und Entscheidung](../../src/billing/views.py#L1206-L1271), [Selbstregistrierung](../../src/billing/views.py#L2712-L2779).

## Kiosk und Einwilligungen

![BPMN: Wartung, Pflichtprüfung am Kiosk und Eingang eines Elternnachweises](bpmn/kiosk-consent.svg)

[Bearbeitbares BPMN-Modell](bpmn/kiosk-consent.bpmn)

Wartung hat Vorrang. Die Zugangskontrolle prüft einen späteren Aufruf nach dem manuellen Ende der Wartung neu. Bei offenen Pflichten bleiben Regeln und Unterlagen erreichbar; normale Kioskfunktionen bleiben gesperrt. Die Zugangsprüfung im Diagramm zeigt den Fall mit gültigem Zugang und bestätigter Identität.

Der verifizierte Elternkontakt reicht separat im Elternportal ein. Der zweite dargestellte Ablauf beginnt mit dem Eingang dieses Nachweises. Teilnehmende können eigene Erklärungen im Kiosk einreichen, wenn die Fachregel dies erlaubt; dieser Weg ist nicht als eigener Ablauf modelliert. Eine Genehmigung hebt keine weiteren offenen Pflichten auf.

[Sperrreihenfolge](../../src/billing/kiosk_access.py#L138-L168), [Fachprüfung](../../src/billing/consent_admin.py#L611-L683), [Regression für beide Kiosk-Modi](../../tests/test_kiosk_maintenance.py#L117-L154).

## Gemeinschaftsauslage und Abrechnung

![BPMN: Auslagenprüfung, versionierter Abrechnungslauf, Export und Rechnungsversand](bpmn/expenses-settlement.svg)

[Bearbeitbares BPMN-Modell](bpmn/expenses-settlement.bpmn)

Die Prüfung einer Auslage, die Erstellung eines Abrechnungslaufs sowie Export und E-Mail-Freigabe sind getrennte Vorgänge. Die aktuelle Abrechnung umfasst auch Buchungen und Zahlungen. Ein historischer Export liest den gespeicherten Stand, nicht später geänderte Preise. Für E-Mail setzt das Diagramm gültige Empfänger, aktivierten Versand und eine gültige Vorschau voraus; es endet mit der Warteschlange, nicht mit der Zustellung.

[Auslagenprüfung](../../src/billing/views.py#L2368-L2417), [Abrechnungslauf](../../src/billing/services.py#L2508-L2551), [historische Exporte](../../src/billing/views.py#L1541-L1558), [Rechnungsvorschau und Versandbestätigung](../../src/billing/email_views.py#L289-L345), [Regression für Versionen und Snapshots](../../tests/test_settlement_runs.py#L18-L39).

## Abdeckung

| Bereich | Modellierte Abläufe |
| --- | --- |
| Kernprozesse auf dieser Seite | Selbstregistrierung; Kiosk und fachliche Prüfung eines Elternnachweises; Gemeinschaftsauslage und Abrechnung |
| [Lageralltag](processes-camp-operations.md) | Essensfristen, Versandmarke und Wiederöffnung; Anwesenheit; Dienstvergabe und Tausch; Kioskbuchung und separat erfasste Zahlung |
| [Verwaltung](processes-admin-exports.md) | Teilnehmerimport mit Vorschau und Bestätigung; KJFP-Vorabprüfung und Export |
| [Zugang und Zustellung](processes-access-communication.md) | Elternkontakt, Einladung, Einlösung und Widerruf; Wiederherstellung von Passwort und Kiosk-PIN; E-Mail-Outbox und Wiederholung |

Nicht im BPMN-Modell: vollständige Varianten von Einwilligung und Versionswechsel, Erinnerungen als eigener Ablauf, Vorlagenverwaltung für Dienste, Zahlungsrückabwicklung und Auszahlungen sowie externe Zahlungsabwicklung. Weitere Umsetzungsdetails stehen in den verlinkten Quellen.

Bei Änderungen die BPMN-Datei und ihre SVG-Vorschau zusammen pflegen. Die Vorschau zeigt dieselben Knoten, Kanten und Positionen wie die Diagrammdaten im XML.
