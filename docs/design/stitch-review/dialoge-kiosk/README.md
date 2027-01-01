# Dialoge und Kioskschritte

[Maßnahmenplan, Paket 5](../../ui-audit.md#paket-5-dialoge-und-kioskschritte) · [Bildpaare](bilder.md) · [Prüfwege](pruefung.md) · [Messungen](messungen.csv) · [Stitch-Abgleich](vorlagen.csv)

**Stand vor der gemeinsamen Abnahme.** Die elf Befunde bleiben bis zur geprüften Übernahme offen. Alle Vergleiche beginnen auf [Main nach #860](https://github.com/Camptower/camptower/commit/07a97df29e82860a5994facc3db083d1c56a418d). Die alten Bilder und die Zählung im Audit bleiben erhalten.

Die Meldung vom 28.12. betraf den **ersten Tipp** auf „Selbst registrieren“ und die **Lesbarkeit beim Drücken**. K1 beginnt später, nach einem POST mit **ungleichen PINs**. Beide Wege haben eigene Nachweise. Der zusätzliche Hinweis zu „Benutzer bearbeiten“ steht bei A10. Die Navigationsstruktur der Verwaltung bleibt außerhalb dieses Pakets.

## Vorlagen und Regeln

Die 18 Vorlagen des Maßnahmenplans stammen aus dem CampTower-Projekt `10047472687122415544`. Das [Verzeichnis](vorlagen.csv) ordnet die HTML-Exporte und 71 ergänzende Vergleiche ihren SHA-256-Werten im [ursprünglichen Inventar](../../ui-audit/nachaudit/inventar.csv) zu. Die Entwurfsbreiten unten beschreiben die Vorlagen. Die Messungen im Produkt nennen die tatsächlich verwendeten Fenster. Die [Regeln aus den Screenshots](#regeln-aus-den-screenshots) bilden eine eigene Grundlage.

| Befund auf Main | Stitch und Breite der Vorlage | Screenshot-Regeln |
|---|---|---|
| [K1](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1950) | [node_12925142815783956664](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2035) · 390 px<br>[node_9187697359748313423](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2035) · 390 px | 1.18, 2.11, 6.6, 6.8, 7.1 |
| [K2](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1951) | [node_12925142815783956664](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2035) · 390 px<br>[node_9187697359748313423](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2035) · 390 px | 1.18, 2.15, 6.7, 7.13 |
| [K3](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1952) | [node_6078964362253997589](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2039) · 390 px<br>[node_14884948923202552752](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2041) · 390 px<br>[node_10821369593454351215](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2042) · 390 px | 1.6, 1.14, 2.5, 2.11, 2.15, 6.6–6.8, 7.10, 7.14 |
| [A5](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1953) | [node_16433149607708586569](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2022) · 1280 px<br>[node_15967092655789628668](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2019) · 1440 px<br>[node_4121589493872088053](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2015) · 390 px | 1.6, 2.5, 2.11, 2.15, 6.6, 7.10, 7.14 |
| [K10](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1954) | [node_6078964362253997589](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2039) · 390 px<br>[node_4476347352726241374](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2040) · 390 px | 2.11, 4.9, 6.6, 6.7, 7.13 |
| [K8](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1955) | [node_4476347352726241374](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2040) · 390 px<br>[node_6104304352916636253](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2040) · 1024 px | 1.18, 2.15, 7.10, 7.14 |
| [C10](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1956) | [node_15565797096014379294](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2025) · 390 px<br>[node_9896575864162737944](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2025) · 390 px | 1.14, 2.11, 2.15, 6.7, 7.10, 7.14 |
| [A10](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1957) | [node_13046573533898840049](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2015) · 1280 px<br>[node_245073765750714470](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2013) · 390 px | 1.6, 2.5, 2.11, 6.7, 7.13 |
| [K14](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1958) | [node_12925142815783956664](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2035) · 390 px<br>[node_9187697359748313423](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2035) · 390 px | 1.10, 3.9, 4.9, 6.6 |
| [K9](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1959) | [node_13480959153368497197](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2034) · 390 px<br>[node_4961697243320231168](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2039) · 390 px | 1.6, 1.14, 1.18 |
| [K11](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1960) | [node_7980801617973570103](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2042) · 390 px<br>[node_5725111169200797267](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L2041) · 390 px | 1.18, 3.6, 6.8 |

## Zugang und Selbstregistrierung

`/kiosk/access/` → `/kiosk/login/` → `/kiosk/register/`. Für das zentrale Gerät gilt das Präfix `/central/kiosk/`. Getestet als Gast in einem synthetischen Lager mit aktivierter Selbstregistrierung. Der Antrag gehört ausschließlich zum gewählten Lager. Die [Abgrenzung zur öffentlichen Vereinsanmeldung](../../../architecture/launch-gap-analysis.md) bleibt bestehen. Dieser Weg erzeugt weder einen Verein noch ein Verwaltungskonto.

**Meldung vom 28.12. vor dem Absenden.** Auf Main war „Selbst registrieren“ ein Button mit Link-Stil. Beim Überfahren und Drücken traf dessen Textfarbe auf denselben Hintergrund aus der allgemeinen Button-Regel. In Chromium und WebKit waren im Dunkelmodus Text und Fläche `#bcd5ff`, im hellen Modus `#005ca9`. Das Verhältnis von 1 ∶ 1 erklärt die unlesbare Beschriftung. Der vorhandene sekundäre Button stellt die Aktion unter „Neu hier?“ dar. „Anmelden“ behält den Vorrang. Als Vergleich dienen [die beiden PIN-Anmeldungen](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L798) `node_10537470429176962305` und `node_13581475583690490387` in 390 px hell und dunkel. Für die zusätzliche Aktion gelten die Screenshot-Regeln 1.6, 2.11, 6.7 und 7.1.

Nach vollständigem Laden öffnete der erste Tipp das Fenster bereits auf Main, auch mit aktivem Service Worker. Ein zweiter Versuch isolierte das Zeitfenster während der Übertragung. Die lokale Gegenstelle hielt die Antwort zunächst am Ende des Hauptbereichs an. Der Button und das Dialog-Markup lagen dort bereits vor. Die gemeinsame Dialogsteuerung fehlte noch. Die Prüfung im Repository hält die Antwort jetzt sogar vor dem Dialog-Markup an. Der erste vom Browser als vertrauenswürdig erkannte Klick traf die richtige Schaltfläche. Nach Abschluss der Übertragung blieb das Fenster geschlossen. Das ließ sich privat und zentral wiederholen. Es belegt einen möglichen Ablauf für die Meldung. Die genaue Ursache auf dem damaligen iPhone lässt sich daraus nicht ableiten.

Ein kleines Skript mit dem bestehenden CSP-Nonce merkt sich vor der Schaltfläche genau diesen frühen Klick über `aria-busy`. Sobald der Helfer da ist, übernimmt er die Öffnung und die Fokusrückgabe. Bei vollständig geladenem Dokument bleibt der normale Klickweg erhalten. Ein Tipp löst keine Registrierung aus. Ohne aktiviertes Angebot erscheint auch der frühe Listener nicht. Es gibt weder eine zweite Dialogverwaltung noch einen automatischen Anmeldeversuch.

Bei 390 × 844 erreicht die Aktion in Chromium im Dunkelmodus 13,22 ∶ 1 in Ruhe und mit Tastaturfokus sowie 7,98 ∶ 1 beim Überfahren und Drücken. Hell sind es 17,08 und 5,98 ∶ 1. Der hohe Kontrast ergibt beim Drücken mindestens 10,44 ∶ 1. Die Prüfung des aktiven Zustands hält die Maustaste gedrückt und kontrolliert `:active`. Für den Tipp zeichnet eine eigene Probe die effektive Schrift- und Hintergrundfarbe, den umschließenden Textrahmen und die vertrauenswürdigen Ereignisse vom ersten Kontakt bis zum Klick auf. In WebKit war bei `pointerdown`, `touchstart` und `mousedown` der gedrückte Zustand aktiv. Bei `touchstart` ergaben sich privat und zentral jeweils 7,98 ∶ 1 dunkel, 5,98 ∶ 1 hell und bei hohem Kontrast 10,44 und 11,30 ∶ 1. Bei `touchend` hatte der Button schon seine normale Farbe. In der lokalen Chromium-Touch-Emulation war bei gedrückt gehaltenem Finger vor dem Loslassen weiterhin der normale Stil aktiv.

Die Stilprobe mit künstlich gesetztem `disabled` machte im ersten Entwurf eine Kollision mit der dunklen Hover-Regel sichtbar. Die deaktivierte Schaltfläche hat jetzt auch bei dunkler Darstellung eine eigene Kontur und gedämpfte Farben. Ein Tipp öffnet hier nichts. Ist die Selbstregistrierung im Lager abgeschaltet, fehlt die Schaltfläche vollständig.

Bei erzwungenen Systemfarben in Firefox war der Fokusring in einem Zwischenstand sichtbar, aber zu hell. Der [Vergleich der Kontur](pruefung.md#fokus-und-markierungen-bei-erzwungenen-systemfarben) belegt 2,94 ∶ 1 vor und 21 ∶ 1 nach der Anpassung an die Textfarbe der Systempalette. Die Messung betrifft den Ring um die Schaltfläche. Die Schrift beim Drücken wurde getrennt geprüft.

### K1 · Den PIN-Fehler im offenen Schritt korrigieren

[Ursprungsbild](../../ui-audit/kiosk/reg-err-tab-l.webp) · Gast, 390 × 844 dunkel und 1440 × 960 hell, beide Kioskarten.

- **Vorher.** Der POST mit zwei verschiedenen, formal zulässigen PINs lieferte HTTP 400 und das HTML-Attribut `open`. Der Dialog war sichtbar, aber `:modal` falsch. Der Fokus lag auf `body`, nach zweimal Tab auf der Teilnehmerauswahl dahinter. Escape schloss das Fenster nicht.
- **Änderung.** Der Server kennzeichnet den Fehlerfall. Das Skript zeigt vor dem Öffnen den ersten ungültigen Schritt. Der vorhandene Helfer setzt den Fokus auf das fehlerhafte Feld oder die Fehlerübersicht. Der Rückpfeil und Escape führen zur Registrierungsschaltfläche. Enter in einem frühen Eingabefeld führt dieselbe Prüfung wie „Weiter“ aus.
- **Gegenprobe.** Genau ein modaler Dialog, Schritt 4, Fokus „PIN wiederholen“. Beide PIN-Felder sind leer. Die übrigen Angaben einschließlich Anreise, Abreise, Notiz und Jugendgruppe bleiben erhalten. Vor der Korrektur besteht keine neue Anfrage. Nach der Korrektur folgen HTTP 302 und genau eine ausstehende Anfrage. Das Lager muss sie weiterhin freigeben. Drosselung, Zugriff und CSRF bleiben bestehen. Bei Abreise vor der Anreise führt derselbe Fehlerpfad zum Abreisedatum in Schritt 2. Nach ausgeschöpftem Kontingent führt HTTP 429 zur fokussierten Meldung mit leerer PIN. Die Wartezeit beträgt 900 Sekunden.

### K2 · Denselben PIN-Hinweis und gut erreichbare Tarifoptionen zeigen

[PIN-Hilfe](../../ui-audit/kiosk/reg-length.webp) · [Tarif](../../ui-audit/kiosk/reg3.webp) · Gast, 320 × 640 hell mit hohem Kontrast, 390 × 844 dunkel, 1440 × 960 hell.

Die Hilfe versprach 4–12 Ziffern. Der Server verlangte schon 6–10. Text, Validator, beide persönlichen Felder und deren HTML-Grenzen verwenden dieselben Werte. Die Lager-PIN bleibt getrennt. Die Tests unterscheiden 5, 6, 10 und 11 Ziffern, triviale PINs, ungleiche Eingaben und eine gültige Wiederholung.

Bei 390 px beanspruchten Notiz und Optionsgruppe jeweils 157,41 px. Jetzt füllen sie mit 324,81 px das Raster aus. Die 18 px breiten Kästchen sitzen in mindestens 44 px hohen Labels. Das Antippen des Textes ändert die Auswahl. Zwischen Labeltext und Feld lagen stellenweise 31 px. Der Text schließt jetzt unten an der Labelzeile ab. Mit dem kleinen Abstand der Vorlage von 4 px bleiben am geprüften Feld etwa 6,5 px bis zum Text. Beim Tabben scrollt das jeweils gewählte Ziel bei Bedarf vor die feste Fußleiste. So bleibt auch das letzte Kästchen im Querformat erreichbar. Bei den leeren nativen Kästchen blieb die Kante in WebKit schwer erkennbar. Die gemeinsame Kante für K2 und A10 gilt nur bei leeren, bedienbaren Kästchen und überlässt erzwungene Farben dem System.

### K14 · Erledigte Schritte von der aktuellen Stufe unterscheiden

[Ursprungsbild](../../ui-audit/nachaudit/kiosk/r3-dm.webp) · Gast, Schritt 3, hell und dunkel, auch mit reduziertem Bewegungsumfang.

Auf diesem Main markiert ein Häkchen bereits abgeschlossene Schritte. Die aktuelle Stufe ist unterstrichen. Diese Gestaltung aus #854 bleibt erhalten. Beim Wechsel 1 → 2 → 1 → 2 → 3 → 4 → 3 und bei sofortigen Richtungswechseln müssen genau ein `aria-current="step"`, sichtbarer Abschnitt, fokussierte Überschrift und Ansage zusammenpassen. Nach einem Serverfehler hat das fehlerhafte Feld Vorrang vor der Überschrift.

## Dialoge im Kiosk

Einstieg als freigegebene Hauptperson über Lager-PIN und persönliche Anmeldung in `/kiosk/` oder `/central/kiosk/`. Als Testdaten dienen ein kurzes Lager und ein längeres Lager mit Familie, Vollmacht, verknüpfter Buchung, eigenen und fremden Zuordnungen, einer zurückgenommenen Mahlzeit und mehreren Auslagen. Die Messwerte unten stammen aus Chromium, soweit kein anderer Browser genannt ist.

### K3 · Einen erreichbaren Schließweg behalten

[Spende auf Main im ursprünglichen Audit](../../ui-audit/kiosk/donate-m.webp) · 390 × 844 hell privat, 568 × 320 hell mit hohem Kontrast zentral.

- **Vorher.** Die Spende zeigte „Schließen“ wie eine weitere Aktion. Am Ende der langen Auslagenliste war das Schließen bei y = −1590,5. Im privaten Querformat verschwand auch das X von „Mehr“ bei y = −655.
- **Änderung.** Der bestehende native Dialog erhält einen kompakten Titel mit zugänglichem Namen. Rechts bleibt ein einziges, als „Schließen“ benanntes X von 44 × 44 px. Nur der Inhalt scrollt. Lange Eingaben behalten eine eigene Abbruchaktion, die vorhandenen Rückfragen schützen Änderungen. „Mehr“ kann die Installationshilfe über denselben Dialoghelfer öffnen. Nach dem Schließen kehrt der Fokus in das Menü zurück.
- **Gegenprobe.** Check-in, Artikel, Essen, Spende, Abrechnung, Menü, Auslagen, Kontakt, Familienverwaltung, Familienmitglied, Kalender, Personenauswahl, PIN-Änderung, Schnellbuchungen und Installation. Bei 390 × 844 bleibt das X der Auslagen bei y = 25, während sich der Inhalt um 1906 px bewegt. Beim zentralen Kiosk bleibt die Uhr im Fenster. Die Installation gehört zum privaten Weg. Die Spende bleibt auf dem Desktop 560 px breit. Die Formularaktionen sind jeweils mindestens 44 px hoch und stehen bei 390 px Breite mit 8 px Abstand untereinander. Geräte folgen unter A10, die Installationsanleitung unter C10.

### K10 · Nach Navigation und Schrittwechsel am richtigen Ort fortfahren

[Ursprungsbild](../../ui-audit/kiosk/menu-return-tab.webp) · „Dienste“ → „Mehr“ sowie „Essen buchen“ → Tag → „Weiter“ → „Zurück“. Privat 390 × 844 hell, zentral 568 × 320 mit hohem Kontrast.

Auf Main blieb der Fokus auf `body`. Im Abenddialog blieb der innere Ausschnitt beim Wechsel in beide Richtungen auf 110 px. Jetzt führt Escape nach einem Seitenwechsel zum sichtbaren „Mehr“-Link. Für den Abendkalender gibt es zwei sichtbare Einstiege. Die erste Fassung wählte das erste passende Element im Dokument. Nach dem Öffnen über die Fußnavigation war das eine Schaltfläche in der Karte. Bei einem Navigationssprung hat deshalb der sichtbare Link „Essen“ Vorrang. Ohne Fußnavigation bleibt ein sichtbarer Auslöser im Inhalt das Ziel. Ein direkter Klick auf die Karte behält weiterhin diese als Rückkehrziel. Bei der Wahl der Person und auf dem Rückweg erhält die Schrittüberschrift den Fokus. Der eine Inhaltsbereich steht jeweils auf 0. Beim Rückweg aus einem untergeordneten Dialog bleibt dagegen der zuvor gewählte Eintrag erreichbar. Die Gegenproben unterscheiden die Eingabe einer PIN, das Öffnen eines Ablehnungsgrundes, den Archivzugang und den Beleglink.

### K8 · Den Kalender im sichtbaren Bereich halten

[Ursprungsbild](../../ui-audit/kiosk/cal-m.webp) · „Essen“, privat 390 × 844 hell und 568 × 320 dunkel, zentral mit laufender Uhr.

Die Oberkante lag bei −25 px. Bei einer privaten Fußnavigation von 57 px beginnt der Kalender bei 390 × 844 jetzt bei y = 8 und endet bei y = 787. Die Höhe der Navigation enthält bereits den unteren Sicherheitsrand. Der zentrale Kiosk reserviert keinen Platz für eine private Navigation. „Zurückgenommen“ bleibt als Wort vollständig, die Zahl der verknüpften Buchungen hat eine eigene Zeile. Im Querformat kann die Einführung bereits den ganzen ersten Ausschnitt füllen. Erster und letzter Tag werden daher über die Liste aufgerufen. Das Datum und die gespeicherten Zuordnungen ändern sich beim Ansehen nicht.

### K9 · Freien Platz nur für vorhandene Aktionen nutzen

[Ursprungsbild](../../ui-audit/kiosk/notifications.webp) · Gast am Lagerzugang und bei „PIN vergessen?“, danach angemeldete Hauptperson unter `/kiosk/notifications/`. 390 × 844 hell, 820 × 1024 dunkel und 1440 × 960 hell.

Ohne Aktion war auf Main eine zweite Kopfzeile vorhanden. Am Zugang sinkt die Kopfhöhe von 136,59 auf 84,59 px, bei der Wiederherstellung von 139,11 auf 87,11 px. Der Titel der leeren Geräteliste nahm bei 390 px Breite zuvor 98,25 px Höhe ein, jetzt 25 px. Hinweis, Titel und Leerzustand stehen am Anfang. Für eine gefüllte Liste, echte Aktionen im Kopf und den zentralen Countdown bleibt Platz.

### K11 · Änderungen und Dienste verständlich beschriften

[Ursprungsbild](../../ui-audit/kiosk/partner-trail-scroll.webp) · „Mehr“ → „Partner & Aktivitäten“ unter `/kiosk/partners/` oder „Dienste“ unter `/kiosk/shifts/`. Beide Wege auch mit zentralem Präfix.

Im Verlauf erschien „Status: pending → accepted“. Für Einladungen, Annahme, Ablehnung und Widerruf verwendet die Anzeige die vorhandenen Bezeichnungen der Vollmacht. Das Beispiel lautet jetzt „Status: Offen → Angenommen“. Unbekannte Werte und andere Vorgänge bleiben unterscheidbar. Die Tests lesen die unveränderten Vorher- und Nachherdaten aus der Datenbank. Die Dienstkarten nutzen die vorhandenen SVG-Symbole für Datum, Uhrzeit und Person. Die jeweiligen Textbezeichnungen sind auch ohne sichtbares Symbol zugänglich.

## Verwaltung und Installation

### A5 · Vorlagen und Kostenstellen im Querformat schließen

[Ursprungsbild](../../ui-audit/verwaltung/querformat.webp) · Leitung und Bearbeitung, „Dienstpläne“ → „Vorlagen“ sowie „Abrechnungsläufe & Kostenstellen“ → „Details“. `/camps/{id}/shift-templates/` und `/camps/{id}/finance-details/`. 844 × 390 dunkel, 390 × 844 hell und 1440 × 960.

Die Dienstvorlage war auf Main bereits betitelt und bei genügend Höhe zentriert. Im Querformat wanderte „Schließen“ beim Scrollen von y = 48,41 auf −160,59. Bei der langen Kostenstelle mit zwölf Ausgaben wanderte die Schaltfläche von y = 110,28 auf −517,72. Mit dem gemeinsamen Rahmen scrollt nur das Formular oder die benannte Detailregion. Das X bleibt im Querformat 844 × 390 bei y = 33. Der Inhalt der Vorlage scrollt um 181 px und der Inhalt der Kostenstelle um 461 px. Auch mit nur einer Ausgabe und nach dem erneuten Öffnen bleiben Titel, Vorzeichen und Detailtabelle lesbar.

In WebKit ragte die letzte Zelle am Desktop um 1/32 CSS-Pixel über ihren Ausschnitt, der Betrag selbst blieb vollständig sichtbar. Ein Pixel Reserve am inneren Ende der Kostenstellendetails hält auch die Zellengrenze im Ausschnitt. Die gezielte Kontrolle verlangt weiterhin die ganze Zelle und die ganze Textbreite.

### A10 · Die Markierung verkleinern und die Trefferfläche erhalten

[Ursprungsbild](../../ui-audit/verwaltung/auswahl.webp) · Leitung, Bearbeitung und zulässige Versandrollen. Preisregeln, Dienste, Essen, Aushang, Empfängerauswahl und Benutzerformular. Außerdem angemeldete Personen unter `/notifications/`, `/account/profile/` und `/kiosk/notifications/`.

- **Preis und Dienste.** Unter `/camps/{id}/prices/` stand das X bei 390 × 844 hell unter der Überschrift bei x = 173. Es sitzt nun rechts bei x = 313. Titel und X haben 8 px Abstand. Die Feldkontur erreicht 4,49 ∶ 1 statt 1,71 ∶ 1. Löschen hat eine eigene Warnfarbe und benötigt weiter die Bestätigung. Auf der eigenständigen Preisseite und in der Personenwahl bleiben die bisherigen 44-px-Eingabeflächen erhalten. Die sichtbare Markierung misst 18 px. Die Dienstliste behält Einzel- und Sammelauswahl.
- **Essen, Aushang und Empfänger.** Über „Essensübersicht“ → „Essenseinstellungen ändern“ gelangt die Leitung nach `/camps/{id}/meals/cutoff/`. Dort, beim Aushang unter `/camps/{id}/announcements/{id}/edit/` und bei der Teilnehmerbearbeitung unter `/participants/{id}/edit/` ist die ganze Beschriftung bedienbar. Die Empfängerliste unter `/camps/{id}/emails/information/` hatte bereits die passende Größe. Die leere Kontur war in WebKit zu hell. Auswahl, Vorschau, Bestätigung und Berechtigungen bleiben getrennt. Auswählen allein löst keine Nachricht aus.
- **Benutzer bearbeiten.** Der Hinweis vom 28.12. ist mit einem synthetischen Konto unter `/users/{id}/edit/` nachgestellt. Bei 390 × 844 hell maß „Aktiv“ 44 px. Das Kästchen misst jetzt 18 px in einer 340 × 44 px großen Zeile. Zwischen Kopf und Karte liegen 16 statt 12 px, zwischen Labelbox und Feld 4 px. Die Karte mit Rolle und Speichern ist 716,14 statt 932,30 px hoch. Bei 1440 × 960 lag „Aktiv“ eine Zeile tiefer. Der Fokusrahmen war über die ganzen 903 px des Eingabefeldes gespannt. Jetzt sitzt die Markierung in derselben 44 px hohen Zeile wie das Label. Die Seitenaußenkante gehört weiter zu A6.
- **Geräte.** Am privaten Kiosk stieß die Aktion beim Umbenennen direkt an das Eingabefeld. Nun beträgt der Abstand 12 px. Beim Öffnen führen Titel und Fokus in das richtige Formular. X und „Abbrechen“ führen zum auslösenden Gerät zurück. Das gilt für serverseitige und nachträglich erzeugte Einträge. Bei 1440 × 960 behält die private Nachrichtenauswahl 560 px Breite, das Verwaltungsprofil behält 896 px.

**Separater Altbefund.** Ein vorhandener Tagespreis vom 17.09.2026 wurde im Test auf Main und auf dem Arbeitsstand geöffnet. Betrag und Mahlzeit stimmten, das native Datumsfeld blieb leer. Die Vorlage übergibt ein für die Anzeige formatiertes Datum. Ein Datumsfeld erwartet das ISO-Format. Der Versuch endete mit Escape, ohne POST. Die gespeicherte Regel blieb unverändert. Diese fachliche Vorbelegung gehört nicht zur Korrektur der Auswahl- und Trefferflächen.

### C10 · Die Installationshilfe aus der Einladung schließen

[Ursprungsbild](../../ui-audit/consent/mobile-klein-i.webp) · Gast unter `/guardian/access/code/` → „Installieren“, 568 × 320 und 390 × 844 hell, 740 × 390 und 1440 × 960 dunkel.

Die mobile iOS-Anleitung ließ „Schließen“ im kurzen Fenster von y = 86 auf −52 scrollen. Das X bleibt jetzt oben bei y = 26,03. Die Anleitung bewegt sich um 55 px. iOS, Android und Desktop behalten die jeweils passende Anleitung. Einmalcode und Anmeldevorgang bleiben unberührt. Auf dem privaten Kiosk führt Schließen zur Installationsaktion im „Mehr“-Menü zurück.

## Regeln aus den Screenshots

Die Nummern verweisen auf die [109 Einzelurteile](../../ui-audit.md#regeln-aus-den-screenshots). Hier steht die konkrete Prüfung im vereinbarten Ausschnitt. Die allgemeinen Urteile zu anderen Routen ändern sich dadurch nicht.

| Regel im Original | Anwendung in diesem Paket |
|---|---|
| [1.6 · Law of Prägnanz](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1638) | K3, A5, A10. Titel links und ein X rechts. Die Primäraktion bleibt beim Formular. |
| [1.10 · Goal-gradient effect](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1642) | K14. Vier Schritte. Häkchen bezeichnen den Fortschritt, Unterstreichung und Ansage die aktuelle Stufe. |
| [1.14 · Occam's razor](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1646) | K3, C10, K9. Der Dialog hat nur einen Schließknopf im Kopf. Eine zusätzliche Abbruchaktion bleibt dort, wo eine Eingabe verworfen werden kann. Keine leere Aktionsleiste. |
| [1.18 · Cognitive load](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1650) | K1, K2, K8, K11. Richtige PIN-Grenzen, erhaltener Entwurf und eindeutige deutsche Statusangaben verhindern Rückfragen. |
| [2.5 · Buttons on one line](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1662) | A5, A10, K3. Titel und X in einer Zeile. Schmale Formulare dürfen ihre Aktionen untereinander in voller Breite anordnen. Keine verkürzten Beschriftungen. |
| [2.11 · Keep the focus ring](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1668) | K1, K3, K10, C10, A5, A10. Kontrast und Platz für den Ring an Feld, X und Auslöser prüfen. Auch das letzte Tarifkästchen muss beim Tabben oberhalb der Leiste sichtbar bleiben. |
| [2.15 · Full screens in svh](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1672) | K2, K3, K8, A5, C10. Die Registrierung nutzt mobil weiter das ganze dynamische Fenster. Kurze Dialoge richten sich am sichtbaren Ausschnitt aus. Texte bleiben durch Scrollen erreichbar. |
| [3.6 · Sparkle icons](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1685) | K11. Die vorhandenen Liniensymbole ersetzen Emoji. Keine zusätzliche Dekoration. Datum, Uhrzeit und Person bleiben als Text vorhanden. |
| [3.9 · Numbered sections](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1688) | K14. Nummer, aktive Überschrift und Ansage stimmen auf dem Hin- und Rückweg überein. |
| [4.9 · Slide direction](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1713) | K10, K14. Die Richtung ergibt sich aus der Schrittfolge und dem Rückweg. Kein neuer Animationseffekt. Die Zustandswechsel funktionieren auch ohne Bewegung. |
| [6.6 · Stage the focus](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1743) | K1, K10, K14. Fokus zum ungültigen Feld, beim Wechsel zur Überschrift und nach dem Schließen zum auslösenden Element. |
| [6.7 · Fitts law](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1744) | K2, K3, A5, K10, A10, C10. 44 × 44 px zum Schließen und mindestens 44 px hohe Bedienzeilen. Kästchen und Label werden gemeinsam geprüft. |
| [6.8 · Hicks Law](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1745) | K1, K3, K11. Nur ein aktiver Dialog. Lesbare Folge einer Aktion und eindeutige Abbruchmöglichkeit. Kein Bestätigen durch das Schließen. |
| [7.1 · Skeleton loaders](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1752) | K1, K3, A5. Früher Tipp wird bis zur Bereitschaft vorgemerkt. Bestehende Ladesperre und Abbruch bei langsamer Antwort aus #837 behalten. |
| [7.10 · Swipe-to-dismiss sheets](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1761) | K3, A5, C10. Wischen scrollt. Es verwirft keinen Entwurf. X, Escape und ein bewusster Tipp außerhalb behalten die vorgesehenen Rückwege. |
| [7.13 · Hit slop](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1764) | K2, K10, A10. Kleine Markierung, große zugeordnete Zeile. Die Flächen für Ablehnungsgrund, Beleg und Bearbeitung bleiben getrennt. |
| [7.14 · Safe area insets](https://github.com/Camptower/camptower/blob/07a97df29e82860a5994facc3db083d1c56a418d/docs/design/ui-audit.md#L1765) | K3, A5, K8, C10. Sicherheitsränder und Fußnavigation einmal einrechnen. Querformat, erste und letzte Zeile sowie die erreichbare Schaltfläche prüfen. |
