# Zugang und Zustellung: Elternportal, Wiederherstellung und E-Mail

[Zurück zu den Prozessen](processes.md)

**Stand:** [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und vorhandene Testassertionen gelesen; keine App-Tests ausgeführt. Die Modelle sind nicht ausführbare Fachausschnitte. Sie zeigen keine Eigenschaften einer konkreten Installation.

## Elternzugang: Zuordnung, Einladung und Widerruf

![BPMN: Elternzugang: Zuordnung, Einladung und Widerruf](bpmn/guardian-access.svg)

[Bearbeitbares BPMN-Modell](bpmn/guardian-access.bpmn)

E-Mail-Erreichbarkeit und fachlich bestätigte Zuordnung bleiben getrennt. Fehler beim Versand können die neu erzeugte Einladung widerrufen. Neue Einladungen und manuelle Erinnerungen sind verschiedene Aktionen. Erinnerungen erzeugen keinen neuen Link oder Code. Für neue Pflichtfassungen gibt es einen getrennten optionalen Worker, der die Kontakte erneut prüft. Eine widerrufene Zuordnung darf nicht durch einen alten Zugang wieder aufleben.

[Kontaktzuordnung und Widerruf](../../src/billing/consent_guardians.py#L118-L244), [Einladung und Fehlerpfad](../../src/billing/consent_guardian_delivery.py#L221-L319), [Einlösung und Portalzugang](../../src/billing/consent_guardian_portal.py#L51-L178), [Einreichung](../../src/billing/consent_guardian_portal.py#L371-L447), [Erinnerungen](../../src/billing/consent_reminders.py#L128-L257), [Optionaler Worker](../../src/billing/consent_publication_notifications.py#L243-L409), [Portalregressionen](../../tests/test_consent_guardian_portal.py).

## Wiederherstellung von Passwort oder Kiosk-PIN

![BPMN: Wiederherstellung von Passwort oder Kiosk-PIN](bpmn/account-recovery.svg)

[Bearbeitbares BPMN-Modell](bpmn/account-recovery.bpmn)

Die neutrale Rückmeldung bestätigt weder ein bestehendes Konto noch einen Versand. Vormerkung ist keine Zustellung. Ohne brauchbare Nachricht oder gültige Freigabe bleiben die Zugangsdaten unverändert. Gezeigt sind Passwort und persönliche Kiosk-PIN, nicht der gemeinsame Lager-PIN.

[Anfrage](../../src/billing/account_recovery.py#L194-L259), [Worker und Kanäle](../../src/billing/account_recovery.py#L266-L333), [Bestätigung und einmalige Nutzung](../../src/billing/account_recovery.py#L420-L524), [Regressionen Wiederherstellung](../../tests/test_account_recovery.py#L573-L649).

## E-Mail-Outbox: Zustellung und Wiederholung

![BPMN: E-Mail-Outbox: Zustellung und Wiederholung](bpmn/email-outbox.svg)

[Bearbeitbares BPMN-Modell](bpmn/email-outbox.bpmn)

Die Darstellung zeigt den Versand nach Übernahme eines zulässigen Auftrags. Ein Verbindungsfehler kann schon vor dem Lesen des Rechnungs-PDF auftreten. Ein fehlendes fest gespeichertes Rechnungs-PDF wird nicht neu erzeugt; für den manuellen Wiederholungsversuch ist dann eine neue Vorschau mit Bestätigung nötig. Ein vorübergehender SMTP-Fehler kann nur mit verbleibenden Versuchen erneut eingeplant werden. Als versandt markiert bedeutet SMTP-Übergabe, keinen bestätigten Eingang. Der freiwillige Worker für neue Einwilligungsfassungen ist nicht Teil dieses Ablaufs.

[Manuelle Wiederholung](../../src/billing/email_delivery.py#L395-L435), [Fehlerbehandlung, Versuch und Wiederholung](../../src/billing/email_delivery.py#L488-L637), [Versandbestätigung und Vorschau](../../src/billing/email_views.py#L289-L345).
