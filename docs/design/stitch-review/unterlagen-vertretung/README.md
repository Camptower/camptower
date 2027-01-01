# Unterlagen und Vertretung

**Paket 4 des [UI-Audits](../../ui-audit.md#paket-4-unterlagen-und-vertretung)** ist lokal umgesetzt. Die elf Einträge bleiben im Maßnahmenplan bis zur Übernahme und Prüfung offen. Die beobachtete Eingabe einer internen Kindnummer gehört zu C2 und zählt einmal.

[47 Bildvergleiche und Einzelzustände](bilder.md) · [27 Prüfszenarien](pruefung.md) · [Messwerte](messungen.csv) · [Gemeinsame Abnahme](../../ui-audit.md#gemeinsame-abnahme)

Ausgangsstand ist [Main nach #851](https://github.com/Camptower/camptower/commit/27375f69f01fdc1ab7222a7957f5d1c4055434ed). Der Vergleich verwendet separat eingerichtete lokale Testlager. Die Bilder nach der Korrektur gehören zu diesem Änderungsstand. Jede Verknüpfung „Original“ führt zu einem erhaltenen historischen Beleg. Unterschiede bei Strecken und Positionen beruhen unter anderem auf Textlänge, Testdaten und Fensterhöhe. Die historischen Werte bleiben separat lesbar.

## Vorlagen und Maßstab

Für das [Stitch-Projekt 10047472687122415544](https://stitch.withgoogle.com/projects/10047472687122415544) gelten die [dokumentierten Entscheidungen](../README.md), die konkrete Bildschirmvariante und das Designsystem. Die 43 lokalen HTML-Vorlagen der sieben betroffenen Gruppen wurden anhand der Prüfsummen im [Inventar](../../ui-audit/nachaudit/inventar.csv) abgeglichen. Die Tabelle verknüpft die 18 unmittelbar maßgeblichen Vorlagen mit den Einträgen auf Main. Zu den ursprünglichen Belegen gehören 45 Bilder und die CSV der Prüffolge.

Die [aus Screenshots abgeleiteten Regeln](../../ui-audit.md#regeln-aus-den-screenshots) sind eine eigene Quelle. Zugänglich waren die im Audit erfassten Regeln und Anwendungsbelege. Ein direkter Vergleich mit den privaten Bildern, aus denen die Regeln abgeleitet wurden, war nicht möglich. Die Regelnummern unten verweisen auf den historischen Wortlaut mit Bewertung. Sie bewerten hier nur den jeweiligen Weg durch die Unterlagen.

| Fall | Maßgebliche Stitch-Vorlagen und Entwurfsbreite | Regeln |
| --- | --- | --- |
| [C2](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1924) | [node_5512100478681399848](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2030) · 1280 px<br>[node_9975721103584699336](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2030) · 390 px | 1.5, 1.8, 1.11, 1.12, 1.14, 1.18, 2.11, 2.14, 6.6, 6.7, 6.8, 7.13, 7.19 |
| [C3](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1925) | [node_686606308070756306](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2031) · 390 px<br>[node_2712849890640404862](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2031) · 390 px | 1.2, 1.3, 1.8, 1.12, 1.17, 1.20, 2.11, 2.14, 6.6, 7.19 |
| [C5](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1926) | [node_468396720640899672](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2031) · 390 px<br>[node_3897917649478894206](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2028) · 390 px | 1.3, 1.8, 1.17, 1.20, 2.9, 2.11, 6.2, 6.6 |
| [C8](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1927) | [node_4322434294431513833](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2027) · 390 px<br>[node_7326177765683021776](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2011) · 1440 px | 1.3, 1.8, 1.11, 2.9, 2.10, 2.11, 4.4, 5.5, 6.2, 6.7, 7.13, 7.19 |
| [N5](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1928) | [node_4697264494472083955](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2009) · 1440 px | 1.8, 1.11, 1.12, 1.17, 2.10, 2.11, 2.14, 6.6 |
| [C6](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1929) | [node_7295479631302113642](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2029) · 1280 px<br>[node_18117650747690445182](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2029) · 390 px | 1.4, 1.8, 1.9, 1.12, 2.1, 2.10, 4.4, 6.2 |
| [C4](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1930) | [node_4515805241276150503](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2027) · 390 px<br>[node_5616989819254477397](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2027) · 1280 px | 1.2, 1.9, 1.11, 2.1, 2.10, 4.4, 6.2, 6.7 |
| [C7](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1931) | [node_18139744515992162277](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2031) · 390 px<br>[node_3558716968095084518](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2028) · 1280 px | 1.3, 1.8, 1.11, 1.12, 1.18, 1.20, 2.14 |
| [N3](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1932) | [node_17891227097102199865](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2030) · 390 px<br>[node_1877829302933209739](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2030) · 390 px | 1.5, 1.17, 1.18, 2.11, 6.6, 7.15 |
| [N4](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1933) | [node_2712849890640404862](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2031) · 390 px<br>[node_4655760098359241197](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2031) · 390 px | 1.4, 1.7, 1.8, 1.20, 2.11, 4.4, 6.2, 6.6, 7.19 |
| [C9](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1934) | [node_18139744515992162277](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2031) · 390 px<br>[node_686606308070756306](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L2031) · 390 px | 1.2, 1.9, 2.1, 2.10, 2.11, 3.7, 6.6 |

## Befunde im Vergleich

### C2 · Kind auswählen und Widerrufe unterscheiden

Lagerregeln und Unterlagen → Elternkontakte zuordnen → Kontaktperson hinzufügen<br>`/camps/{c}/consent/guardians/`

**[Original](../../ui-audit/consent/zugang-m.webp) und Wiederholung auf Main** — Kind als Nummer. Enter auf einer Widerrufsaktion hatte unmittelbar Wirkung.

Eingabe links, Kontakte rechts, mobil untereinander. Suche, Vorschläge und eine native Liste ohne Skript. Personentyp, Familienzugehörigkeit und Status unterscheiden Einträge. Bei vollständig gleicher Anzeige erhält jeder Eintrag eine Ordnungsangabe. Die Leitung muss die Identität weiterhin prüfen.

Am Smartphone 4 px von Label zu Eingabe und 16 px zur nächsten Gruppe. Bei 390 px wächst der Abstand der Widerrufe von 14 auf 132,5 px. Dazwischen erklären Überschrift und Satz, welche Zugänge enden. Abbruch und Bestätigung haben je mindestens 44 px Höhe. Die zweite Handlung hat einen eigenen Dialog.

[Gleichnamige Kinder in der Auswahl](bilder/c2-kind-390-nachher.png) · [Gleichnamige Kinder in der Auswahl](bilder/c2-kind-1280-nachher.png)

### C3 · Fehler korrigieren, Konflikte sicher verlassen

Einreichungen kontrollieren → Rückgabe oder Papiernachweis · Elternportal und Kiosk<br>`/camps/{c}/consent/paper/` · `/camps/{c}/consent/review/{e}/` · `/guardian/portal/submit/`

**[Original](../../ui-audit/consent/scan-err-m.webp) und Wiederholung auf Main** — Reiner Fehlertext oder Python-Liste. Der Scanfehler kam mit 200, Person und Fassung waren leer. Bei Parallelabgabe gab es bereits eine 409.

Fehlerkarte und Feldlink verwenden die Hinweise aus der Portalvorlage. Dokumente werden nach einem Fehler neu ausgewählt. Bei einer fehlerhaften Rückgabe bleibt die Leitung bei der Korrektur des Grundes. Die aktuelle Prüfliste oder der Portalstand werden nur per GET aufgerufen.

Die kompakte Statuskarte aus Paket 2 begrenzt den Rückweg bei 403 und 409 auf eine eindeutige Aktion im Inhalt. Deren Fokus nutzt die deckende Systemfarbe der Anwendung. Bei 390 px ist der Link 308 × 44 px groß. Die detaillierte Fehlerkarte für 400 und 422 bleibt in der Formularspalte.

[Rückgabe ohne Begründung](bilder/c3-rueckgabe-390-nachher.png) · [Falsches Dateiformat beim Papiernachweis](bilder/c3-scan-1440-nachher.png)

### C5 · Zur richtigen fehlerhaften Karte führen

Privater und zentraler Kiosk → Unterlagen · Elternportal → Korrektur<br>`/kiosk/consent/` · `/central/kiosk/consent/` · `/guardian/portal/`

**[Original](../../ui-audit/consent/k-online-fehler-M.webp) und Wiederholung auf Main** — Bei der zweiten Karte lag die Feldmeldung in der mobilen Wiederholung bei y = 1.410,67. In der ursprünglichen Prüfung begann sie bei y = 1.245.

Die Fehlerübersicht im betroffenen Eintrag fokussiert beim Laden. Jeder Link zielt auf genau dessen Feld. Rückgabegrund und Status stehen vor den Eingaben. Der korrigierende Portalzugang behält seine eigene Notiz.

Im privaten und zentralen mobilen Fall beginnt die Übersicht bei y ≈ 408. Bei 390 px bleibt darüber der Grund lesbar. Der Timer endet oberhalb von y = 51. Der Portal-Fokusring erreicht hell 9,82 und dunkel 10,01 zu 1. Auch der Zoomvergleich bei 200 % zeigt den Fokus.

[Fehler der zweiten Karte im privaten Kiosk](bilder/c5-privat-390-nachher.png) · [Dateihilfe im zentralen Kiosk](bilder/c5-zentral-1280-nachher.png)

### C8 · Signatur und wartende Dialoge sichtbar sperren

Kiosk → Unterlagen-Einstellungen → eigene Erklärung · Person → Zahlung erfassen<br>`/kiosk/consent/settings/` · `/central/kiosk/consent/settings/` · `/participants/{p}/`

**[Original](../../ui-audit/consent/touch-off-m.webp) und Wiederholung auf Main** — Gesperrte Aktionen wirkten aktiv. Die Zeichenhöhe betrug bei 390 px nur 91,39 px. Öffner, Alternative und Lücke zum Absenden maßen 22,5, 18 und 2 px.

Eine bewusste Zustimmung und ein Strich mit Bewegung geben die Aktion frei. Zurücksetzen sperrt wieder. Die Alternative ist ohne Zeichnung und ohne Skript nutzbar. Der Dialog meldet Laden und Fehler textlich, behält seine Sperre und reagiert erst auf das geladene Formular.

Leeres Zeichenfeld 300 × 160 px bei 390 px und 512 × 160 am Desktop. Öffner 46,5 px, Alternative 44 px, Lücke 8 px. Die Sperrfläche mischt die Linienfarbe mit der Oberfläche. Die Schrift bleibt deckend und erreicht 7,34 bzw. 7,38 zu 1. So bleibt der Grund auch auf dunkler Fläche lesbar.

[Zeichnen und ausdrückliche Zustimmung](bilder/c8-feld-390-nachher.png) · [Zahlungsdialog während des Abrufs](bilder/c8-warten-390-nachher.png)

### N5 · Zum Schalter des richtigen Lagers führen

Leitung → Lagerregeln und Unterlagen → Regeln einstellen → Nutzerfunktionen<br>`/camps/{c}/consent/rules/` → `/camps/{c}/features/`

**[Original](../../ui-audit/nachaudit/link-start-P.webp) und Wiederholung auf Main** — Der Link aus den Lagerregeln öffnete die allgemeine Bearbeitung des Lagers.

Der Einstieg führt zur Seite der Nutzerfunktionen desselben Lagers. Der bestehende Schalter zeigt Wirkung und Rückfrage. Bei abgebrochener oder ungeklärter Änderung bleibt der zuletzt bestätigte Stand erkennbar.

Die 1.440-px-Vorlage gibt die Schalterzeile vor. Auf 390 px ist sie 340 × 44 px groß. Mobil und am Desktop bleiben alle Funktionen und die Auswirkung im Kontext. Die Aktivierung veröffentlicht keine Fassung.

[Ziel des Links bei ausgeschaltetem Modul](bilder/n5-nutzerfunktionen-390-nachher.png) · [Direkter Aufruf für das gewählte Lager](bilder/n5-nutzerfunktionen-1280-nachher.png)

### C6 · Rolle, Pflicht und Bearbeitungsstand vergleichen

Einreichungen kontrollieren → Übersicht aller erforderlichen Unterlagen<br>`/camps/{c}/consent/overview/`

**[Original](../../ui-audit/consent/liste-d.webp) und Wiederholung auf Main** — Die Angaben standen in Absätzen ohne gleichbleibende Zuordnung. Aufeinanderfolgende Anforderungen hatten 0 px Abstand.

Im vorhandenen Personenblock stehen Bezeichnung, Fassung, Rolle, Pflicht und Stand in einer Definitionsliste. Der Vorlage folgt die Trennung nach Person. Der Vergleich ist teilweise, weil die Übersicht auch mehrere Anforderungen pro Person abbilden muss.

Fünf ausgerichtete Spalten auf breiten Karten. Auf schmalen Karten stehen Titel und Details gestapelt mit 12 px Abstand zur nächsten Anforderung. Der Rückweg misst 44 px Höhe. Text macht die Unterschiede unabhängig von Farbe und Zähler erkennbar.

[Je Person eine Karte mit aktuellen Anforderungen](bilder/c6-status-390-nachher.png) · [Je Person eine Karte mit aktuellen Anforderungen](bilder/c6-status-1440-nachher.png)

### C4 · Beschriftung, Eingabe und Fehler zusammenhalten

Regeln einstellen → Entwurf bearbeiten · Papiernachweis · Kioskformular<br>`/camps/{c}/consent/rules/?edit={v}` · `/camps/{c}/consent/paper/` · `/kiosk/consent/`

**[Original](../../ui-audit/consent/regeln-M.webp) und Wiederholung auf Main** — Im Editor trennten nur 2 px die Eingabe vom nächsten Label. Im Papierformular waren beide Abstände 14 px.

Feldgruppen im Editor und auf Papier verwenden Beschriftung, Eingabe, Hilfetext und Fehler gemeinsam. Für Einreichungen in Kiosk und Portal dient dieselbe Gruppierung. Aktivierbare Labelzeilen für Checkboxen bleiben mindestens 44 px hoch.

4 px innerhalb des Eingabefelds, 16 px zwischen Feldern, 24 px zwischen Abschnitten. Lange Texte dürfen umbrechen. Die Abstände zwischen den Feldgruppen sind am tatsächlichen Rechteck gemessen. Die Anzahl der Eingaben steuert bestehende Werte, Speichern bleibt ein eigener Schritt.

[Zusammenhängende Felder im Editor](bilder/c4-gruppen-390-nachher.png) · [Zusammenhängende Felder im Editor](bilder/c4-gruppen-1280-nachher.png)

### C7 · Fassung, Prüfstatus und Kontakt auseinanderhalten

Leitung → Vorschau und Prüfverlauf · zwei getrennte Portalzugänge<br>`/camps/{c}/consent/definitions/{v}/preview/` · `/camps/{c}/consent/submissions/` · `/guardian/portal/`

**[Original](../../ui-audit/consent/abgeloest-m.webp) und Wiederholung auf Main** — Auch eine veröffentlichte Fassung trug Entwurfstext. Ein zweiter Kontakt las eine fremde Abgabe als seine eigene.

Die Vorschau trennt Fassung und Bearbeitungsstand und benennt Feldtypen auf Deutsch. Der zweite Zugang sieht „Stand der Einreichung“. Der Rückgabegrund gehört zur einreichenden Person.

Die beiden Vorlagen dienen als Statusmuster. Ein zweiter Zugang erhält keinen leeren Abschnitt für fremde Daten. Die kürzere Karte behält die Abstände der übrigen Portalansicht. Die Vorschau unterscheidet Folgen eines Entwurfs und Stand einer abgelösten Fassung.

[Aktueller Prüfstatus für einen zweiten Kontakt](bilder/c7-vertretung-390-nachher.png) · [Abgelöste Fassung in der Vorschau](bilder/c7-fassung-1280-nachher.png)

### N3 · Einladung und Einmalcode verständlich erklären

Gast → Einladung öffnen oder Code manuell eingeben<br>`/guardian/access/code/` · `/guardian/access/confirm/`

**[Original](../../ui-audit/nachaudit/c-codef.webp) und Wiederholung auf Main** — Die Meldung erklärte weder das Format noch den Fundort der Kennung.

Die Einladung nennt die Schreibweise 8-4-4-4-12, der Code acht Ziffern und die E-Mail als Quelle. Hilfen und Formatfehler sind den Feldern zugeordnet. Ein ungültiger Zugang bleibt neutral.

Bei 390 px bleiben 44 px für die Kennung und 48 px für den Code. Die Hilfe braucht eigene Zeilen. So bleibt der Platzhalter entbehrlich. Einfügen und führende Null lösen bis zur bewussten Bestätigung keine Anfrage aus.

[Kennung und Code mit ungültigem Format](bilder/n3-fehler-390-nachher.png) · [Kennung und Code mit ungültigem Format](bilder/n3-fehler-1440-nachher.png)

### N4 · Die Erfolgsmeldung zusammen mit der Folgekarte zeigen

Leitung → Einreichungen kontrollieren → In Prüfung → Freigeben<br>`/camps/{c}/consent/submissions/?status=submitted`

**[Original](../../ui-audit/nachaudit/prueffolge.csv) und Wiederholung auf Main** — Der Folgefokus stimmte schon. Die Meldung lag nach dem zehnten Schritt im ursprünglichen Lauf bei y = −4.033. Im neuen Vergleich auf Main lag sie bei −3.455,81 bzw. −3.018.

Die Meldung folgt der nächsten Karte. Filter, Seite und Position bleiben erhalten. Bei leerer Liste übernimmt die Zusammenfassung. Nach dem Laden der Schriften wird nur bei unverändertem Fokus zur Fortsetzung gescrollt.

Schritt zehn bei 390 px zeigt die Meldung bei y ≈ 191 und den nächsten Öffner bei y ≈ 456. Bei 1.440 px sind es rund 197 und 407. Genau eine Meldung pro Entscheidung, Tab erreicht den Öffner. Der sichtbare Rahmen gehört zur Folgekarte.

[Zehnte Entscheidung in der gefilterten Prüfliste](bilder/n4-folge-390-nachher.png) · [Zehnte Entscheidung in der gefilterten Prüfliste](bilder/n4-folge-1440-nachher.png)

### C9 · Eine Hauptregion und bündige Kartenränder verwenden

Papiernachweis und Vorschau mit Prüfliste vergleichen · Elternportal nach Einreichung<br>`/camps/{c}/consent/paper/` · `/camps/{c}/consent/definitions/{v}/preview/` · `/guardian/portal/`

**[Original](../../ui-audit/consent/portal-banner-D.webp) und Wiederholung auf Main** — Papier und Vorschau hatten zwei Hauptregionen, bei 390 px eine andere Außenkante und das Portal eine 1.180 px breite Meldung über einer 600-px-Spalte.

Eine Hauptregion und dasselbe Sprungziel wie in der Prüfliste. Portalhinweise folgen der Lesespalte. Eine Abstandsregel im Stapel verhindert die Addition mehrerer Außenabstände.

Prüfliste, Papier und Vorschau beginnen bis einschließlich 560 px bei x = 16, bei 561 px bei x = 12. Das gemeinsame Raster wechselt dort. Am Desktop beginnt die Verwaltung bei x = 280. Die Portalnachricht liegt bei 1.440 px jetzt bei x = 420, Breite 600. Zwischen den Karten bleiben 16 statt zuvor 40 px.

[Papiernachweis mit gemeinsamer Außenkante](bilder/c9-papier-390-nachher.png) · [Erfolgsmeldung im Lesebereich des Portals](bilder/c9-portal-1440-nachher.png)

## Komponenten und bewusste Abweichungen

- Die Desktopverwaltung bleibt bei 248 px Seitenleiste und 32 px Einzug. Die kompakte Zwischenbreite übernimmt das gemeinsame Raster. Bei 820 px beginnt der Inhalt bei x = 30 und bei 1.024 px bei x = 20. Die separate C2-Konfliktmeldung nutzt die schmale Verwaltungskarte ohne zweispaltiges Detailraster.
- Die eingezeichnete Fläche verwendet weiter das bestehende 600 × 180-Papier. Im schmalen leeren Zeichenbereich bleiben nur unbeschriebene Seitenränder außerhalb des Ausschnitts. Striche werden auf die sichtbare Fläche zurückgerechnet. Bei einem Wechsel auf ein schmaleres Fenster bleibt eine vorhandene Zeichnung vollständig sichtbar. Ein zuvor 512 × 160 px breiter Ausschnitt kann dann auf 230 × 71,875 px schrumpfen. Eine neue leere Fläche derselben Breite misst 230 × 160 px.
- Die Signaturvorlage liefert den Zustand und die Größen. Im Zahlungsdialog ist der bereits vorhandene Ladeablauf maßgeblich. Die 503-Karte hat einen eigenen Link. Der numerische Betrag im geladenen Formular misst am Desktop weiterhin 252 × 41,5 px mit klickbarem Label, mobil 334 × 44 px. Die Korrektur betrifft die gesperrte Aktion und ihren Grund. Die Bereichsnavigation und die allgemeinen Formularstile sind unverändert.
- Die gemessenen Karten, Hinweise und Eingabefelder verwenden die vorhandenen Farben und lokalen Schriften. Das Raster richtet sich nach den zusammengehörigen Inhalten. Ein mehrzeiliger Fehler, ein Name oder ein Umbruch darf Platz beanspruchen. Einwilligungen bleiben Checkboxen. Einzelne und vollständige Widerrufe verlangen jeweils eine eigene Bestätigung.
- Bei hohen Systemkontrasten verwendet die Kontur auf den bearbeiteten Formularen die Textfarbe des Systems. So bleibt der Fokus unabhängig von der jeweiligen Akzentfarbe sichtbar. Die Zeichenfläche hat weißes Papier und dunkle Tinte. Es wurden keine neuen Übergänge oder zeitlich verschwindenden Aktionen eingeführt.

## Screenshot-Regeln im Einzelnen

Die historischen Kürzel stammen aus der ursprünglichen Bewertung. Die Prüfbeobachtungen ergänzen sie ausschließlich für dieses Paket.

| Regel und damalige Bewertung | Nachweis in diesem Paket |
| --- | --- |
| [1.2 · Law of proximity](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1634) · F | C3, C4, C9 — Label, zugehöriger Hinweis und Fehler bleiben dichter zusammen als zwei Eingabegruppen. |
| [1.3 · Von Restorff effect](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1635) · F | C3, C5, C8, C7 — Sperre, Fehler und wirksame Aktion unterscheiden sich sichtbar und sprachlich. |
| [1.4 · Zeigarnik effect](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1636) · F | C6, N4 — Offene Pflichten und verbleibende Prüfungen behalten getrennte Zähler. |
| [1.5 · Tesler's law](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1637) · F | C2, N3 — Name und Auswahl ersetzen die Eingabe der internen Nummer. Fundort und Format stehen am Code. |
| [1.7 · Serial position effect](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1639) · T | N4 — Zehn Entscheidungen erhalten die Reihenfolge der verbliebenen Karten. |
| [1.8 · Progressive disclosure](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1640) · F | C2, C3, C5, C8, N5, C6, C7, N4 — Rückfragen eröffnen nur eine Entscheidung. Die Folgekarte bleibt als eigener Schritt erreichbar. |
| [1.9 · Law of common region](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1641) · F | C6, C4, C9 — Fassung, Rolle und Prüfung bleiben beim zugehörigen Profil. Meldungen stehen in derselben Lesespalte. |
| [1.11 · Law of similarity](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1643) · F | C2, C8, N5, C4, C7 — Haken bedeuten eigene Zustimmung. Den gemeinsamen Schalter gibt es für die Lagerfunktion. |
| [1.12 · Recognition over recall](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1644) · F | C2, C3, N5, C6, C7 — Name, Personentyp, Lager und Wirkung stehen bei der Auswahl und vor dem Widerruf. |
| [1.14 · Occam's razor](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1646) · F | C2 — Die Rückfrage schützt die wirksame Handlung. Der Weg zum bereits vorhandenen Schalter ist direkt. |
| [1.17 · Paradox of the active user](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1649) · F | C3, C5, N5, N3 — Nach der Eingabe bleibt die konkrete Korrektur am Feld verständlich. |
| [1.18 · Cognitive load](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1650) · F | C2, C7, N3 — Verständliche Feldtypen und Hilfen zur Einladung verringern den Bedarf an Vorwissen. |
| [1.20 · Peak-end rule](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1652) · F | C3, C5, C7, N4 — „In Prüfung“ schließt die Abgabe ab. Die Folgeentscheidung zeigt die zugehörige Meldung. |
| [2.1 · Fewer alignment lines](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1658) · F | C6, C4, C9 — Gleiche Spalten für Pflichten, gleiche Kanten für Liste, Papier und Vorschau. |
| [2.9 · Highlights stick out](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1666) · F | C5, C8 — Die gesperrte Schaltfläche bleibt beim Zeigen mit der Maus zurückgenommen. |
| [2.10 · Use my design system](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1667) · F | C8, N5, C6, C4, C9 — Bestehende Komponenten, Raster, Typografie und Themen bleiben erhalten. |
| [2.11 · Keep the focus ring](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1668) · F | C2, C3, C5, C8, N5, N3, N4, C9 — Umriss auf Fehlerziel, Rückweg, Auswahl, Schalter, Aktion und Folgekarte geprüft. |
| [2.14 · Urgency in words](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1671) · F | C2, C3, N5, C7 — Frist, Folgen der Sperre und des Widerrufs werden auch in Worten vermittelt. |
| [3.7 · Everything in a card](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1686) · F | C9 — Die Außenkarte fasst eine Aufgabe zusammen. Die Lesespalte erhält keinen zusätzlichen Kartenrahmen. |
| [4.4 · Expanding cards](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1708) · B | C8, C6, C4, N4 — Der Öffner bleibt bedienbar. Eingaben überstehen das Ein- und Ausklappen. |
| [5.5 · Skeleton handoff](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1727) · F | C8 — Warten, fehlgeschlagener Abruf und geladenes Formular verbleiben im selben Dialog. |
| [6.2 · Expand the same element](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1739) · B | C5, C8, C6, C4, N4 — Felder bleiben in ihrer betroffenen Karte, eine Korrektur führt zum dortigen Feld. |
| [6.6 · Stage the focus](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1743) · F | C2, C3, C5, N5, N3, N4, C9 — Abbruch kehrt zum Auslöser zurück. Feldlink und Folgefokus sind eigene Tastaturschritte. |
| [6.7 · Fitts law](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1744) · F | C2, C8, C4 — Touchziele über die vollständige Beschriftung, den Öffner oder den Button geprüft. |
| [6.8 · Hicks Law](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1745) · F | C2 — Der Widerruf eines Zugangs ist von der gesamten Zuordnung getrennt. |
| [7.13 · Hit slop](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1764) · F | C2, C8 — Treffer am Zentrum und an benachbarten Aktionen einschließlich Checkbox-Label geprüft. |
| [7.15 · One-time code autofill](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1766) · T | N3 — Numerische Eingabe und Autovervollständigung bleiben verfügbar. Systemvorschläge erfordern ein Gerät. |
| [7.19 · Idempotency keys](https://github.com/Camptower/camptower/blob/27375f69f01fdc1ab7222a7957f5d1c4055434ed/docs/design/ui-audit.md#L1770) · F | C2, C3, C8, N4 — Doppelte Aufträge mit Stand und Ziel abgeglichen. Datenbankzustand vor und nach Wiederholung kontrolliert. |
