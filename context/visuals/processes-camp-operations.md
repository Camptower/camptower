# Lageralltag: Verpflegung, Anwesenheit, Dienste und Buchung

[Zurück zu den Prozessen](processes.md)

**Stand:** [CampTower main](https://github.com/Camptower/camptower/tree/be19b5eca96a4fdbf5d5f9279dd7fbf5a5f5316a). Code und vorhandene Testassertionen gelesen; keine App-Tests ausgeführt. Die Modelle sind nicht ausführbare Fachausschnitte. Sie zeigen keine Eigenschaften einer konkreten Installation.

## Verpflegung: Fristen, Bestellung und Freigabe

![BPMN: Verpflegung: Fristen, Bestellung und Freigabe](bpmn/meal-order.svg)

[Bearbeitbares BPMN-Modell](bpmn/meal-order.bpmn)

Die Versandmarke erfasst eine bereits abgeschickte Bestellung; dieser Schritt sendet keine E-Mail. Die Rücknahme gilt für aktuelle oder zukünftige Lagertage. Das manuelle Öffnen oder Schließen gilt für das Abendessen. Eine wirksame Versandmarke bleibt vorrangig. Nach Rücknahme gelten der gespeicherte manuelle Status oder die Regelfrist wieder. Frühstück und Abendessen haben getrennte Regeln.

[Bestellstatus und Freigabe](../../src/billing/views.py#L4435-L4530), [Regelpriorität und Frist nach Rücknahme](../../tests/test_meal_booking_overrides.py#L26-L112).

## Anwesenheit: Check-in und Zählung

![BPMN: Anwesenheit: Check-in und Zählung](bpmn/attendance.svg)

[Bearbeitbares BPMN-Modell](bpmn/attendance.bpmn)

Gezeigt sind gültiger Kioskzugang und erlaubte Änderungen; Funktionen und Berechtigungen bleiben Voraussetzung. Eine ausdrücklich erfasste Tagesliste mit null Nächten ist gültig. Ohne diese Erfassung gilt die bisherige Nachtzahl.

[Check-in und Zielprüfung](../../src/billing/views.py#L3540-L3650), [Aufenthalt und Tagesdaten](../../src/billing/attendance.py#L38-L130), [Regression für null Nächte](../../tests/test_daily_attendance.py#L84-L109).

## Dienste: Eintragen und Tauschübernahme

![BPMN: Dienste: Eintragen und Tauschübernahme](bpmn/shift-assignment.svg)

[Bearbeitbares BPMN-Modell](bpmn/shift-assignment.bpmn)

Ein vorhandener eigener Dienst wird nicht erneut belegt. Bei einem vollen Dienst ersetzt die Übernahme eines offenen Tauschangebots die vorherige Belegung. Das Anbieten und Zurückziehen sind eigenständige Aktionen mit erneuter Prüfung. Mehrfachanmeldungen sind atomar; die Verwaltung von Vorlagen ist nicht dargestellt.

[Einzel- und Mehrfachanmeldung](../../src/billing/views.py#L5716-L5807), [Tausch und Widerruf](../../src/billing/views.py#L5824-L5892), [Atomare Belegung und Tauschtest](../../tests/test_kiosk_shifts.py#L646-L685), [Erfolgreiche Tauschübernahme](../../tests/test_kiosk_shifts.py#L839-L852).

## Kioskbuchung und separat erfasste Zahlung

![BPMN: Kioskbuchung und separat erfasste Zahlung](bpmn/kiosk-booking-payment.svg)

[Bearbeitbares BPMN-Modell](bpmn/kiosk-booking-payment.bpmn)

Buchende Person, Zielperson und belastetes Konto sind verschiedene Angaben. Eine gesperrte Position in einer Mehrfach-Essensbuchung darf keine Teilbuchung erzeugen. Zahlungserfassung ist eine getrennte Verwaltungsaktion am Teilnehmerkonto. Das Diagramm zeigt keinen externen Zahlungsvorgang und keine automatische Zahlung durch den Kiosk.

[Schnellbuchung](../../src/billing/views.py#L4702-L4830), [Essensbuchung und Speichersperren](../../src/billing/views.py#L5130-L5280), [Administrative Zahlungserfassung](../../src/billing/views.py#L1720-L1732), [Buchungsidentität](../../tests/test_kiosk.py#L2251), [Keine Teilbuchung](../../tests/test_kiosk.py#L2825).
