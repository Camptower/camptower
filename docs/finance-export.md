# Finanzdaten eines Lagers exportieren

Öffne **Finanzen → Abrechnungsläufe und Kostenstellen → Finanzdaten exportieren**. Wähle beide Grenztage einschließlich. Voreingestellt ist das Kalenderjahr des Lagers. Für Vorauszahlungen oder spätere Erstattungen den Zeitraum entsprechend anpassen. Admins und Bearbeiter erhalten Excel. Nur Admins können zusätzlich einen Buchungsstapel herunterladen. Der Download ändert keine Datensätze und führt keine Übertragung aus. Wer eine Datei erneut importiert, kann doppelt buchen.

## Gemeinsamer Extrakt 1.0

Der [Datenvertrag](../src/billing/finance_export.py) trennt Fachlogik und Dateiformat. Die frei lesbare Kurzbeschreibung von [ISO 21378:2019](https://www.iso.org/standard/70823.html) beschreibt systemübergreifende Begriffe für Buchhaltungsdaten. [ISO/TS 21377:2023](https://www.iso.org/standard/81233.html) behandelt XML, JSON und CSV und nennt XML- und JSON-Schemata sowie Beispiele. Dieses lokale Modell orientiert sich an der Trennung. Eine Prüfung anhand der vollständigen Normtexte und Schemata steht aus. Es gibt keinen ISO-Konformitätsnachweis. Ein späterer JSON-Adapter kann dieselben Zeilen mit ISO-Datum und exakten Dezimalzeichenfolgen serialisieren.

| Feld | Inhalt |
| --- | --- |
| schema_version, camp_id | Version des Datenvertrags und interne Lager-ID |
| period_start, period_end | Lokale Kalendertage einschließlich beider Grenzen |
| currency, amount | EUR und vorzeichenbehafteter Decimal-Betrag in Cent-Genauigkeit |
| id, kind, category | Zeilenkennung, Vorgangsart und fachliche Untergruppe für die Kontierung |
| date, reference, related_id | Wirksamkeitstag, Belegreferenz und Bezug zur Datenquelle |
| description, cost_center | Bezeichnung und gegebenenfalls historische CampTower-Kennung |
| totals | Summen je Vorgangsart sowie Nettozahlungsbewegung |

Excel enthält die Blätter „Summen“ und „Buchungen“. Forderungen nach Förderung und Ausgaben stehen getrennt von Zahlungen. Eine Zahlung gleicht eine Forderung aus. Sie erhöht den Erlös kein zweites Mal. Auslagen und deren Umlagen bilden unterschiedliche Sachverhalte. Auslagen sind negativ, Umlagen sind Forderungen. Die Nettozahlungsbewegung umfasst Zahlungseingänge, deren signierte Korrekturen und negative Guthabenauszahlungen. Nicht alle Auslagen sind bereits über die Lagerkasse geflossen. Insbesondere ergibt die Summe aller Zeilen keinen Kassenbestand.

Der Export zeigt den aktuellen Abrechnungsstand. Bei automatischen Preisregeln ohne Belegdatum dient das Lagerende als Stichtag. Fehlt es, muss es vor dem Export hinterlegt werden. Eine unveränderliche frühere Abrechnung steht nur im jeweiligen gespeicherten Lauf. Bei maschinell erzeugten Kiosk-Buchungen für Familienmitglieder und verknüpfte Teilnehmer verwendet der Export die nicht personalisierte Artikelbezeichnung statt des automatisch angehängten Namens. Neue Buchungs-Audits sichern die kanonische Bezeichnung. Für ältere Auditstände ohne diese Bezeichnung darf nur ein exakt belegter historischer Namenszusatz entfallen; wenn die Zuordnung unklar ist, bricht der Export mit der Buchungsreferenz ab. Der Export filtert keine beliebigen manuell eingetragenen Beschreibungen, Regelbezeichnungen oder Freitexte. Diese vor der Weitergabe auf personenbezogene Angaben prüfen.

## DATEV einrichten

Eine fachkundige Person muss Konten, Gegenkonten, Steuerschlüssel und Kostenrechnung mit dem Mandat abstimmen. Ohne gespeichertes Lagerprofil gilt weiter der Eintrag für genau dieses Lager in `DATEV_EXPORT_CONFIG`. Fehlt die Kontierung, bleibt Excel verfügbar. Bei der Installation wird nichts übernommen.

### Lagerprofil prüfen und aktivieren

1. Öffne im gewünschten Lager **Finanzdaten exportieren → DATEV-Profil verwalten**. Nur aktive Superuser können Profile und deren Verlauf einsehen oder ändern. Das Downloadrecht der Gruppe Admin reicht dafür nicht aus.
2. Wähle **Übernahme prüfen** für eine Kopie des externen Profils oder erfasse Buchungskopf und Regeln im Formular und wähle **Vorschau prüfen**. Der Editor fasst bis zu 89 Regeln innerhalb des Django-Feldlimits. Größere Profile lassen sich vollständig aus der Umgebung übernehmen und dort zur erneuten Übernahme vorbereiten.
3. Prüfe Lager-ID, Mandant, Wirtschaftsjahr und jede Zuordnung. Vergleiche sie mit der bisherigen Kontierung, soweit diese gültig ist. Jede Aktivierung ersetzt das gesamte Profil. Die Vorschau prüft auch unbenutzte Regeln und Überschneidungen. Ob alle Buchungen des gewählten Zeitraums abgedeckt sind, prüft der Download.
4. Bestätige die Prüfung und gib innerhalb von fünf Minuten dein aktuelles lokales Passwort ein. Erst **Profil aktivieren** speichert die Revision. Bei zwischenzeitlichen Änderungen den aktuellen Stand laden und neu prüfen. Auch ein veraltetes Downloadformular muss neu geladen werden.

Die jüngste Revision gilt sofort für neue DATEV-Downloads des Lagers, auch wenn der gewählte Zeitraum in der Vergangenheit liegt. Ein aktives Lagerprofil hat Vorrang vor der Umgebung. Bei beschädigtem Profil bricht der Export ab. Früher heruntergeladene Dateien und gespeicherte Abrechnungen bleiben unverändert. Der Verlauf zeigt Zeitpunkt, Benutzer-ID, Aktion und die jeweils gespeicherte Kontierung. Er ist kein Archiv heruntergeladener Dateien.

### Zur externen Konfiguration zurückkehren

Wähle **Rückkehr zur Umgebung prüfen**. Kontrolliere die angezeigte externe Kontierung und bestätige **Zur Umgebung zurückkehren** mit dem lokalen Passwort. Eine fehlende, ungültige oder inzwischen geänderte Quelle kann nicht bestätigt werden. Die Revision protokolliert die Rückkehr. Sie enthält keine Kopie der externen Werte. Spätere Änderungen an der Umgebung wirken nach einem Neustart aller Webprozesse. Halte die Konfiguration aller Instanzen identisch.

Die Migration `0120_datev_profile_revision` legt nur die leere Verlaufstabelle an. Vor der ersten Aktivierung müssen alle Webprozesse das neue Verfahren unterstützen. Ältere Versionen lesen ausschließlich die Umgebung. Die Anwendung schützt auch inaktive Lager mit Verlauf vor Löschung. Die Rückkehr zur Umgebung bewahrt die Historie. Ein Datenbankrückbau auf `0119` ist nur bei leerer Verlaufstabelle möglich.

### Format der externen Konfiguration

Hinterlege im Webprozess die Umgebungsvariable `DATEV_EXPORT_CONFIG` als JSON-Objekt mit der dezimalen Lager-ID als Schlüssel. Für jedes Lager gelten genau ein Kopf und eine Liste von Regeln. Die folgenden Platzhalter sind absichtlich keine verwendbare Kontierung.

```json
{
  "<Lager-ID>": {
    "header": {
      "consultant_number": "<Beraternummer>",
      "client_number": "<Mandantennummer>",
      "fiscal_year_start": "2026-01-01",
      "account_length": 4,
      "batch_name": "Sommerlager 2026",
      "currency": "EUR",
      "chart_of_accounts": "42"
    },
    "rules": [{
      "kind": "payment",
      "category": "Bar",
      "account": "<Kassenkonto>",
      "counter_account": "<Verrechnungskonto>",
      "side": "S",
      "kost1_sphere": "<abgestimmte Sphäre>"
    }]
  }
}
```

Die Regel muss zu Art und Kategorie der Excel-Zeile passen. Eine leere Kategorie trifft nur auf Buchungen ohne Kategorie zu. Fehlt `cost_center_selector`, gilt die Regel für alle Kostenstellen. Der leere String steht für Buchungen ohne Kostenstelle. Jeder andere Wert bezeichnet eine konkrete CampTower-Kennung. Genau eine Regel muss passen. Eine allgemeine Regel und eine passende spezifische Regel sind mehrdeutig. `side` bezeichnet Soll (S) oder Haben (H) des Kontos für einen positiven Betrag. Negative Zeilen drehen die Seite um. `tax_key` setzt bei Bedarf explizit den vierstelligen BU-Schlüssel. Ohne Vorgabe bleibt er leer. Automatikfunktionen der Konten mit der Kanzlei klären.

Bei [SKR42](https://www.datev.de/web/de/unternehmen/loesungen/loesungen-fuer-branchen/vereine-stiftungen-ggmbhs) muss `kost1_sphere` die abgestimmte Sphäre berücksichtigen. [DATEV beschreibt die erste Stelle der Kostenstelle](https://www.datev.de/content/dam/markenassets/themen-und-produktgruppen/zielgruppen/mandant/unternehmer/branche/vereine%2C-stiftungen%2C-ggmbhs/19513_Musterauswertung%20aus%20der%20Kostenrechnung%20f%C3%BCr%20die%20Branche%20Vereine.pdf) mit den Kennzeichen 1 bis 4 und 9. `kost2_cost_center` setzt KOST2 separat. Eine CampTower-Kostenstelle wird nie automatisch als Sphäre übernommen.

Je Buchungsperiode eine Datei erzeugen und innerhalb des konfigurierten Wirtschaftsjahrs bleiben. Auch bei abweichendem Wirtschaftsjahr am 31. Dezember trennen: Das Belegdatum im Buchungsstapel enthält kein Kalenderjahr. Der DATEV-Adapter verweigert einen jahresübergreifenden Stapel; Excel bleibt für beide Jahre verfügbar. Vor dem Import Zeitgrenzen, Summen, offene Posten und Gegenkonten prüfen. [DATEV-Format](https://developer.datev.de/de/file-formats/details/datev-format) mit [EXTF-Kopf 700](https://developer.datev.de/de/file-formats/details/datev-format/format-description/header) und [Buchungsstapel 21, Version 13](https://developer.datev.de/de/file-formats/details/datev-format/format-description/booking-batch). Die Datei verwendet Semikolon, CRLF, Windows-1252 und positive Beträge mit Dezimalkomma. Kein Online-Dienst, keine Zertifizierung. Ein Probeimport im Zielmandat steht aus.

## Quellen und Grenzen

| Art | Kategorie | Bezugsdatum und Behandlung |
| --- | --- | --- |
| income | charge: plus Buchungsart | Ursprünglicher Leistungstag oder lokales Erstellungsdatum. Änderungen stornieren den alten Betrag am Änderungstag und buchen den neuen Betrag. Löschung und Wiederherstellung erzeugen jeweils eine Gegenbewegung. |
| income | drink: plus Getränkeart | Lokaler Buchungstag. Differenzen der kumulierten Gruppensumme verteilen die Rundung auf die Belege. |
| income | price_rule: plus Regel-ID | Aktuelle Regel für Teilnehmende oder Familienmitglieder zum Lagerende. |
| income | expense_allocation | Umlage mit Bezug zur Auslage und ihrer Kostenstelle. |
| expense | Auslagenkategorie | Nur genehmigte Auslagen. Zahltag, ersatzweise Freigabe- oder Erfassungstag. |
| payment, correction | Zahlart | Ursprüngliche Zahlung am Zahltag. Änderungen, Löschungen und Wiederherstellungen am lokalen Protokolltag. Für Korrekturen dieselben Konten und dieselbe positive Seite wie bei der ursprünglichen Zahlart hinterlegen. |
| payout | Auszahlungsart | Lokaler Auszahlungstag, negativer Betrag. |

Die Archivierung lässt vorhandene Einzelbelege, Umlagen und Zahlungen im Export. Die automatisch berechneten Pauschalen folgen der aktuellen Abrechnung aktiver Konten. Historische Förderberechtigungen werden im Buchungsprotokoll nicht eingefroren. Der Export rechnet mit der aktuellen Berechtigung. Bei unvollständigen Protokollketten mit Lagerbezug bricht er ab. Nach vollständiger Löschung aller Lagerbezüge lassen sich fehlende Belege keinem Lager sicher zuordnen.

Belegfeld 1 enthält etwa Z-00001 für Z#00001. Ist die ursprüngliche Referenz nicht als Belegfeld zulässig, erhält sie eine zulässige Ersatzkennung. Das erste Beleginfo-Paar bewahrt das Original. Tabellenkalkulationsformeln werden bei Textwerten neutralisiert. Bei nicht darstellbaren Zeichen und überlangen Texten bricht der DATEV-Export ab. Die Excel-Datei unterstützt Unicode.

## Stornos und Wiederherstellungen prüfen

Bei einer eigenen Kiosk-Stornierung ohne separates Partnerprotokoll bleibt der Löschzeitpunkt zunächst an der Buchung gespeichert. Vor der Wiederherstellung sichern die Admin-Funktion und der Wiederherstellungsdienst ihn im Feld `deleted_at` des unveränderlichen Vorher-Zustands. Der Export erfasst das Storno am lokalen Löschdatum und die Wiederherstellung am lokalen Protokolltag. Ein bereits durch das Kiosk- oder Buchungsprotokoll belegtes Storno zählt nur einmal. Bei erneutem Storno erhält die neue Bewegung eine eigene ID. Fehlt bei einer früheren Wiederherstellung jeder Nachweis für den Stornotag, bricht der Export mit der Buchungsreferenz ab. Auch nach erneutem Buchen einer administrativ wiederhergestellten Mahlzeit bleiben die erforderlichen Stornos erhalten. Preisänderungen und erneute Wiederherstellungen erweitern eine bestehende Auditkette. Änderungen im Django-Admin werden mit Vorher- und Nachher-Zustand atomar protokolliert. Die Auswertung verändert keine historischen Einträge.

Für Zahlungskorrekturen gilt die zum Vorgang protokollierte Zahlungsart. Bei einer Löschung ist das `before.method`, bei einer Wiederherstellung `after.method`. Die ursprüngliche Zahlungszeile verwendet den ältesten vollständig belegten Vorher-Zustand und dessen Zahltag. Änderungen im Django-Admin werden atomar als unveränderliche Vorher-/Nachher-Zustände protokolliert. Wenn Betrag, Zahltag oder Zahlungsart geändert werden, stehen am lokalen Änderungstag ein negatives Storno des alten und ein positiver Neuansatz des neuen Betrags. Der korrigierte Zahltag bleibt im Audit gespeichert; bereits exportierte frühere Zeiträume werden nicht rückdatiert. Reine Notizänderungen und Teilnehmerwechsel innerhalb desselben Lagers erzeugen keine Zahlungsbewegung. Hinterlege für jede verwendete Zahlungsart eine eigene passende Korrekturregel. Fehlt eine plausible, vollständige Auditkette, bricht der Export mit einer Referenz zur Zahlung ab und erfindet keine historischen Änderungszeitpunkte.

Lagerübergreifende Zahlungszuordnungen sind kein unterstützter Exportvorgang. Der Django-Admin protokolliert Änderungen der Zuordnung, aber bei widersprüchlicher Lagerzugehörigkeit verweigert der Export beide betroffenen Lager, damit ursprüngliche Beträge nicht unbemerkt verschwinden. Vor dem Export muss die Zahlung anhand der Audit-Referenz fachlich abgestimmt werden. Eine lagerübergreifende Umbuchung wird nicht automatisch erzeugt.
