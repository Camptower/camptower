# Abgleich mit den CampTower-Vorlagen

Quelle ist [Stitch-Projekt 10047472687122415544](https://stitch.withgoogle.com/projects/10047472687122415544). Das neue CampTower-Design im Stitch-Projekt ersetzt das bisherige visuelle Konzept. Der zugeordnete neue Screen pro Ansicht und Gerätegröße ist maßgeblich, danach folgt das `DESIGN.md` im Projekt. Bestehende Komponenten bleiben dort, wo sie mit dem neuen Konzept übereinstimmen. Fehlt eine exakte Vorlage, gilt als Nächstes ein passendes Muster des neuen Konzepts. Eine neue Vorlage im selben Projekt ist erst nötig, wenn ein solches Muster fehlt. Funktionen, Rollen, Zustände und Daten bleiben auch bei fehlender Vorlage verfügbar. Die App-Aufnahmen verwenden synthetische Lager- und Kontodaten. Das Logo hat denselben Git-Blob wie `public/favicon.svg` in `Camptower/camptower.com`.

## Überarbeitete Ansichten im Draft

| Ansicht | Stitch-Screen | Prüfung in der App |
| --- | --- | --- |
| Lagerübersicht | `node_16575472322395816165`, mobil `node_4320142381498204411` | Kontext im Header, Seitenleiste am Rand, Konto am unteren Rand, vier Kennzahlen, Auswahl und Suche über der Tabelle. Zusätzliche Abrechnungswerte bleiben aufklappbar. |
| Lagerliste | `node_18099243520767366769`, mobil `node_11850300215730521480` | Kartenraster mit der gemeinsamen Verwaltungsseitenleiste am Desktop, Suche und Sortierung über den Karten, bestehende Ziele für die jeweiligen Rollen. |
| Verwaltungsnavigation | `node_2258941356605568230`, mobil `node_7644217041665680256` | Neue Vorlagen im selben Projekt. Lagerregeln und Unterlagen nach Teilnehmenden, KJFP unter Berichte und Downloads. Die mobile Leiste bleibt am unteren Bildschirmrand. |
| KJFP-Export und Vorab-Prüfung | `node_2540349706232290438`, mobil `node_13674150878564804684` | Neue Vorlagen im selben Projekt. Download-Leiste, Kennzahlen, kompakte Statuszeilen und geteilte Kostenansicht. Die App behält die vollständigen Beleg- und Teilnahmelisten sowie die tatsächliche Zuschussberechnung. |
| Teilnehmerverwaltung | `node_16361899190574285263`, mobil `node_4899659998631502666` | Person und Status in einer Zelle, Aufenthalt und PIN-Status nur mit Verwaltungsberechtigung, klarer Verwalten-Zugang. |
| Nutzerverzeichnis | `node_18128573611485072060` | Globaler Kopf, Suche, kompakte Identitäts- und Rollenspalten, vorhandene Aktionen für Bearbeitung, Kennwort und Entsperrung. |
| Einreichungen | `node_10419971919089171800`, `node_2258941356605568230`, mobil `node_2712849890640404862` | Echte Zähler für aktuellen Prüfstand, Export und Regeln im Kopf. Gegenstand, Fassung, Prüfaktion und Verlauf bleiben pro Einreichung zugänglich. Die Prüfliste nutzt weiterhin aufklappbare Karten, mit sichtbaren Details zur Herkunft und Berechtigung. |
| Anmeldung | `node_3765208795769440323`, dunkel `node_17345869126195791447` | Zentrierte 448px-Karte mit Logo, Kennwort, Wiederherstellung und optionalem Passkey. Der tatsächliche Login unterstützt Benutzername und E-Mail. |
| SMTP | `node_12691118945870223961` | Konfiguration und Verbindungstest im 3:2-Raster, untereinander auf kleinen Bildschirmen. Testergebnis basiert auf gespeichertem Zeitstempel. |
| Rechtstexte | `node_6461123433626281769`, Desktop-Raster aus `node_10690963300505564476` | Vorschau und Editor pro Dokument, explizite Beispielübernahme pro Dokument, veröffentlichter Status basiert auf gespeichertem Inhalt. |
| Offline | `node_15405931217189857364`, dunkel `node_875968379310870993` | Zentrierte Rückfallkarte im passenden Farbschema mit erneuter Navigation. Der Browser-Test ruft die Seite über den Service Worker auf. |
| PIN-Anmeldung im Kiosk | `node_10537470429176962305` | Logo und Einstieg über der PIN-Eingabe, Nummernfeld darunter. Die PIN bleibt maskiert und über die Tastatur bedienbar. Hilfe und App-Einstellungen folgen dem Formular. |
| Kiosk-Abrechnung | `node_16235806973779013210` | Schließen steht auf Mobile neben der Überschrift. Abrechnung und PDF-Aktionen behalten ihre Zugriffsvoraussetzungen. |

## Weitere Oberflächen und ihre Stitch-Zuordnung

Die fünf Teilprüfungen haben bestehende App-Aufnahmen und Templates mit dem Stitch-Inventar verglichen. Die Übersicht hält die Zuordnungen fest. Die abschließende Entscheidung über die verbleibenden Abweichungen steht unter „Abschluss der visuellen Nacharbeit“.

| Oberfläche | Vorlagen im Projekt und verbleibender Abgleich |
| --- | --- |
| Teilnehmerverwaltung, Detail, Buchungen, Ein-/Auszahlungen, Archiv | `node_16361899190574285263`, `node_4899659998631502666`, `node_2976091998046864059`. Buchungen und Zahlungseingänge folgen jetzt auf die Kennzahlen. Stammdaten bleiben rollenabhängig und weiter unten verlinkt. Separate Buchungs-, Zahlungs- und Auditabläufe erhalten ihre vorhandenen Einstiege. Dienststatus im Verzeichnis und seitlicher Zahlungseditor bleiben bewusst zurückgestellt. |
| Lager anlegen und bearbeiten, PIN, Nutzerfunktionen, Import und Auswertung | `node_6517782070082115548`, `node_8529695568829523054`, `node_9816859159196263647`, `node_7132402113345803466`, `node_16979918387318908708`, `node_3003394547426649178`. Die generischen Formulare nutzen das bestehende Verwaltungsraster. Die Importvorschau hat eine eigene Scrollregion. |
| Anwesenheit, Essen, Kalender, Dienstplan, Vorlagen, Dienst bearbeiten und Report | `node_11263507613059360273`, `node_4119674138745659014`, `node_5766521492612289029`, `node_16433149607708586569`, `node_13041789234481847120`, `node_2334160934080246284`, `node_5725111169200797267`, `node_4150132850943969003`. Die drei Essenskennzahlen sind angeglichen. Der Dienstplan behält seine Filter- und Sammelaktionen und nutzt den gemeinsamen Seitenkopf. |
| Preisregeln, Auslagen, Belege und Abrechnungsläufe | `node_13046573533898840049`, `node_16015001689181556272`, `node_10569134544661628528`, `node_15043890065285571638`, `node_13102485276743263899`, `node_14146406745288046720`, `node_10503722070814748308`. Der bestehende eigenständige Preisregel-Editor erhält den Bearbeitungsschritt. Auslagenprüfung und Abrechnungsdetail sind mit den vorhandenen Stitch-Zuordnungen abgeglichen. Auslagen zeigen Beleg und Umlage getrennter. Die Abrechnung zeigt unveränderliche Kennzahlen, eine eigene Tabelle und berechtigungsabhängige Versandaktionen. |
| Nutzer, eigene Profile, Passkeys und Kennwort-Wiederherstellung | `node_18128573611485072060`, P1-Profilvarianten, `node_5407067575740588854`, `node_3219852796602718`, `node_10525131775212483781`, `node_5386291393006377131`. Ersteinrichtung und Wiederherstellungszustände nutzen die bereits geprüfte gemeinsame Anmeldekarte. Passkeys teilen deren Feldlayout. Für Kontoanlage, Kontobearbeitung, Kennwortsetzung durch Leitung und Versandbestätigung fehlt eine exakte Zuordnung. Die Versandbestätigung verwendet deshalb die gemeinsame Karte. |
| Versand, Ankündigungen, Vorbestellung, Push, Updates, Einrichtung, Hilfe und 404 | `node_2714347168125697303`, `node_7238793859353201492`, `node_17492719594132958926`, `node_8066688549601872484`, `node_8705830977834640800`, `node_4961697243320231168`, `node_18333810108642302716`, `node_2837921004550265924`, `node_10975514254928693994`, `node_4602729449026536081`, `node_15054556745242121052`. Support und Systemansichten übernehmen den vorhandenen Seitenkopf und die 404-Seite die vorhandene Statuskarte. |
| Kiosk-Zugang, private Startseite, Zentral-Tablet, Mobilmenü, Vor-/Nachlager, deaktivierte Module, Wartung | `node_10537470429176962305`, `node_13242958034343578708`, `node_8474225942062131429`, `node_4886366754149304610`, `node_17522302820537830053`, `node_74564697081696184`, `node_17780404481862872281`, `node_17051829235404915629`. Die private Startseite nutzt Lager und Person in einer kompakten Kopfzeile, Logout oben, Mehr unten und ein zweispaltiges Getränkeraster auf Mobil. Getränkehilfe und Spendenaktion bleiben erreichbar. Essen und Dienste behalten ihre vorhandenen Kalender und Einstiege. Der aktuelle Abendessenstatus nutzt dieselben Lagertage und Buchungsdaten wie der bestehende Kalender. Der nächste freie Dienst wird angezeigt, sofern er im bestehenden Dienstplan zur Eintragung offen steht. Der Link führt zur regulären Buchung im Dienstplan, mit Prüfung der Kapazität beim Absenden. |
| Kiosk-Registrierung, Profil, Familie, PDF, Auslagen, Partner und App-Installation | `node_12925142815783956664`, `node_17312252268694962916`, `node_12374140985524703134`, `node_2394405213725881337`, `node_12925142815783958342`, `node_7980801617973570103`, `node_15565797096014379294`. Die schrittweise Registrierung und das kurze PDF-Fenster sind durch vorhandene Paketaufnahmen belegt. PDF- und Bildbelege teilen den gemeinsamen Dialograhmen. Die übrigen zustandsabhängigen Aktionen behalten ihre vorhandenen Dialoge. |
| Rechtliche öffentliche Seiten, unveröffentlichte Seiten und Fehler im Editor | `node_15784273747158570448`, `node_294860917162600634`, `node_2165007242975123229`, `node_2396101517820079658`, `node_9807178074163534624`. Der Editor zeigt eine fokussierte Fehlerzusammenfassung mit Links zu den betroffenen Feldern und erhält die eingegebenen Texte. |
| Unterlagen, Einwilligung, Papiernachweis, Elternkontakte, Einladungen, Korrekturen und Aufbewahrung | `node_1254069492453958641`, `node_4322434294431513833`, `node_5616989819254477397`, `node_2609972016635947890`, `node_7295479631302113642`, `node_5512100478681399848`, `node_9975721103584699336`, `node_3558716968095084518`, `node_3897917649478894206`, `node_3021881608298290097`. Elternkontakte trennen Erfassung und Kontaktkarten. Der Status bleibt je Kontakt sichtbar, auch ohne E-Mail-Adresse. Versand, Verifikation und Widerruf verwenden die bestehenden serverseitigen Voraussetzungen. Gemeinsame Dokumentvorschauen verwenden den angeglichenen Dialograhmen. Spezialisierte Nachweiszustände bleiben bestehen. |
| Technischer Django-Admin, generische 403/500 und weitere technische Zwischenzustände | Keine exakte Stitch-Zuordnung bestätigt. |

Der [Abgleich zu N9](n9/README.md) ergänzt die Zuordnung für Rundmails, Abrechnungsläufe und Versandaufträge. Er zeigt die bewusste Auswahl und die getrennte Bestätigung für E-Mail, Push, Kiosk-Aushang und Rechnungs-PDFs.

## Stichproben im laufenden Build

Chromium hat 47 Einstiege bei 1280 und 390 Pixeln ausgeführt. Die 94 Layoutprüfungen meldeten weder horizontales Scrollen auf Dokumentebene noch JavaScript-Fehler. Der absichtlich ungültige Pfad zeigte die 404-Ansicht. Der Kiosk-Hilfeaufruf erreichte ohne Lagerzugang die Zugangsschranke. Die Neuanlage von Schichtvorlagen öffnete die gemeinsame Vorlagenansicht.

Chromium und WebKit haben Kartenliste, Lagerübersicht, Gruppen für Lagerregeln und Tastaturbedienung der Navigation geprüft. Die KJFP-Browserprüfung hat die echte Excel-Arbeitsmappe und das ZIP-Paket heruntergeladen und die Dateisignaturen geprüft. Die Einreichungsprüfung hat Filter und Fokus über zehn Entscheidungen verfolgt. Der Offline-Test hat den Service Worker und dessen Fallback verwendet.

## Nacharbeit am bestehenden Draft

Teilnehmerdetail, private Kiosk-Startseite und Wiederherstellungsanfrage wurden bei 1280 × 1024 und 390 × 884 in der laufenden App aufgenommen. Die Teilnehmerseite behält direkte, separate Einstiege für Buchung und Zahlung. Das verhindert doppelte Formulare für denselben Vorgang und erhält die serverseitige Fehler- und Berechtigungsbehandlung. Die zentrale Kioskvariante sowie das Vor- und Nachlager behalten ihre spezialisierten Navigationspfade. Das private Mehr-Menü enthält weiterhin Farbschema und Kontrast. Systemseiten teilen das Kartenlayout mit der Anmeldung. Die vorhandene Formvalidierung und die Einmal-Link-Weiterleitungen bleiben im Einsatz.

Der Nachlauf umfasste die tatsächlich geänderten Einstiege und wiederholte die frühere Browser-Matrix nicht.

Der seitliche Zahlungseditor bleibt bewusst als bestehende Zahlungsseite erreichbar. Eine zusätzliche Formularinstanz würde Zahlungsvalidierung und Rückkehrlogik verdoppeln. Die Auslagenprüfung nutzt dieselbe Belegvorschau samt Ausweichlink wie die Lagerübersicht.

## Auslagen, Abrechnungsdetails und Elternkontakte

Chromium hat mit synthetischen Daten die Umlagemethode zwischen Teilnehmendenauswahl und Kostenstelle gewechselt und den PDF-Beleg im bestehenden Dialog geöffnet. Der gespeicherte Abrechnungslauf und die Elternkontaktliste wurden auf Desktop und Mobil geprüft. Die Kontaktliste zeigt sowohl ungeprüfte als auch bestätigte Zuordnungen. Die Vorbestellungsseite nutzt dieselbe Formularbreite und denselben Seitenkopf wie die übrigen Verwaltungsformulare. Der Bedien- und Berechtigungsnachweis stützt sich zusätzlich auf gezielte Django-Tests.

## Abschluss der visuellen Nacharbeit

Die Entscheidung je Restpunkt folgt der vorhandenen Referenz und der Abgrenzung auf Präsentation. Rollen, Upload- und Exportgrenzen sowie Buchungs-, Einwilligungs- und Zahlungsabläufe bleiben erhalten.

| Restpunkt | Entscheidung |
| --- | --- |
| PDF- und Bildbelegvorschau | **Erledigt.** Gemeinsamer Dialograhmen mit erreichbarem Schließen und berücksichtigt sicheren Bildschirmrändern. Browser-Einbettung, Direktlink bei fehlender Darstellung und Bildfehlerzustand bleiben aktiv. Chromium im Headless-Modus zeigt in der Aufnahme die PDF-Hülle mit Direktlink. Öffnen, Schließen, kurze Queransicht und same-origin Einbettung sind separat geprüft. |
| 404, Versand, Ankündigung, Updates, Hilfe | **Erledigt im vorhandenen Muster.** 404 nutzt die schmale Statuskarte mit dem bisherigen Ziel je Anmeldung. Versand, Versandprotokoll, Ankündigung, Updates und Hilfe übernehmen Seitenkopf oder Formularraster der Verwaltung. Updatephasen und Meldungen bleiben serverseitig bestimmt. |
| Lagerformulare, PIN-Verwaltung, Import, Berichte und Dienstplan | **Erledigt im vorhandenen Muster.** Generische Eingaben verwenden das vorhandene Verwaltungsformular. PIN-Verwaltung, Import, Positionsbericht und Dienstverwaltung nutzen denselben Seitenkopf. Die breite Importvorschau scrollt separat. **Bewusst beibehalten:** Die Dienstfilter und Sammelaktionen bleiben vollständig, damit Auswahl und Mehrfachbearbeitung weiter bedienbar sind. |
| Seitlicher Zahlungseditor und Dienststatus im Teilnehmerverzeichnis | **Bewusst zurückgestellt.** Die bestehende Zahlungsseite ist der einzige Abgabe- und Validierungspfad. Ein seitlicher Editor würde eine weitere Formularinstanz oder eine Umstellung dieses Pfads erfordern. Die Liste zeigt keinen neuen pauschalen Dienststatus, da die bestehenden Fortschrittsdaten zwischen Teilnehmenden und Begleitpersonen unterscheiden und eine einheitliche Zählweise für diese Liste noch festgelegt werden müsste. |
| Unterlagen, Papiernachweis, Einladungen, Korrekturen und Aufbewahrung | **Bewusst beibehalten.** Die angeglichenen Elternkontaktkarten und die gemeinsamen Dokumentvorschauen decken die Präsentationsnacharbeit ab. PDF-/Signaturanzeige und Zuständigkeiten im Einwilligungsablauf behalten ihre spezialisierten Zugangs- und Freigabezustände. |
| Kontoanlage, Bearbeitung und administratives Kennwort | **Bewusst beibehalten.** Ohne passende Einzelvorlagen nutzen diese Einstiege das gemeinsame Verwaltungsformular, mit eigenem Berechtigungs- und Validierungskontext. |
| Kiosk-Registrierung, Profil, Familie, Partner, Auslagen und App-Installation | **Bewusst beibehalten.** Die in der Arbeitsliste belegten Zustände nutzen ihre bestehenden Komponenten, die gemeinsame Beleg- und PDF-Vorschau wirkt auch im Kiosk. Registrierung, Partneraktionen und Installation behalten ihre zustandsabhängigen Texte und Wege. |
| Technischer Django-Admin und generische 403-/500-Seiten | **Außerhalb dieser Nacharbeit.** Für diese technischen Seiten liegt keine bestätigte Stitch-Zuordnung vor. Die fachliche 404-Seite ist oben separat berücksichtigt. |

## Visuelle Abnahme nach CI-Rückmeldung

Verglichen wurden echte Stitch-Originale aus dem bestehenden Projekt und frische App-Aufnahmen mit synthetischen Daten. Diese Stichprobe ergänzt die früheren Zuordnungen. Die übrigen Einträge oben belegen ihre damalige Prüfung oder die dokumentierte Abgrenzung.

| Route und Rolle | Vorlage | Zustand | Befund und Nachweis |
| --- | --- | --- | --- |
| `/camps/<id>/`, Lagerverwaltung | `node_16575472322395816165` | Desktop, hell, vorhandene Teilnehmende | Bestehender Anmeldestatus in einer Marke. Der Name bleibt der Einstieg. [App](camp-overview-desktop.png) |
| `/camps/<id>/consent/rules/`, Lagerverwaltung | `node_7644217041665680256` | 390 px, hell, Menü offen | Symbole, Gruppentrenner und Schließen-Symbol. Bestehende zusätzliche Ziele bleiben scrollend erreichbar. [App](consent-menu-mobile.png) |
| `/camps/<id>/export/kjfp/`, Lagerverwaltung | `node_2540349706232290438`, mobil `node_13674150878564804684` | 1280 px, hell | Vier Kennzahlen auf Desktop. Mobil bleibt die ZIP-Aktion primär, der Rückweg zur Lagerübersicht steht in der Brotkrume. [App](kjfp-desktop.png) |
| PDF-Belegdialog, berechtigte Lagerverwaltung | Dokumentvorschau gemäß vorhandenem Dialogmuster | Desktop, hell, synthetischer einseitiger Beleg | Chromium mit PDF-Viewer zeigt die PDF-Seite. Der Download aus dem Dialogkopf verwendet dieselbe autorisierte URL. Der Direktlink bleibt. Dateiname und Seitenzahl kommen aus dem nativen Viewer, soweit dieser sie kennt. [App](document-pdf-desktop.png) |
| `/settings/email/`, Verwaltung | Gemeinsame CampTower-Darstellungssteuerung, kein eigener Fehlerzustand in Stitch | Desktop und 390 px | Dunkles Farbschema und Kontrast verwenden den gemeinsamen Schalter. Bei Speicherfehler bleibt der bestätigte Zustand erhalten. E-Mail-Versand bleibt eine Checkbox, da das Formular erst beim Speichern übernommen wird. [Desktop](switch-and-checkbox-desktop.png) · [Mobil](switch-and-checkbox-mobile.png) |

Die geprüften Checkboxen für Einwilligung, Bestätigung, Mehrfachauswahl, Vorbestellung, SMTP und weitere gespeicherte Formularoptionen bleiben Checkboxen. In den geprüften Vorlagen gab es keine weitere unmittelbar gespeicherte Ein/Aus-Checkbox, die ohne Änderung ihres Ablaufs in einen Schalter überführt werden konnte.

## Nachprüfung von Kopfzeile, Navigation, System und Kiosk

| Einstieg, Rolle und Zustand | Stitch | App-Nachweis und Abgrenzung |
| --- | --- | --- |
| Lagerliste und camptypische Seiten, angemeldete Verwaltung | `node_2258941356605568230`, `node_7644217041665680256`; Profilseiten `node_15435849071504712742` und `node_14480041288672197821` | Profil und Einstellungen sind getrennte Ausklappmenüs. Beide lassen die Höhe der Kopfzeile unverändert. Escape schließt das Menü und gibt den Fokus zurück. Die Profilvorlagen zeigen die Zielseite. Für das geöffnete Profilmenü gilt das vorhandene Ausklappmuster. [Profil Desktop](header-profile-desktop.png) · [Profil Mobil](header-profile-mobile.png) · [Einstellungen Desktop](header-settings-desktop.png) · [Einstellungen Mobil](header-settings-mobile.png) |
| Teilnehmerliste und weitere Seiten im selben Camp, Verwaltung und Bearbeitung | `node_2258941356605568230`, `node_7644217041665680256` | Kompakte Gruppen und ausgerichtete Symbole im Desktop-Rand und mobilen Ausklappmenü. Mehrere Ziele bilden eine native Gruppe mit gespeichertem Klappzustand pro Konto. Eine eingeklappte aktive Gruppe bleibt sichtbar markiert. Ein Gruppenbereich mit einem Ziel bleibt direkt erreichbar. Teilnehmeranlage liegt in der Ansicht. Reihenfolge, Reload, zweite Rolle und Mobilbreite geprüft. [Vorher Desktop](sidebar-before-desktop.png) · [Nachher Desktop](sidebar-after-desktop.png) · [Vorher Mobil](sidebar-before-mobile.png) · [Nachher Mobil](sidebar-after-mobile.png) |
| System-Update über Einstellungen, Superuser | `node_18333810108642302716`, neue Mobilvorlage `node_9454322252861276496` | Versionskopf, Prüfen-Aktion und Karten folgen der Vorlage. Der Browser zeigt den echten Zustand ohne konfigurierten Update-Agenten. Versionsauswahl und Installation behalten ihre vorhandenen Bedingungen. Kein Live-Update ausgelöst. [Desktop](system-update-desktop.png) · [Mobil](system-update-mobile.png) |
| Positionsauswertung aus Campnavigation, Verwaltung, gefülltes synthetisches Camp | `node_3003394547426649178`, dunkel `node_7686822865656080325`; keine exakte Mobilvorlage bestätigt | Die frühere mobile Kartenumwandlung wird durch echte Tabellen mit Spaltenüberschriften ersetzt. Vier Kennzahlen bei 1280 px, zwei je Zeile bei 390 px. Die Artikeltabelle misst mobil 334/544 px und scrollt in ihrem eigenen Bereich. Vier fachliche Tabellen und vorhandene Berechnungen bleiben erhalten. [Desktop](position-report-desktop.png) · [Mobil](position-report-mobile.png) |
| Privater und zentraler Kiosk, PIN und laufendes Lager | PIN `node_10537470429176962305`, privat `node_13242958034343578708`, zentral `node_8474225942062131429` und `node_4886366754149304610` | Kompakter gemeinsamer Identitätskopf, vorhandene Restzeit zentral, Getränke, Saldo, Essen und Dienste. Die definierten Zusatzaktionen wie Spenden und Check-in bleiben erreichbar. Sichtprüfung bei 1280/390 px sowie zentral am 768-px-Tablet. [PIN privat](private-pin-mobile.png) · [PIN zentral](central-pin-mobile.png) · [Privat Desktop](private-booking-desktop.png) · [Privat Mobil](private-booking-mobile.png) · [Zentral Desktop](central-booking-desktop.png) · [Zentral Mobil](central-booking-mobile.png) · [Zentral Tablet](central-booking-tablet.png) |
| Privater und zentraler Kiosk, Essen und Dienste | `node_4150132850943969003` und `node_5725111169200797267` | Kalender und Dienstplan aus der echten Buchungsansicht geöffnet, jeweils mit synthetischen Einträgen auf Desktop und Mobil. [Essen privat](private-meal-calendar-mobile.png) · [Essen zentral](central-meal-calendar-mobile.png) · [Dienste privat](private-shifts-desktop.png) · [Dienste zentral](central-shifts-desktop.png) |
| Kiosk-Pflichtregel, PDF und Wartung auf beiden Modi | Regeln `node_1254069492453958641`, Statusmuster `node_17051829235404915629`; keine exakte Wartungsvorlage bestätigt | Pflichtregel führt vor der Buchungsseite auf die Unterlagen. Autorisierter PDF-Abruf liefert echte PDF-Bytes, ohne eine Erklärung abzugeben. Wartung liefert 503 und eine sichtbare Meldung. [Sperre privat](private-consent-blocked-mobile.png) · [Sperre zentral](central-consent-blocked-mobile.png) · [Wartung privat](private-maintenance-mobile.png) · [Wartung zentral](central-maintenance-mobile.png) |
| Browser-Tab, Apple-Icon und Manifest in öffentlicher Anmeldung, Verwaltung und beiden Kiosken | CampTower im Standardprodukt | Das frühere Vereinsicon im privaten Kiosk ist überholt. Für beide Kioskvarianten gilt der neuere [native Browsernachweis](#native-symbole) mit dem CampTower-Logo. |

Echte Installationen und externe Zustellungen lagen außerhalb der Browserabnahme.

## Rückwege, Menüdetails und Dialoge

| Einstieg und Rolle | Abgleich und Prüfung | Nachweis |
| --- | --- | --- |
| Camp-Navigation, Verwaltung und Bearbeitung | Desktop und mobiles Ausklappmenü folgen `node_2258941356605568230` und `node_7644217041665680256`. Ohne gespeicherte Auswahl öffnet sich nur Lager. Die Gruppenwahl übersteht den Reload. Auch die eingeklappte aktive Gruppe ist erkennbar. Beschriftungen und Symbole erscheinen nebeneinander. | [Desktop](followup-sidebar-desktop.png) · [Mobil](followup-sidebar-mobile.png) |
| Mein Profil über Weitere Bereiche, angemeldete Teilnehmende im privaten und zentralen Kiosk | Der Rückweg gehört zum jeweiligen Kiosk (`node_17312252268694962916`). Der Browser hat denselben Übersichts-URL-Kontext und dieselbe Scrollposition wiederhergestellt. Die geprüfte Kiosk-Startseite hat kein Such- oder Filterfeld. Der synthetische URL-Parameter prüft die Kontextübernahme. Ein Direkteinstieg führt auf die reguläre Übersicht des jeweiligen Kiosks. | [Desktop](followup-kiosk-return-desktop.png) · [Mobil](followup-kiosk-return-mobile.png) |
| Auslage erfassen über Lagerübersicht → Ausstehende Gemeinschaftsausgaben, Bearbeitung und Verwaltung | Listen- und Belegmuster aus `node_16015001689181556272` und `node_15043890065285571638`. Das bestehende Formular öffnet über der Liste. Beim zurückgewiesenen Beleg bleibt der Dialog offen und erhält die Dateiauswahl. Speichern aktualisiert die Liste mit ihrem Filter. Abbrechen gibt den Fokus zurück. | [Desktop](followup-expense-desktop.png) · [Mobil](followup-expense-mobile.png) |
| Teilnehmerdetail → Buchungen → Bearbeiten, Verwaltung | Dialograhmen nach `node_2976091998046864059`. Speichern übernimmt Buchung und Audit-Verlauf über den vorhandenen Endpunkt. Im kurzen Querformat bleibt der Dialog mittig und die Formularfläche scrollt. Die PDF-Vorschau nutzt dieselbe sichtbare Fensterzentrierung. | [Buchung Desktop](followup-booking-desktop.png) · [Buchung Mobil](followup-booking-mobile.png) · [Querformat](followup-booking-landscape.png) · [PDF Desktop](followup-pdf-desktop.png) · [PDF Mobil](followup-pdf-mobile.png) |

**Darstellungsschalter vor der Nacharbeit.** In der Verwaltung standen „Dunkles Farbschema“ und „Hoher Kontrast“ zunächst als Symbolknöpfe direkt in der Kopfzeile. Den aktuellen Einstieg und Schalter zeigt der Nachweis unten. Das Profil öffnet sein eigenes überlagerndes Menü. Escape gibt den Fokus an den Auslöser zurück. Im laufenden privaten Kiosk erreicht eine angemeldete Person beide Schalter über „Weitere Bereiche öffnen“ auf Desktop oder „Mehr“ in der unteren mobilen Leiste. Im zentralen Kiosk öffnet „Bereiche“ dasselbe Menü. Auf der PIN-Anmeldung stehen beide Schalter bei den App-Einstellungen. Erstattungsfähigkeit und weitere Optionen in den bearbeiteten Formularen benötigen Speichern und bleiben Checkboxen.

**Offen.** Eine echte mobile Bildschirmtastatur war in der Cloud-Prüfung nicht verfügbar. Die kurze Querformatansicht und die sichtbare Dialogfläche wurden im Browser gemessen. Eine exakte Stitch-Vorlage für „Auslage erfassen“ als überlagerndes Formular liegt nicht vor. Das vorhandene Auslagenmuster und der gemeinsame Dialograhmen bilden den Abgleich. Der sichere Self-Service für die Login-E-Mail ist separat als [#784](https://github.com/Camptower/camptower/issues/784) erfasst. Die bestehende SSO-Zuordnung nutzt die Login-E-Mail als Identitätsschlüssel.

### Passkeys und Dialogkopf

- **Profil → Passkeys verwalten.** Authentifizierte Nutzerinnen und Nutzer sehen den Eintrag, wenn Passkeys aktiviert sind. Der Dialog verwendet die vorhandenen Registrierungs- und Löschaktionen und den CampTower-Dialograhmen. Eine eigene Stitch-Vorlage für den Passkey-Inhalt ist nicht dokumentiert. Chromium mit virtuellem Authenticator prüfte Registrierung, Anmeldung, abgebrochenes und bestätigtes Entfernen sowie Escape, Schließen und Fokus auf „Profil“. Die native Systemabfrage eines echten Geräts war nicht Teil der Cloud-Prüfung. [Desktop](followup-passkeys-desktop.png) · [Mobil](followup-passkeys-mobile.png)
- **Gemeinsamer Dialogkopf.** Auslage, Buchung, Passkeys, PDF- und Belegvorschau sowie „Weitere Bereiche“ verwenden den X-Knopf mit dem zugänglichen Namen „Schließen“. Bei knapper Höhe scrollt der Inhalt. „Weitere Bereiche“ deckt die untere Kioskleiste als Modal ab. Nach Schließen ist die unveränderte Leiste wieder bedienbar. Kopfzeilenmenüs bleiben am Auslöser. Die bestehende Frontend-Regel in `AGENTS.md` beschreibt diese Bedienung.
- **Kiosk-Menü nach unabhängiger Browserprüfung.** Der Titel und der X-Knopf stehen auch mobil in einer Zeile. Die Menüzeilen wachsen mit ihrem Untertext. Bei 390 × 844 px bleiben Kopf und Schließen sichtbar, während die Liste scrollt. [Desktop](followup-kiosk-menu-desktop.png) · [Mobil](followup-kiosk-menu-mobile.png)
- **PDF mit nativem Viewer.** Der Desktop-Beleg wurde in Chromium mit aktivem PDF-Viewer geöffnet. Der Viewer zeigt die synthetische Seite und die Seitenzahl. Die autorisierte Vorschau-URL liefert HTTP 200 und PDF-Daten. [Desktop](followup-pdf-desktop.png)

### Profilformular und Hintergrundklick

- **Profil → Profileinstellungen.** Die vorhandenen Profilvorlagen (`node_15435849071504712742`, `node_14480041288672197821`) zeigen die Felder auf der Profilseite. Der Dialog übernimmt dieselben Stammdaten und den vorhandenen zentrierten Dialograhmen. Das Formular bleibt bei einer serverseitigen Validierungsrückmeldung geöffnet. Beim erfolgreichen Speichern bleibt die Quellansicht mit ihrem Filter und ihrer Scrollposition erhalten. Der bisherige Direktlink und sein eigener Speicherablauf bleiben verfügbar. Die Änderung der Login-E-Mail ist separat in #784 erfasst.
- **Abbruch.** X, Escape, Abbrechen und ein Klick oder Tap auf den Hintergrund teilen den Abbruchweg. Bei einem geänderten Formular entscheidet eine Bestätigung über das Verwerfen. Klicks im Inhalt, Ziehen über den Rand und Scrollen schließen den Dialog nicht. Ein Hintergrundklick führt keine Aktion hinter dem Dialog aus. Der Fokus kehrt zum Auslöser zurück.
- **Synthetische App-Aufnahmen.** [Vorher Desktop](profile-dialog-before-desktop.png) · [Nachher Desktop](profile-dialog-after-desktop.png) · [Vorher Mobil](profile-dialog-before-mobile.png) · [Nachher Mobil](profile-dialog-after-mobile.png)

### Abschlussprüfung der verbleibenden LoP

Die Browserstichproben verwenden synthetische Konten und Lager. Als Ausgangspunkt ist Code `6b7cb08` mit grünem integriertem Lauf belegt. Danach wurde ausschließlich der überlagernde Kioskmenü-Hintergrund korrigiert und seine Prüfung ergänzt.

| Punkt | Stand und Nachweis |
| --- | --- |
| Auslage erfassen | Grün bei 1280 × 900 und 390 × 844. Die unabhängige Prüfung bestätigte Einstieg, Position, Abbrechen und Fokus. Ein ungültiger PDF-Beleg lieferte 422 und blieb im Feld ausgewählt. Ein korrekter PDF-Beleg ließ sich speichern, der Listenfilter blieb erhalten. [Desktop](followup-expense-desktop.png) · [Mobil](followup-expense-mobile.png) |
| Buchung bearbeiten | Grün bei 1280 × 900 und 390 × 844. Der unabhängige Browsercheck bestätigte Einstieg aus dem Teilnehmerdetail, Position, Escape und Fokus. Der Server wies eine fehlende Beschreibung zurück. Der Listenwert blieb bis zur erfolgreichen Korrektur erhalten. Der integrierte Browsertest prüft den Audit-Verlauf. [Desktop](followup-booking-desktop.png) · [Mobil](followup-booking-mobile.png) |
| Gemeinsame Dialogposition und Abbruch | Grün für die ausdrücklich genannten Auslagen-, Buchungs- und PDF-Dialoge und das Kioskmenü. PDF-Abruf und Zentrierung auf Desktop und Mobil und das Buchungsformular bei 844 × 300 geprüft. Ziehen aus dem Kioskmenü und ein absichtlicher Hintergrundklick wurden nach dem Fix getrennt geprüft. Die ältere Kiosk-Weiterleitung erhält keine Hintergrundklicks des gemeinsamen Menüs mehr. [Querformat](followup-booking-landscape.png) · [PDF im nativen Chromium-Viewer](followup-pdf-desktop.png) |
| Passkeys | Grün. Unabhängig geprüft sind Einstieg aus Profil, sichtbare Verwaltung, Zentrierung, X und Fokus-Rückgabe bei beiden Breiten. Mit virtuellem Authenticator wurden Registrierung, Anmeldung, abgebrochenes Entfernen und bestätigtes Entfernen geprüft. Das echte Betriebssystemfenster ist eine externe Gerätegrenze. [Desktop](followup-passkeys-desktop.png) · [Mobil](followup-passkeys-mobile.png) |
| Update-Menü | Grün für Desktop und Mobil. Zusätzlich zum Zustand ohne Agenten wurde die echte Ansicht über Einstellungen → Updates mit einem rein lokalen synthetischen Agenten geprüft. Versionsauswahl, Prüfen, Abbrechen, abgesendeter synthetischer Auftrag und Statusanzeige funktionierten ohne seitlichen Überlauf. Das Testgegenstück startet keinen Container und verwendet kein Registry-Image. Echte Installation und Neustart bleiben externe Grenzen. [Desktop](final-update-agent-desktop.png) · [Mobil](final-update-agent-mobile.png) |
| Favicons | Am 18.12.2026 auf `068261a` geprüft. Chromium 159 zeigte in einem frischen Desktop-Profil auf der synthetischen Standardinstanz das CampTower-Symbol in beiden Kiosk-Tabs. Der fokussierte Chromium-Test bestätigte für beide Modi den Abruf des SVG-Favicons, der Manifest-Icons und die Apple-Touch-Icon-Verknüpfung. [Native Kiosk-Tabs](#native-favicons-im-kiosk) |
| Seitenleiste | Grün, unabhängig bei 1280 px und 390 px mit Verwaltungs- und Bearbeitungsrolle. Ohne Präferenz öffnete nur „Lager“. Reihenfolge, Beschriftungen und Symbole blieben im selben Kontext stabil. Mobil maßen sichtbare Menüziele und Gruppen 44 px. Die aktive Teilnehmergruppe blieb eingeklappt erkennbar. Klappzustand überstand den Reload und blieb pro Konto getrennt. „Teilnehmer anlegen“ ist eine Ansichtsaktion und kein Sidebar-Eintrag. [Desktop und Mobil](#rückwege-menüdetails-und-dialoge) |
| Positionsauswertung | Grün, unabhängig bei 1280 px und 390 px mit 24 Buchungen, 117,50 € und 60 Nächten. Vier Kennzahlen auf Desktop, 2 × 2 auf Mobil. Die ersten drei Tabellen scrollten mobil in ihrem 334 px breiten Bereich bei 544 px Inhalt. Die Seite selbst hatte keinen horizontalen Überlauf. [Vorlagen und App-Aufnahmen](#nachprüfung-von-kopfzeile-navigation-system-und-kiosk) |
| Darstellungsschalter vor der Nacharbeit | Grün für den damaligen Stand. Verwaltung → Kopfzeile → „Dunkles Farbschema“ bzw. „Hoher Kontrast“ ist bei 1280 px und 390 px bedienbar. Die unabhängige Prüfung hat beide Zustände umgeschaltet und wiederhergestellt. „E-Mail-Versand aktivieren“ bleibt eine Checkbox, deren Änderung erst beim Speichern übernommen wird. Die Einstiegspfade der beiden Kioske stehen oben. |
| Kiosk privat und zentral | Grün für beide Modi. Unabhängig nachgeprüft sind PIN-Einstieg, Navigationswege, Regel-PDF und Einwilligungssperre sowie Wartungsanzeige und Freigabe. Der private Kiosk wurde zusätzlich bis zur synthetischen Essenbuchung geprüft. Die zuvor verifizierten Tablet-, Zentralbuchungs- und Dienstplanbelege gelten für denselben Ausgangscommit. [Kiosk-Belege und Stitch-Zuordnung](#nachprüfung-von-kopfzeile-navigation-system-und-kiosk) |
| Kiosk-Nutzerdetail | Grün, unabhängig im privaten und zentralen Kiosk bei 1280 px und 390 px. „Zur Übersicht“ führte zur jeweiligen Kiosk-Übersicht. URL-Kontext und Scrollposition wurden wiederhergestellt. Der isolierte Direkteinstieg führte auf die normale Kiosk-Startseite. Ein Suchfeld ist in diesem Übersichtszustand nicht vorhanden. [Desktop](followup-kiosk-return-desktop.png) · [Mobil](followup-kiosk-return-mobile.png) |

<a id="native-symbole"></a>

<details id="native-favicons-im-kiosk">
<summary>Native Favicons im Kiosk · 18.12.2026</summary>

Ausschnitte der sichtbaren Chromium-Fensterleiste auf dem Cloud-Desktop. Nach Eingabe der synthetischen Lager-PIN wurde jeder Login-Tab einzeln aktiviert. Die Adresszeile zeigt den jeweiligen Einstieg der lokalen Instanz.

![CampTower-Favicon im aktiven Tab des privaten Kiosks](favicon-kiosk-private-native.png)

![CampTower-Favicon im aktiven Tab des zentralen Kiosks](favicon-kiosk-central-native.png)

Die [historische Aufnahme der vier Tabs](final-native-tabs.png) dokumentiert öffentliche Anmeldung, Verwaltung und den damaligen Kiosk-Stand vor der Umstellung auf CampTower-Standardbranding. Eine Installation auf einem Apple-Gerät war außerhalb dieser Prüfung.

</details>

**Grenzen der Abnahme.** Die Nachweise decken die gemeinsamen Dialoge an den genannten Einstiegen und die anschließend migrierten Kiosk-Dialoge für PIN-Wechsel, Frühstück und Abendessen ab. Die mobile PDF-Aufnahme belegt den Dialograhmen und den Direktlink. Das gerenderte PDF ist im Desktop-Chromium-Viewer belegt. Eine echte mobile Bildschirmtastatur, native Hardware-Passkey-Abfragen, eine Apple-Installation und ein Live-Update waren im Cloud-Test nicht verfügbar.

### Finanztabellen am neuen Stitch-Konzept

| Ansicht | Referenz und begründete Übernahme |
| --- | --- |
| Teilnehmende und Abrechnungsläufe auf der Lagerübersicht | Lagerübersicht `node_16575472322395816165` / `node_4320142381498204411`, Abrechnung `node_13102485276743263899`, Detail `node_14146406745288046720`. Die eigenständigen Abschnitte behalten ihre Aktionen. Die Suche ist im Teilnehmendenkopf und „Abrechnungslauf erstellen“ beim Lauf. Die redundanten Sprünge „Teilnehmende / Läufe“ entfallen. |
| Ausstehende und genehmigte Gemeinschaftsausgaben | `node_16015001689181556272` Desktop und `node_15043890065285571638` Mobil. Der kompakte Kopf und die gestapelten mobilen Karten folgen dem jeweiligen Aufbau. Die getrennten Suchfelder und die vorhandenen Freigabe-, Beleg- und Umlageaktionen bleiben zugänglich. |
| Kostenstellen und Positionsbericht | `node_3003394547426649178` (Positionsbericht). Für die Kostenstellen und die mobile Positionsansicht gibt es keine exakte Vorlage. Die gemeinsamen Tabellenköpfe, Abstände und Beträge folgen dem Positionsbericht. Die lokal scrollbar angeordneten Spalten, aufklappbaren Details und Auswertungen bleiben erhalten. |
| Preisregeln | `node_13046573533898840049` Desktop. Für die mobile Preisregel-Tabelle ist keine exakte Vorlage dokumentiert. Die kompakte Tabellenstruktur und der separate Scrollbereich halten Eingaben und Aktionen erreichbar. Eurobeträge werden wie in der mobilen Auslagenvorlage und im Positionsbericht mit Leerzeichen vor dem Eurozeichen angezeigt. |

**Desktop und Mobil.** Bei 1280 × 900 und 390 × 844 mit kurzen und langen Beschreibungen, positiven und negativen Beträgen geprüft. Beide Auslagenfilter lieferten Treffer, einen Leerzustand mit sichtbarer Trefferzahl und nach Löschen der Suche die vollständige Tabelle. Beträge sind rechts ausgerichtet und verwenden tabellarische Ziffern. Sortierrichtung im Tabellenkopf und die mobile Auslagensortierung blieben bedienbar. Wenn Anfragen anstehen, bleibt ihr direkter Link bei den Übersichtsaktionen.

- Gemeinschaftsausgaben: [Desktop vorher](finance-expenses-before-desktop.png) · [Desktop nachher](finance-expenses-after-desktop.png) · [Mobil vorher](finance-expenses-before-mobile.png) · [Mobil nachher](finance-expenses-after-mobile.png)
- Auswertung, Abrechnung und Preisregeln: [Desktop vorher](finance-reports-before-desktop.png) · [Desktop nachher](finance-reports-after-desktop.png) · [Mobil vorher](finance-reports-before-mobile.png) · [Mobil nachher](finance-reports-after-mobile.png)

### Nachprüfung: Abschnittsköpfe, Kiosk-Einstieg und Kiosk-Dialoge

- **Finanz- und Dienstabschnitte.** Die kurzen sichtbaren Suchhinweise passen in beide Auslagenfelder. Ihre zugänglichen Namen unterscheiden ausstehende und genehmigte Ausgaben. Abrechnungsläufe, Preisregeln und Dienste erhalten ausgerichtete Aktionen, die auf schmalen Ansichten unter den Text umbrechen. Die Finanzreferenzen stehen im vorherigen Abschnitt. Im Browser bei Desktop- und Mobilbreite sowie bei echtem Chromium-Seitenzoom von 200 % geprüft. [Desktop](followup-finance-headers-desktop.png) · [Mobil](followup-finance-headers-mobile.png)
- **Kiosk-PIN-Anmeldung.** Die im Projekt vorhandene PIN-Referenz `node_10537470429176962305` gibt die Anordnung vor. Bei ausreichend breitem Querformat stehen Auswahl und PIN links, der Ziffernblock rechts. Im Hochformat stehen sie untereinander. Die Lagerbezeichnung bleibt in der Unterzeile. Bei erlaubter Selbstregistrierung öffnet „Selbst registrieren“ direkt unter dem Formular den bestehenden Assistenten. Bei 740 × 390 sind die unteren Aktionen per vertikalem Scrollen erreichbar. Privat und zentral bei 1280 × 900, 844 × 390, 740 × 390 und 390 × 844 geprüft, zusätzlich die Fehlerdarstellung nach abgelehnter PIN, den Fokus im Registrierungsdialog und den neutralen Wiederherstellungszustand. [Privat hoch](followup-kiosk-login-private-portrait.png) · [Privat quer](followup-kiosk-login-private-landscape.png) · [Zentral hoch](followup-kiosk-login-central-portrait.png) · [Zentral quer](followup-kiosk-login-central-landscape.png)
- **Separater PIN-Wechsel und Essensbuchung.** „Eigene PIN ändern“, Abendessen und die unmittelbar verwandte Frühstücksvorbestellung verwenden den gemeinsamen sichtbaren Rahmen mit X, innerem Scrollbereich und Abbruchweg. Die PIN-Anmeldevorlage `node_10537470429176962305` und der Essenskalender `node_4150132850943969003` bilden die jeweiligen Einstiege ab. Für die modalen Folgeschritte ist das Kopf- und Abbruchmuster aus `node_9896575864162735182` maßgeblich. Im privaten Kiosk bei 390 × 844 und 740 × 390 geprüft. Abgelehntes Verwerfen behielt die Eingaben, angenommenes Verwerfen setzte sie zurück. Der Fokus und der Rückweg zum jeweiligen vorausgehenden Dialog blieben erhalten. [PIN Hochformat](followup-kiosk-pin-portrait.png) · [PIN Querformat](followup-kiosk-pin-landscape.png) · [Essen Hochformat](followup-kiosk-meal-portrait.png) · [Essen Querformat](followup-kiosk-meal-landscape.png)
- **Externe Prüfgrenzen.** Eine echte mobile Bildschirmtastatur und ein physischer Passkey waren nicht verfügbar. Für die getesteten Abbruch- und Layoutzustände wurden kein Kontowechsel, keine Berechtigungsänderung und kein externer Dienst benötigt.


### Darstellung und Dialogposition

- **Darstellung.** In der Verwaltung über Einstellungen → Darstellung, am Kiosk-Einstieg über Darstellung und im angemeldeten Kiosk über „Weitere Bereiche“ bzw. „Mehr“ oder „Bereiche“. Die Schalter zeigen „Dunkles Farbschema“ und „Hoher Kontrast“, einen beweglichen Knopf auf der Schiene und den Zustand als „An“ oder „Aus“. Die Bedienfläche ist mindestens 44 × 44 CSS-px. Bei reduzierter Bewegung wechselt die Position direkt. Ein Speicherfehler meldet sich im geöffneten Abschnitt und lässt den bestätigten Zustand stehen. Die Formularoption „E-Mail-Versand aktivieren“ bleibt eine Checkbox.
- **Stitch-Bezug.** Das Design-System `node_7408607041820979299` und die gerenderten Einstellungsansichten `node_8529695568829523054` und `node_7362080785721099285` geben Typografie, Abstände und Farben vor. Beim Farbschema zeigen die beiden Einstellungsansichten einen Symbolknopf. Die beauftragte Schalterdarstellung ergänzt ihn mit sichtbarer Beschriftung, Schiene und An/Aus. In der gerenderten Nutzerfunktionsansicht `node_7132402113345803466` gehören die Checkboxen zum erst beim Speichern übernommenen Formular.
- **Browserbelege.** [Desktop vorher](appearance-before-desktop.png) · [Desktop nachher](appearance-after-desktop.png) · [Mobil vorher](appearance-before-mobile.png) · [Mobil nachher](appearance-after-mobile.png) · [Hoher Kontrast Desktop](appearance-after-desktop-high.png) · [Hoher Kontrast Mobil](appearance-after-mobile-high.png) · [Kiosk-Zugang mit schmalem Menü](appearance-kiosk-mobile.png) · [„Weitere Bereiche“ im Mobilkiosk](appearance-kiosk-menu-mobile.png)
- **Dialogposition.** Unabhängig mit den vorhandenen Nachweisen für Auslage, Buchung, PDF-Vorschau und die migrierten PIN-, Frühstücks- und Abendessendialoge abgeglichen. Der sichtbare Rahmen, X, das Scrollen im Dialog und der gemeinsame Abbruchweg sind für diese Einstiege belegt. Die native mobile Bildschirmtastatur und ein physischer Passkey bleiben Geräteprüfungen.


### Kiosk-Rückwege, Fußzeile und Tab-Symbol

- **Rückwege.** PIN-Wiederherstellung und Rückmeldung „Anfrage erhalten“ nutzen denselben Kiosk-Rahmen und führen zur passenden privaten oder zentralen Anmeldung zurück. Der zentrale ungültige Bestätigungslink bietet die passende PIN-Wiederherstellung an. Ein gültiger privater PIN-Link bleibt unter seinem bisherigen gemeinsamen Pfad erreichbar. Ein abgelaufener Link an diesem gemeinsam genutzten Pfad führt weiterhin zur neutralen allgemeinen Fehlerseite, da sein Kiosk-Kontext nicht mehr feststeht. Zurück führt zu einem festen Ziel im passenden Modus. Die neutrale Rückmeldung, Zugangssperren und Rollen bleiben erhalten.
- **Gemeinsame Fußzeile.** Kurze Seiten füllen das sichtbare Fenster aus. Bei langen Inhalten folgt die Fußzeile im Dokumentfluss. Die normale untere Navigation des privaten Kiosks behält ihren Platz. Die vorhandene Kiosk-Start-/PIN-Gestaltung (`node_74564697081696184`, `node_10537470429176962305`) liefert das Muster für den Kiosk-Rahmen. Für die konkrete neutrale PIN-Rückmeldung ist keine eigene Vorlage dokumentiert.
- **Tab-Symbole im früheren Prüfstand.** Die private Variante verwendete damals noch ein Vereinsicon. Die heutige Standardkonfiguration verwendet in beiden Kiosken das CampTower-Logo. Siehe [aktuelle Tab-Aufnahmen](#native-symbole).
- **Synthetische App-Nachweise.** [Privat Desktop](kiosk-sent-private-desktop.png) · [Privat Mobil](kiosk-sent-private-mobile.png) · [Zentral Desktop](kiosk-sent-central-desktop.png) · [Zentral Mobil](kiosk-sent-central-mobile.png) · [Langer Wartungstext im Querformat](kiosk-footer-maintenance-landscape.png)

### Timeline · Bedienung und Sprache

| Rolle und Einstieg | Stichprobe und Stitch-Bezug | Befund |
| --- | --- | --- |
| Berechtigte Verwaltung, Lagerübersicht → Teilnehmerabrechnungen | Desktop `node_16575472322395816165`, Mobil `node_4320142381498204411`, mobiles Verwaltungsmenü `node_7644217041665680256`. 1280, 768 und 390 px. | Suchfeld, Treffer und zugehörige Aktionen blieben erreichbar. Die Mobilansicht behält das überlagernde Menü mit sichtbarem Schließen und unterer Navigation. Bei 768 px erzeugte eine horizontale Flex-Basis im vertikalen Kopf einen großen Leerraum. Der Kopf gruppiert Titel und seine Aktionen jetzt enger. Der Namenslink und der getrennte Abrechnungslauf folgen den bereits dokumentierten Entscheidungen. |
| Kiosk-Nutzerin oder Kiosk-Nutzer, privater und zentraler PIN-Einstieg | `node_10537470429176962305`, Wartungsstatus nach gemeinsamem Muster `node_17051829235404915629`. | PIN und primäre Anmeldung sind beschriftet. Die Lager-PIN-Sperre, die optionalen Rückwege und der neutrale Wartungshinweis verwenden ihre bestehende Komponente. |
| Verifizierter Elternkontakt, Einmalcode → Elternportal → Erklärung | Einmalcode `node_17891227097102199865`, Korrektur `node_468396720640899672`, Formularfehler `node_686606308070756306`, Prüfung `node_18139744515992162277`. Synthetischer Korrekturfall bei 1280 × 900 und 390 × 844. | „Erklärung einreichen“ ist Überschrift und Button. Der Hinweis für Antworten oder Datei steht vor beiden Eingabewegen. Die Bestätigung war anfangs leer. Nach Tastatur-Submit mit Fehler blieb ein anderer Wert erhalten. Fokus wechselte zur Fehlerübersicht und über deren Link zum Feld. Nach erfolgreicher Serverantwort erschien „Status: In Prüfung“. |
| Kiosk-Nutzerin oder Kiosk-Nutzer, PIN-Wiederherstellung | PIN-Vorlage `node_10537470429176962305`; neutrale Rückmeldung im gemeinsamen Kiosk-Rahmen. | Synthetische bekannte und unbekannte Angaben führten in gezielten Tests zur gleichen Rückmeldung. Bei der Prüfung wurde keine echte Nachricht verschickt. |
| Berechtigte Verwaltung, Teilnehmerdetail → Buchungen → Manuelle Buchung | Buchungsdialog `node_2976091998046864059`; synthetische Teilnehmendenansicht auf Desktop und 390 × 844. | Escape führte zum Auslöser zurück. Menge 0 blieb im Dialog mit feldbezogener Fehlermeldung und Fokus im Mengenfeld. Menge 2 wurde gespeichert. Die Seite bestätigte das Hinzufügen der Buchung. |

**Geänderte Elternansicht.** [Desktop vorher](timeline-guardian-before-desktop.png) · [Desktop nachher](timeline-guardian-after-desktop.png) · [Mobil vorher](timeline-guardian-before-mobile.png) · [Mobil nachher](timeline-guardian-after-mobile.png)

**Lagerübersicht bei 768 px.** [Vorher](timeline-camp-768-before.png) · [Nachher](timeline-camp-768-after.png)

### Nachprüfung · Preisregeln und App-Installation im Profil

- **Preisregeln.** Die Felder und Aktionen folgen der vorhandenen Preisregelansicht `node_13046573533898840049`. Der Dialog benutzt die gemeinsame Zentrierung auf dem sichtbaren Fenster. Im kurzen Querformat scrollt das Formular und die beschriftete Schließen-Schaltfläche bleibt erreichbar. [Desktop vorher](followup-price-dialog-before.png) · [Desktop nachher](followup-price-dialog-desktop.png) · [Mobil](followup-price-dialog-mobile.png) · [Kurzes Querformat](followup-price-dialog-short.png)
- **Profilinstallation.** Die Profileinstellungen (`node_15435849071504712742`, `node_14480041288672197821)) behalten ihren Einstieg aus dem Profilmenü. Der App-Bereich öffnet die bestehende Installationshilfe (`node_15565797096014379294)) auch bei ausgeschaltetem Push. Die manuelle iOS-Anleitung wurde im emulierten Chromium-Zustand geprüft. Der Profilpfad und die Installationshilfe bleiben ohne JavaScript erreichbar. Eine tatsächliche Installation per Betriebssystem wurde nicht ausgeführt. [Profil Desktop](followup-profile-install-1280.png) · [Profil Mobil](followup-profile-install-390.png) · [iOS-Anleitung](followup-profile-instructions-390.png)

### Kiosk-Anmeldung nach Nutzersichtprüfung

Die PIN-Referenz `node_10537470429176962305` bleibt für die Anordnung maßgeblich. Sie zeigt keine Selbstregistrierung. Der vorhandene Einstieg für freigegebene Camps steht jetzt mit einem kurzen Hinweis zur Freigabe direkt bei der Teilnehmerauswahl. Bei einer falschen PIN erhält das Eingabefeld den Fokus, wird bei Bedarf ins Sichtfeld gescrollt und ist mit der Fehlermeldung verknüpft.

Mit synthetischen Konten in Chromium geprüft bei 390 × 844, 844 × 390, 1024 × 768 und auf 195 CSS-px Breite als Reflow-Stichprobe. In allen vier Ansichten funktionierten Öffnen und Schließen der Registrierung mit Fokusrückgabe sowie der Wechsel von einer falschen zur korrekten PIN. Native Bildschirmtastatur und Screenreader waren nicht Teil der Prüfung.

### Kiosk-Nacharbeit nach drei mobilen Rückmeldungen

| Ansicht | Stitch | Änderung |
| --- | --- | --- |
| PIN-Anmeldung | `node_10537470429176962305` | Im gestapelten Layout trennt eine 8-px-Fuge das Eingabefeld vom Ziffernblock. Die Authentifizierung nutzt weiter das echte beschriftete PIN-Feld. Im breiten Querformat stehen Formular und Ziffernblock nebeneinander. |
| Getränke im privaten und zentralen Kiosk | `node_13242958034343578708`, `node_8474225942062131429` | Am Getränkebereich steht „Buchungshilfe“. Der vorhandene Dialog erklärt Menge, Buchung und den Weg zu den stornierbaren Schnellbuchungen. |
| Zentral-Kiosk im Lager | `node_8474225942062131429`, `node_4886366754149304610` | Getränke und Verpflegung stehen gemeinsam in der Buchungsspalte. Dienste und Check-in stehen in einer unabhängig hohen Spalte. Die einzelnen Aktionen und Statusinformationen bleiben erreichbar. |

### Kiosk-Anmeldung als zusammenhängender Block

Die vorhandene PIN-Referenz `node_10537470429176962305` gibt die Abfolge vor. Das mittige Formular behält im Querformat zwei Spalten. Die Teilnehmerauswahl und Registrierung stehen links, PIN-Feld und Ziffernblock rechts direkt übereinander. Im Hochformat folgt die PIN-Gruppe auf die Auswahl. „Anmelden“ bleibt im Seitenfluss unter beiden Gruppen, sodass zusätzliche Fehlermeldungen und kurze Fenster den Button nicht überdecken. Das beschriftete PIN-Feld bleibt für Tastatur und Fokusführung erhalten.

Der Link zur PIN-Wiederherstellung steht an der PIN-Gruppe. „Hilfe und weitere Optionen“ bündelt die Hilfe, den Admin-Einstieg, die Darstellung, die bedingt verfügbare Installation und den Hinweis zur erstmaligen PIN-Vergabe.

### Kiosk-Selbstregistrierung

Die vorhandenen hellen und dunklen Stitch-Vorlagen `node_12925142815783956664` und `node_9187697359748313423` geben den Rückpfeil, den Lagerkontext und die schlichte Formularkarte vor. Der bestehende Dialog bleibt mehrstufig, weil Aufenthalt, Tarif und PIN-Bestätigung zur Lageranmeldung gehören. Nach dem Absenden prüft die Lagerleitung die Anmeldung. Der einzige Einstieg steht bei der Teilnehmerauswahl unter „Neu hier?“. Darstellung ist in der PIN-Fußzeile erreichbar. Der Installationsbutton ist aus dieser Seite entfernt.

### Kiosk-Startseite nach Anmeldung (18.12.)

| Ansicht | Stitch-Referenz | Abgleich |
| --- | --- | --- |
| Privater Desktop, dunkel | `node_17306389401957674012` | Die fehlende Variante wurde im vorhandenen Projekt aus der privaten Mobil- und der zentralen Querformat-Vorlage ergänzt. Getränke und Essen stehen links, Saldo und Dokumente mittig, Dienstfortschritt, Dienstplan und Check-in rechts. |
| Privater Kiosk mobil | `node_13242958034343578708`, Dunkelmodus `node_926959457766211818` | Saldo und Fortschritt ergeben den kompakten Einstieg. Danach folgen Getränke, Verpflegung und Dienste in einer Spalte. |
| Zentral-Kiosk | `node_8474225942062131429`, `node_4886366754149304610` | Die breite Ansicht bündelt Saldo und Fortschritt links, Buchungen mittig und Aufgaben rechts. Die schmalere Tablet-Ansicht nutzt zwei Spalten. |

Die vorhandene Buchungshilfe bleibt erreichbar. Die Getränkemenge wird weiterhin vor dem Buchen ausgewählt. Abendessen zeigt den tatsächlichen Buchungsstatus, und Check-in behält seinen Dialog. Die App zeigt nur verfügbare Dienste und Buchungen aus dem jeweiligen Lager. Rechnungen und Archiv sind direkt über eine dezente Zeile erreichbar. Der Zentral-Kiosk verlinkt in dieser Zeile seine vorhandenen PDF-Routen und verwendet die bestehenden Zugriffsprüfungen.

### Verwaltungsseitenleiste (18.12.)

Die vorhandene Verwaltungsnavigation aus `node_2258941356605568230` und `node_7644217041665680256` bleibt auf Desktop und im mobilen Menü der gemeinsame Einstieg. Die Verzeichnisse markieren „Alle Lager“ bzw. „Nutzer“. Ohne ausdrücklich ausgewähltes Lager zeigt die Leiste die globalen Ziele. Ein Wechsel aus dem Lager trägt dessen Kennung in die Verzeichnisse weiter. Das Datenbankmodell lässt genau ein gleichzeitig aktives Lager zu. Geprüft wurden ein leeres Verzeichnis, zwei vorhandene Lager und der Wechsel aus dem zweiten Lager mit erhaltenem Klappzustand. Für Bearbeiter bleiben die Verwaltungslinks ausgeblendet.

### Rückweg aus den Kiosk-Lagerregeln (18.12.)

Die Vorlage `node_1254069492453958641` bleibt für Kopf und Regelkarten maßgeblich. Ein Rückweg direkt vor der Überschrift ergänzt die Vorlage auch bei sichtbaren Regeln. Bei freiwilligem Einstieg oder leerer Liste führt der Link zur Kiosk-Übersicht desselben Modus. Solange Pflichtunterlagen offen sind, führt er über die bestehende Abmeldung zur passenden PIN-Anmeldung. Die Regeln bleiben offen. Ein während der Regelansicht aktivierter Wartungsmodus blockiert die Buchungsansicht weiterhin.

Die [Kiosk-Gesamtabnahme vom 18.12.](kiosk-abnahme-1812.md) führt Routen, Zustände, Stitch-Referenzen und den jeweiligen Prüfstand zusammen.

- [Lagerdaten und Einstellungen](camp-settings-1812.md) dokumentiert die Desktop- und Mobilansicht, die Formularvalidierung und den Sofortschalter für Getränkebuchungen.

- [Alle Schalter der Lagerdaten und Einstellungen](camp-setting-switches.md) ergänzt die Abnahme um die vollständige Feldliste, kritische Bestätigungen und die gemeinsamen Rückmeldungszustände.

Die [Auslagenabnahme](admin-expenses.md) zeigt die eigenständige campbezogene Verwaltung und den vorhandenen Erfassungsdialog im Vergleich zu den Desktop- und Mobil-Exporten.

### Offene LoP · Admin-Lagerübersicht

- [x] Allgemeine Zusammenfassung, Lagerstatus, offene Beträge und gespeicherte Abrechnungsläufe in der Lagerübersicht belassen. Nur die bestehende Teilnehmerabrechnung unter „Teilnehmende“ auslagern. Der Filter bleibt in der Teilnehmendenliste. Der neue Sidebar-Einstieg, Sortierung, Suche und Tabellenlayout wurden in Chromium geprüft. Die Django-Tests prüfen zudem den Wechsel und den Ausschluss archivierter Personen.
- [x] Preisregeln aus der Lagerübersicht auslagern und für die Verwaltung den bestehenden Admin-Einstieg „Finanzen → Preise verwalten“ nutzen. Bearbeiter behalten den vorhandenen Lesezugriff. Schreibzugriff bleibt auf die bestehenden berechtigten Admin-Rollen begrenzt.
- [x] Den doppelten Gemeinschaftsausgaben-Banner aus der Lagerübersicht entfernen. Die eigene Auslagen-Seite, den Zähler im Menü und die Kostenstellenauswertung erhalten.

### Offene LoP · Kiosk-Stammdatenbearbeitung

- [x] Die Stammdatenbearbeitung aus Teilnehmersicht im privaten und zentralen Kiosk mit der [Stitch-Familienreferenz `node_9361864154535287890`](kiosk-stitch-code-1812.md#exporte) abgleichen. Das gemeinsame Template `kiosk_profile.html` und die bestehenden Unterschiede bei Rollen, Berechtigungen und Funktionen erhalten.
- [x] Je Kioskmodus das eigene Profil, Erziehungsberechtigte mit Kind, Begleitpersonen mit eigenem Datensatz sowie den deaktivierten Schalter mit Lesemodus prüfen. Für Desktop, Mobil im Hochformat und Querformat jeweils Einstieg, Feldgruppen, Validierungsfehler, Speichern und Abbrechen sowie den Rückweg im passenden Kioskmodus dokumentieren.
- [x] Fünf ergänzte Zustände aus dem bestehenden Stitch-Projekt `10047472687122415544` wurden per HTML-Export abgeglichen. Die [Vergleichsbilder und Prüfrouten](kiosk-stammdaten.md) zeigen Desktop, Mobil und Tablet quer.

Der gezielte Gesamtlauf für die vier Pakete umfasste 123 Django- und 20 Chromium-Tests. Die native Smartphone-Tastatur und ein physischer Passkey bleiben gesonderte Geräteabnahmen.

## Nachprüfung des Designchecks vom 20.12.2026

Ausgangspunkt ist `56e457d`. Die Nachher-Bilder stammen aus der lokalen Korrektur auf dieser Basis, jeweils mit synthetischen Konten. Maßgeblich sind die HTML-Exporte aus Projekt `10047472687122415544`. Die App verwendet ihre eigenen Schriftdateien, Formulare und Design-Tokens. Es wurden keine externen Skripte oder Beispieldaten aus den Exporten eingebunden.

| Einstieg und Zustand | Vorlage | Ergebnis |
| --- | --- | --- |
| Verwaltung → Teilnehmerliste → Person → Zahlung, Position oder PIN | `node_14915605020221833707` | Lager und Person stehen vor dem Titel. Betrag und Datum der Zahlung stehen am Desktop nebeneinander. Abbrechen führt zur Person zurück. Die beispielhafte Rechnungsnummer und der offene Betrag aus Stitch sind in diesen Formularen keine verlässlichen Kontextdaten. |
| Verwaltung → Lagerdaten & Einstellungen | `node_17130183001438189400` | Zwölf Funktionsschalter stehen am Desktop neben den Stammdaten. Mobil folgen sie im Dokumentfluss. Die zwei weiteren Schalter, Bestätigungen und Rückmeldungen bleiben erhalten. |
| Seitenleiste und Finanztabellen | `node_2258941356605568230`, `node_7644217041665680256`, `node_15944085785313958254`, `node_3003394547426649178` | Sichtbare Symbole, 44 px hohe Gruppen und Links, mindestens 44 px hohe Sortierziele. Beträge in Spline Sans Mono. Die langen deutschen Titel können an Wortgrenzen umbrechen. |
| Finanzen → Preisregeln → Standardpreise | `node_13046573533898840049` | Bei 320 px bleibt das Dokument in Chromium, Firefox und WebKit 320 px breit. Der Scrollbereich umfasst die Tabelle einschließlich der unsichtbaren Feldbeschriftungen. |
| Anmeldung → Impressum oder Datenschutz ohne gültigen Zugang | `node_7366926205350320806` | Die 403-Seite bietet Anmeldung und Lager-PIN an. Vor der Lager-PIN erklärt der Footer den Zugang in beiden Kioskmodi. Er enthält keine Links, die zurück auf dieselbe Sperre führen. |
| Privat und zentral → Profil → Kind | `node_5634303803992371958`, `node_11264921325780023954`, `node_1355466874726232260`, `node_13560003857261036030` | Angemeldete Person, Kind und aktives Profil sind erkennbar. Eigener Datensatz, Begleitperson, Kind und Lesemodus wurden in beiden Varianten geprüft. |
| Profil, Partner, private Benachrichtigungen und Auslagen | Kopf aus `node_14652323892800581734`, Auslagen `node_10821369593454351215`, Benachrichtigungen `node_4961697243320231168` | Gemeinsamer Rückweg, Name, Lager, Abmeldung und zentraler Timer. Installation im privaten Footer bei Browserunterstützung. Die Auslagenliste bleibt im vorhandenen Dialog. Das Formular gruppiert Auslage und Beleg. Für die Benachrichtigungen war Push nur lokal mit Testschlüsseln aktiviert, ohne Zustellung. |
| Erster Tastaturfokus im Dunkelmodus | Designsystem `node_7408607041820979299` | Sprunglink auf Login, Elterncode, Lagerübersicht, Teilnehmerabrechnungen und beiden Lagerzugängen mit 7,69∶1 statt 1,71∶1. Schnelles Schließen des Profil-Dialogs per Escape bei 320 px gab den Fokus in allen drei Browsern zurück. |

Die unabhängige Sichtprüfung betraf den integrierten Diff und ausgewählte App-Bilder. Die spätere Ausrichtung der Formularaktionen und der Gruppenhöhe wurde separat im Browser nachgemessen. Native Tastaturen, physische Passkeys, Screenreader und Betriebssystem-Installation bleiben Geräteprüfungen.

<details>
<summary>Verwaltung · Zahlung · 1280 × 900</summary>

`/participants/50/payments/new/`

![Verwaltung · Zahlung vorher](design-check-2012/zahlung-desktop-vorher.jpg)

![Verwaltung · Zahlung nachher](design-check-2012/zahlung-desktop-nachher.jpg)

</details>

<details>
<summary>Verwaltung · Zahlung · 320 × 844</summary>

`/participants/50/payments/new/`

![Verwaltung · Zahlung vorher](design-check-2012/zahlung-mobil-vorher.jpg)

![Verwaltung · Zahlung nachher](design-check-2012/zahlung-mobil-nachher.jpg)

</details>

<details>
<summary>Verwaltung · Einstellungen · 1280 × 900</summary>

`/camps/1/edit/`

![Verwaltung · Einstellungen vorher](design-check-2012/einstellungen-vorher.jpg)

![Verwaltung · Einstellungen nachher](design-check-2012/einstellungen-nachher.png)

</details>

<details>
<summary>Verwaltung · Abrechnung · 390 × 844</summary>

`/camps/1/participant-settlements/`

![Verwaltung · Abrechnung vorher](design-check-2012/abrechnung-vorher.jpg)

![Verwaltung · Abrechnung nachher](design-check-2012/abrechnung-nachher.png)

</details>

<details>
<summary>Öffentlich · gesperrtes Impressum · 390 × 844</summary>

`/legal/impressum/`

![Öffentlich · gesperrtes Impressum vorher](design-check-2012/rechtstexte-vorher.jpg)

![Öffentlich · gesperrtes Impressum nachher](design-check-2012/rechtstexte-nachher.png)

</details>

<details>
<summary>Privater Kiosk · Auslage · 390 × 844</summary>

`/kiosk/shared-expenses/request/`

![Privater Kiosk · Auslage vorher](design-check-2012/auslage-privat-vorher.jpg)

![Privater Kiosk · Auslage nachher](design-check-2012/auslage-privat-nachher.png)

</details>

<details>
<summary>Zentraler Kiosk · Auslage · 320 × 700</summary>

`/central/kiosk/shared-expenses/request/`

![Zentraler Kiosk · Auslage vorher](design-check-2012/auslage-zentral-vorher.jpg)

![Zentraler Kiosk · Auslage nachher](design-check-2012/auslage-zentral-nachher.png)

</details>

<details>
<summary>Verwaltung · Dunkelmodus · 1280 × 720</summary>

`/camps/1/`

![Verwaltung · Dunkelmodus vorher](design-check-2012/sprunglink-vorher.jpg)

![Verwaltung · Dunkelmodus nachher](design-check-2012/sprunglink-nachher.jpg)

</details>

<details>
<summary>Zentraler Kiosk · Familienprofil · 1280 × 900</summary>

`/central/kiosk/family-members/<id>/profile/`

![Angemeldete Person und aktives Kinderprofil](design-check-2012/familienprofil.png)

</details>

## Verwaltung und Lagerzugang · 21.12.2026

Lokaler Arbeitsstand auf `56e457d`, einschließlich der lokalen Design- und Bedienkorrekturen. Alle Aufnahmen zeigen synthetische Daten in Chromium. „Vorher“ bezeichnet den lokalen Stand vor dieser Nacharbeit. Die [Testkonten](../../README.md#lokale-testkonten) gehören ausschließlich zur lokalen Testinstanz.

Die sechs ergänzten HTML-Exporte aus [Stitch](https://stitch.withgoogle.com/projects/10047472687122415544) wurden mit der Projektkonfiguration lokal gerendert. Stitch lehnte den direkten Render-Aufruf mit „Request contains an invalid argument“ ab. Der Vergleich deckt Aufbau und Elementzuordnung ab. Externe Schrift- und Symbolressourcen waren im lokalen Vorlagenrender ausgeschaltet. Die App verwendet ihre eigenen Komponenten und Icons.

| Einstieg und Zustand | Vorlage | Ergebnis und Grenze |
| --- | --- | --- |
| Verwaltung · `/camps/<id>/` | `node_3755117026499098273` | Zähler öffnen die Anfragen und Auslagen des Lagers. Freie Plätze zählen ab heute, morgen ist eine Teilmenge. Das Ranking bleibt verlinkt. Abrechnungsläufe und Kostenstellen bleiben erhalten. |
| Teilnehmende → Registrierungsanfragen · `/camps/<id>/registrations/` | `node_2846327692212087558`, mobil `node_245073765750714470` | Prüfen öffnet die konkrete Anfrage mit Preiswahl und Aktionen. Ohne PIN bleibt die Freigabe gesperrt. |
| Person geöffnet · `/participants/<id>/` | `node_7326177765683021776` | Namensgruppe nur in der Person, Sprungziele gemäß Rolle. Breite Fachtabellen stehen untereinander und scrollen bei Bedarf im eigenen Bereich. Zahlung, Position, PIN und Archivierung nutzen Dialoge mit den bestehenden Serverprüfungen. |
| Verwaltung · `/camps/<id>/features/` | `node_4697264494472083955`, Schalter `node_7132402113345803466` | Regeln und Unterlagen zeigen die Auswirkung vor der Aktivierung. KJFP aus blendet Rollen und Export aus und sperrt die zugehörigen Downloadrouten. Gespeicherte Rollen bleiben erhalten. |
| Verwaltung · `/camps/<id>/preorders/` | `node_8066688549601872484` | Gemeinsames Speichern der beiden zusammengehörigen Vorbestelloptionen im ausgewählten Lager. Der alte globale Einstieg schreibt keine Daten mehr. |
| Gast · `/kiosk/access/` und `/central/kiosk/access/` | `node_11729589853751715883` | Neutraler Kopf vor der Lagerfreigabe. Gemeinsamer Ziffernblock zusätzlich zur Tastatur, kein eigener Schalter dafür. Beide Darstellungsschalter sind rechts ausgerichtet. |
| Gast · `/login/`, Verwaltung · `/account/profile/` im Dialog | `node_3765208795769440323`, `node_15435849071504712742`, `node_14480041288672197821` | CampTower im Titel und auf der Karte. Installation bleibt nach Anmeldung im Profil erreichbar. Abstand der Profilgruppen bei 320, 390 und 1440 px geprüft. |
| Verwaltung · `/users/`, `/settings/email/` | Nutzerverwaltung `node_18128573611485072060`, bestehendes Versandmuster `node_2714347168125697303` | Nutzerkonten bleiben von Teilnehmenden getrennt. SMTP nach Verbindung, Anmeldung und Absender gruppiert. Lange Betreffe umbrechen, bei wenig Platz scrollt nur die Tabelle. Kein echter Versand. |

<details>
<summary>Lagerübersicht und Registrierungsprüfung · 1440 × 940 und 390 × 844</summary>

![Übersicht vorher](verwaltung-2112/registration-before.png)
![Übersicht mit Aufgaben und Dienstplätzen](verwaltung-2112/registration-1440.png)
![Eigene Liste der offenen Anfragen](verwaltung-2112/inbox-1440.png)
![Anfrage am Desktop prüfen](verwaltung-2112/review-1440.png)
![Anfrage mobil prüfen](verwaltung-2112/review-390.png)

</details>

<details>
<summary>Person und Nutzerkonten · 1440 × 940 und 390 × 844</summary>

![Person vorher](verwaltung-2112/detail-before.png)
![Person mit Menü](verwaltung-2112/detail-1440.png)
![Person mobil](verwaltung-2112/detail-390.png)
![Zahlung erfassen](verwaltung-2112/Zahlung-1440.png)
![Position buchen](verwaltung-2112/Position-390.png)
![PIN setzen](verwaltung-2112/PIN-390.png)
![Nutzerkonten und Rollen](verwaltung-2112/user-1440.png)

</details>

<details>
<summary>Lagereinstellungen und E-Mail · 1440 × 940 und Versandaufträge bei 1128 × 844</summary>

![Nutzerfunktionen](verwaltung-2112/features-1440.png)
![Aktivierung von Regeln und Unterlagen](verwaltung-2112/activation-1440.png)
![Vorbestellungen eines Lagers](verwaltung-2112/preorders-1440.png)
![SMTP-Einstellungen](verwaltung-2112/smtp-1440.png)
![Versandaufträge mit langen Betreffen](verwaltung-2112/mail-1128.png)

</details>

<details>
<summary>Anmeldung, Darstellung und Profil · 1440 × 844 und 390 × 844</summary>

![Verwaltungsanmeldung](verwaltung-2112/login-1440.png)
![Privater Lagerzugang und Darstellung](verwaltung-2112/access-private-1440.png)
![Zentraler Lagerzugang und Darstellung](verwaltung-2112/access-central-390.png)
![Profileinstellungen im Dialog](verwaltung-2112/profile-390.png)

</details>

Die Messungen im Desktop- und Mobilbrowser sind keine Abnahme mit einer nativen Smartphone-Tastatur oder einem physischen Passkey.

## Lagerübersicht nach Lagerphase

Stand 21.12.2026 · lokaler Entwurf auf `56e457d` mit den bereits lokal vorliegenden Verwaltungsänderungen. Alle drei Varianten öffnen über „Alle Lager → Lagername → Übersicht“ auf `/camps/<id>/`. Die Beispiele verwenden synthetische Lager und Personen.

Die sechs HTML-Exporte aus [Stitch](https://stitch.withgoogle.com/projects/10047472687122415544) liefern Aufbau, Reihenfolge, Kennzahlen und Diagrammtypen. Django rendert die Karten mit den CampTower-Tokens, SVG und nativen Fortschrittsbalken. Die Werte stehen als Text zur Verfügung. Die mobilen Aufnahmen zeigen Einstieg und nach unten gescrollte Ansicht mit der echten unteren Navigation.

| Phase und Beispielroute | Desktop · 1440 × 900 | Mobil · 390 × 844 | Inhalt |
| --- | --- | --- | --- |
| Vorlager · `/camps/8/` | `node_17227346987135727242` | `node_8270454498468971089` | Anmeldungen der letzten sieben Tage, Pflichtnachweise für Admins, Zahlungen und Portionen an den ersten bis zu drei Lagertagen |
| Laufend · `/camps/9/` | `node_14069420889207144739` | `node_6475822740903585688` | Umsatz, freie und besetzte Dienstplätze, Verpflegung für morgen und Finanzstatus |
| Nachlager · `/camps/10/` | `node_13294155050480469110` | `node_2383835262703444294` | Offene Beträge und Guthaben, letzte gespeicherte Version, Kioskumsatz und noch zu prüfende Auslagen |

### Entscheidungen und Messwerte

- Das Lagerdatum bestimmt die Phase einschließlich Anfangs- und Endtag. „Zeitraum offen“ vermeidet eine erfundene Phase bei fehlenden Daten. Am letzten Tag zeigt die Übersicht heutige Dienste und lässt die Vorhersage für morgen weg.
- Der doppelte Hinweis „Handlungsbedarf“ entfällt. Größere Diagramme mit Zahlen und Einheiten führen direkt zur jeweiligen Detailansicht. Die Seitenleiste bleibt bei identischen Rechten und Funktionen stabil. Der Dienstplan und das Ranking stehen unter „Dienste“, das Archiv in der Teilnehmerliste und gespeicherte Läufe unter „Finanzen → Abrechnungsläufe & Kostenstellen“.
- „Voll besetzt“ und „Keine Dienste“ bleiben unterscheidbar. Die Gesamtzahl freier Plätze zählt ab heute bis Lagerende. Die Grafik zeigt bis zu vier Tage. Vorbestellungen zählen die aktiven Buchungen der Essensübersicht.
- Der Umsatz umfasst höchstens sieben Lagertage bis heute oder bis zum Lagerende. Es zählen aktive Kioskpositionen der freigeschalteten Bereiche Getränke und Verpflegung. Stornierte, manuelle und Spendenpositionen zählen nicht. Für Bearbeitende führt die Karte zur Finanzübersicht, die Positionsauswertung bleibt Admins vorbehalten.
- Die Übersicht zählt offene Konten und zeigt offene Beträge und Guthaben getrennt. Der Deckungsgrad erreicht 100 % erst bei vollständig gedecktem Soll. Die Detailseite benennt den bisherigen Nettowert als „Saldo nach Guthaben“.
- Gemessen in Chromium bei 320 × 700, 390 × 844, 844 × 390, 1024 × 768, 1280 × 900 und 1440 × 900. In allen 18 Fällen kein horizontaler Seitenüberlauf, keine abgeschnittenen Kartentexte, alle Karten mindestens 44 × 44 CSS-Pixel und keine laufenden Animationen bei reduzierter Bewegung. Sechs gezielte axe-Prüfungen im Dashboard für Kontrast, Linknamen, Überschriftenfolge, ARIA-Werte und verschachtelte Bedienelemente ohne Befund.
- HTTP 200 für 20 Admin- und 18 Bearbeiter-Ziele, je Phase nach URL zusammengefasst. Bearbeitende sehen weder Pflichtnachweisdaten noch „Abrechnungslauf erstellen“. Chromium, Firefox und WebKit wurden mit Tastatureinstieg, vergrößertem Text und dem Weg zu den Abrechnungsläufen ohne JavaScript geprüft. Die isolierte WebKit-Nachprüfung bestand nach einem Timeout beim Start des Testservers. Eine native Geräte- oder Screenreader-Abnahme steht damit nicht fest.

<details>
<summary>Vorlager · Desktop · Stitch und App</summary>

![Vorlager-Desktop in Stitch](dashboard-2112/Vorlager-Desktop-Stitch.png)
![Vorlager-Desktop in CampTower](dashboard-2112/Vorlager-Desktop.png)

</details>

<details>
<summary>Vorlager · Mobil · Stitch und App</summary>

![Vorlager-Mobil in Stitch](dashboard-2112/Vorlager-Mobil-Stitch.png)
![Vorlager-Mobil in CampTower](dashboard-2112/Vorlager-Mobil.png)
![Vorlager-Mobil nach dem Scrollen](dashboard-2112/Vorlager-Mobil-Details.png)

</details>

<details>
<summary>Laufend · Desktop · Stitch und App</summary>

![Laufend-Desktop in Stitch](dashboard-2112/Laufend-Desktop-Stitch.png)
![Laufend-Desktop in CampTower](dashboard-2112/Laufend-Desktop.png)

</details>

<details>
<summary>Laufend · Mobil · Stitch und App</summary>

![Laufend-Mobil in Stitch](dashboard-2112/Laufend-Mobil-Stitch.png)
![Laufend-Mobil in CampTower](dashboard-2112/Laufend-Mobil.png)
![Laufend-Mobil nach dem Scrollen](dashboard-2112/Laufend-Mobil-Details.png)

</details>

<details>
<summary>Nachlager · Desktop · Stitch und App</summary>

![Nachlager-Desktop in Stitch](dashboard-2112/Nachlager-Desktop-Stitch.png)
![Nachlager-Desktop in CampTower](dashboard-2112/Nachlager-Desktop.png)

</details>

<details>
<summary>Nachlager · Mobil · Stitch und App</summary>

![Nachlager-Mobil in Stitch](dashboard-2112/Nachlager-Mobil-Stitch.png)
![Nachlager-Mobil in CampTower](dashboard-2112/Nachlager-Mobil.png)
![Nachlager-Mobil nach dem Scrollen](dashboard-2112/Nachlager-Mobil-Details.png)

</details>

## Personenübersicht, Lageroptionen und lokale Testzugänge · 21.12.2026

Der App-Vergleich führt von `dd51c42` zu `5ff687acd203`. Die vorherigen Aufnahmen im Abschnitt „Verwaltung und Lagerzugang“ zeigen den damaligen Stand. Alle Aufnahmen nutzen synthetische Daten. Die Screens aus [Stitch](https://stitch.withgoogle.com/projects/10047472687122415544) sind lokal gerenderte HTML-Exporte. Die Django-Seiten verwenden CampTower-Komponenten, lokale Schriften und den vorhandenen Rahmen. Die Desktopfenster messen 1440 × 900, bei langen Ansichten zeigt der Screenshot auch den Bereich unterhalb des Fensters. Mobil wurde mit 390 × 844, 320 × 844 in Dunkel und 844 × 390 geprüft.

| Einstieg als Verwaltung | Referenz | Umsetzung und Abgrenzung |
| --- | --- | --- |
| Teilnehmende → Teilnehmerliste → Name, `/participants/1/` | `node_1255013651202069044` | Kennzahlen und Bereichskarten führen zu eigenen Unterseiten. Guthaben und offene Beträge werden unterschieden. Zahlungsprotokoll und Zahlungseingänge bleiben getrennt erreichbar. |
| Name → Stammdaten, `?section=profile` | `node_12010117055182903422`, mobil `node_12123744653334236292` | Kontakt, Person und Aufenthalt mit eigenständigen Karten. Bearbeitende ohne entsprechenden Zugriff sehen weder Stammdaten noch Anwesenheit. Die Seite erhält die bestehende CampTower-Navigation mit langen Namen und mobiler Leiste. |
| Name → Buchungen bzw. Zahlungen und Aktionen, `?section=bookings` und `?section=payments` | Navigation aus `node_1255013651202069044`, bestehende Buchungsdialoge | Die Aktionen bleiben auch im Personenmenü erreichbar. Die Bestätigung für die PIN-Sperre bleibt bestehen. Abbrechen führt zur auslösenden Aktion, nach dem Speichern zum sichtbaren Menüknopf oder zur sichtbaren Aktion. |
| Lager → Nutzerfunktionen, `/camps/1/features/` | `node_965090830148441409` | Vier Gruppen mit 5, 5, 2 und 1 Schaltern. Der gemeinsame Status meldet die bestätigte Einzeländerung. Der im Export gezeigte globale Speicherknopf entfällt wegen Sofortspeicherung. |
| Lager → Vorbestellungen, `/camps/1/preorders/` | `node_446608673468846472` | Die beiden Schalter speichern getrennt für das gewählte Lager. Den Zeitraum bestimmen die Lagerdaten. Eigenständige Zeitfenster aus dem Export unterstützt die App nicht. |
| Lager → Lagerdaten & Einstellungen, `/camps/1/edit/` | Bestehende Lagerdatenansicht, nur reduzierte Seitenkarte | Beide Verweise stehen nur in der Navigation. Die redundante Erläuterung zur Kiosk-Abrechnung entfällt. Stammdaten behalten den eigenen Speicherknopf. |

**Prüfung.** Zwei getrennte Umsetzungspakete für Lageroptionen und Personenansichten, anschließend unabhängige Sicht- und Codeprüfung. Die Integration ergänzt unter anderem die erlaubten Rückwege. Django prüft Rollen, Feldzugriff, Bestätigungen, Rücksprünge und Datumsformat. Playwright prüft Speicherung, Fehler und Tastaturbedienung. Die Browseransichten zeigten keinen horizontalen Seitenüberlauf. Native Eingabefelder folgen Browser und Betriebssystem. Die deutsche Textanzeige nutzt Tag.Monat.Jahr und 24 Stunden.

**Lokale Anmeldung.** [Testzugänge](../../README.md#lokale-testkonten) wurden am echten Startskript auf Loopback in Chromium bei 320, 390 und 1440 Pixeln geprüft. Die Anmeldungen führten zur Verwaltung sowie zum privaten und zentralen Kiosk. Kopieren und die manuelle Alternative wurden mit synthetischen Konten geprüft. Kein Screenshot von Anmeldewerten ist Teil der Abnahme.

<details>
<summary>Personenübersicht · Desktop und Mobil</summary>

![Personenübersicht vorher am Desktop](personen-lager-2112/before-overview-1440.png)

![Personenübersicht im Stitch-Export](personen-lager-2112/node_1255013651202069044.png)

![Personenübersicht am Desktop](personen-lager-2112/overview-1440.png)

![Personenübersicht vorher auf dem Smartphone](personen-lager-2112/before-overview-390.png)

![Personenübersicht auf dem Smartphone](personen-lager-2112/overview-390.png)

</details>

<details>
<summary>Stammdaten · Desktop und Mobil</summary>

![Stammdaten vorher am Desktop](personen-lager-2112/before-profile-1440.png)

![Stammdaten im Stitch-Export](personen-lager-2112/node_12010117055182903422.png)

![Stammdaten am Desktop](personen-lager-2112/profile-1440.png)

![Stammdaten vorher auf dem Smartphone](personen-lager-2112/before-profile-390.png)

![Mobiler Stitch-Export](personen-lager-2112/node_12123744653334236292.png)

![Stammdaten auf dem Smartphone](personen-lager-2112/profile-390.png)

![Stammdaten bei 320 px im dunklen Modus](personen-lager-2112/profile-320.png)

![Stammdaten im Querformat](personen-lager-2112/profile-844.png)

</details>

<details>
<summary>Nutzerfunktionen · Desktop und Mobil</summary>

![Nutzerfunktionen vorher am Desktop](personen-lager-2112/before-features-1440.png)

![Nutzerfunktionen im Stitch-Export](personen-lager-2112/node_965090830148441409.png)

![Nutzerfunktionen am Desktop](personen-lager-2112/features-1440.png)

![Nutzerfunktionen vorher auf dem Smartphone](personen-lager-2112/before-features-390.png)

![Nutzerfunktionen auf dem Smartphone](personen-lager-2112/features-390.png)

</details>

<details>
<summary>Vorbestellungen · Desktop und Mobil</summary>

![Vorbestellungen vorher am Desktop](personen-lager-2112/before-preorders-1440.png)

![Vorbestellungen im Stitch-Export](personen-lager-2112/node_446608673468846472.png)

![Vorbestellungen am Desktop](personen-lager-2112/preorders-1440.png)

![Vorbestellungen vorher auf dem Smartphone](personen-lager-2112/before-preorders-390.png)

![Vorbestellungen auf dem Smartphone](personen-lager-2112/preorders-390.png)

</details>

<details>
<summary>Lagerdaten · Desktop und Mobil</summary>

![Lagerdaten vorher am Desktop](personen-lager-2112/before-settings-1440.png)

![Lagerdaten am Desktop](personen-lager-2112/settings-1440.png)

![Lagerdaten vorher auf dem Smartphone](personen-lager-2112/before-settings-390.png)

![Lagerdaten auf dem Smartphone](personen-lager-2112/settings-390.png)

</details>

<details>
<summary>Unterseiten und Personenmenü</summary>

![Untermenü der ausgewählten Person](personen-lager-2112/menu-390.png)

![Aktionen der ausgewählten Person](personen-lager-2112/actions-390.png)

![Aktionen bei 320 px im dunklen Modus](personen-lager-2112/actions-320.png)

![Buchungen auf der Unterseite](personen-lager-2112/bookings-1440.png)

![Buchungen mit mobiler Sortierung](personen-lager-2112/bookings-390.png)

</details>

## Stammdaten direkt bearbeiten · 21.12.2026

Als Admin über **Teilnehmende → Teilnehmerliste → Name → Stammdaten → Bearbeiten**. Auf `/participants/1/?section=profile` wechseln die vorhandenen Karten zwischen Lesewerten und Eingabefeldern. Ohne JavaScript öffnet `&edit=1` dieselben Karten. „Teilnehmer bearbeiten“ unter Aktionen bleibt für die übrigen Angaben erhalten.

Die beiden HTML-Exporte aus [Stitch](https://stitch.withgoogle.com/projects/10047472687122415544) ergänzen die oben dokumentierten Leseansichten. Die App übernimmt die Feldgruppen, die Aktionen im Kopf, den Alterswert als Text und die Meldung direkt am Feld. Die vorhandene Navigation mit Personenname und Lager bleibt erhalten. Das Datumsformat der Eingabefelder hängt vom Browser ab. Die KJFP-Rolle erscheint nur bei aktivierter Funktion.

<details>
<summary>Desktop · 1440 × 900 · Abreise vor Anreise</summary>

![Stitch Desktop mit Validierungsfehler](inline-stammdaten/node_3690625063198790083.png)
![App mit fokussierter Abreise und Fehlermeldung](inline-stammdaten/error-1440.png)

</details>

<details>
<summary>Mobil · 390 × 844 · Bearbeiten und Fehleranzeige</summary>

![Stitch Mobil mit allen drei Karten](inline-stammdaten/node_3602289698437182972.png)
![App nach dem Einschalten der Bearbeitung](inline-stammdaten/edit-390.png)
![App nach ungültiger Abreise mit sichtbarem Hinweis über der Navigation](inline-stammdaten/focus-390.png)

</details>

**Nachweis für `c49c415abd4b`** mit synthetischen Daten. Das Formular basiert auf `node_3690625063198790083` (Desktop) und `node_3602289698437182972` (Mobil). Chromium, Firefox und WebKit prüften Tastatur, Abbruch, erneutes Öffnen, Speichern und ungültige Abreise. Bei 390 × 844 bleibt die Meldung über der unteren Navigation. In Chromium zusätzlich bei 320 × 844, 844 × 390 und 1440 × 900 nachgemessen. Der Speichervorgang ohne JavaScript wurde in Chromium geprüft. Die 15 fokussierten Django-Tests decken unter anderem den Rollen- und KJFP-Zugriff ab.

## Anwesenheit in der Verwaltung

Admin · synthetisches Testlager · vor der Änderung `b9099a5b493a` · nach der Änderung `6bc9d56fc8ea`. Die Stitch-Bilder zeigen die vollständigen Exporte mit lokal geladenen Schriften und CampTower-Logo, die App-Bilder den sichtbaren Fensterausschnitt. Die HTML/CSS-Exporte aus [Stitch](https://stitch.withgoogle.com/projects/10047472687122415544) ergänzen die Vorlagen `node_9816859159196263647` und `node_11263507613059360273` um zwei reine Leseansichten. PIN- und Speicheraktionen gehören in andere Abläufe. Die bestehende Navigation, die Rechte und die Berechnung der Übernachtungen bleiben erhalten.

| Einstieg und Zustand | Desktop · 1440 × 900 | Mobil · 390 × 844 | Übernahme |
| --- | --- | --- | --- |
| Teilnehmende → Teilnehmerliste → Nora Nordwind → Anwesenheit · `/participants/1/?section=attendance` · vier Personen, unterschiedliche Aufenthalte, Kommentar | `node_13602502574590931515` | `node_15949712281598940130` | Karten mit sieben Nächten je Reihe, getrennten Summen, Symbolen mit Textalternative und datierten Kommentaren. Die Suche findet auch Status und Kommentare. |
| Teilnehmende → Anwesenheit · `/camps/1/attendance/` · 35 Zeilen, 18 Nächte | `node_12897436894828609998` | `node_6392835323097415294` | Legende, Suche, fixierte Namen und Daten, sortierbare Tagessummen, Kommentare und Export. Bei Platzmangel startet die Matrix an der ersten Nacht eines Aufenthalts. Frühere und spätere Nächte bleiben erreichbar. |

Der Export bleibt im Seitenkopf der Lageransicht, damit die gemeinsame Navigation unverändert bleibt. Tage außerhalb eines Aufenthalts werden in den Personensummen nicht mitgezählt. Bei null Übernachtungen wird kein Erhebungsstatus unterstellt. Die Summen gelten für das gesamte Lager, auch wenn die Matrix gefiltert ist.

<details>
<summary>Person und Familie · Desktop</summary>

![Vorher, breite Tabelle](anwesenheit/before-person-1440.png)
![Stitch, Karten für Familienmitglieder](anwesenheit/node_13602502574590931515.png)
![App, vier Personen mit eigenen Summen](anwesenheit/final-person-1440.png)

</details>

<details>
<summary>Person und Familie · Mobil</summary>

![Vorher, die ersten Nächte außerhalb des Aufenthalts](anwesenheit/before-person-390.png)
![Stitch, einspaltige Ansicht](anwesenheit/node_15949712281598940130.png)
![App, vollständiger Kalender mit Kommentar](anwesenheit/final-person-390.png)
![App, dunkles Schema bei 320 × 844](anwesenheit/final-person-320.png)

</details>

<details>
<summary>Gesamtes Lager · Desktop</summary>

![Vorher, Summen vor dem Kalender](anwesenheit/before-camp-1440.png)
![Stitch, Matrix vor den Tagessummen](anwesenheit/node_12897436894828609998.png)
![App, erste Nächte und Tagessummen](anwesenheit/final-camp-1440.png)

</details>

<details>
<summary>Gesamtes Lager · Mobil</summary>

![Vorher, lange Liste der Summen](anwesenheit/before-camp-390.png)
![Stitch, kompakte Matrix](anwesenheit/node_6392835323097415294.png)
![App, Matrix mit Datum und Namensspalte](anwesenheit/final-camp-390.png)
![App, Familienname als Filter](anwesenheit/final-filtered.png)
![App, sortierte Tagessummen bei 320 × 844](anwesenheit/final-totals-320.png)

</details>

Die Datenaufbereitung und Django-Regressionen übernahm `attendance_data`, den ersten Browserfall `attendance_browser`. Sol integrierte die Vorlagen, erweiterte die Browserprüfung und prüfte beide Wege. `attendance_review` verglich die Ansichten unabhängig anhand der Bilder und des Codes. Die längere Lagerbezeichnung darf mobil umbrechen.

31 gezielte Django-Tests decken unter anderem Familien, ungültige Lagerzeiträume, Rollen und XLSX ab. Der Browserfall zu Personenansicht, Matrix, Suche, Sortierung, Tastatur und Download bestand in Chromium, Firefox und WebKit ohne Wiederholungen. In Chromium blieben beim horizontalen und vertikalen Scrollen die Namensspalte und die Datumszeile an ihrer Position. Kein seitlicher Seitenüberlauf bei 320 × 844, 390 × 844, 844 × 390 oder 1440 × 900. Bildschirmleser auf einem echten Gerät wurden nicht geprüft.

### Guthaben in der Personenübersicht

Verwaltung → Teilnehmerliste → Name (`/participants/1/`, synthetische Daten). Wie in [Stitch](personen-lager-2112/node_1255013651202069044.png) (`node_1255013651202069044`) folgen auf die Kennzahlen die Bereichskarten. Die Kachel „Auszahlungen“ führt zu `?section=payouts`. In Chromium waren dort dieselben 352,00 € verfügbar wie in der Kennzahl der Übersicht. Es wurde keine Auszahlung ausgelöst. Fünf gezielte Django-Tests prüften Anzeige, Navigation, Auszahlungsrechte und Export.

<details>
<summary>Desktop · 1440 × 900 · vollständige Seite</summary>

![Vorher mit zusätzlicher Aufforderung, 42b571f](guthaben/before-1440.png)
![Nachher mit Guthaben als Kennzahl, eef3d5b](guthaben/after-1440.png)

</details>

<details>
<summary>Mobil · 390 × 844 · Seitenende</summary>

![Vorher mit doppeltem Hinweis, 42b571f](guthaben/before-end-390.png)
![Nachher mit direktem Abschluss nach den Bereichen, eef3d5b](guthaben/after-end-390.png)

</details>

### Kioskumsatz im lokalen Testlager

Verwaltung → Local Testlager Active → Übersicht (`/camps/1/`, laufendes Lager, synthetische Daten). Verglichen wurden die Kacheln von `a2936aa` und `1886666` mit der bestehenden [Desktopvorlage](dashboard-2112/Laufend-Desktop-Stitch.png) (`node_14069420889207144739`) und [Mobilvorlage](dashboard-2112/Laufend-Mobil-Stitch.png) (`node_6475822740903585688`).

Vor der Korrektur fehlte den Demobuchungen die Kioskzuordnung. Nach erneutem Start über `scripts/start-testinstanz.sh` enthielt die Grafik 27 Getränke- und 13 Essensbuchungen mit zusammen 240,50 €. Im zweiten Demolager „Buchung und Positionsauswertung“ (`/camps/5/`) waren es 54 Buchungen mit 225,00 €. Bei zwei Neustarts blieben IDs, Kontozuordnung, Art, Menge, Preis, Datum und Stornostatus aller 128 Positionen gleich. Die Umsatzberechnung blieb unverändert.

<details>
<summary>Desktop · Chromium · 1440 × 900</summary>

![Fehlende Zuordnung beim ersten Start](kioskumsatz/before-1440.png)
![Grafik mit vier Tageswerten nach Neustart](kioskumsatz/final-1440.png)

</details>

<details>
<summary>Mobil · Chromium · 390 × 844 und 320 × 700</summary>

![Leere Umsatzkarte vor der Korrektur](kioskumsatz/before-390.png)
![Umsatzkarte bei 390 Pixeln](kioskumsatz/final-390.png)
![Vier Tageswerte unter den zugehörigen Punkten im dunklen Schema bei 320 Pixeln](kioskumsatz/final-320.png)

</details>

Geprüft mit 19 gezielten Django-Tests, dem Chromium-Test für die drei Lagerphasen und Browseraufrufen beider Demolager. Bei allen drei Fenstergrößen lagen die Datumsmitten weniger als einen CSS-Pixel neben den zugehörigen Punkten.

### Lokale Testzugänge und Beispielregeln · 21.12.2026

[Anleitung und Konten](../../README.md#lokale-testkonten) · Chromium mit dem lokalen Startskript, synthetische Daten, Kopierwerte in den Aufnahmen verdeckt. Vergleich zwischen `e870c1f` und `a944d94`. Die HTML-Exporte aus Stitch-Projekt `10047472687122415544` liefern den aufklappbaren Bereich, die Namensschaltfläche und die getrennten Kopierfelder. Unter 320 Pixeln verfügbarer Kartenbreite entfällt das zusätzliche Wort „Anmelden“, damit lange Rollenbezeichnungen Platz haben. Der zugängliche Name bleibt erhalten.

<details>
<summary>Verwaltung · /login/ · Desktop 1440 × 940</summary>

![Bisherige Kopierfelder](testzugang/admin-before.png)
![Stitch CT25 Desktop, node_11557352992657700682](testzugang/node_11557352992657700682.png)
![Adam Admin und weitere Testkonten mit Anmeldeaktion](testzugang/admin-desktop.png)

</details>

<details>
<summary>Privater Kiosk · /kiosk/login/ · Desktop 1440 × 940 und Mobil 390 × 844</summary>

![Vorher mit zwei Personen](testzugang/person-before.png)
![Stitch CT25 Kiosk, node_2143252953634047373](testzugang/node_2143252953634047373.png)
![Anmelde- und Kopiertasten am Desktop](testzugang/kiosk-desktop.png)
![Anmeldung mit persönlicher PIN im dunklen Farbschema](testzugang/kiosk-mobil.png)

</details>

<details>
<summary>Hinweise und Regeln · privat 1440 × 940 bzw. 1440 × 1180 und zentral 1024 × 768</summary>

![Mara sieht auf der Kiosk-Startseite zwei Hinweise](testzugang/home.png)
![Nils sieht im zentralen Kiosk zwei Freigaben](testzugang/regeln-tablet.png)
![Vorher, einzelne Bestätigung mit gestreckter Meldung](testzugang/message-before.png)
![Oona nach Einreichen der ersten von zwei Regeln](testzugang/message-after.png)

</details>

Die Regelseite nutzt weiterhin `node_1254069492453958641`. Unter `/kiosk/consent/` schrumpfte der einzeilige Erfolgshinweis bei gleicher Fenstergröße von 239 auf 47 Pixel. Er ist mit den Regelkarten ausgerichtet. Die Beispiele enthalten unterschiedlich viele Regeln. Unter `/central/kiosk/consent/` waren dieselben Einreichungen nach erneutem Start vorhanden.

Die Namensauswahl schickte pro Anmeldeschritt genau einen regulären POST. Kopieren löste keine Anmeldung aus. Geprüft wurden auch die Tastatur, die manuelle Anmeldung ohne JavaScript, die Begleitperson mit eigenem Datensatz, der Pflichtstopp bei offenen Regeln und die Abgrenzung des lokalen Testmodus. Eine manuell geänderte persönliche PIN blendet den Schnellzugang aus, ohne den Fehlversuchszähler zu verändern.

## Kiosk mit Lagerhinweisen

Vergleich der angemeldeten Startseite im laufenden Lager von `283f928` mit `2935b39` in Chromium. Alle Namen, Hinweise und Buchungsdaten sind synthetisch. Einstieg über Lager-PIN und persönliche Anmeldung, privat unter `/kiosk/` und zentral unter `/central/kiosk/`.

Die Vorlagen `node_7616560706951260963` und `node_6671429459441026653` zeigten den Zustand mit zwei Hinweisen und einem einzelnen Getränk nicht. Die Ergänzung im Stitch-Projekt `10047472687122415544` ist `node_7988925493297571105`. Aus dem HTML/CSS-Export `screens/ct26-kiosk-hinweise/CT26KioskHinweise.html` wurden die kompakte Erfolgsmeldung, das responsive Hinweisraster und die volle Breite für ein einzelnes Angebot in die gemeinsame Kioskansicht übernommen. Buchungshilfe und Tagesdialog bleiben über die vorhandenen Aktionen erreichbar.

Zuvor summierten sich die Abstände der untereinander angeordneten Karten. Bei 1280 × 720 sank die Höhe der beiden Hinweise von 309 auf 83 Pixel. Die ersten Buchungsflächen beginnen bei 278 statt 564 Pixeln. Bei 390 × 844 bleiben die Hinweise untereinander. Die erste Essensbuchung beginnt bei 501 statt 686 Pixeln.

<details>
<summary>Privater Kiosk · hell · 1440 × 940</summary>

![Vorher mit zwei gestapelten Hinweisen und halber Getränkekachel](kiosk-hinweise/before-private-1440.png)
![Stitch mit zwei Hinweisen über der Buchungszeile](kiosk-hinweise/stitch-desktop.png)
![Nachher mit Hinweisen in einer Zeile und breiter Getränkekachel](kiosk-hinweise/after-private-1440.png)
![Zusatzfall mit sechs Getränken und einem Hinweis bei 1440 × 900](kiosk-hinweise/edge-1.png)

</details>

<details>
<summary>Zentraler Kiosk · dunkel · 1280 × 720</summary>

![Vorher mit wenig Platz zum Buchen](kiosk-hinweise/before-central-1280.png)
![Nachher mit sichtbaren Buchungen, Saldo und Diensten](kiosk-hinweise/after-central-1280.png)

</details>

<details>
<summary>Privater Kiosk · hell · 390 × 844</summary>

![Vorher mit schmaler Getränkekachel](kiosk-hinweise/before-private-390.png)
![Stitch bei 390 Pixeln Breite, vollständige Seite](kiosk-hinweise/stitch-mobile.png)
![Nachher mit Getränk und Essen über dem Saldo](kiosk-hinweise/after-private-390.png)
![Nach dem Scrollen sind die Saldo-Aktionen und der Check-in erreichbar](kiosk-hinweise/mobile-scroll.png)

</details>

23 fokussierte Django-Tests und vier Chromium-Tests bestanden. Der neue Browserfall prüft zwei aktive Hinweise, einen ausgeblendeten Hinweis, die Desktop-Anordnung, die einzelne Getränkekachel und den mobilen Umbruch. Zusätzlich geprüft wurden die Buchungshilfe, Mengenwahl und Essensdialog sowie sechs Getränke mit null, einem und drei Hinweisen einschließlich langer Texte bei 320, 390, 1024 und 1440 Pixeln. Kein horizontaler Überlauf. Die unabhängige Sichtprüfung ergab keinen weiteren Desktop-Befund.

## Kioskmenü und mobile Fußzeile

Die synthetischen Browseraufnahmen vergleichen `dd5f0d3` mit `0147625`. Der Stitch-Export `CT27KioskMehr.html` aus Projekt `10047472687122415544`, `node_6078964362253997589`, ergänzt das Menü `node_17522302820537830053` um die Darstellungsgruppe aus `node_11729589853751715883`. Das gemeinsame Menü übernimmt die begrenzte Dialogbreite, ganze Schalterzeilen und rechts ausgerichtete Zustände und Schienen. Das Beispiel in Stitch zeigt eine Auswahl der Menüpunkte. Die App behält alle jeweils freigegebenen Aktionen und ihre Erläuterungen.

<details>
<summary>Mehr · privat unter /kiosk/ und zentral unter /central/kiosk/ · 390 × 808</summary>

![Privat vorher mit versetzten Schaltern](kiosk-mehr/before-private-menu-390.png)
![Stitch bei 390 Pixeln Breite](kiosk-mehr/stitch-mobile.png)
![Privat nachher mit beiden Schaltern aus](kiosk-mehr/after-private-menu-390.png)
![Zentral mit dunklem Farbschema und normalem Kontrast](kiosk-mehr/after-central-menu-390.png)

</details>

<details>
<summary>Mein Profil · privat unter /kiosk/profile/62/ · bis zum Formularende gescrollt · 390 × 808</summary>

![Vorher mit zusätzlicher Fußzeile und zweiter Abmeldung](kiosk-mehr/before-profile.png)
![Stitch Eigenes Profil bei 390 Pixeln Breite](kiosk-mehr/stitch-profile.png)
![Nachher mit Speichern und Abbrechen über der Navigation](kiosk-mehr/after-profile.png)

</details>

<details>
<summary>Weitere Bereiche · privat unter /kiosk/ · 1280 × 820</summary>

![Vorher mit Schaltern nebeneinander](kiosk-mehr/before-private-menu-1280.png)
![Stitch Desktop bei 1440 Pixeln Breite](kiosk-mehr/stitch-desktop.png)
![Nachher mit bündigen Schaltern](kiosk-mehr/after-private-menu-1280.png)

</details>

Das mobile Profil folgt `node_11264921325780023954`. Bei der privaten Navigation bis 780 Pixel bleiben Abmelden oben und Mehr unten. Mehr führt zu Darstellung, Installation, freigeschalteten Regeln und Rechtstexten. Bei offenen Pflichtregeln ist das Menü gesperrt. Dann bleiben die direkten Links erhalten. Die bestehende Entscheidung über die Sperre wird für die Anzeige wiederverwendet. Der zentrale Kiosk hat keine feste untere Navigation und behält seine eigenen Rückwege.

Die Prüfung bei 390 Pixeln ergab 0 statt 32 Pixel horizontalen Versatz. Chromium prüfte beide Modi mit Tastatur bei 320, 390, 780, 781, 844 und 1280 Pixeln Breite. Der Menütest mit Profil und Rechtstexten bestand auch in Firefox und WebKit. Die gesperrten Wege bis zum PDF, Wartung, Installationshilfe und Profil wurden gezielt in Chromium geprüft. Alle 18 Django-Tests der Zustimmungssperre bestanden.

## Mobile Kiosknavigation und Saldo

21.12.2026 · Vorher `44fb63b` · App `4eac8c9` · Stitch-Projekt `10047472687122415544`. Die Belege verwenden synthetische Daten. Für den mobilen Start im laufenden Lager gilt die folgende Reihenfolge. Ältere Aufnahmen mit der Saldokarte unter den Buchungen zeigen den früheren Stand.

| Einstieg und Zustand | Vorlage und Umsetzung | Browserbefund |
| --- | --- | --- |
| Privat `/kiosk/`, angemeldet, zwei Hinweise | `node_9942821016988884108` · HTML-Export `screens/ct26-kiosk-saldo-zuerst-privat/CT26KioskSaldoZuerstPrivat.html` | Bei 390 × 808 beginnt der Saldo bei 135 px, die Hinweise bei 285 px und die Buchung bei 479 px. |
| Zentral `/central/kiosk/`, angemeldet, zwei Hinweise | `node_17396671385462785341` · HTML-Export `screens/ct26-kiosk-saldo-zuerst-zentral/CT26KioskSaldoZuerstZentral.html` | Bei 390 × 808 beginnt der Saldo bei 148 px, die Hinweise bei 298 px und die Buchung bei 492 px. Die App zeigt den dunklen Modus und den laufenden Timer. |
| Startseite vor und nach dem Lager, Menü | `node_17202159709884474366`, `node_804728258671490810`, Menü `node_6078964362253997589` | Gemeinsamer Kopf mit einer Abmeldung. „Mehr“ enthält auch nach dem Lager die Darstellung. Im zentralen Kiosk bleibt das Menü im Kopf. |
| Profil, Familie, Dienste unter beiden Kioskpfaden | `node_11264921325780023954`, `node_5725111169200797267` | Ein Rückweg im Lesemodus. „Abbrechen“ bleibt bei bearbeitbaren Feldern. Ein Filter-Reset im leeren Dienstplan. Der private mobile Einstieg „Dienste“ ersetzt den zweiten Listenlink. Einzeldienste bleiben direkt erreichbar. |
| `consent/` und `consent/settings/`, freiwillig oder gesperrt | `node_1254069492453958641`, `node_4322434294431513833` | Name nur im Kopf. Leseeinstellungen sind von der Darstellung getrennt. Bei Pflichtregeln bleiben Abmeldung, Rechtstexte und Darstellung direkt erreichbar, da „Mehr“ gesperrt ist. |
| `/help/`, Impressum und Datenschutz | Bestehender Kiosk-Unterseitenkopf wie im Profil. Für die Textseiten gibt es keine eigene neue Vorlage. | Zurück bleibt im angemeldeten privaten bzw. zentralen Kiosk. Bei einer Sperre führt der Rückweg aus dem Datenschutz zu den Regeln. |
| Wartung und Desktop | `node_4442015004459912451`, `node_7988925493297571105` | Wartung in beiden Modi ohne Buchung. Am Desktop bleibt die Saldokarte rechts. |

Aus den beiden mobilen HTML/CSS-Exporten wurden die Reihenfolge der Gruppen und die kompakte Anordnung von Saldo und Aktionen bis 979 px übernommen. Die App verwendet eine Saldokarte mit den vorhandenen Komponenten. Kurzzeitige Systemmeldungen bleiben davor. Die freigeschaltete Spendenaktion bleibt neben den Details erreichbar. Auf sehr schmalen Geräten dürfen die Aktionen umbrechen. Der Saldo verdeckt beim Scrollen keine Inhalte.

<details>
<summary>Privat bei 390 × 808 · vorher, Stitch und App</summary>

![Privat vorher](kiosk-mobil/before-private.png)
![Privat mit Saldo zuerst im Stitch-Export, ganze Seite](kiosk-mobil/stitch-private.png)
![Privat mit Saldo vor den Hinweisen](kiosk-mobil/after-private.png)

</details>

<details>
<summary>Zentral bei 390 × 808 · vorher, Stitch und App</summary>

![Zentral vorher](kiosk-mobil/before-central.png)
![Zentral mit Saldo zuerst im Stitch-Export, ganze Seite](kiosk-mobil/stitch-central.png)
![Zentral mit Saldo unter dem Timer und der Anmeldebestätigung](kiosk-mobil/after-central.png)

</details>

<details>
<summary>Lagerregeln, Hilfe und Nachlager bei 390 × 808</summary>

![Private Regeln vorher](kiosk-mobil/before-rules.png)
![Private Regeln mit einem Namen und einem Rückweg](kiosk-mobil/after-rules.png)
![Private Pflichtregeln mit Abmeldung](kiosk-mobil/required.png)
![Zentrale Hilfe vorher](kiosk-mobil/before-help.png)
![Zentrale Hilfe mit Rückweg und Timer](kiosk-mobil/after-help.png)
![Privates Menü nach Lagerende vorher](kiosk-mobil/before-post-menu.png)
![Privates Menü nach Lagerende mit Darstellung](kiosk-mobil/final-post-menu.png)

</details>

<details>
<summary>Schmal, quer und am Desktop</summary>

![Zentral bei 320 × 640](kiosk-mobil/narrow.png)
![Privat bei 740 × 390](kiosk-mobil/landscape.png)
![Stitch-Referenz für den Desktop](kiosk-hinweise/stitch-desktop.png)
![Privat bei 1440 × 940](kiosk-mobil/desktop.png)

</details>

Chromium erfasste bei 390 × 808 im laufenden Lager 32 private und 30 zentrale Ansichten und Dialogzustände. Enthalten waren Zugang, Anmeldung, Registrierung, PIN-Wiederherstellung, Startseite, Menü, Profil, Kind, Partner, Regeln, Leseeinstellungen, Rechtstexte, Hilfe, Dienste, Auslagen, PIN-Wechsel, Kontakt, Schnellbuchung, Familie, Getränke, Mahlzeiten, Check-in und Saldo. Benachrichtigungen und Installation wurden nur privat geprüft. Zusätzliche Prüfungen deckten die Rückwege aus Tagesdialog, Dienstdetails und Hilfe sowie die Aktionen der PDF-Vorschau ab. Bei 320 × 640 und 740 × 390 wurden je 13 private und 12 zentrale Zustände geprüft. In den gemessenen Ansichten trat kein horizontaler Seitenüberlauf auf.

Die Umsetzung war zwischen `mobile_saldo` (Startseite), `mobile_subpages` (Unterseiten) und der Integration (gemeinsame Navigation, Hilfe, Rechtstexte und Sperre) aufgeteilt. Die unabhängige Sichtprüfung durch `mobile_review` fand den doppelten Namen über den Regeln. Die korrigierte Ansicht ist oben abgebildet. 192 gezielte Django-Tests, neun Chromium- und drei WebKit-Fälle bestanden. Nach der Ergänzung der direkten Links bei gesperrtem Menü bestanden die drei betroffenen Fälle erneut in beiden Browsern. Native Tastatur, Screenreader, Geräteinstallation, Push-Zustellung und native PDF-Darstellung wurden damit nicht geprüft.

## Prüfzähler in der Verwaltungsnavigation

Am 21.12.2026 verglichen wir die Lagerübersicht `/camps/1/` als Admin mit synthetischen Testdaten auf `b8cb729` und `862d61d2bdc1`. Die Übersichtsseite behält ihre Kennzahlen. Im Menü erscheinen nur Aufgaben, die die jeweilige Rolle im ausgewählten Lager bearbeiten darf. Bei null Aufgaben entfällt der Zähler.

- **Lagerregeln und Unterlagen** zeigt eingeklappt drei Prüfaufgaben. Geöffnet stehen zwei aktuelle Einreichungen bei „Einreichungen kontrollieren“ und ein ungeprüfter Kontakt bei „Elternkontakte zuordnen“. Fehlende Unterlagen, frühere Fassungen und bereits entschiedene Einreichungen zählen nicht mit.
- **Finanzen** zeigt eingeklappt eine ausstehende Gemeinschaftsausgabe. Geöffnet steht die Eins am vorhandenen Eintrag „Auslagen“. Die Summe verschwindet beim Aufklappen auch aus dem zugänglichen Namen der Gruppe.

Vorlage im Stitch-Projekt `10047472687122415544` war `node_1770521657517191061` aus `html/CT28Pruefzaehler.html`. Aus dem Export stammen die Anordnung der Gruppensummen vor dem Klappsymbol, rechtsbündige Einzelwerte und mindestens 24 Pixel große Zahlenmarken. Die App verwendet dafür die vorhandenen Warnfarben und behält ihre Symbole, weiteren Finanzlinks und nativen Klappgruppen.

<details>
<summary>Stitch-Vorlage und App im Vergleich · Desktop und Mobil</summary>

![Stitch mit eingeklappten Gruppen links und Einzelzählern rechts](nav-pruefzaehler/stitch.png)

| Chromium, Ausschnitt | Vorher | Nachher |
| --- | --- | --- |
| 1280 × 900, zu | ![Desktop vorher zu](nav-pruefzaehler/before-1280-closed.png) | ![Desktop mit Summen](nav-pruefzaehler/after-1280-closed.png) |
| 1280 × 900, offen | ![Desktop vorher offen](nav-pruefzaehler/before-1280-open.png) | ![Desktop mit Einzelwerten](nav-pruefzaehler/after-1280-open.png) |
| 390 × 844, zu | ![Mobil vorher zu](nav-pruefzaehler/before-390-closed.png) | ![Mobil mit Summen](nav-pruefzaehler/after-390-closed.png) |
| 390 × 844, offen | ![Mobil vorher offen](nav-pruefzaehler/before-390-open.png) | ![Mobil mit Einzelwerten](nav-pruefzaehler/after-390-open.png) |

| Weitere Ansichten | Eingeklappt | Ausgeklappt |
| --- | --- | --- |
| 320 × 640 | ![Schmal mit Summen](nav-pruefzaehler/after-320-closed.png) | ![Schmal mit Einzelwerten](nav-pruefzaehler/after-320-open.png) |
| 390 × 844, dunkel | ![Dunkel mit Summen](nav-pruefzaehler/after-390-dark-closed.png) | ![Dunkel mit Einzelwerten](nav-pruefzaehler/after-390-dark-open.png) |

</details>

`badge_counts` implementierte die Zählung und die Django-Tests, `badge_browser` den Browserfall. `badge_review` prüfte unabhängig die Zählregeln, Rollen und Darstellung. Die Integration umfasst das gemeinsame Menü, die schmalere Gruppenbeschriftung und die Wiederherstellung der Scrollposition, falls WebKit sie vor dem Laden der Schriften begrenzt.

47 gezielte Django-Tests und 12 Browserfälle in Chromium, Firefox und WebKit prüften unter anderem Lager- und Rollengrenzen, Tastaturbedienung, Menüwechsel und Neuladen. Die abgebildeten Zeilen sind mindestens 44 CSS-Pixel hoch. Auch bei 320 Pixeln Breite musste das Menü nicht horizontal scrollen. Die Prüfung der zugänglichen Beschriftungen erfolgte im Browser ohne praktischen Test mit einem Screenreader.

### Notbetrieb (#693)

Die bestehende Offline-Karte aus `node_15405931217189857364` und `node_875968379310870993`
führt nach dem Verbindungsverlust per GET zurück zum jeweiligen Einstieg.
Verwaltung auf `/camps/` nach dem Offline-Ereignis in Chromium mit synthetischem Lager
[1280 × 800 hell](notbetrieb-1280.png) und [390 × 844 dunkel](notbetrieb-390.png).
