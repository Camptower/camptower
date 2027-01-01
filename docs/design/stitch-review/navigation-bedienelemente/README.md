# Navigation und gemeinsame Bedienelemente

[Audit, Paket 6](../../ui-audit.md#paket-6-navigation-und-gemeinsame-bedienelemente) · [42 Bildpaare](bilder.md) · [Messwerte](messungen.csv) · [Prüfwege](pruefung.md) · [Stitch-Verzeichnis](vorlagen.csv)

**Sechs Befunde in der lokalen Prüfung.** Vergleich mit [Main nach #857](https://github.com/Camptower/camptower/commit/6fc420a0652d699045307073c2b17367a9760f6e). Die nachfolgenden Ergebnisse gehören zum Git-Baum `f66984554d1a3ad4dd6cc6d02dd3aaebbaff0cfe` des Verzeichnisses `src/`. Er lässt sich mit `git rev-parse HEAD:src` prüfen. Bis zur geprüften Übernahme bleiben die ursprünglichen Befunde und Belege erhalten. A3 wird separat behandelt.

## A1 · Vom Personenverzeichnis bis zur letzten Aktion

Die Meldung vom 31.12. aus der installierten iOS-PWA gehört zu [A1](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit.md#L1976). Das Gerätebild von 943 × 2048 Pixeln erlaubt keinen Rückschluss auf die CSS-Breite. Für den Vergleich öffnet die Lagerleitung eine synthetische Person über **Teilnehmende → Person → Weitere Aktionen**. Die erste Zeile zeigt denselben Fehler wie bei der Meldung. Der zweite Fall ergänzt die gesperrte PIN.

| Dunkel, 390 × 844 | Main | Paket 6 |
|---|---|---|
| Reguläre Aktionen | ![Links abgeschnitten](bilder/person-vorher.png) | ![Vom Archivieren bis zur PDF-Aktion vollständig lesbar](bilder/person-nachher.png) |
| Gesperrte PIN | ![Timeout und PIN-Aktionen links abgeschnitten](bilder/gesperrt-vorher.png) | ![Alle fünf Ziele einschließlich Timeout vollständig sichtbar](bilder/gesperrt-nachher.png) |

**Ursache.** Bis 780 px rückt der Auslöser beim Stapeln links an die Außenkante. Das bisher rechtsbündige Menü mit 256 px Mindestbreite begann bei x = −94,22. Das Dokument selbst hatte 0 px horizontalen Überlauf. Ein erfolgreicher Tipp auf die PDF-Zeile erfasst deshalb den Verlust der linken Trefferbereiche nicht.

**Abnahme.** Das Menü öffnet am gestapelten Auslöser links, im breiten Werkzeugbereich rechts. Die Breite ist auf den sicheren Bereich begrenzt. Bei 390 px liegen die Kanten auf 16 und 304 px. Bei wenig Höhe scrollt das Menü zwischen Kopf und Fuß bis zum letzten Eintrag. 8 px Innenrand, 4 px Zeilenabstand, 16 px große SVG-Symbole, mindestens 44 px pro Aktion und 12 px Radius. An beiden Rändern, oben, unten und in der Mitte muss das jeweilige Ziel selbst getroffen werden. Escape schließt zuerst die innere Ebene und bringt den Fokus zum Auslöser zurück. Ein Klick außerhalb oder Tab aus dem Menü schließt es, ein geöffneter Dialog behält seinen Rückweg.

**Gegenprobe.** „Darstellung“ lag bei Anmeldung, Wiederherstellung, 403 und 404 auf dieser Basis bereits im Fenster. Der Außenklick schloss das Menü noch nicht. Nach Touch blieb WebKit beim nächsten Tab auf einer verschachtelten Beschriftung hängen. Das native `summary` trägt den Text jetzt direkt. Der Sprunglink bleibt während elastischen Scrollens ohne Fokus beschnitten und nimmt keine Berührung an. Tab zeigt ihn innerhalb der Sicherheitsränder, Enter springt zum Hauptinhalt. Die Geräteprüfung steht aus.

## A8 · Lesbarer Text während des Drückens

Beim Überfahren und Drücken überlagerte die allgemeine Button-Fläche die Linkfarbe. In der [Essensübersicht](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit.md#L1977), im Archiv und bei den Lösch- und Wiederherstellungsaktionen setzt das gemeinsame Element Text und Fläche pro Zustand. Die Unterstreichung kennzeichnet die Aktion zusätzlich. Gesperrte Schaltflächen tragen weder die aktive Fläche noch die Unterstreichung.

| Textkontrast beim Überfahren | Hell davor → danach | Dunkel davor → danach |
|---|---|---|
| Datum | 1,00 → 5,98 | 1,00 → 7,99 |
| Buchung löschen | 1,05 → 5,00 | 1,14 → 8,13 |

Über Ruhe, Tastaturfokus, Hover, Druck und die gezielt gesperrten Varianten lag der niedrigste gemessene Wert bei 5,00 ∶ 1. Ein normaler Link im Personenbereich und der als Link umgesetzte Preiszugang dienten als Kontrolle. [Beispielbilder](bilder.md) zeigen den Hoverzustand. Der Druckzustand wurde mit gehaltener Maustaste und Abbruch außerhalb des Ziels geprüft.

## N1 · Formularwert und bestätigte Änderung

Der historische [140-ms-Übergang](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit.md#L1978) bei reduzierter Bewegung war auf Main nach #854 bereits behoben. Die Schiene und `::before` lieferten direkt den zur Eingabe passenden Zustand. Auf „Lager anlegen“ fehlten das sichtbare Zustandswort und der Hinweis auf die noch nötige Speicherung.

Die 15 Schalter der Anlage zeigen „An“ oder „Aus“ abhängig vom nativen Feld. Ein gemeinsamer Platz für beide Wörter verhindert einen verzögerten Bildwechsel in WebKit. Der zugängliche Name bleibt unverändert. Der sichtbare Schalter misst 36 × 20 px, das Label mindestens 44 px in der Höhe. Der Status ist mit 8 px Abstand am Schalter ausgerichtet. Die Anlage sendet beim Umschalten keine Änderung. Die Bestätigung bei den bestehenden Sofortschaltern bleibt erhalten.

Mit normaler Bewegung gelten 100 ms `ease-out`. Bei reduzierter Bewegung stimmten im ersten gezeichneten Bild Wort und Kontrollfeld überein. Die Kugel wechselte direkt zwischen 0 und 16 px, ohne Übergangsereignisse. WebKit verwendet bei erzwungenen Systemfarben das native Kontrollfeld. Dort ist die CSS-Kugel ausgeblendet. [Die Zeitmessung](pruefung.md#schalter-und-speicherung) trennt diese Fälle.

## A2 · Ein Menü bis zur Seitenleiste

[A2](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit.md#L1979) ließ zwischen 901 und 1100 px die offene Liste vor der eigentlichen Aufgabe stehen. Bei 1024 × 768 verschob sie die Überschrift der Übersicht auf y = 724 und die der Person auf y = 1566. Beide beginnen jetzt bei y = 134. Bei 900 px bleibt die Übersicht auf y = 126, ab 1101 px auf y = 108.

CSS und `matchMedia` verwenden dieselbe Grenze. Dieselbe Liste mit denselben Links und Gruppenzuständen zieht zwischen Kopfmenü und Seitenspalte um. Unter 1101 px öffnen die Schaltflächen im Kopf und in der Fußleiste das gemeinsame Menü. Nach dem Drehen bleibt der Fokus auf dem sichtbaren Ziel oder am zugehörigen Auslöser. Ohne JavaScript bleibt die native Aufgabengruppe zugänglich.

| Lagerverwaltung | Persönlicher Kiosk | Zentraler Kiosk |
|---|---|---|
| ![Mehr mit Kommunikation und Darstellung](bilder/kommunikation-nachher.png) | ![Kategorien und Fußleiste](bilder/privat-nachher.png) | ![Kategorien und verbleibende Zeit](bilder/zentral-nachher.png) |

**Verwaltung.** Im mobilen Menü begann „Kommunikation“ 8 px weiter links als „Finanzen“. Die Überschriften waren 15 bzw. 44 px hoch und unterschiedlich fett. Bei 390 px beginnt der Symbolbereich beider Gruppen jetzt bei x = 37, die Zeilen messen 44 px bei Gewicht 700. „Information versenden“ steht darunter. „Kommunikation“ und „Darstellung“ bleiben fest. Nur aufklappbare Gruppen zeigen Plus oder Minus. Der aktuelle Ort trägt eine Linie und `aria-current`. Das geöffnete Menü zeigt ein Kreuz und meldet den Zustand über `aria-expanded`. Die Symbolmasken verwenden die Textfarbe, bei Systemfarben die Vordergrundfarbe. Auch die Personenverwaltung verwendet die sachlichen SVGs.

**Teilnahme.** Die Saldoanzeige bleibt zuerst sichtbar. Native Symbole ergänzen die bestehenden Texte, etwa bei Getränken, Verpflegung und „Partner & Aktivitäten“. Die farbigen Kreise der Kategorien messen 32 px und haben 8 px Abstand zum Titel. Die dekorativen Piktogramme sind für Screenreader ausgeblendet. Ihre Darstellung variiert je Betriebssystem. In der privaten Fußleiste bleibt das gewählte Ziel zusätzlich unterstrichen. Der zentrale Kiosk behält Sitzungsuhr und Abmeldung im Kopf. Das Gerät bleibt online gebunden. Weder Angebote noch Berechtigungen wurden ergänzt.

## A6 · Stabile Kanten und zugeordnete Anzahl

[A6](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit.md#L1981) betraf die Außenkante beim Wechsel zwischen gleichrangigen Seiten. Bei 390 px begannen zum Beispiel Lagerdaten, Profil und Personenansicht bei 8 px, die Übersicht bei 16 px. Die gemeinsame Fläche hält jetzt 16 px auf beiden Seiten ein. Hinzu kommen bei Bedarf die Sicherheitsränder. Bei 900 px bleibt die Fläche auf 760 px begrenzt, von 901 bis 1100 px bleibt es bei 20 px Rand. Einzüge innerhalb einer Karte sind separat zu beurteilen.

In „Registrierungsanfragen“ stehen Titel und Anzahl in einer Zeile mit 8 px Abstand. Bei 390 px sank der vertikale Versatz der Mittelpunkte von 33,57 auf 0,61 px. Bei 320 px bleibt das Wort mit zweistelliger Anzahl zusammen. Der Titel verwendet dort 18 px, bei mehr Platz bis zu 28 px. Die größere Lücke im Formular für Lagerdaten enthält den reservierten Platz für den Speicherrücklauf. Eine Meldung soll die darunterliegenden Schalter beim Tippen nicht verschieben.

## A11 · Aufgabe und Marke im Tab, Deutsch bei Prüfung und Auswahl

[A11](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit.md#L1982) hatte zwei Ursachen. Die Vorlagen setzten unterschiedliche Produktnamen ein, und die deutschen Kataloge der verwendeten Django-Version deckten einzelne Formulierungen nicht ab. Die Basisvorlagen hängen jetzt die konfigurierte Marke an den Aufgabentitel. Das gilt auch für die technische Anmeldung. Zum Beispiel wird aus „Profileinstellungen | Fliegerlager“ der Titel „Profileinstellungen | CampTower“. Eine freigegebene eigene Marke bleibt wirksam.

Die beiden deutschen Projektkataloge ergänzen Filterhinweise und -aktionen, Suche, Seitennavigation und Löschprüfung. Bei 390 px stieg der gemessene Kontrast am Titel der gewählten Rechte von 1,57 auf 15,86 ∶ 1. Die beiden Pfeile nutzen je ein 44 × 44 px großes Ziel im 104 × 50 px großen Rahmen. Zuvor ragten die je 24 × 44 px großen Ziele aus dem 64 × 30 px großen Rahmen. Der 24-px-Ausschnitt des Django-Symbols bleibt zentriert.

Die technische Oberfläche bleibt dicht. Die Rechte selbst, modellbezogene Bezeichnungen in der Objektliste, der Inhalt der Löschzusammenfassung und die Prüfungen vor einer Änderung bleiben bei Django. Einzelne gespeicherte Berechtigungsnamen, automatisch gebildete Relationsnamen und ein fest eingebauter Suchbild-Alternativtext sind weiterhin englisch. Die Übersetzung deckt den beschriebenen Bedienweg ab. Sie ist keine vollständige Übersetzung fremder Module.

## Vorlagen und Screenshot-Regeln

Grundlage sind das [CampTower-Projekt](https://stitch.withgoogle.com/projects/10047472687122415544), die [Fassung des Designsystems](../../ui-audit.md#welche-fassung-gilt), die [ursprünglichen Regeln](../../ui-audit.md#regeln-aus-den-screenshots) und die [gemeinsame Abnahme](../../ui-audit.md#gemeinsame-abnahme). Das [Verzeichnis](vorlagen.csv) erfasst 46 geprüfte HTML-Exporte mit SHA-256 und dem Verweis auf das [Inventar](../../ui-audit/nachaudit/inventar.csv). 45 sind konkrete Vergleiche. `node_4899659998631502546` kombiniert Essen und Schichten und dient als Teilvergleich. Die Maße in der Tabelle bezeichnen die **Vorlage**, die Anwendungsgrößen stehen bei den [Prüfwegen](pruefung.md).

| Befund | Stitch und Maß in CSS-Pixeln | Anwendung der Regeln |
|---|---|---|
| A1 | [node_1255013651202069044](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L261) 1440 × 1024, [node_5754137107950886506](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L230) 390 × 884 | 5.7 Ursprung am Auslöser, 2.11 Fokus, 2.12 beide Kanten. Die Vorlage für das Profil liefert das Ankermuster. Für das Personenmenü kommen Scrollgrenze und lange Beschriftung hinzu. |
| A8 | [node_4119674138745659014](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L44) und [node_16361899190574285263](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L4) 1280 × 1024 | 1.11 ähnliche Aktionen, 2.9 aktive und gesperrte Zustände, 2.10 bestehende Farbpaare, 2.11 sichtbarer Fokusring. Normaltext mindestens 4,5 ∶ 1, Fokus mindestens 3 ∶ 1. |
| N1 | [node_9674236620082260890](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L317) 1280 × 1024, [node_965090830148441409](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L265) 1440 × 1024, [node_6445015845781455004](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L236) 390 × 884 | 1.9 Gruppierung, 1.11 und 1.16 Wort beim Feld, 4.12 Umkehr, 5.1 direkte Rückmeldung, 7.18 runde Schiene. Die Anlage unterscheidet sich in der Speicherlogik vom [Sofortschalter](../camp-setting-switches.md). |
| A2 | [node_2258941356605568230](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L193) 1280 × 1024, [node_7644217041665680256](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L194) 390 × 1001, [node_14069420889207144739](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L258) 1440 × 900 | 1.6 erster Arbeitsbereich, 1.9 zusammengehörige Gruppen, 2.1 gleiche Einzüge, 2.9 und 2.11 unterscheidbare Auswahl und Tastaturfokus. Die kompakte Navigation gilt auch im schmalen Querformat. |
| A2, Teilnahme | [node_9942821016988884108](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L276), [node_17396671385462785341](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L277) und [node_6078964362253997589](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L275) 390 × 884, [node_8474225942062131429](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L12) und [node_12983891831494455098](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L15) 768 × 1024 | 1.1, 1.11, 2.10 und 7.18. Saldo zuerst, Menü mit Text. Die farbigen Symbole folgen der späteren Gestaltungsentscheidung für die Teilnahme. Die Wirkung auf die wahrgenommene Bedienbarkeit bleibt offen. |
| A6 | [node_8313197843602980617](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L239), [node_245073765750714470](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L254) 390 × 884 | 1.1, 1.16, 2.1, 7.17 und 7.18. Gleiche Kante, Zähler am Titel, volle Rundung am Zähler. Die kleine Schriftanpassung gilt nur für diese lange Überschrift. |
| A11 | [node_2258941356605568230](https://github.com/Camptower/camptower/blob/6fc420a0652d699045307073c2b17367a9760f6e/docs/design/ui-audit/nachaudit/inventar.csv#L193) 1280 × 1024 als Orientierung | 1.18 weniger Sprachwechsel, 2.9 und 2.11 lesbare Auswahl und Tastaturbedienung. Es gibt keine eigene technische Admin-Vorlage. |

Das Raster nutzt 4 px zwischen eng verwandten Aktionen, 8 px zwischen Symbol und Wort und 16 px zum mobilen Außenrand. Größere Abstände von 24, 32 und 40 px bleiben der jeweiligen Seitenhierarchie vorbehalten. Die vorhandenen Typografien, feinen Kanten und hellen und dunklen Tonflächen bleiben erhalten. Bei wenig Höhe scrollt der längere Inhalt. Das vermeidet kleinere Touchziele.
