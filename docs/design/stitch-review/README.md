# Abgleich mit den CampTower-Vorlagen

Quelle ist [Stitch-Projekt 10047472687122415544](https://stitch.withgoogle.com/projects/10047472687122415544). Maßgeblich ist der zugeordnete Screen pro Ansicht und Gerätegröße, danach `DESIGN.md`. Die App-Aufnahmen verwenden synthetische Lager- und Kontodaten. Das Logo hat denselben Git-Blob wie `public/favicon.svg` in `Camptower/camptower.com`.

## Überarbeitete Ansichten im Draft

| Ansicht | Stitch-Screen | Prüfung in der App |
| --- | --- | --- |
| Lagerübersicht | `node_16575472322395816165`, mobil `node_4320142381498204411` | Kontext im Header, Seitenleiste am Rand, Konto am unteren Rand, vier Kennzahlen, Auswahl und Suche über der Tabelle. Zusätzliche Abrechnungswerte bleiben aufklappbar. |
| Lagerliste | `node_18099243520767366769`, mobil `node_11850300215730521480` | Kartenraster ohne Desktop-Sidebar, Suche und Sortierung über den Karten, bestehende Ziele für die jeweiligen Rollen. |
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

## Vergleich der übrigen Oberflächen

Die fünf Teilprüfungen haben bestehende App-Aufnahmen und Templates mit dem Stitch-Inventar verglichen. Die folgende Übersicht benennt die Zuordnung sowie verbleibende Abweichungen. Ein frischer Browsernachweis liegt für die oben bebilderte Auswahl vor.

| Oberfläche | Vorlagen im Projekt und verbleibender Abgleich |
| --- | --- |
| Teilnehmerverwaltung, Detail, Buchungen, Ein-/Auszahlungen, Archiv | `node_16361899190574285263`, `node_4899659998631502666`, `node_2976091998046864059`. Der Dienststatus in der Verwaltung und die Reihenfolge von Saldo und Stammdaten im Detail weichen ab. Rolle und Berechtigung müssen bei der Anordnung erhalten bleiben. |
| Lager anlegen und bearbeiten, PIN, Nutzerfunktionen, Import und Auswertung | `node_6517782070082115548`, `node_8529695568829523054`, `node_9816859159196263647`, `node_7132402113345803466`, `node_16979918387318908708`, `node_3003394547426649178`. Die generischen Formulare und Importzustände brauchen einen eigenen Vergleich im Browser. |
| Anwesenheit, Essen, Kalender, Dienstplan, Vorlagen, Dienst bearbeiten und Report | `node_11263507613059360273`, `node_4119674138745659014`, `node_5766521492612289029`, `node_16433149607708586569`, `node_13041789234481847120`, `node_2334160934080246284`, `node_5725111169200797267`, `node_4150132850943969003`. Die drei Essenskennzahlen sind angeglichen. Der Dienstplan nutzt breitere Filter und Aktionen als die Referenz. |
| Preisregeln, Auslagen, Belege und Abrechnungsläufe | `node_13046573533898840049`, `node_16015001689181556272`, `node_10569134544661628528`, `node_15043890065285571638`, `node_13102485276743263899`, `node_14146406745288046720`, `node_10503722070814748308`. Der bestehende eigenständige Preisregel-Editor erhält den Bearbeitungsschritt. Auslagen- und Abrechnungsdetail benötigen aktuelle Vergleichsaufnahmen. |
| Nutzer, eigene Profile, Passkeys und Kennwort-Wiederherstellung | `node_18128573611485072060`, P1-Profilvarianten, `node_5407067575740588854`, `node_3219852796602718`, `node_10525131775212483781`, `node_5386291393006377131`. Für Kontoanlage, Kontobearbeitung, Kennwortsetzung durch Leitung und Versandbestätigung fehlt eine exakte Zuordnung. |
| Versand, Ankündigungen, Vorbestellung, Push, Updates, Einrichtung, Hilfe und 404 | `node_2714347168125697303`, `node_7238793859353201492`, `node_17492719594132958926`, `node_8066688549601872484`, `node_8705830977834640800`, `node_4961697243320231168`, `node_18333810108642302716`, `node_2837921004550265924`, `node_10975514254928693994`, `node_4602729449026536081`, `node_15054556745242121052`. Mehrere Support- und Systemansichten verwenden weiterhin generische Panels. |
| Kiosk-Zugang, private Startseite, Zentral-Tablet, Mobilmenü, Vor-/Nachlager, deaktivierte Module, Wartung | `node_10537470429176962305`, `node_13242958034343578708`, `node_8474225942062131429`, `node_4886366754149304610`, `node_17522302820537830053`, `node_74564697081696184`, `node_17780404481862872281`, `node_17051829235404915629`. Bei der privaten Startseite beanspruchen Kopf und Hilfetexte mehr Platz. Tablet-Navigation und Wartung wurden bereits in eigenen Paketprüfungen belegt. |
| Kiosk-Registrierung, Profil, Familie, PDF, Auslagen, Partner und App-Installation | `node_12925142815783956664`, `node_17312252268694962916`, `node_12374140985524703134`, `node_2394405213725881337`, `node_12925142815783958342`, `node_7980801617973570103`, `node_15565797096014379294`. Die schrittweise Registrierung und das kurze PDF-Fenster sind durch vorhandene Paketaufnahmen belegt. Die übrigen Dialoge benötigen einen erneuten Vergleich. |
| Rechtliche öffentliche Seiten, unveröffentlichte Seiten und Fehler im Editor | `node_15784273747158570448`, `node_294860917162600634`, `node_2165007242975123229`, `node_2396101517820079658`, `node_9807178074163534624`. Der Editor zeigt Feldfehler, die eigene Fehlerzusammenfassung des Stitch-Screens fehlt. |
| Unterlagen, Einwilligung, Papiernachweis, Elternkontakte, Einladungen, Korrekturen und Aufbewahrung | `node_1254069492453958641`, `node_4322434294431513833`, `node_5616989819254477397`, `node_2609972016635947890`, `node_7295479631302113642`, `node_5512100478681399848`, `node_9975721103584699336`, `node_3558716968095084518`, `node_3897917649478894206`, `node_3021881608298290097`. Kontaktlisten und schreibgeschützte Vorschauen sind funktional vorhanden, die Kartenhierarchie und die Formzustände benötigen weiteren Abgleich. |
| Technischer Django-Admin, generische 403/500 und weitere technische Zwischenzustände | Keine exakte Stitch-Zuordnung bestätigt. |

## Stichproben im laufenden Build

Chromium hat 47 Einstiege bei 1280 und 390 Pixeln ausgeführt. Die 94 Layoutprüfungen meldeten weder horizontales Scrollen auf Dokumentebene noch JavaScript-Fehler. Der absichtlich ungültige Pfad zeigte die 404-Ansicht. Der Kiosk-Hilfeaufruf erreichte ohne Lagerzugang die Zugangsschranke. Die Neuanlage von Schichtvorlagen öffnete die gemeinsame Vorlagenansicht.

Chromium und WebKit haben Kartenliste, Lagerübersicht, Gruppen für Lagerregeln und Tastaturbedienung der Navigation geprüft. Die KJFP-Browserprüfung hat die echte Excel-Arbeitsmappe und das ZIP-Paket heruntergeladen und die Dateisignaturen geprüft. Die Einreichungsprüfung hat Filter und Fokus über zehn Entscheidungen verfolgt. Der Offline-Test hat den Service Worker und dessen Fallback verwendet.
