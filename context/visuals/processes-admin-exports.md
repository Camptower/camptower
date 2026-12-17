# Verwaltung: Teilnehmerimport und Förderexport

[Zurück zu den Prozessen](processes.md)

**Stand:** [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und vorhandene Testassertionen gelesen; keine App-Tests ausgeführt. Die Modelle sind nicht ausführbare Fachausschnitte. Sie zeigen keine Eigenschaften einer konkreten Installation.

## Teilnehmerimport: Vorschau und Bestätigung

![BPMN: Teilnehmerimport: Vorschau und Bestätigung](bpmn/participant-import.svg)

[Bearbeitbares BPMN-Modell](bpmn/participant-import.bpmn)

Wechsel der Datei startet mit einer neuen Vorschau. Die Bestätigung ist an Lager und Benutzer gebunden und kann ablaufen. Fehlerhafte Zeilen bleiben draußen; nur Admins dürfen Admin-Felder übernehmen. Die Bestätigung kann null gültige Zeilen ergeben.

[Zugriff und Vorschau](../../src/billing/views.py#L2427-L2469), [Validierung und Speicherung](../../src/billing/importers.py#L511-L669), [Regressionen Import](../../tests/test_importers.py), [Regression für Feldberechtigungen](../../tests/test_kjfp_export.py).

## KJFP: Vorabprüfung und Export

![BPMN: KJFP: Vorabprüfung und Export](bpmn/kjfp-export.svg)

[Bearbeitbares BPMN-Modell](bpmn/kjfp-export.bpmn)

Auch die Vorabprüfung ist auf Admins und Superuser beschränkt. Fehlende oder nicht vollständig lesbare Belege führen zu Hinweisen, nicht zu einer Exportsperre. Genehmigte Ausgaben ohne passende KJFP-Kostenstelle sind gesondert sichtbar; ihre Belege landen nicht in der Sammlung.

[Berechtigung und Downloads](../../src/billing/kjfp_views.py), [Bericht und Belegsammlung](../../src/billing/kjfp.py#L1014-L1093), [ZIP und unlesbare Belege](../../src/billing/kjfp_export.py#L844-L907), [Regressionen für Zugriff und Bundle](../../tests/test_kjfp_export.py).
