# CampTower · Visueller Qualitätsaudit

**27. Dezember 2026 · Prüfstand vor Umsetzung**

Geprüft wurde der beim Start aktuelle Stand [`47540f6`](https://github.com/Camptower/camptower/commit/47540f6cc1608a570fb79a81ab2bb94957ee1a15) von `origin/main` (#830, 27.12.2026 01:13:48 MEZ). Vollständige Revision `47540f6cc1608a570fb79a81ab2bb94957ee1a15`. Die Remote-Abfragen um 00:44 und 01:35 UTC am 27.12. bestätigten dieselbe Revision. Separater Worktree `/workspace/audit`, Branch `docs/ui-audit-20261227`. Die geprüfte Anwendung blieb unverändert. Alle Empfehlungen sind offen.

## Entscheidung und Reihenfolge

**Zuerst die Bedienbarkeit absichern.** Schon ein Wechsel von 900 auf 901 px kann den Titel um fast 600 px verschieben. Am Smartphone fehlen links Teile von Aktionsmenüs. Am Desktop verschwinden beim Zeigen mit der Maus ganze Beschriftungen. Diese Probleme lassen sich an wenigen gemeinsamen Komponenten beheben. Eine generelle Neugestaltung des Rasters wäre dafür unverhältnismäßig.

**23 relevante und 10 geringfügige Befunde**, kein als kritisch eingestufter Befund. A1–A12 betreffen die Verwaltung und gemeinsame Komponenten, C1–C10 die Unterlagen und K1–K11 den Kiosk. Einzelne Maßnahmen beheben mehrere Befunde. Die Fehlerdarstellung C1 betrifft beispielsweise alle drei Bereiche. Das Laden zweier Protokollzustände scheitert vollständig (A7). Schon ein einzelner Eintrag ohne Bearbeiterkonto kann das gesamte Protokoll einer Person blockieren. Weitere blockierte Fälle sind am Ende abgegrenzt.

| Reihenfolge | Gemeinsame Aufgabe | Abnahme nach einer späteren Freigabe |
|---|---|---|
| 1 | Protokolle trotz fehlendem Bearbeiter öffnen (A7), Aktionsmenüs sichtbar halten (A1), Kontrast im Hover-Zustand wiederherstellen (A8). | Beide Verläufe mit gelöschtem und bestehendem Konto liefern eine lesbare Ansicht. Menüeinträge sind bei 320, 390 und 780 px vollständig sichtbar. Texte bleiben unter dem Zeiger erkennbar. |
| 1 | Rückfragen, Plausibilitätsprüfung und kritische Schritte absichern (A4, A9, A12, C2, C3, C5, C8, K1, K2, K4, K5, K7). | Kein Fokus hinter Rückfragen. Grund, betroffene Person und Folgen vor Bestätigung sichtbar. Fehler führen zum Feld, Eingaben bleiben erhalten. Ein Lagerende vor dem Beginn führt zu einer verständlichen Fehlermeldung. |
| 2 | Kompakte Navigation durchgehend verfügbar machen (A2), Identität in breiten Tabellen erhalten (A3, C6, K4), Dialogköpfe erreichbar halten (A5, C10, K3). | Hoch- und Querformat ohne manuelles Wegklappen der Navigation. Spalten bleiben zuordenbar. Schließen funktioniert am Anfang und Ende langer Inhalte. |
| 2 | Eine gemeinsame Darstellung für Fehler, Warnung und Erfolg verwenden (C1, C3, K6). Registrierungs-, Versand-, Push-, Passkey- und Formularfehler gemeinsam nachprüfen. | Ergebnis durch Text, Symbol und Farbe unterscheidbar. Gesperrte Direktpfade bieten einen Rückweg. Fokus oder Live-Ansage am richtigen Ort, auch in Dunkel und erhöhtem Kontrast. |
| 3 | Abstände, Gruppen und Beschriftungen bereinigen (A6, A10, A11, C4, C7, C9, K8–K11). | Identische Außenkanten bei Seitenwechsel, kleinere sichtbare Auswahlfelder mit großen Trefferflächen, eindeutige Titel und konsistente Sprache. |

**Leseschlüssel.** Kritisch bedeutet, dass ein wesentlicher Ablauf ohne sicheren Ausweg scheitert oder ein unmittelbarer schwerer Schaden droht. Relevant beeinträchtigt Bedienung, Verständnis oder sichere Zuordnung. Geringfügig steht für erkennbare Reibung bei funktionierendem Ablauf. Akzeptabel umfasst begründete Unterschiede einschließlich dynamischer Daten. Die Reihenfolge berücksichtigt zusätzlich Reichweite und Wiederverwendung. Der Prüfstatus „blockiert“ markiert eine nicht darstellbare Zielansicht oder eine Grenze der Testumgebung. Er ist unabhängig vom Schweregrad.

### Abdeckung

Die Matrix enthält **504 Prüfzeilen**. Eine Zeile kann mehrere zusammengehörige Zustände und Breiten umfassen. Mehrere Zeilen können dieselbe Seite betreffen. 275 verlinkte Bilddateien belegen die Ergebnisse, teilweise als nummerierte Vergleichsbilder.

| Prüfbereich | Geprüft | Blockiert | Befunde und Schwerpunkte |
|---|---:|---:|---|
| [Verwaltung](#prüfmatrix-verwaltung) | 272 | 3 | [A1–A12](#gemeinsame-befunde) · Zwei Protokolle und eine Wiederholungsprobe mit fehlendem Bearbeiter (A7). |
| [Dialoge](#dialoge-der-verwaltung) | 59 | 0 | 38 Gruppen mit Größen- und Fokusmessungen sowie 21 [native Rückfragen](#native-bestätigungen). |
| [Technische Verwaltung](#technische-verwaltung) | 59 | 0 | 32 Einzelproben und 27 [Modellgruppen](#technische-modellseiten) mit Listen, Anlage und Detail. |
| [Unterlagen und Elternportal](#unterlagen-einwilligungen-und-elternportal) | 30 | 0 | [C1–C10](#befunde-und-prioritäten-bei-unterlagen) · Dokumente, Einreichung, Vertretung, Freigabe und Rückgabe. |
| [Kiosk](#kiosk) | 79 | 2 | [K1–K11](#kiosk-befunde-und-empfehlungen) · Alte Frühstücksdialoge ohne Auslöser und gerätegebundene Funktionen. |
| **Summe** | **499** | **5** | [Grenzen und Abschluss](#grenzen-und-abschluss) |

[Prüfgrundlage](#prüfgrundlage) · [Quellenverzeichnis](#quellenverzeichnis-der-oberflächen) · [Vorlagenverzeichnis](#weitere-zuordnungen-im-stitch-inventar) · [Grenzen](#grenzen-und-abschluss)

## Prüfgrundlage

- Die Referenz ist das [Stitch-Projekt 10047472687122415544](https://stitch.withgoogle.com/projects/10047472687122415544) (`app.camptower.com`, Projektstand 24.12.2026 20:48:47 UTC). Gelesen wurden alle 316 Screen-Einträge samt HTML-Export und das zugehörige `DESIGN.md` der Designsysteminstanz `node_7408607041820979299`. SHA-256 der gelesenen Designfassung `8ee30941e6f18ae309ee040906984aae79d836ef6191fc5e315f0626f64074d9`. Die Schnittstelle lieferte keine separaten Bildschirmbilder. Den Vergleich tragen Aufbau, Text, Maße und Klassen im Original-HTML sowie die [hinterlegten Vorlagen und dokumentierten Entscheidungen](stitch-review/README.md), insbesondere die direkten Bildpaare für Personen, Stammdaten und Anwesenheit. Keine neuen Screens oder Änderungen am Projekt.
- Ein jüngerer, zustandsspezifischer CampTower-Screen hat für das Aussehen Vorrang vor allgemeinen Vorgaben. So zeigen die neueren Übersichten Archivo, Lato, Spline Sans Mono, Dunkelblau und eine 248-px-Leiste. Der allgemeine Text nennt Inter 600, 14 px für Tabellen, Himmelblau und 240 px. Die unterschiedlichen Werte sind dokumentiert, eine flächendeckende Änderung lässt sich daraus nicht ableiten. Bei fehlender Spezialvorlage gilt das ähnlichste, mit **≈** markierte Muster. Mehrere IDs in einer Zeile bezeichnen zugehörige Teilansichten, Breiten oder Modi. Bei nur einem passenden Screen wird das Muster auf die angeführten Varianten übertragen. Eine ID belegt keine zusätzliche Vorlage für jede einzelne Fehlermeldung.
- Geprüft wurde nach [AGENTS.md](../../AGENTS.md), [UI-Vertrag](../../context/agent-engineering.md#ui-and-stitch), [Beitragsregeln](../../CONTRIBUTING.md) und [Testkarte](../../tests/TEST_MAP.md). Bei Dialogen zählen Beschriftung, Tastatur, Fokus, Rückweg und Erreichbarkeit vor einer exakten Breite. Die Anweisung für diesen Audit schließt neue Stitch-Entwürfe und Implementierungen aus.
- Lokal mit Django 6.1.4, SQLite und synthetischen Testlagern aus `seed_local_test_db --active-today --visual-demo --realistic-demo`, ergänzt um isolierte Aufbauten für leere Einrichtung, gesperrte Konten, fehlende Bearbeiter, Einreichungen, Nachweise, Beispielgeräte und externe Identität. Die Testkonten stammen ausschließlich aus der lokalen Umgebung. Zugang über lokale Sitzungen und Browserformulare. Die erfolgreiche Passkey-Registrierung, Anmeldung und erneute Bestätigung liefen mit einem virtuellen WebAuthn-Gerät in Chromium, ausschließlich auf einer isolierten Datenbankkopie. Keine Produktion, keine echte Zustellung und keine Installation. Aktualisierungsdienst, vorgeschaltete sichere Verbindung, absichtlich verzögerte Antworten und ausgewählte Netzwerkfehler wurden lokal nachgebildet. Beträge in Zählern und Preisbeispielen sind fiktiv. Die Belege lassen sensible Tabellenwerte, Zugangswerte und die Namensnennung in der Fußzeile aus oder decken sie ab.
- Die Oberfläche wurde mit Playwright 1.66.0 und Chromium 155.0.8059.79 unter Linux geprüft. Verglichen wurden sichtbare Ergebnisse und `getComputedStyle`, Rechtecke aus `getBoundingClientRect()`, Dokument- und Containerbreiten, Scrollposition, aktives Element sowie `:modal`. Ausgewählte Abläufe liefen mit Touch-Emulation, Tastatur, Maus, Offline-Umschaltung, ausgeschaltetem JavaScript oder geänderter Gerätekennung. Unter anderem wurden 44 Verwaltungs- und Zugangsszenarien auf Zwischenbreiten und nach abgeklungenem Theme-Wechsel vermessen. 91 längere Seitenvarianten wurden zusätzlich weitergescrollt. Datenlisten wurden stichprobenartig am Anfang, in der Mitte und am Ende geprüft. Dynamische Zeilenanzahl, reale Textlänge und eine für Eingaben sinnvolle größere Höhe zählen nicht allein als Fehler.
- Für Textkontrast diente das Verhältnis der relativen sRGB-Leuchtdichten nach WCAG als Prüfkriterium, üblicherweise 4,5 zu 1 für normalen Text. Die automatische Stichprobe umfasst nur eindeutig auflösbare, deckende Flächen. Zustände mit Transparenz, Fokus, Hover oder nativen Steuerelementen wurden gezielt ergänzt. 24 px sind ein Anhaltspunkt für Ziele mit zu prüfenden Abstands- und Textausnahmen. 44 px sind ein sinnvolles Touch-Ziel. Ein einzelner kleiner Textlink begründet noch keinen Verstoß.

### Inventar und Zuordnung der Routen

Ausgangspunkte waren [Projekt-URLs](../../src/config/urls.py), die 202 Einträge in [billing.urls](../../src/billing/urls.py), 138 HTML-Dateien unter [src/templates](../../src/templates/), registrierte Django-Modelle, Rollenbedingungen, `details`, `dialog`, Bestätigungen, JavaScript-Dialoge und die 38 [Playwright-Spezifikationen](../../tests/e2e/). Eingeflossen sind insbesondere die Tests zu Navigation, Fokus, Touch, Preis- und Kostenregeln, Kontrast, PWA, Profil, Kiosk, Unterlagen und Elternportal. Die Spezifikationen dienten als Inventar und Erwartungsgrundlage. Ausgeführt wurden gezielte Browserläufe gegen diesen Stand.

| URL-Bereich | Zuordnung im Audit |
|---|---|
| Projekt-URLs und Stammroute | Login, Logout-Ziel, 404, Offline-Karte, Kiosk-Einstieg und technischer Admin. `healthz`, Symbole und Manifest sind Ressourcen. |
| Konto, Wiederherstellung, Nutzer, Passkeys, Push | Vollseiten, Einbettung, Kontextdialoge, Abbruch, Übermittlung, Fehler und Zugriff nach Rolle. Die Options-, Verifikations- und Abonnement-URLs liefern Daten für diese Oberflächen. |
| Lager, Personen, Finanzen, Schichten, Mahlzeiten | Übersichten, Unterbereiche, separate Formulare sowie nachgeladene Fragmente. Bei POST-Aktionen ist der sichtbare Zustand des aufrufenden Formulars, der Rückfrage oder des Rücksprungs erfasst. Bei eigener Fehlerseite ist auch der Zielpfad vermerkt. |
| Einstellungen, E-Mail, Recht, Updates, Einrichtung | Abschnitte des Betreiberbereichs, Vorschau, Datenprüfung, Protokolle, Auftragsphasen und Berechtigungsgrenzen. Status-JSON und IP-Diagnose haben kein eigenes UI. |
| Einwilligung und Kiosk | Elternzugang, Papier und digitale Einreichung, interne Prüfung, beide Kioskpräfixe, Familien- und Vertretungswege. Gemeinsame Komponenten mit eigenem Rollen- oder Timerverhalten sind getrennt aufgeführt. |
| Datei- und Aktionsrouten | CSV, XLSX, ZIP, Vorlagendownload, PDF, Anhänge, Belege und Service Worker werden über Auslöser, Vorschau, Fehler oder Rückkehr erfasst. Binärinhalt, native Druck-, Datei-, Datums- und Passwortauswahl sowie JSON sind keine zusätzlichen App-Layouts. |

## Gemeinsame Befunde

### A1 · Relevant · Links abgeschnittene Aktionsmenüs

**Soll.** In der [Personenübersicht](stitch-review/personen-lager-2112/node_1255013651202069044.png) und dem Profilmenü (`node_1255013651202069044`, `node_5754137107950886506`) bleibt die gesamte Aktion lesbar. Für das schmale Personenmenü ist das eine Übertragung. Die Verwaltungsregeln verlangen ein verankertes Menü.

**Ist.** Beim Öffnen von „Weitere Aktionen“ steht die linke Kante bei 320, 360, 390 und 430 px auf **−96 px**. Bei 390 px beginnt der Auslöser bei 8 px und ist 152 px breit. Vom 256 px breiten Menü sind nur 160 px erreichbar. Gerade die Anfänge von „Teilnehmer archivieren“ und „PIN sperren“ fehlen. Dasselbe passiert im Archiv. Bei 767, 768 und 780 px beträgt der Versatz noch −92 px, bei 781 px liegt das Menü bei x = 391. Der erste Tab geht auf die Archivierung. Escape lässt dieses Menü offen. Im Profilmenü schließt Escape das Menü und gibt den Fokus zurück. [Person 1/3](ui-audit/verwaltung/aktionen.webp) · [Archiv 2/3](ui-audit/verwaltung/aktionen.webp) · [Profil als Gegenprobe 3/3](ui-audit/verwaltung/aktionen.webp)

Das zweite Muster ist „Darstellung“. Auf Anmeldung, Wiederherstellung und 404 beginnt das 359 px breite Menü bei x = −106, am gesperrten Impressum bei −169. Der Schalter bleibt zum Teil bedienbar, Beschriftungen fehlen. `scrollWidth − innerWidth` ist trotzdem 0. [Login 1/3](ui-audit/verwaltung/darstellung.webp) · [Rechtsseite 2/3](ui-audit/verwaltung/darstellung.webp) · [Dunkel mit erhöhtem Kontrast 3/3](ui-audit/verwaltung/darstellung.webp)

**Ansatz.** [admin-redesign.css L429](../../src/static/billing/admin-redesign.css#L429) verankert die rechte Kante am schmalen Auslöser. [app-v8.css L521](../../src/static/billing/app-v8.css#L521) macht das beim zweiten Menü mit einer anderen Breitenregel. Auf kleinen Flächen je nach Platz linksbündig oder mittig öffnen, beide Kanten gegen den sichtbaren Bereich prüfen. Escape und Fokus wie im Profilmenü behandeln. Im Regressionstest die beiden Außenkanten des geöffneten Menüs gegen die Viewportgrenzen prüfen.

### A2 · Relevant · Der Seitenanfang verschwindet zwischen 901 und 1100 px

**Soll.** Kompaktes Menü am Tablet, feste Seitenleiste am breiten Bildschirm. `node_2258941356605568230`, `node_7644217041665680256`, `node_14069420889207144739` und `node_6475822740903585688` halten Übersicht und Aufgaben gleichzeitig auffindbar.

**Ist.** Dasselbe laufende Lager hat bei [900 px 1/3](ui-audit/verwaltung/breitenwechsel.webp) den Titel auf y = 126, bei [901 px 2/3](ui-audit/verwaltung/breitenwechsel.webp) und 1100 px auf y = 724, bei [1101 px 3/3](ui-audit/verwaltung/breitenwechsel.webp) auf y = 108. Die untere Navigation endet bei 900 px. Die Seitenleiste wird erst ab 1101 px zur eigenen Spalte. Dazwischen steht die offene Aufgabennavigation im Inhaltsfluss. Bei 1024 × 768 ist auf der [Übersicht 1/3](ui-audit/verwaltung/tabletnavigation.webp) unter dem Titel fast kein Platz. Nach [Einklappen 2/3](ui-audit/verwaltung/tabletnavigation.webp) liegt der Titel auf y = 198. Mit zusätzlicher Personengruppe beginnt der [Personentitel 3/3](ui-audit/verwaltung/tabletnavigation.webp) sogar erst bei y = 1566. Die Höhe hängt von den Berechtigungen ab, der abrupte Wechsel vom Breakpoint.

**Ansatz.** Die Zuständigkeit für den Wechsel in [admin-redesign.css L931–949](../../src/static/billing/admin-redesign.css#L931) und [ab L1176](../../src/static/billing/admin-redesign.css#L1176) zusammenführen. Bis zur tatsächlich verfügbaren Seitenspalte die kompakte Navigation oder eine anfänglich geschlossene Gruppe nutzen. Laden und Drehen mit und ohne Personenkontext prüfen.

### A3 · Relevant · Horizontaler Bildlauf verliert den Zeilenbezug

**Soll.** Auf 390 px Karten oder eine scrollbare Vergleichstabelle mit sichtbarer Identität pro Zeile. Die Anleitung in `node_15944085785313958254` erklärt das Scrollen. Das allgemeine Design verlangt bei breiten Tabellen die feststehende erste Spalte. `node_6392835323097415294` zeigt das Vergleichsmuster.

**Ist.** Die Tabellen scrollen lokal. Pfeil rechts bewegte den fokussierten Bereich meist um 40 px. Nach horizontalem Mausrad bis zum Ende ergaben sich diese Werte in CSS-Pixeln. Die letzte Zahl beschreibt die linke Kante der ersten Datenzelle im Viewport.

| Bereich | Horizontaler Weg | x am Ende | Wirkung |
|---|---:|---:|---|
| [Anwesenheit 1/5](ui-audit/verwaltung/tabellen.webp) | 1267 | 9 | Name bleibt mit `position: sticky` lesbar. Positives Beispiel. |
| [Teilnehmerabrechnungen 2/5](ui-audit/verwaltung/tabellen.webp) | 546 | −510 | Scrollhinweis vorhanden, Name und Endbetrag nicht gleichzeitig sichtbar. |
| [Dienstplan 3/5](ui-audit/verwaltung/tabellen.webp) | 434 | −406 | Steuerung verliert die Zuordnung zum Dienst. |
| [Finanzen 4/5](ui-audit/verwaltung/tabellen.webp) | 291 und 280 | −255 und −244 | Kennung oder Kostenstelle wandert aus dem Bild. |
| [Nutzerliste 5/5](ui-audit/verwaltung/tabellen.webp) | 74 bzw. 128 | −57 bzw. −111 | Mit Entsperraktion wächst die letzte Spalte von 94 auf 138 px, die ganze Tabelle von 430 auf 484 px bei 356 px Platz. [Vorher 1/2](ui-audit/verwaltung/nutzerstatus.webp) · [Nachher 2/2](ui-audit/verwaltung/nutzerstatus.webp) |
| Weitere statische erste Spalten | 674 und 353 bei Essen, 379 im Versandlauf, 351 im Lauf, 243 bei automatischen Positionen | −647 und −326, −352, −315, −215 | Besonders bei gleichartigen Zeilen schwer zuzuordnen. |

**Ansatz.** Bei Vergleichen gezielt eine schmale, deckende Identitätsspalte mit sichtbarer Abgrenzung fixieren. Bei Aktionen pro Person das Kartenmuster des Teilnehmerverzeichnisses übernehmen. Technische oder rein erläuternde Tabellen mit kurzen Zeilen gesondert beurteilen. Ein Scrollhinweis allein löst das Zuordnungsproblem nicht.

### A4 · Relevant · Rückfrage zur Familienabrechnung lässt den Fokus durch

**Soll.** Nach einer abrechnungswirksamen Änderung soll die Entscheidung im Vordergrund bleiben. Als Vergleich dienen die Schalterbestätigung `node_8313197843602980617` und der UI-Vertrag.

**Ist.** Familienmitglied bearbeiten, „Aktiv“ ändern, speichern. Der [Dialog 1/2](ui-audit/verwaltung/familienentscheidung.webp) misst 358 × 247 bei x = 16 und y = 299. Der Mittelpunkt stimmt. Auf Mobil und Desktop ist `:modal` falsch. Der Fokus liegt auf `body`, Tab springt zum [Link hinter dem Dialog 2/2](ui-audit/verwaltung/familienentscheidung.webp), Escape lässt ihn offen. „Zurück“ schließt. Beide blauen Schaltflächen sind 304 × 44 groß und berühren sich bei y = 474. Die parallele Fehlerdarstellung der Kioskregistrierung ist unter K1 erfasst.

**Ansatz.** [participant_family_member_edit.html L15](../../src/templates/billing/participant_family_member_edit.html#L15) setzt nur `open`. Als echtes modales Fenster mit sicherem Initialfokus, sekundärem Zurück, Abstand und Fokuswiederherstellung öffnen. Ohne Skript die Entscheidung als eigenen, eindeutig abgegrenzten Formularschritt anzeigen. Die Schalterbestätigung ist eine funktionierende Gegenprobe.

### A5 · Relevant · Lange Dialoge verlieren ihre Bedienelemente

**Soll.** Der Dialogtitel benennt das Fenster, der kurze Abschlussweg bleibt sichtbar. [Auslage 1/3](ui-audit/verwaltung/dialogkopf.webp) (`node_4121589493872088053`) und [Buchung im Querformat 1/3](ui-audit/verwaltung/querformat.webp) sind brauchbare Muster.

**Ist.** Für eine neue Dienstvorlage liegt der [Desktopdialog](ui-audit/verwaltung/vorlage.webp) mit 896 × 523 bei x = 272, y = 16 und damit **202 px oberhalb** der vertikalen Mitte. Mobil sind es 358 × 651 bei 16/16, rund 80 px zu hoch. `margin` ist berechnet 16/272/421 px am Desktop. [Die Regel für aufeinanderfolgende Panels](../../src/static/billing/admin-redesign.css#L61) trifft auch den [Dialog mit Klasse panel](../../src/templates/billing/shift_templates_manage.html#L61). Die Überschrift ist nicht mit `aria-labelledby` verknüpft.

Bei 844 × 390 scrollt die [Vorlage 2/3](ui-audit/verwaltung/querformat.webp) als Ganzes um 285 px. „Schließen“ wandert von y = 41 auf −244. Bei [Kostenstellen 3/3](ui-audit/verwaltung/querformat.webp) wandert der Knopf von 50 auf −89. Escape bleibt möglich. Dagegen behalten Buchung und Profil bei 443 bzw. 540 px Innenlauf das X auf y = 33. Bei Preisen bleiben im Querformat 241 px im Formular scrollbar. Siehe auch K3 und C10.

**Ansatz.** Die bestehende Struktur aus Kopf, scrollendem Inhalt und Fuß nutzen. Den Abstand benachbarter Karten auf Karten außerhalb von Dialogen beschränken. Die Maximalhöhe am sichtbaren Viewport bemessen, den Titel verknüpfen und nach dem Scrollen Schließen per Touch und Escape überprüfen.

### A6 · Geringfügig · Wechselnde mobile Außenkanten und umgebrochene Zähler

**Soll.** 16 px Außenrand im mobilen Raster, Karten innen abgesetzt. `node_8313197843602980617` legt `px-gutter-md` an. In `node_245073765750714470` bilden Titel und Zahl eine erkennbare Einheit.

**Ist.** Bei 390 px beginnen Übersicht, Lagerliste, Nutzer, Teilnehmerverzeichnis, Anfragen und Finanzen auf x = 16. [Lagerdaten 1/3](ui-audit/verwaltung/raster.webp), Nutzerfunktionen, Vorbestellungen, Personen, Essen, Preise und Dienste beginnen auf x = 8. Das Eingabefeld für den Lagernamen beginnt nach 1 px Rahmen und 16 px Innenabstand bei x = 25. Eine gewöhnliche Karte hat 18 px Innenabstand. Der Wechsel zwischen Seiten ist auffälliger als die 2 px Unterschied in den Karten. C9 zeigt dasselbe bei Unterlagen. [Grundregel](../../src/static/billing/admin-redesign.css#L1125) und [Ausnahmen](../../src/static/billing/admin-redesign.css#L1408) hängen vom Seiteninhalt ab.

Bei [390 px 2/3](ui-audit/verwaltung/raster.webp) liegt die 28-px-Überschrift der Anfragen in einer 317 px breiten Spalte und belegt 65,5 px Höhe. Die einzelne Zahl rutscht in die zweite Zeile. Bei [320 px 3/3](ui-audit/verwaltung/raster.webp) bricht bereits das Wort um. Eine veränderte Anzahl Anfragen ist kein Fehler.

**Ansatz.** Eine Außenkante pro Breakpoint vorgeben. Dichte Tabellen können bei Bedarf bis zum Rand reichen. Für Überschrift und Zähler genug Breite lassen, den Zähler gegebenenfalls direkt dem Listenwerkzeug zuordnen.

### A7 · Relevant · Protokolle ohne Bearbeiterkonto nicht aufrufbar

**Soll.** Die Änderungshistorie bleibt bei einem gelöschten Konto lesbar. Das Template sieht den Ersatztext „System“ vor. Für die Zieldarstellung gilt näherungsweise `node_2976091998046864059`, für den Fehlerrahmen `node_15054556745242121052`.

**Ist.** Ein synthetischer Buchungs- bzw. Zahlungseintrag mit intakten Fachdaten und leerem `changed_by` reicht aus. Die betroffenen Abschnitte liefern [HTTP 500 bei Buchungen 1/2](ui-audit/verwaltung/protokollfehler.webp) und [HTTP 500 bei Zahlungen 2/2](ui-audit/verwaltung/protokollfehler.webp). Die Übersicht und andere Abschnitte bleiben erreichbar. Mit Bearbeiter laden die [Buchungshistorie 1/2](ui-audit/verwaltung/wiederherstellen.webp) und das [Zahlungsprotokoll 2/2](ui-audit/verwaltung/wiederherstellen.webp) einschließlich Rückfrage zum Wiederherstellen. Der Fehlerbildschirm ist geprüft, die fachliche Ansicht mit fehlendem Bearbeiter bleibt **blockiert**. Er ist in beiden Fällen bei ausgeschaltetem Debug-Modus belegt.

**Ansatz.** [Buchungsprotokoll](../../src/billing/models.py#L1810) und [Zahlungsprotokoll](../../src/billing/models.py#L2063) erlauben `SET_NULL`. In [Zeile 259](../../src/templates/billing/participant_detail.html#L259) und [Zeile 484](../../src/templates/billing/participant_detail.html#L484) wird `log.changed_by.username` schon als Argument zum ersten Standardwert aufgelöst. Bei leerem Konto schlägt die Auflösung mit `VariableDoesNotExist` fehl. Die Kontoprüfung vor die Namenswahl ziehen und beide Abschnitte nach einem synthetischen Kontowegfall auf Status 200, Ersatztext und verbleibende Aktionen testen.

### A8 · Relevant · Beschriftungen verschwinden unter dem Mauszeiger

**Soll.** Eine sekundäre Tabellenaktion bleibt bei Fokus und Hover lesbar. Die Preisliste zeigt den funktionierenden Link. `node_4119674138745659014` und `node_16361899190574285263` geben die jeweiligen Tabellenmuster vor.

**Ist.** Auf 1440 × 960 bleibt die Schrift bei Tastaturfokus dunkelblau. Sobald der Zeiger auf dem Button liegt, bekommen Vorder- und Hintergrund dieselbe Farbe. Bei [Essen vor Hover 1/3](ui-audit/verwaltung/datum-hover.webp), [Essen unter dem Zeiger 2/3](ui-audit/verwaltung/datum-hover.webp) und [Essen dunkel 3/3](ui-audit/verwaltung/datum-hover.webp) ist der Effekt ohne Finanzdaten zu erkennen. Bestätigt bei Frühstück, Abendessen, Archiv, Buchungs- und Zahlungswiederherstellung. Es betrifft `button.button-link`, die Links `a.button-link` der Preisregeln behalten eine transparente Fläche.

| Zustand | Text auf Fläche | Gemessener Kontrast |
|---|---|---:|
| Normal, helle weiße Zeile | `#004480` auf `#FFFFFF` | 9,82 ∶ 1 |
| Hover hell bzw. dunkel | jeweils `#005CA9` bzw. `#BCD5FF` auf gleicher Farbe | **1,00 ∶ 1** |
| [Löschen hell 1/2](ui-audit/verwaltung/loeschen-hover.webp) | `#BA1A1A` auf `#005CA9` | 1,05 ∶ 1 |
| [Löschen dunkel 2/2](ui-audit/verwaltung/loeschen-hover.webp) | `#FFB4AB` auf `#BCD5FF` | 1,14 ∶ 1 |

**Ansatz.** [Die globale Hover-Regel](../../src/static/billing/app-v8.css#L432) setzt die Fläche, [die Linkvariante](../../src/static/billing/app-v8.css#L3693) überschreibt im gleichen Zustand nur Schrift und Unterstreichung. Für die Variante Vorder- und Hintergrund gemeinsam definieren. Normal, Gefahr, Tastaturfokus und Hover in beiden Themes messen.

### A9 · Relevant · Verlorene Eingaben und widersprüchliche Rückmeldungen

**Soll.** Wie bei der [Abreise im Stammdatenformular 1/3](ui-audit/verwaltung/dienstfehler.webp) und im Muster `node_3602289698437182972` sollen Fehler am betroffenen Feld stehen. Eine erfolglose Aktion muss von Erfolg zu unterscheiden sein. Diese drei Fälle erfordern neben der gemeinsamen Fehlfarbe C1 eine Prüfung der Formularlogik.

- **Dienstvorlagen.** Einen Namen aus drei Leerzeichen und zwei benötigte Personen eingeben. Beim Anlegen verschwindet das Fenster mit den Eingaben. Die [unveränderte Liste 2/3](ui-audit/verwaltung/dienstfehler.webp) enthält keinen Fehlerhinweis. Beim Bearbeiten steht nach dem Rücksprung lediglich eine [globale Meldung 3/3](ui-audit/verwaltung/dienstfehler.webp). [Beide Aktionen](../../src/billing/views.py#L2570) leiten auch bei ungültigem Formular weiter. Die Eingaben mit Feldfehlern im Dialog oder auf der Formularseite erhalten.
- **Auslagen.** Der [Ablehnungsdialog 1/2](ui-audit/verwaltung/ablehnung.webp) bezeichnet den Grund als Pflichtfeld. Drei Leerzeichen führten tatsächlich zur [Ablehnungsbestätigung 2/2](ui-audit/verwaltung/ablehnung.webp) im lokalen Testlager. Der [Handler](../../src/billing/views.py#L2985) entfernt Leerraum, der Dienst [speichert auch den leeren Text](../../src/billing/services.py#L2998). Vor dem Ablehnen den bereinigten Wert prüfen, Eingabe und Fokus im Formular halten.
- **Registrierung und Buchung.** Bei der Jugendgruppenfreigabe führt ein fehlerhafter Fördersatz nach serverseitiger Prüfung zur [allgemeinen Rückfrage 2/3](ui-audit/verwaltung/freigabe.webp) auf der Liste. Die konkrete Zeile und Eingabe sind nicht mehr geöffnet. Ein korrekter Versuch zeigt die [Freigabe 3/3](ui-audit/verwaltung/freigabe.webp) auf derselben grünen Fläche `#ECFDF3`. Bei der [Positionsbuchung 1/3](ui-audit/verwaltung/eingabefehler.webp) enthält die rote Übersicht einen internen Namen für eine Datenbankbedingung. Bei diesen beiden Negativproben wurde die native HTML-Prüfung gezielt übersprungen. Die App sollte auch für diese Serverantworten konkrete Feldmeldungen ausgeben.

**C1 gilt übergreifend.** Neben den bei Unterlagen belegten Fällen nutzen [Rechtstexte 1/5](ui-audit/verwaltung/meldungen.webp), [Gerätename 2/5](ui-audit/verwaltung/meldungen.webp), [Kategorie 3/5](ui-audit/verwaltung/meldungen.webp) und die [Passkey-Fehlerprobe 4/5](ui-audit/verwaltung/meldungen.webp) denselben grünen Stil. Eine korrekt platzierte rote Rückmeldung liefert der [fehlgeschlagene Schalter 5/5](ui-audit/verwaltung/meldungen.webp). Bei reinem Fehlertext ohne Navigation gehören [gesperrter E-Mail-Wechsel 1/2](ui-audit/verwaltung/zugriff.webp) und [erweiterte Updates ohne sicheren Eingang 2/2](ui-audit/verwaltung/zugriff.webp) zu demselben Darstellungsproblem wie C3 und K6. Auch nach erneutem Anmelden in einem zweiten Tab zeigt das alte Formular eine [technische 403-Seite](ui-audit/verwaltung/sitzungsfehler.webp) mit einem Hinweis auf den Debug-Modus. Die Sperre beibehalten. Erklären, dass ein Neuladen erforderlich ist, und einen passenden Rückweg anbieten.

### A10 · Geringfügig · Auswahlfelder und Schließen folgen verschiedenen Maßstäben

**Soll.** Das Design trennt ein 16-px-Auswahlfeld von der größeren interaktiven Beschriftung. Die [Registrierungsprüfung 1/4](ui-audit/verwaltung/auswahl.webp) verwendet sichtbare 18,4 × 18,4 px mit zugehörigem Label. Dessen gemessene Trefferfläche ist 322 × 44 px. Ein Antippen der Zeile schaltete die Option „Kind“ um. [Kontrolle nach dem Antippen 2/3](ui-audit/verwaltung/mobilbedienung.webp)

**Ist.** In [Preisregeln 2/4](ui-audit/verwaltung/auswahl.webp), [Essenseinstellungen 3/4](ui-audit/verwaltung/auswahl.webp), Aushängen und [Empfängerlisten 4/4](ui-audit/verwaltung/auswahl.webp) sind die Kontrollkästchen selbst rund 44 × 44 px groß. Dadurch dominieren sie die Schrift und verkürzen den sichtbaren Ausschnitt. Bei den Preisen steht das 44 × 44 große X auf 390 px mittig **unter** dem Titel bei x = 173, y = 158. Im [Zahlungsdialog 2/3](ui-audit/verwaltung/dialogkopf.webp) steht es rechts oben bei x = 321, y = 85. Das X bleibt in beiden Fällen bedienbar. Beim [Umbenennen 3/3](ui-audit/verwaltung/dialogkopf.webp) endet das 304 × 44 große Feld bei y = 420, wo „Abbrechen“ unmittelbar beginnt. Im restlichen Formular beträgt der Abstand der Aktionen etwa 9 px.

**Ansatz.** Die gesamte Labelzeile als Touch-Ziel erhalten und die native Box auf rund 16–18 px begrenzen. Dem Dialogtitel eine flexible Spalte, dem X eine feste Spalte und Formularaktionen mindestens den bestehenden kleinen Abstand zum letzten Feld geben.

### A11 · Geringfügig · Seitentitel und Sprache im technischen Bereich

**Soll.** CampTower und der aktuelle Aufgabenname helfen beim Wechsel zwischen Tabs. Der technische Admin hat keine eigene Stitch-Ausarbeitung. Als Orientierung dienen die Verwaltung und `node_2258941356605568230`.

**Ist.** „Übersicht · … · CampTower“ und „Anmelden | CampTower“ wechseln mit „Fliegerlager-Abrechnung“ bei Personen, Essen, Preisen und Finanzen oder „Profileinstellungen | Fliegerlager“. Im [technischen Login 1/2](ui-audit/verwaltung/technik-anmeldung.webp) steht „Fliegerlager-Administration“. Bei der [technischen Löschprüfung 2/2](ui-audit/verwaltung/technik-anmeldung.webp) ist die Frage englisch, die Zusammenfassung deutsch. Der Gruppenfilter wechselt ebenfalls zwischen Sprachen. Die eigentliche Verwaltung verwendet das CampTower-Signet.

**Ansatz.** In [base.html](../../src/templates/base.html#L7) und [admin/base_site.html](../../src/templates/admin/base_site.html#L4) die Produktbezeichnung zentral halten. Aufgabenname ergänzen und die verfügbaren deutschen Django-Übersetzungen prüfen. Die technische Werkzeugoberfläche darf dichter bleiben.

### A12 · Relevant · Lagerende vor dem Beginn wird als Erfolg bestätigt

**Soll.** `node_15104336996565092472` zeigt für das Formular „Lagerdaten & Einstellungen“ eine Fehlerübersicht und den Feldhinweis „Enddatum muss nach dem Startdatum liegen.“ Die rote Feldmeldung bei der Abreise in A9 zeigt ein passendes bestehendes Muster.

**Ist.** In einer isolierten Datenbankkopie stand der Beginn auf 24.12.2026. Über das reguläre Formular wurde das Ende auf 23.12.2026 gesetzt. Nach „Änderungen speichern“ erschien die grüne Meldung [Lager wurde gespeichert 1/2](ui-audit/verwaltung/lagerdaten-zeitraum.webp). Auf der Übersicht stand „24.12.2026 – 23.12.2026“. Das [erneut geladene Formular 2/2](ui-audit/verwaltung/lagerdaten-zeitraum.webp) bestätigte beide Werte. Der fehlende Fehlerhinweis ist durch die gespeicherte Eingabe reproduzierbar.

**Ansatz.** Die [gemeinsame Formularprüfung](../../src/billing/forms.py#L543) mit dem [Speicherpfad](../../src/billing/views.py#L1212) abgleichen. Wenn beide Daten angegeben sind, eine umgekehrte Reihenfolge vor dem Speichern am Enddatum erklären. Vormals gespeicherte Daten intakt lassen, Korrektur im Formular ermöglichen. Ob ein eintägiges Lager mit identischen Daten erlaubt ist, muss fachlich entschieden werden. Die Probe betraf nur eine eindeutig umgekehrte Reihenfolge.

### Akzeptabel und beibehalten

- [Laufende Übersicht](ui-audit/verwaltung/uebersicht.webp) (`node_14069420889207144739`) setzt bei 1440 px die Inhaltskante auf **248 + 32 = 280 px**. Kopf, Titel und Diagramme fluchten. Die beiden Diagrammspalten sind je 556 px breit mit 16 px Abstand im 1128-px-Bereich. Dies entspricht dem jüngeren Screen mit `gap-gutter-md`. Die Differenz zur pauschalen 24-px-Rastervorgabe ist hier sinnvoll. Die Werte der Karten und die Anzahl offener Aufgaben variieren mit Lagerphase und Rolle.
- [Anmeldung](ui-audit/verwaltung/anmeldung.webp) (`node_3765208795769440323`) misst 448 px mit 32 px Innenabstand und 24 px Zwischenraum. Die [Profileinstellungen](ui-audit/verwaltung/profil.webp) sind am Desktop auf 920 px begrenzt, die Passkey-Verwaltung auf 440 px. Beide sind innerhalb des Arbeitsbereichs zentriert. Die Formbreite passt zum Inhalt. 24 px Innenabstand am Desktop und 16–18 px auf kleinen Karten sind schlüssig.
- In der Verwaltung misst die große Überschrift 36/42 px, mobil 28/33 px in Archivo 700. Tabellenzellen verwenden meist Lato 14,4 px. Die neueren Screens rechtfertigen die gewählte Schriftfamilie. Die zusätzliche Personenüberschrift, Kontokennzahlen und getrennte Schaltflächen für Buchen und Bezahlen helfen bei der Zuordnung. Für die [Stammdaten](stitch-review/inline-stammdaten/node_3602289698437182972.png) sind Reihenfolge, Icons und Feldgruppen wichtiger als die durch Kontext und Navbar bedingte Höhe.
- Auf dem Dashboard erreicht die Phasenmarke in Hell 5,40 ∶ 1, ein heller Navigationslink in Dunkel 6,97 ∶ 1. Kein Anlass, wegen A8 alle Farben auszutauschen. Die [Offline-Karte](ui-audit/verwaltung/swlogin.webp) erschien mit registriertem Service Worker nach tatsächlicher Netzunterbrechung in allen drei URL-Bereichen. „Erneut versuchen“ erreichte nach Wiederverbindung jedes Mal den Zugang.

## Prüfmatrix Verwaltung

**✓** wurde im Browser geprüft. **×** bezeichnet die geprüfte Fehlerantwort mit blockierter Zielansicht. Ein Eintrag ohne Befundverweis bedeutet **akzeptabel** im geprüften Zustand. A, C und K mit Zahl verweisen auf die gruppierten Befunde. Die Spalte „Stitch“ nennt das Sollmuster. **≈** steht für eine Übertragung ohne gesicherte eigene Vorlage. Die Beobachtung nennt das Ist oder den Unterschied. Bei einem Sammelbild steht hinter dem Linktext die Position, etwa 2/4 für die zweite Aufnahme von vier. Die Nummer ist am Bildrand wiederholt. Die Aufnahmen stehen im Originalmaßstab. Mehrere Messungen derselben Komponente teilen sich einen repräsentativen Bildbeleg, auch bei anderer Rolle oder Breite.

**Rollen** · G = Gast, V = Leitung mit Superuser-Rechten, A = Admin ohne Superuser-Rechte, B = Bearbeiter, H = Essensrolle Hübers, F = extern verwaltetes Bearbeiterkonto, E = erstes Administratorkonto ohne weitere Lager. Zahlen in Pfaden sind lokale Test-IDs. `{token}` steht für ein nicht veröffentlichtes Testgeheimnis. Ein Pfeil verbindet den Einstieg mit einem abweichenden Rückgabeziel. Die Testlager 1, 2, 3, 4, 6 und 7 repräsentieren Betrieb, Vorlager, Nachlager, Unterlagen, Wartung und leeres Lager. Bei isolierten Testdatenbanken gelten die IDs nur lokal.

**Browsergrößen der Verwaltung** · D = 1440 × 960, L = 1280 × 900, T = 820 × 1024, M = 390 × 844, S = 320 × 640, Q = 844 × 390. Großbuchstaben bedeuten hell, Kleinbuchstaben dunkel. `m+` bezeichnet Dunkel mit erhöhtem Kontrast. Bei Systemseiten ohne Theme ist die angeforderte Browsereinstellung gemeint. Zwischenbreiten sind bei den jeweiligen Befunden angegeben. Kiosk und Unterlagen haben eigene Legenden.

### Zugang und System

| Status · Rolle | Route | Größe · Theme | Stitch | Zustand und Soll/Ist |
|---|---|---|---|---|
| ✓ G | `/login/` | D m | `node_3765208795769440323` `node_17345869126195791447` | **Anmeldung mit Passkey** · 448-px-Karte zentriert, Passkey unter Kennwort. Darstellung A1. [Bild](ui-audit/verwaltung/anmeldung.webp) |
| ✓ G | `/account/recovery/` | M t | `node_3219852796602718` `node_8240890968812040924` | **Wiederherstellung** · Einzelnes Kontaktfeld bleibt kompakt. Darstellung A1. [Bild 1/4](ui-audit/verwaltung/wiederherstellung.webp) |
| ✓ G | `/account/recovery/sent/` | m | ≈`node_8240890968812040924` | **Versandhinweis** · Gleiches Kartenmuster mit neutraler Versandbestätigung. [Bild 2/4](ui-audit/verwaltung/wiederherstellung.webp) |
| ✓ G | `/account/recovery/confirm/{token}/` | D M | `node_10525131775212483781` | **Neues Passwort, gültiger Link** · Zwei Kennwortfelder und gemeinsamer Abschluss auf der Karte. [Bild 3/4](ui-audit/verwaltung/wiederherstellung.webp) |
| ✓ G | `/account/recovery/confirm/invalid/` | m | `node_11544925019204835507` | **Ungültiger Link** · 400 im Formularrahmen, erneuter Einstieg sichtbar. [Bild 4/4](ui-audit/verwaltung/wiederherstellung.webp) |
| ✓ G | `/account/email/confirm/{token}/` | D M | `node_1547497915356981645` `node_824039094046222728` | **Anmeldeadresse, gültiger Link** · Vorherige und neue Adresse von der Bestätigung getrennt. [Bild 1/4](ui-audit/verwaltung/adresse.webp) |
| ✓ G | `/account/email/confirm/invalid/` | m | `node_824039094046222728` | **Abgelaufener Link** · Ungültigkeitsmeldung statt Bestätigungsaktion, 400. [Bild 2/4](ui-audit/verwaltung/adresse.webp) |
| ✓ G | `/offline/` | D m | `node_15405931217189857364` `node_875968379310870993` | **Offline-Karte** · Zentrierter Rückweg. Mit aktivem Worker in allen drei Bereichen bestätigt. [Bild 1/4](ui-audit/verwaltung/fehlerseiten.webp) |
| ✓ G | `/fehlende-seite/` | d M | `node_5511873839553338856` `node_15054556745242121052` | **Fehler 404** · 404 mit Rückweg. Untermenü A1. [Bild 2/4](ui-audit/verwaltung/fehlerseiten.webp) |
| ✓ V | `/fehlende-seite/` | M | `node_15054556745242121052` | **Fehler mit Verwaltungskontext** · Verwaltungsbezug im Rückweg bleibt erhalten. [Bild 3/4](ui-audit/verwaltung/fehlerseiten.webp) |
| ✓ G | `/legal/impressum/` | M | `node_7366926205350320806` | **Ohne Zugang** · Sachgerechte Zugangssperre mit Rahmen, Darstellung A1. [Bild 4/4](ui-audit/verwaltung/fehlerseiten.webp) |
| ✓ V | `/legal/impressum/` | D m | `node_15784273747158570448` `node_10506699668254213751` | **Veröffentlicht** · Lesespalte und Produktkopf bleiben getrennt. [Bild 1/4](ui-audit/verwaltung/hilfe.webp) |
| ✓ V | `/legal/datenschutz/` | M | `node_2396101517820079658` | **Unveröffentlicht** · Fehlender Inhalt wird als Zustand ausgewiesen. [Bild 2/4](ui-audit/verwaltung/hilfe.webp) |
| ✓ G | `/help/` | D M | ≈`node_10975514254928693994` ≈`node_11729589853751715883` | **Hilfe vor der Freischaltung** · Ohne Lagerzugang Weiterleitung zu `/kiosk/access/?next=…`. Anleitung im Kioskteil. [Bild 3/4](ui-audit/verwaltung/hilfe.webp) |
| ✓ V | `/help/admin/` | T m | `node_4602729449026536081` `node_16179250571276796853` | **Verwaltungshandbuch** · Längere Textabschnitte fließen einspaltig, letzter Abschnitt erreichbar. [Bild 4/4](ui-audit/verwaltung/hilfe.webp) |
| ✓ G | `/setup/` | D M | `node_10078568656566937240` `node_18432077003518549496` | **Ersteinrichtung** · Einrichtung mit Administrator, E-Mail, Einrichtungscode und Kennwort. [Bild 1/2](ui-audit/verwaltung/einrichtung.webp) |

### Konten und Betrieb

| Status · Rolle | Route | Größe · Theme | Stitch | Zustand und Soll/Ist |
|---|---|---|---|---|
| ✓ V | `/account/profile/` | D m | `node_4846488398603398112` `node_14145155397442101566` | **Eigenes Profil mit offener Änderung** · Formular zentriert, ausstehende Bestätigung mit separatem Abbruch. A11. [Bild](ui-audit/verwaltung/profil.webp) |
| ✓ B | `/account/profile/` | M T | `node_14480041288672197821` `node_15435849071504712742` | **Eigenes Konto** · Eigene Felder ohne Betreiberfunktionen. [Bild 1/4](ui-audit/verwaltung/konto.webp) |
| ✓ V | `/account/email/` | D M | `node_6534916987439890189` `node_14824755172885688693` | **Erneute Authentifizierung** · Ausstehende Änderung, Kennwort und zweite Bestätigung getrennt. [Bild 3/4](ui-audit/verwaltung/adresse.webp) |
| ✓ V | `/passkeys/` | D m | `node_5407067575740588854` `node_1702507496493637945` | **Registrierter Schlüssel** · Enges Formular und Schlüsselzeile. Entfernen mit Rückfrage. [Bild 3/4](ui-audit/verwaltung/konto.webp) |
| ✓ B | `/passkeys/` | M | ≈`node_5407067575740588854` | **Keine Schlüssel** · Leerhinweis unter Erfassungsformular. [Bild 4/4](ui-audit/verwaltung/konto.webp) |
| ✓ V | `/notifications/` | D m | `node_8705830977834640800` `node_15036488638804179631` | **Registriertes Testgerät** · Gerätezeile trotz fehlender Aktivierungsmöglichkeit sichtbar. [Bild 1/5](ui-audit/verwaltung/geraete.webp) |
| ✓ B | `/notifications/` | T | ≈`node_8705830977834640800` | **Kein Gerät** · Keine registrierten Geräte, Hinweis zur Konfiguration. [Bild 1/3](ui-audit/verwaltung/geraete-tablet.webp) |
| ✓ V | `/users/` | D m T | `node_18128573611485072060` `node_17206906986441355206` | **Nutzerliste** · Suche, Rolle und Status, bei Sperre zusätzliche Zeilenaktion. Mobil A3. [Bild 1/3](ui-audit/verwaltung/verwaltung.webp) |
| ✓ V | `/users/new/` | M | ≈`node_18128573611485072060` ≈`node_6517782070082115548` | **Konto anlegen** · Konto, Kennwort und Rollenauswahl in einer Spalte. [Bild 1/4](ui-audit/verwaltung/konten.webp) |
| ✓ V | `/users/2/edit/` | D t | ≈`node_18128573611485072060` | **Konto bearbeiten** · Bestehende Daten mit separater Kennwortaktion. [Bild 1/3](ui-audit/verwaltung/person-tablet.webp) |
| ✓ V | `/users/2/password/` | M | ≈`node_10525131775212483781` | **Administratives Kennwort** · Wiederholung und Speichern, passender Abstand der Felder. [Bild 2/4](ui-audit/verwaltung/konten.webp) |
| ✓ V | `/settings/email/` | D m | `node_12691118945870223961` `node_15955098822240217958` | **SMTP konfiguriert** · Konfiguration und Test nebeneinander, mobil gestapelt. Breites Protokoll separat scrollbar. [Bild 2/3](ui-audit/verwaltung/verwaltung.webp) |
| ✓ V | `/settings/legal/` | D M | `node_10690963300505564476` `node_6461123433626281769` | **Vorschau und Editor** · Beispiel und Vorschau jedes Texts getrennt. Fehler C1. [Bild 4/4](ui-audit/verwaltung/konten.webp) |
| ✓ V | `/settings/operator/` | D m T | `node_13404281371178053478` `node_12929508610159472938` | **Betreiberübersicht** · Thematische Gruppen und Status am jeweiligen Schalter. [Bild 3/3](ui-audit/verwaltung/verwaltung.webp) |
| ✓ V | `/settings/limits/` | D M | `node_16384219519317620771` `node_12575093202591797077` | **Speicher und Kiosk** · Größenangaben mit Einheit, Hilfe bei den Grenzwerten. [Bild 1/4](ui-audit/verwaltung/system.webp) |
| ✓ V | `/settings/preorders/` | d M | ≈`node_11850300215730521480` | **Altes Lesezeichen** · Historisches Lesezeichen leitet zu `/camps/`. Bearbeitung am einzelnen Lager. [Bild 4/4](ui-audit/verwaltung/system.webp) |
| ✓ V | `/deployment/update/` | D M | `node_18333810108642302716` `node_9454322252861276496` | **Version und Sicherung** · Stand und Verfügbarkeit getrennt. Agentfehler als Status geprüft. [Bild 2/4](ui-audit/verwaltung/system.webp) |
| ✓ V | `/deployment/update/advanced/` | D m | ≈`node_738372006586090357` ≈`node_11315121134778132069` | **Erweiterte Optionen, HTTP** · Ohne sichere Eingangsinformation 403 als einfacher Text. Siehe C3 und Ersatzlauf über lokalen Testadapter. [Bild 2/2](ui-audit/verwaltung/zugriff.webp) |
| ✓ B | `/users/` | M | ≈`node_3765208795769440323` | **Fehlende Berechtigung** · Rücksprung zur Anmeldung, keine Nutzerliste für die Rolle. [Bild 3/4](ui-audit/verwaltung/system.webp) |

### Lager und Personen

| Status · Rolle | Route | Größe · Theme | Stitch | Zustand und Soll/Ist |
|---|---|---|---|---|
| ✓ V | `/camps/` | D m T | `node_18099243520767366769` `node_16983083423461306093` | **Lagerliste** · Filter, Status und Karten, im mobilen Raster 16 px. [Bild 1/4](ui-audit/verwaltung/lager.webp) |
| ✓ H | `/camps/` | M | ≈`node_11850300215730521480` | **Essensrolle** · Lagerwahl mit rollenabhängigem Einstieg zum Essen. [Bild 2/4](ui-audit/verwaltung/lager.webp) |
| ✓ V | `/camps/new/` | D m T | `node_9674236620082260890` ≈`node_6517782070082115548` | **Anlage und Schalter** · Einheitliche Schalter statt zweiter Schalterlogik, Abschluss unter den Gruppen. [Bild 1/2](ui-audit/verwaltung/phasen.webp) |
| ✓ V | `/camps/1/` | D m T | `node_14069420889207144739` `node_6475822740903585688` | **Betrieb** · Vier Kennzahlen, Diagramme und nächste Aufgaben. A2. [Bild](ui-audit/verwaltung/uebersicht.webp) |
| ✓ V | `/camps/2/` | D M | `node_17227346987135727242` `node_8270454498468971089` | **Vorlager** · Anmeldungen, Vorauszahlungen und Vorbestellungen vor Betriebskennzahlen. [Bild 3/4](ui-audit/verwaltung/lager.webp) |
| ✓ V | `/camps/3/` | d M | `node_13294155050480469110` `node_2383835262703444294` | **Nachlager** · Finanzstatus und Läufe im Vordergrund. Rollenabhängige Folgeschritte. [Bild 2/2](ui-audit/verwaltung/phasen.webp) |
| ✓ V | `/camps/7/` | M | ≈`node_6475822740903585688` | **Lager ohne Belegung** · Leere Datenbereiche, keine künstlichen Personenzeilen. [Bild 4/4](ui-audit/verwaltung/lager.webp) |
| ✓ B | `/camps/1/` | T M | ≈`node_14069420889207144739` ≈`node_6475822740903585688` | **Bearbeiter** · Eingeschränkte Navigation und Aufgaben mit gleicher Hierarchie. [Bild 1/3](ui-audit/verwaltung/rollen-tablet.webp) |
| ✓ A | `/camps/1/` | D | ≈`node_14069420889207144739` | **Admin ohne Superuser-Rechte** · Rolle Admin ohne Betreiberrechte, Verwaltungskopf bleibt konsistent. [Bild](ui-audit/verwaltung/uebersicht.webp) |
| ✓ V | `/camps/1/edit/` | D M t | `node_17130183001438189400` `node_8313197843602980617` | **Lagerdaten und Schalter** · Angaben und Statusschalter, getrennte Speichervorgänge. A6 und A12. [Bild 1/3](ui-audit/verwaltung/raster.webp) |
| ✓ V | `/camps/1/features/` | D m | `node_965090830148441409` `node_16963321298152670709` | **Nutzerfunktionen** · Vier fachliche Gruppen und sofortige Statusanzeige. A6. [Bild 1/4](ui-audit/verwaltung/lagereinstellungen.webp) |
| ✓ V | `/camps/1/preorders/` | D M | `node_446608673468846472` | **Lagerbezogene Vorbestellung** · Datumsbezug vor zwei Schaltern. Der Zeitraum selbst wird in den Lagerdaten gepflegt. [Bild 2/4](ui-audit/verwaltung/lagereinstellungen.webp) |
| ✓ V | `/camps/1/kiosk-access/` | D M | ≈`node_9816859159196263647` ≈`node_8923366512429305863` | **Zugang konfiguriert** · Zugang, Widerruf und Wartung getrennt, kein Bestandswert im Klartext. [Bild 1/2](ui-audit/verwaltung/zugang.webp) |
| ✓ V | `/camps/7/kiosk-access/` | m | ≈`node_9816859159196263647` | **Kein Lagerzugang eingerichtet** · Ersteinrichtung ohne Widerruf, zusätzlich Wartung. [Bild 3/4](ui-audit/verwaltung/lagereinstellungen.webp) |
| ✓ V | `/camps/6/kiosk-access/` | T | ≈`node_9816859159196263647` | **Wartung** · Aktiver Wartungshinweis kann aktualisiert werden. [Bild 2/3](ui-audit/verwaltung/rollen-tablet.webp) |
| ✓ V | `/camps/1/?bereich=teilnehmende` | D m T | `node_16361899190574285263` `node_13144562583527113944` | **Teilnehmende aktiv** · Desktopzeilen werden Karten, Status und Aufenthaltsangaben erkennbar. [Bild 1/4](ui-audit/verwaltung/verzeichnis.webp) |
| ✓ B | `/camps/1/?bereich=teilnehmende` | M | ≈`node_4899659998631502666` | **Eingeschränkte Spalten** · Weniger Verwaltungsfelder, Namenslink bleibt erreichbar. [Bild 2/4](ui-audit/verwaltung/verzeichnis.webp) |
| ✓ V | `/camps/1/?bereich=teilnehmende&status=storniert` | T | ≈`node_16361899190574285263` | **Stornierungen** · Aktivierter Statusfilter, Leerzustand bzw. Treffer im Listenrahmen. [Bild 3/3](ui-audit/verwaltung/rollen-tablet.webp) |
| ✓ V | `/camps/1/?bereich=teilnehmende&status=offen` | M | ≈`node_4899659998631502666` | **Offene Beträge** · Statusfilter und angepasste Trefferliste. [Bild 3/4](ui-audit/verwaltung/verzeichnis.webp) |
| ✓ V | `/camps/1/?bereich=teilnehmende&status=archiv` | D | ≈`node_16361899190574285263` | **Archiv** · Archivfilter mit Leerzustand. Für Einträge A8. [Bild 2/2](ui-audit/verwaltung/zugang.webp) |
| ✓ V | `/camps/1/registrations/` | D M | `node_2846327692212087558` `node_245073765750714470` | **Offene Anfragen** · Prüfung pro Zeile. Anordnung des Zählers A6. [Bild 2/3](ui-audit/verwaltung/raster.webp) |
| ✓ V | `/camps/7/registrations/` | m | ≈`node_245073765750714470` | **Keine Anfragen** · Leermeldung im gleichen Listenrahmen. [Bild 4/4](ui-audit/verwaltung/verzeichnis.webp) |
| ✓ V | `/participants/1/` | D m T | `node_1255013651202069044` ≈`node_7326177765683021776` | **Übersicht mit Familie** · Drei Kennzahlen und Verweise auf Unterbereiche. A1, A2, A6. [Bild 1/5](ui-audit/verwaltung/person.webp) |
| ✓ B | `/participants/1/` | M | ≈`node_1255013651202069044` | **Bearbeiter** · Reduzierte Aktionen, gleiches Übersichtsmuster. [Bild 2/5](ui-audit/verwaltung/person.webp) |
| ✓ V | `/participants/1/?section=profile` | D M | `node_12010117055182903422` `node_12123744653334236292` | **Stammdaten** · Kontakt, Person und Aufenthalt mit eigenem Bearbeitungsweg. [Bild 3/5](ui-audit/verwaltung/person.webp) |
| ✓ V | `/participants/1/?section=profile&edit=1` | D t M | `node_3690625063198790083` `node_3602289698437182972` | **Direkte Bearbeitung** · Drei Gruppen mit Abbruch und Speichern, Fehler direkt beim Feld. [Bild 4/5](ui-audit/verwaltung/person.webp) |
| ✓ V | `/participants/1/?section=attendance` | M | `node_15949712281598940130` | **Aufenthalt** · Kalenderkarten pro Person mit Legende und Kommentar. [Bild 5/5](ui-audit/verwaltung/person.webp) |
| ✓ V | `/participants/1/?section=bookings` | D m | ≈`node_2976091998046864059` ≈`node_13260825466141275823` | **Einzelbuchungen** · Einträge und Mehrfachauswahl. Löschen unter dem Zeiger A8. [Bild 1/5](ui-audit/verwaltung/buchungen.webp) |
| ✓ V | `/participants/1/?section=payments` | M T | ≈`node_14915605020221833707` ≈`node_2976091998046864059` | **Zahlungen** · Zahlungen und Löschaktion, Hover A8. [Bild 2/5](ui-audit/verwaltung/buchungen.webp) |
| ✓ V | `/participants/1/?section=payment-log` | d | ≈`node_13260825466141275823` | **Zahlungshistorie vor Fehlerfall** · Zunächst erreichbar. Beleg des gleichen leeren Zustands bei Person 2. Vergleich mit befülltem Protokoll A7, A8. [Bild](ui-audit/verwaltung/verlauf.webp) |
| ✓ V | `/participants/1/?section=automatic` | M | ≈`node_1255013651202069044` | **Automatische Positionen** · Automatische Zeilen mit eigener Tabelle. Zeilenbezug A3. [Bild 3/5](ui-audit/verwaltung/buchungen.webp) |
| ✓ V | `/participants/1/?section=payouts` | T | ≈`node_1255013651202069044` | **Auszahlungen** · Guthabenformular und Verlauf getrennt. [Bild 2/3](ui-audit/verwaltung/person-tablet.webp) |
| ✓ V | `/participants/1/?section=family` | D M | ≈`node_1255013651202069044` | **Familienmitglieder** · Familienmitglieder und Bearbeitungslinks einzeln erkennbar. [Bild 1/4](ui-audit/verwaltung/familie.webp) |
| ✓ V | `/participants/1/?section=snapshots` | M | ≈`node_14146406745288046720` | **Archivstände** · Abrechnungsstände mit eigener Vorschau. Tabelle lokal scrollbar. [Bild 4/5](ui-audit/verwaltung/buchungen.webp) |
| ✓ V | `/participants/1/?section=audit` | d M | ≈`node_13260825466141275823` | **Buchungshistorie** · Historie mit Sammelauswahl und Rückfragen. A7, A8. [Bild 5/5](ui-audit/verwaltung/buchungen.webp) |
| ✓ V | `/camps/1/participants/new/` | D M | ≈`node_12010117055182903422` ≈`node_12123744653334236292` | **Neue Person** · Langes Formular mit erreichbarem Abschluss. [Bild 2/4](ui-audit/verwaltung/familie.webp) |
| ✓ V | `/participants/1/edit/` | M | ≈`node_3602289698437182972` | **Bearbeitungseinstieg** · Vollständiges Formular als zweiter Einstieg neben direkter Bearbeitung. Große Boxen A10. [Bild 3/4](ui-audit/verwaltung/familie.webp) |
| ✓ V | `/participants/1/family/1/edit/` | D m | ≈`node_12010117055182903422` ≈`node_12123744653334236292` | **Familienformular** · Statusänderung führt zur Rückfrage A4. [Bild 4/4](ui-audit/verwaltung/familie.webp) |
| ✓ V | `/participants/1/charges/new/` | M | ≈`node_14915605020221833707` ≈`node_2976091998046864059` | **Buchungsseite** · Formular auch als Seite nutzbar. [Bild 1/4](ui-audit/verwaltung/buchung-formulare.webp) |
| ✓ V | `/charges/1/edit/` | T | ≈`node_14915605020221833707` ≈`node_2976091998046864059` | **Buchung bearbeiten** · Bestehender Eintrag, geänderte Felder vor der Aktion. [Bild 3/3](ui-audit/verwaltung/person-tablet.webp) |
| ✓ V | `/participants/1/payments/new/` | D | `node_14915605020221833707` `node_2976091998046864059` | **Zahlung als Seite** · Eigenständige Zahlungsmaske mit Personenbezug. [Bild](ui-audit/verwaltung/zahlung.webp) |
| ✓ V | `/participants/1/?section=payouts` → POST `/participants/1/credit-payout/?section=payouts` | M | ≈`node_14915605020221833707` | **Auszahlung mit zu hohem Betrag** · POST aus Auszahlungen, unzulässiger Betrag zeigt Formularfehler. [Bild 2/4](ui-audit/verwaltung/buchung-formulare.webp) |
| ✓ V | `/participants/1/pin/set/` | m | ≈`node_9816859159196263647` | **Persönliche PIN** · Maskierte Eingabe und Wiederholung mit Personenbezug. [Bild 3/4](ui-audit/verwaltung/buchung-formulare.webp) |
| ✓ V | `/camps/1/import/` | D M | `node_16979918387318908708` | **Teilnehmerimport** · Dateiauswahl vor Übernahme, Vorschau separat geprüft. [Bild 4/4](ui-audit/verwaltung/buchung-formulare.webp) |

### Planung und Kommunikation

| Status · Rolle | Route | Größe · Theme | Stitch | Zustand und Soll/Ist |
|---|---|---|---|---|
| ✓ V | `/camps/1/attendance/` | D m T | `node_12897436894828609998` `node_6392835323097415294` | **Anwesenheitsmatrix** · Fixierte erste Spalte, getrennte Summen und Kommentare. Positivbeispiel A3. [Bild 1/5](ui-audit/verwaltung/planung.webp) |
| ✓ V | `/camps/1/meals/` | D M t | `node_4119674138745659014` `node_4899659998631502546` `node_11676650742268165903` | **Verpflegung** · Tagessteuerung vor Einzelübersichten, eigene Scrollbereiche. A3, A8. [Bild 2/5](ui-audit/verwaltung/planung.webp) |
| ✓ H | `/camps/1/meals/` | M T | ≈`node_4119674138745659014` ≈`node_4899659998631502546` | **Essensrolle** · Eingeschränkter Zugriff bei gleichen Daten. Datumsaktionen A8. [Bild 3/3](ui-audit/verwaltung/lager-tablet.webp) |
| ✓ H | `/camps/1/meals/cutoff/` | M | ≈`node_4119674138745659014` | **Essenseinstellungen** · Kompakte Zeitangaben, im Vergleich große Auswahlfelder A10. [Bild 3/4](ui-audit/verwaltung/auswahl.webp) |
| ✓ V | `/camps/1/shifts/` | D m T | `node_5766521492612289029` `node_17435815340077472785` | **Dienstplan** · Filter und Sammellöschung. Spalten A3, Größen A10. [Bild 3/5](ui-audit/verwaltung/planung.webp) |
| ✓ V | `/camps/1/shifts/new/` | M | ≈`node_13041789234481847120` | **Dienst anlegen** · Formular für neuen Zeitraum und Besetzung. [Bild 1/4](ui-audit/verwaltung/dienst.webp) |
| ✓ V | `/shifts/4/edit/` | D M | `node_13041789234481847120` | **Dienst bearbeiten** · Zuerst Dienst, dann Zuordnungen. Aus- und Eintragen bleiben erreichbar. [Bild 2/4](ui-audit/verwaltung/dienst.webp) |
| ✓ V | `/camps/1/shift-templates/` | D m | `node_16433149607708586569` `node_7481618148622552102` | **Schichtvorlagen** · Generierung und Anlage getrennt. Dialog A5 und Fehler A9. [Bild 4/5](ui-audit/verwaltung/planung.webp) |
| ✓ V | `/camps/1/shifts/report/` | D T m | `node_2334160934080246284` `node_6513026725756644124` | **Soll und Ist** · Farblich abgesetzte Differenzen mit Zahlen und Status, horizontaler Restlauf. [Bild 5/5](ui-audit/verwaltung/planung.webp) |
| ✓ V | `/camps/1/emails/information/` | D m | `node_2714347168125697303` `node_5549346757203200714` | **Rundmail und Aushänge** · Aushänge, Empfänger und Vorschau nacheinander. Empfängerliste A10. [Bild 1/4](ui-audit/verwaltung/kommunikation.webp) |
| ✓ H | `/camps/1/emails/information/` | M | ≈`node_2714347168125697303` | **Essensbenachrichtigung** · Essensrolle mit eingeschränkten Optionen. A10. [Bild 2/4](ui-audit/verwaltung/kommunikation.webp) |
| ✓ V | `/camps/1/announcements/1/edit/` | M | `node_17492719594132958926` | **Aushang ändern** · Formular und Rückweg zur Kommunikation. A10. [Bild 3/4](ui-audit/verwaltung/kommunikation.webp) |
| ✓ V | `/emails/batches/1/` | D M | `node_7238793859353201492` | **Gemischter Versandstatus** · Versandstatus und Empfängerfilter. Letzte Spalten A3. [Bild 4/4](ui-audit/verwaltung/kommunikation.webp) |

### Finanzen und Exporte

| Status · Rolle | Route | Größe · Theme | Stitch | Zustand und Soll/Ist |
|---|---|---|---|---|
| ✓ V | `/camps/1/prices/` | D M t | `node_13046573533898840049` ≈`node_13485362969482632835` | **Preisregeln** · Preisarten getrennt. Eigene Scrollbereiche, keine überbreite Seite. A3, A6. [Bild 1/5](ui-audit/verwaltung/preise.webp) |
| ✓ V | `/camps/1/prices/new/` | M | ≈`node_13046573533898840049` | **Anlage als Seite** · Formular als Seite. Sichtbare Radiogröße A10. [Bild 2/5](ui-audit/verwaltung/preise.webp) |
| ✓ V | `/prices/1/edit/` | D | ≈`node_13046573533898840049` | **Preis ändern** · Bestehende Daten, eigenständige Bearbeitung. [Bild 1/3](ui-audit/verwaltung/finanzseiten.webp) |
| ✓ V | `/camps/1/expenses/` | D m T | `node_16015001689181556272` `node_8674490378708993052` | **Auslagen nach Status** · Karten für Anträge und genehmigte Auslagen. Genehmigen und Ablehnen verschieden gewichtet. [Bild 3/5](ui-audit/verwaltung/preise.webp) |
| ✓ V | `/camps/1/expenses/new/` | M | ≈`node_4121589493872088053` | **Erfassung als Seite** · Erfassung mit Belegfeld auch ohne Dialog. [Bild 4/5](ui-audit/verwaltung/preise.webp) |
| ✓ V | `/expenses/2/approve/` | D M | `node_10569134544661628528` | **Prüfung und Umlage** · Beleg und Verteilung in eigenen Abschnitten. [Bild 5/5](ui-audit/verwaltung/preise.webp) |
| ✓ V | `/camps/1/finance-details/` | D m T | `node_15967092655789628668` `node_13598438499723501426` `node_5904359015788540681` `node_11698028566270553134` | **Abrechnung und Kostenstellen** · Abrechnung, Tarif- und Kostenstellengruppen. A3 bei horizontalem Vergleich. [Bild 2/3](ui-audit/verwaltung/finanzseiten.webp) |
| ✓ V | `/camps/1/participant-settlements/` | D M | `node_15944085785313958254` ≈`node_13102485276743263899` | **Teilnehmerabrechnungen** · Scrollhinweis vorhanden. Beim rechten Ende fehlt die Identität A3. [Bild 1/4](ui-audit/verwaltung/auswertung.webp) |
| ✓ V | `/settlements/runs/1/` | D m | `node_14146406745288046720` `node_14744436794333581649` | **Gespeicherter Lauf** · Gespeicherte Einzelstände mit Downloadaktionen. A3. [Bild 2/4](ui-audit/verwaltung/auswertung.webp) |
| ✓ V | `/settlements/runs/1/email/` | M | ≈`node_13102485276743263899` | **Rechnungsversand** · Inhaltsfelder vor Rechnungsauswahl. Versand erst nach Vorschau. [Bild 3/4](ui-audit/verwaltung/auswertung.webp) |
| ✓ V | `/camps/1/downloads/` | D m | ≈`node_2258941356605568230` ≈`node_7644217041665680256` | **Downloadübersicht** · Getrennte Gruppen nach Abrechnung und Lagerdaten, eindeutige Formate. [Bild 3/3](ui-audit/verwaltung/finanzseiten.webp) |
| ✓ V | `/camps/1/auswertung/` | D T m | `node_3003394547426649178` `node_7686822865656080325` | **Positionsbericht** · Mehrere unabhängige Auswertungen. Horizontaler Zeilenbezug A3. [Bild 4/4](ui-audit/verwaltung/auswertung.webp) |
| ✓ V | `/camps/1/export/finance/` | D M | `node_9511865806935242112` `node_547447747152904953` | **Finanzdaten** · Zeitraum und Ausgabeformat getrennt, Fehlerprobe unten. [Bild 1/5](ui-audit/verwaltung/export.webp) |
| ✓ V | `/camps/1/export/kjfp/` | D M t | `node_2540349706232290438` `node_13674150878564804684` | **Zuschuss und Vorprüfung** · Vorprüfung vor Personenlisten, lange Karten mit wiederholtem Namen und Bearbeitungslink. [Bild 2/5](ui-audit/verwaltung/export.webp) |

### Zugang, Konten und Rückmeldungen

| Status · Rolle | Route | Größe · Theme | Stitch | Geprüfter Zustand, Beobachtung und Beleg |
|---|---|---|---|---|
| ✓ G | `/login/` | M | ≈`node_3765208795769440323` | Falsches Kennwort. Rote Fehlermeldung im Kartenrahmen, ohne Layoutsprung. [Bild 1/5](ui-audit/verwaltung/konto-zugang.webp) |
| ✓ G | `/login/` | M | `node_3765208795769440323` | Passkeys deaktiviert. Kennwort bleibt zentral, kein leerer Aktionsplatz. [Bild 2/5](ui-audit/verwaltung/konto-zugang.webp) |
| ✓ G | `/login/` | D M | `node_11557352992657700682` | Lokale Testzugänge aufgeklappt. Werte im Beleg verdeckt. [Bild 1/2](ui-audit/verwaltung/leere-installation.webp) |
| ✓ G | `/login/` | m+ | ≈`node_17345869126195791447` | „Darstellung“ geöffnet und erhöhter Kontrast eingeschaltet. A1. [Bild 3/3](ui-audit/verwaltung/darstellung.webp) |
| ✓ G | `/account/recovery/` | M | `node_3219852796602718` | Leere Wiederherstellung. Nativer Hinweis, Fokus im Kontaktfeld. [Bild 3/5](ui-audit/verwaltung/konto-zugang.webp) |
| ✓ V | `/camps/1/` · `/passkeys/` (Dialog) | M | ≈`node_5407067575740588854` ≈`node_1255013651202069044` | Passkey im Profilmenü für das lokale Testkonto hinzugefügt. Nach Aktualisierung steht der Fokus wieder im Namensfeld. [Bild 1/3](ui-audit/verwaltung/passkey-virtuell.webp) |
| ✓ V | `/account/email/` | M | `node_14824755172885688693` | Erneute Bestätigung mit virtuellem Passkey erfolgreich. Hinweis unter dem Knopf, kein Versand ausgelöst. [Bild 2/3](ui-audit/verwaltung/passkey-virtuell.webp) |
| ✓ V | `/login/` → `/camps/` · `/passkeys/` | M | ≈`node_5407067575740588854` | Nach Anmeldung mit dem neuen Passkey und Bestätigung zeigt die Schlüsselliste das Datum der letzten Verwendung. [Bild 3/3](ui-audit/verwaltung/passkey-virtuell.webp) |
| ✓ G | `/login/` | M | ≈`node_3765208795769440323` | Lokal abgewiesener Abruf der Passkey-Optionen. Rückmeldung C1. [Bild 4/5](ui-audit/verwaltung/konto-zugang.webp) |
| ✓ B | `/passkeys/` | m | ≈`node_1702507496493637945` | Passkey hinzufügen, lokaler Fehler beim Optionsabruf. C1. [Bild 4/5](ui-audit/verwaltung/meldungen.webp) |
| ✓ V | `/account/email/` | M | ≈`node_14824755172885688693` | E-Mail per Passkey bestätigen. Lokaler Fehler erscheint im Hinweisrahmen. [Bild 5/5](ui-audit/verwaltung/konto-zugang.webp) |
| ✓ G | `/setup/` | m | ≈`node_18432077003518549496` | Fünf Pflichtfehler im dunklen Einrichtungsformular sichtbar. [Bild 2/2](ui-audit/verwaltung/einrichtung.webp) |
| ✓ G | `/setup/` | T | ≈`node_10078568656566937240` | Einrichtung deaktiviert, 403 ohne App-Rahmen. C3. [Bild 1/3](ui-audit/verwaltung/erstkonto.webp) |
| ✓ E | `/camps/` | D M | `node_2665274088549019266` | Erster Einstieg ohne Lager. Leerhinweis und Anlage verfügbar. [Bild 2/2](ui-audit/verwaltung/leere-installation.webp) |
| ✓ E | `/users/` | T | ≈`node_18128573611485072060` | Nur Erstkonto vorhanden. Nutzerliste bleibt bedienbar. [Bild 2/3](ui-audit/verwaltung/erstkonto.webp) |
| ✓ V | `/users/new/` | m | ≈`node_18128573611485072060` | Leeres neues Konto. Pflichtfehler stehen an den Feldern. [Bild 3/4](ui-audit/verwaltung/konten.webp) |
| ✓ V | `/users/` | M | ≈`node_18128573611485072060` | Gesperrtes Konto, zusätzliche Aktion für den Timeout. A3. [Bild 1/2](ui-audit/verwaltung/nutzerstatus.webp) |
| ✓ V | POST `/users/2/unlock/` → `/users/` | M | ≈`node_18128573611485072060` | Timeout zurückgesetzt, kompaktere Aktionsspalte mit gleichem Inhalt in den übrigen Zeilen. A3. [Bild 2/2](ui-audit/verwaltung/nutzerstatus.webp) |
| ✓ V | `/users/` | D | `node_18128573611485072060` | Inaktives Konto mit eigener Statusmarke. Der zeitweise gesperrte Zugang ist oben separat belegt. A3. [Bild 1/3](ui-audit/verwaltung/verwaltung.webp) |
| ✓ V | `/account/email/` | M | ≈`node_14824755172885688693` | Falsches aktuelles Kennwort. Fehlerblock vor den Feldern. [Bild 4/4](ui-audit/verwaltung/adresse.webp) |
| ✓ F | `/account/profile/` | M | `node_14145155397442101566` | Extern geführte Identität. Profil zeigt den abweichenden Bearbeitungsweg. [Bild 2/4](ui-audit/verwaltung/konto.webp) |
| ✓ F | `/account/email/` | M | ≈`node_14145155397442101566` | Direktaufruf mit externer Identität. 403, reine Textantwort. C3. [Bild 1/2](ui-audit/verwaltung/zugriff.webp) |
| ✓ E | `/account/email/` | M | ≈`node_14824755172885688693` | Ohne Versandkanal verweigert, 403. C3. [Bild 1/2](ui-audit/verwaltung/zugriff.webp) |
| ✓ V | POST `/account/email/cancel/` → `/account/email/` | m | ≈`node_14145155397442101566` | Abbruch der ausstehenden E-Mail-Änderung. Die Vormerkung verschwindet, Rückmeldung und Formular sind sichtbar. [Bild 2/2](ui-audit/verwaltung/sitzungswechsel.webp) |
| ✓ B | `/account/profile/` | M | `node_5292967109364534130` | Profiländerung mit verzögerter Antwort. Speichern gesperrt und „Speichert …“ sichtbar. [Bild 1/4](ui-audit/verwaltung/speicherzustand.webp) |
| ✓ B | `/account/profile/` | M | `node_342032671802267516` | Gespeichertes Testprofil. Grüne Rückmeldung, Formular erneut nutzbar. [Bild 2/4](ui-audit/verwaltung/speicherzustand.webp) |
| ✓ B | `/account/profile/` | M | `node_14206594893140161995` | Zu langer Vorname. 422 mit Fokus am fehlerhaften Feld. [Bild 3/4](ui-audit/verwaltung/speicherzustand.webp) |
| ✓ B | `/account/profile/` | M | `node_14242906621191303310` | Simulierter Transportfehler. Sichtbare Fehlermeldung, Eingabe erhalten. [Bild 4/4](ui-audit/verwaltung/speicherzustand.webp) |
| ✓ V | `/account/profile/` | T | ≈`node_15435849071504712742` | Push-Bereich aus dem Profil erreichbar, eigenständige Gruppe. [Bild 2/3](ui-audit/verwaltung/geraete-tablet.webp) |
| ✓ V | `/notifications/` | M | `node_8705830977834640800` | Eingerichteter lokaler Dienst und registriertes Gerät. Auswahlfelder A10. [Bild 2/5](ui-audit/verwaltung/geraete.webp) |
| ✓ B | `/notifications/` | M | ≈`node_8705830977834640800` | Berechtigung verweigert. „Im Browser blockiert“, Aktivieren gesperrt. [Bild 3/5](ui-audit/verwaltung/geraete.webp) |
| ✓ B | `/notifications/` | m | ≈`node_8705830977834640800` | iPhone-Kennung. „Installation erforderlich“, Aktivieren gesperrt. [Bild 4/5](ui-audit/verwaltung/geraete.webp) |
| ✓ B | `/notifications/` | M | ≈`node_8705830977834640800` | Simulierter installierter Modus. Gerätestatus und Browserblockade bleiben getrennt. [Bild 5/5](ui-audit/verwaltung/geraete.webp) |
| ✓ B | `/notifications/` | T | ≈`node_8705830977834640800` | Ohne Push-Unterstützung verschwindet das Aktivierungsformular. [Bild 3/3](ui-audit/verwaltung/geraete-tablet.webp) |
| ✓ V | `/notifications/` | M | ≈`node_8705830977834640800` | Leere Kategorieauswahl. 400 im offenen Dialog, C1. [Bild 3/5](ui-audit/verwaltung/meldungen.webp) |
| ✓ V | `/notifications/` | M | ≈`node_8705830977834640800` | Gerätename nur aus Leerzeichen. 400 am Eingabefeld, C1, A10. [Bild 2/5](ui-audit/verwaltung/meldungen.webp) |

### Navigation, Recht und System

| Status · Rolle | Route | Größe · Theme | Stitch | Geprüfter Zustand, Beobachtung und Beleg |
|---|---|---|---|---|
| ✓ V | `/participants/1/?section=profile` | D | ≈`node_1255013651202069044` | Aktionsmenü der Seitenleiste per Eingabetaste geöffnet, Tab erreicht den ersten Eintrag. [Bild 1/2](ui-audit/verwaltung/tastatur.webp) |
| ✓ V | `/camps/1/` | M | `node_7644217041665680256` | Alle fünf sichtbaren Aufgabengruppen durch Antippen geöffnet und bis ans Ende gescrollt. [Bild 1/3](ui-audit/verwaltung/mobilbedienung.webp) |
| ✓ V | `/camps/1/` | D m | `node_10252896011417066024` `node_5754137107950886506` | Profil per Eingabetaste geöffnet, Tab in die Liste. Escape landet auf dem Auslöser. [Bild 1/3](ui-audit/verwaltung/kopf.webp) |
| ✓ V | `/camps/1/` | D | ≈`node_10252896011417066024` | Globale Einstellungen im Kopf aufgeklappt. Gruppen und Schalter bleiben lesbar. [Bild 2/3](ui-audit/verwaltung/kopf.webp) |
| ✓ V | `/camps/1/` | M T | `node_7644217041665680256` | „Mehr“ mit Aufgaben geöffnet. Escape schließt, Fokus auf dem Auslöser. [Bild 1/3](ui-audit/verwaltung/mobilnavigation.webp) |
| ✓ V | `/camps/1/` | M | ≈`node_7644217041665680256` | Rechtliches im mobilen Menü aufgeklappt, Ziele einzeln anwählbar. [Bild 2/3](ui-audit/verwaltung/mobilnavigation.webp) |
| ✓ V | `/camps/4/` | L | `node_1770521657517191061` | Zähler und Untergruppen für das Lager mit Unterlagen geöffnet. [Bild 3/3](ui-audit/verwaltung/kopf.webp) |
| ✓ V | `/participants/1/?section=profile` | M | ≈`node_7644217041665680256` ≈`node_1255013651202069044` | Personenaktionen im mobilen Menü erreichbar. Zweiter Weg zu Buchung und PIN. [Bild 3/3](ui-audit/verwaltung/mobilnavigation.webp) |
| ✓ V | `/help/admin/` | D | `node_4602729449026536081` | Bis zum letzten Abschnitt gescrollt. Die Fußzeile ist erreichbar. [Bild 2/2](ui-audit/verwaltung/tastatur.webp) |
| ✓ V | `/camps/1/` | T | ≈`node_14069420889207144739` | Lagernotiz geöffnet. Zeilen und Dashboard bleiben unterscheidbar. [Bild 3/3](ui-audit/verwaltung/einstellungen-tablet.webp) |
| ✓ V | `/settings/email/` | M | ≈`node_12691118945870223961` | Providerhilfe nach Auswahl des Versandwegs. [Bild 1/4](ui-audit/verwaltung/email.webp) |
| ✓ V | `/settings/email/` | T | ≈`node_12691118945870223961` | Cloudflare ausgewählt. Zugehörige Felder ersetzen die SMTP-Konfiguration. [Bild 1/3](ui-audit/verwaltung/einstellungen-tablet.webp) |
| ✓ V | `/settings/email/` | M | ≈`node_12691118945870223961` | Letzten fehlgeschlagenen Test aufgeklappt. Protokoll separat scrollbar. [Bild 2/4](ui-audit/verwaltung/email.webp) |
| ✓ E | `/settings/email/` | M | ≈`node_12691118945870223961` | Noch kein Verbindungstest. Zustand ohne scheinbar aktuellen Test. [Bild 3/4](ui-audit/verwaltung/email.webp) |
| ✓ V | `/settings/legal/` | M | `node_9807178074163534624` | Zu langer Rechtstext. Fokus auf der Fehlerübersicht, Meldungsfarbe C1. [Bild 1/5](ui-audit/verwaltung/meldungen.webp) |
| ✓ V | `/settings/limits/` | M | `node_12575093202591797077` | Grenzwerthilfe aufgeklappt. Kontext bei den Einstellungen bleibt sichtbar. [Bild 4/4](ui-audit/verwaltung/email.webp) |
| ✓ V | `/settings/operator/` | T | ≈`node_13404281371178053478` | Passkey-Einstellungen geöffnet. [Bild 2/3](ui-audit/verwaltung/einstellungen-tablet.webp) |
| ✓ V | `/settings/operator/` | M | `node_9414539703873483660` | Web-Push-Einstellungen geöffnet. [Bild 1/4](ui-audit/verwaltung/betreiber.webp) |
| ✓ V | `/settings/operator/` | D | `node_17988310773919578178` | Aufbewahrung geöffnet, Konfiguration vom Schalter getrennt. [Bild 1/2](ui-audit/verwaltung/betriebsdaten.webp) |
| ✓ V | `/settings/operator/` | m | ≈`node_12929508610159472938` | Sicherungsintervall im dunklen Modus geöffnet. [Bild 2/4](ui-audit/verwaltung/betreiber.webp) |
| ✓ V | `/settings/operator/` | M | `node_12929508610159472938` | Erweiterten Bereich geöffnet. [Bild 3/4](ui-audit/verwaltung/betreiber.webp) |
| ✓ V | `/deployment/update/` | D | ≈`node_18333810108642302716` | Änderungsprotokoll geöffnet, Version und Details zusammen. [Bild 1/2](ui-audit/verwaltung/aktualisierung.webp) |
| ✓ V | `/deployment/update/` | T | `node_18333810108642302716` | Installierbare Version aus lokalem Adapter. Aktion sichtbar. [Bild 1/3](ui-audit/verwaltung/version.webp) |
| ✓ V | `/deployment/update/` | M | ≈`node_9454322252861276496` | Fehlgeschlagene Sicherung und Agentstatus am unteren Ende. [Bild 5/5](ui-audit/verwaltung/updatephasen.webp) |
| ✓ V | `/deployment/update/` | M | ≈`node_9454322252861276496` | Installation läuft. Fortschrittsanzeige über lokalen Adapter. [Bild 1/5](ui-audit/verwaltung/updatephasen.webp) |
| ✓ V | `/deployment/update/` | M | ≈`node_9454322252861276496` | Rücknahme läuft. Phase kenntlich gemacht. [Bild 2/5](ui-audit/verwaltung/updatephasen.webp) |
| ✓ V | `/deployment/update/` | M | ≈`node_9454322252861276496` | Abschlussmeldung der Aktualisierung. [Bild 3/5](ui-audit/verwaltung/updatephasen.webp) |
| ✓ V | `/deployment/update/` | M | ≈`node_9454322252861276496` | Fehlgeschlagene Aktualisierung mit Statusmeldung. [Bild 4/5](ui-audit/verwaltung/updatephasen.webp) |
| ✓ V | `/deployment/update/advanced/` | D M | `node_13475055918634213424` `node_15434333107888273789` | Sicherer lokaler Testkontext. Neustart ausstehend und Abschnitt geöffnet. [Bild 2/2](ui-audit/verwaltung/aktualisierung.webp) |
| ✓ V | `/deployment/update/advanced/` | T | ≈`node_738372006586090357` | Erweiterte Optionen nach Abschluss. [Bild 2/3](ui-audit/verwaltung/version.webp) |
| ✓ V | `/deployment/update/advanced/` | T | ≈`node_738372006586090357` | Erweiterte Optionen bei Dienstfehler, 503 mit Fehlerrückmeldung. [Bild 3/3](ui-audit/verwaltung/version.webp) |

### Lager und Personen im Ablauf

| Status · Rolle | Route | Größe · Theme | Stitch | Geprüfter Zustand, Beobachtung und Beleg |
|---|---|---|---|---|
| ✓ V | `/camps/` | M | ≈`node_2665274088549019266` | Lager sortiert, Suche ohne Treffer mit aktiver Rücksetzoption. [Bild 1/5](ui-audit/verwaltung/lagerfehler.webp) |
| ✓ V | `/camps/new/` | T | `node_9674236620082260890` | Funktionsgruppen der Anlage am Tablet. [Bild 1/3](ui-audit/verwaltung/lager-tablet.webp) |
| ✓ V | `/camps/new/` | M | ≈`node_9674236620082260890` | Pflichtfelder bei Anlage leer, Fehlerübersicht und Feldhinweise. [Bild 2/5](ui-audit/verwaltung/lagerfehler.webp) |
| ✓ V | `/camps/1/edit/` | M | `node_15104336996565092472` | Ende vor Beginn bleibt nach erneutem Aufruf eingetragen. A12. [Bild 2/2](ui-audit/verwaltung/lagerdaten-zeitraum.webp) |
| ✓ V | POST `/camps/1/edit/` → `/camps/1/` | M | ≈`node_6475822740903585688` ≈`node_15104336996565092472` | Nach Speichern trotz umgekehrter Daten grüne Bestätigung auf der Übersicht. A12. [Bild 1/2](ui-audit/verwaltung/lagerdaten-zeitraum.webp) |
| ✓ V | `/camps/1/edit/` | M | `node_15104336996565092472` | Lagername fehlt. Roter Fehlerkasten vor den Daten. [Bild 3/5](ui-audit/verwaltung/lagerfehler.webp) |
| ✓ V | `/camps/1/features/` | m | ≈`node_17720110256483752280` ≈`node_16963321298152670709` | Auswirkungen der Regeländerung. Escape gibt Fokus an den Schalter zurück. [Bild 4/5](ui-audit/verwaltung/lagerfehler.webp) |
| ✓ V | `/camps/1/features/` | M | ≈`node_6445015845781455004` | Schalter speichert. Weitere Schalter vorübergehend deaktiviert. [Bild 5/5](ui-audit/verwaltung/lagerfehler.webp) |
| ✓ V | `/camps/1/features/` → `/camps/1/settings/features/self_registration/` | M | ≈`node_6445015845781455004` | Antwort 503 lokal simuliert. Zustand zurückgesetzt und roter Hinweis. [Bild 5/5](ui-audit/verwaltung/meldungen.webp) |
| ✓ V | `/camps/2/edit/` → `/camps/2/settings/features/is_active/` (ohne JS) | M | ≈`node_8313197843602980617` | Bestätigungsseite ohne JavaScript über POST. Beide Entscheidungen erreichbar. [Bild 4/4](ui-audit/verwaltung/filter.webp) |
| ✓ V | `/camps/7/kiosk-access/` | M | ≈`node_9816859159196263647` | Lagerzugang erstmals einrichten. Leere maskierte Felder, keine Widerrufsaktion. [Bild 4/4](ui-audit/verwaltung/lagereinstellungen.webp) |
| ✓ V | `/camps/7/features/` | D | `node_965090830148441409` | Inaktive Module mit gruppierten Schaltern. [Bild 1/2](ui-audit/verwaltung/funktionen.webp) |
| ✓ H | `/camps/1/` | T | ≈`node_3765208795769440323` | Direkter Lageraufruf für Essensrolle führt zur Anmeldung. Zugelassene Essensseite separat geprüft. [Bild 3/3](ui-audit/verwaltung/erstkonto.webp) |
| ✓ V | `/camps/7/?bereich=teilnehmende` | m | ≈`node_13144562583527113944` | Leeres Teilnehmerverzeichnis mit Filterrahmen. [Bild 1/4](ui-audit/verwaltung/filter.webp) |
| ✓ V | `/camps/3/?bereich=teilnehmende&status=archiv` | T | ≈`node_16361899190574285263` | Archiv mit Eintrag. Bei Hover verschwindet Wiederherstellen, A8. [Bild 2/3](ui-audit/verwaltung/lager-tablet.webp) |
| ✓ V | `/camps/1/?bereich=teilnehmende` | D | `node_16361899190574285263` | Kopf zum Sortieren betätigt und nach Familiennamen gefiltert. [Bild 2/2](ui-audit/verwaltung/funktionen.webp) |
| ✓ V | `/camps/1/?bereich=teilnehmende` | M | `node_4899659998631502666` | Mobil gefiltert. Eingabe und Trefferzahl oberhalb der Karten. [Bild 2/4](ui-audit/verwaltung/filter.webp) |
| ✓ V | `/camps/1/?bereich=teilnehmende` | M | ≈`node_4899659998631502666` | Teilnehmersuche ohne Treffer. Kein Datensatz vorgetäuscht. [Bild 3/4](ui-audit/verwaltung/filter.webp) |
| ✓ V | `/camps/1/registrations/` | S | ≈`node_245073765750714470` | Anfrage auf sehr schmalem Gerät. Trennung im Wort, A6. [Bild 3/3](ui-audit/verwaltung/raster.webp) |
| ✓ V | `/camps/1/registrations/?review=68#review-68` | M | ≈`node_245073765750714470` | Direkte Prüfung im Seitenfluss, Abbruchlink statt X. [Bild 1/4](ui-audit/verwaltung/anfragen.webp) |
| ✓ V | `/camps/1/registrations/` | m | `node_245073765750714470` | Jugendgruppe aktiviert, Sätze eingeblendet. Ablehnen öffnet native Rückfrage. [Bild 2/4](ui-audit/verwaltung/anfragen.webp) |
| ✓ V | `/camps/2/registrations/` | D | ≈`node_2846327692212087558` | Zweites Lager, fehlende PIN. Freigabeschaltfläche deaktiviert. [Bild 1/3](ui-audit/verwaltung/haushalt.webp) |
| ✓ V | `/camps/2/registrations/` | M | `node_245073765750714470` | Test-PIN eingerichtet, Prüfung bestätigt und Fördersätze geöffnet. Freigabe bedienbar. [Bild 1/3](ui-audit/verwaltung/freigabe.webp) |
| ✓ V | POST `/camps/2/participants/39/approve/` → `/camps/2/registrations/` | M | ≈`node_245073765750714470` | Ungültiger Fördersatz. Rücksprung zur Liste, C1 und A9. [Bild 2/3](ui-audit/verwaltung/freigabe.webp) |
| ✓ V | POST `/camps/2/participants/39/approve/` → `/camps/2/registrations/` | M | ≈`node_245073765750714470` | Nach korrekter Freigabe sinkt der Zähler auf null. Gleiche Fläche wie beim Fehler, C1. [Bild 3/3](ui-audit/verwaltung/freigabe.webp) |
| ✓ V | `/participants/1/` | M | ≈`node_1255013651202069044` | Zusätzliche Abrechnungswerte und Aktionsmenü geöffnet. A1. [Bild 3/4](ui-audit/verwaltung/anfragen.webp) |
| ✓ V | `/participants/5/` | M | ≈`node_1255013651202069044` | Archiviert mit Wiederherstellung im offenen Menü. A1. [Bild 2/3](ui-audit/verwaltung/aktionen.webp) |
| ✓ V | `/participants/1/` | M | ≈`node_1255013651202069044` | Timeout-Aktion im Zusatzmenü der Person mit gesperrter PIN. A1. [Bild 1/3](ui-audit/verwaltung/aktionen.webp) |
| ✓ V | `/participants/1/?section=profile` | M | `node_3602289698437182972` | Änderung im Lesebereich abgebrochen, Rückkehr zur Anzeige. [Bild 3/5](ui-audit/verwaltung/person.webp) |
| ✓ V | `/participants/1/?section=profile&edit=1` → `/participants/1/?section=profile` | M | `node_3602289698437182972` | Unplausible Datumsfolge. Nach Absenden Fokus und roter Hinweis an der Abreise. [Bild 1/3](ui-audit/verwaltung/dienstfehler.webp) |
| ✓ V | `/participants/1/?section=attendance` | D | `node_13602502574590931515` | Haushaltskalender am Desktop nebeneinander. [Bild 2/3](ui-audit/verwaltung/haushalt.webp) |
| ✓ B | `/participants/9/?section=family` | M | ≈`node_1255013651202069044` | Person ohne Angehörige im eingeschränkten Konto. [Bild 4/4](ui-audit/verwaltung/anfragen.webp) |
| ✓ V | `/participants/1/?section=payouts` | M | ≈`node_14915605020221833707` | Auszahlungsverlauf sichtbar. Werte im Bild verdeckt. [Bild 1/3](ui-audit/verwaltung/abrechnung.webp) |
| ✓ V | `/participants/9/?section=payment-log` | M | ≈`node_14915605020221833707` | Gefülltes Zahlungsprotokoll mit Bearbeiter. Gegenprobe zu A7. [Bild 2/3](ui-audit/verwaltung/abrechnung.webp) |
| × V | `/participants/9/?section=audit` | D | ≈`node_15054556745242121052` | Ziel blockiert. Buchungsänderung ohne Bearbeiter, neutrale Seite 500. A7. [Bild 1/2](ui-audit/verwaltung/protokollfehler.webp) |
| × V | `/participants/10/?section=payment-log` | M | ≈`node_15054556745242121052` | Ziel blockiert. Zahlungsänderung ohne Bearbeiter, neutrale Seite 500. A7. [Bild 2/2](ui-audit/verwaltung/protokollfehler.webp) |
| × V | `/participants/1/?section=payment-log` | M | ≈`node_15054556745242121052` | Dasselbe Problem nach Hinzufügen eines Eintrags bei einer zuvor erreichbaren Person. A7. [Bild 2/2](ui-audit/verwaltung/protokollfehler.webp) |
| ✓ V | `/camps/1/import/` | D M | `node_16979918387318908708` | Gemischte CSV-Datei in der Vorschau. Gültige und fehlerhafte Zeilen unterscheidbar. [Bild 3/3](ui-audit/verwaltung/haushalt.webp) |
| ✓ V | `/camps/1/import/` | M | ≈`node_16979918387318908708` | Ungültiges Dateiformat vor Übernahme zurückgewiesen. [Bild 3/3](ui-audit/verwaltung/abrechnung.webp) |

### Planung, Kommunikation und Abrechnung im Ablauf

| Status · Rolle | Route | Größe · Theme | Stitch | Geprüfter Zustand, Beobachtung und Beleg |
|---|---|---|---|---|
| ✓ V | `/camps/1/attendance/` | M | `node_6392835323097415294` | Namensfilter und aufgeklappte Tagessummen. Name fixiert. [Bild 1/3](ui-audit/verwaltung/anwesenheit.webp) |
| ✓ V | `/camps/1/attendance/` | M | `node_6392835323097415294` | Summen eingeklappt. Kommentare und Rückweg bleiben erreichbar. [Bild 2/3](ui-audit/verwaltung/anwesenheit.webp) |
| ✓ V | `/camps/7/attendance/` | M | ≈`node_6392835323097415294` | Fehlender Zeitraum. Erklärung anstelle der Anwesenheitsmatrix. [Bild 3/3](ui-audit/verwaltung/anwesenheit.webp) |
| ✓ V | `/camps/1/meals/` | M | ≈`node_4899659998631502546` | Frühstück mit Einträgen auch mobil geöffnet. [Bild 1/2](ui-audit/verwaltung/mahlzeiten.webp) |
| ✓ V | POST `/camps/1/meals/booking-state/` → `/camps/1/meals/` | M | `node_4899659998631502546` | Buchungen für einen Tag manuell gesperrt. Status und Aktion wechseln zusammen. [Bild 1/2](ui-audit/verwaltung/tagessteuerung.webp) |
| ✓ V | POST `/camps/1/meals/booking-state/` → `/camps/1/meals/` | M | `node_4899659998631502546` | Tag wieder geöffnet. Gleiche Kartengröße und Reihenfolge, Status „Offen“. [Bild 2/2](ui-audit/verwaltung/tagessteuerung.webp) |
| ✓ H | `/camps/1/meals/` | M | ≈`node_4899659998631502546` | Essensrolle hat den Versandstatus einer Bestellung lokal markiert. [Bild 2/5](ui-audit/verwaltung/planung.webp) |
| ✓ V | `/camps/2/shifts/` | D | ≈`node_5766521492612289029` | Vorlager ohne Dienste mit leerer Liste. [Bild 1/3](ui-audit/verwaltung/dienste.webp) |
| ✓ V | `/shifts/4/edit/?q=Nordwind` | D M | `node_13041789234481847120` | Suche nach einer ausführenden Person direkt im Dienst. [Bild 2/3](ui-audit/verwaltung/dienste.webp) |
| ✓ V | `/camps/2/shift-templates/` | M | ≈`node_16433149607708586569` | Keine täglichen Vorlagen. Anlage verfügbar. [Bild 3/4](ui-audit/verwaltung/dienst.webp) |
| ✓ V | `/camps/1/shift-templates/new/` → `/camps/1/shift-templates/` | D | ≈`node_16433149607708586569` | Direkter GET auf Anlage führt zur Vorlagenliste. Formular per Dialog. [Bild 3/3](ui-audit/verwaltung/dienste.webp) |
| ✓ V | `/shift-templates/1/edit/` → `/camps/1/shift-templates/` | M | ≈`node_16433149607708586569` | Direkter GET auf Bearbeiten führt zur Vorlagenliste. [Bild 3/3](ui-audit/verwaltung/dienste.webp) |
| ✓ V | `/camps/1/shift-templates/` | M | ≈`node_16433149607708586569` | Ungültiger Name bei Neuanlage, Rückkehr ohne sichtbare Erklärung. A9. [Bild 2/3](ui-audit/verwaltung/dienstfehler.webp) |
| ✓ V | `/camps/1/shift-templates/` | M | ≈`node_16433149607708586569` | Ungültiger Name bei Bearbeitung. Globale Fehlermeldung nach Rücksprung. A9, C1. [Bild 3/3](ui-audit/verwaltung/dienstfehler.webp) |
| ✓ V | `/camps/1/emails/information/` | D M | `node_2714347168125697303` | Empfänger ausgewählt und Rundmailvorschau geöffnet, ohne Versand. [Bild 1/2](ui-audit/verwaltung/versand.webp) |
| ✓ V | `/camps/1/emails/information/` | m | ≈`node_5549346757203200714` | Unvollständige Vorschau. Formularvalidierung im Versandbereich. [Bild 1/4](ui-audit/verwaltung/auswahlfehler.webp) |
| ✓ V | `/emails/batches/1/` | M | ≈`node_7238793859353201492` | Filter auf fehlgeschlagenen Empfänger. [Bild 2/4](ui-audit/verwaltung/auswahlfehler.webp) |
| ✓ V | `/settlements/runs/1/email/` | D M | `node_13102485276743263899` | Rechnungsvorschau, Auswahl und Folgeschritte ohne Versand. [Bild 2/2](ui-audit/verwaltung/versand.webp) |
| ✓ V | `/camps/7/prices/` | D | ≈`node_13046573533898840049` | Lager ohne vorhandene Einzelregeln. Standardgruppen bleiben erhalten. [Bild 1/3](ui-audit/verwaltung/finanzdialoge.webp) |
| ✓ B | `/camps/1/prices/` | M | ≈`node_13046573533898840049` | Preisübersicht des Bearbeiters ohne Verwaltungsaktionen. [Bild 3/4](ui-audit/verwaltung/auswahlfehler.webp) |
| ✓ V | `/camps/1/prices/` | m | ≈`node_13485362969482632835` | Kompakte Preislogik im dunklen Modus aufgeklappt. [Bild 4/4](ui-audit/verwaltung/auswahlfehler.webp) |
| ✓ V | `/camps/1/prices/` → `/camps/1/prices/new/` | M | ≈`node_13046573533898840049` | Ungültiger Einzelpreis aus dem Dialog. Fehler auf der separaten Formularseite mit großen Auswahlfeldern. A10. [Bild 3/3](ui-audit/verwaltung/eingabefehler.webp) |
| ✓ V | `/camps/7/expenses/` | M | ≈`node_15043890065285571638` | Leere Antragsgruppen im gleichen Rahmen. [Bild 4/4](ui-audit/verwaltung/dienst.webp) |
| ✓ V | `/expenses/2/approve/` | T | `node_10569134544661628528` | Umlage auf ausgewählte Personen. Zusätzliche Auswahl erscheint. [Bild 2/2](ui-audit/verwaltung/mahlzeiten.webp) |
| ✓ V | `/expenses/2/approve/` | M | `node_10569134544661628528` | Umlage auf Kostenstelle. Abhängiges Feld ersetzt Personenauswahl. [Bild 1/5](ui-audit/verwaltung/auslagen.webp) |
| ✓ V | `/camps/1/expenses/` | M | ≈`node_15043890065285571638` | Ablehnung mit Leerzeichen trotz Pflichtangabe erfolgreich. A9. [Bild 2/2](ui-audit/verwaltung/ablehnung.webp) |
| ✓ V | `/camps/1/expenses/` | Q | `node_2394405213725881337` | Vorschau im Querformat, Link zum direkten Öffnen geprüft. Ziel antwortet mit HTTP 200 und PDF. Darstellung im integrierten Betrachter siehe Grenzen. [Bild](ui-audit/verwaltung/beleg-quer.webp) |
| ✓ V | `/camps/1/expenses/` | m | ≈`node_1018513490740573973` | Belegbild lokal mit 404 simuliert. Ersatzhinweis und Direktlink im Dialog. [Bild 2/5](ui-audit/verwaltung/auslagen.webp) |
| ✓ V | `/camps/1/expenses/` | D | `node_16180782846871292787` | Klick außerhalb des unveränderten Auslagenformulars schließt. Fokus am Auslöser. [Bild 2/3](ui-audit/verwaltung/finanzdialoge.webp) |
| ✓ V | `/camps/1/expenses/` | m | ≈`node_4121589493872088053` | 503 beim Laden der Auslage simuliert. Link zur eigenständigen Seite hat Fokus. [Bild 3/5](ui-audit/verwaltung/auslagen.webp) |
| ✓ V | `/participants/1/?section=bookings` | M | ≈`node_2976091998046864059` | Manuelle Buchung außerhalb des Zeitraums. Fehler im wieder geöffneten Dialog. [Bild 2/3](ui-audit/verwaltung/eingabefehler.webp) |
| ✓ V | `/participants/1/` | m | ≈`node_2976091998046864059` | Menge unter Mindestwert. 422 mit Fokus im Formular und technischem Text. A9. [Bild 1/3](ui-audit/verwaltung/eingabefehler.webp) |
| ✓ V | `/camps/7/finance-details/` | M | ≈`node_11698028566270553134` | Leeres Lager ohne gespeicherte Läufe. [Bild 4/5](ui-audit/verwaltung/auslagen.webp) |
| ✓ B | `/camps/1/finance-details/` | M | ≈`node_11698028566270553134` | Bearbeiter ohne Tarifeditor. Anzeige der übrigen Daten. [Bild 5/5](ui-audit/verwaltung/auslagen.webp) |
| ✓ V | `/camps/1/finance-details/` | D | ≈`node_15967092655789628668` | Weitere Abrechnungswerte aufgeklappt. [Bild 3/3](ui-audit/verwaltung/finanzdialoge.webp) |
| ✓ V | `/camps/1/finance-details/` | D M | `node_5904359015788540681` `node_11698028566270553134` | Tarifmodus umgestellt, native Rückfrage abgebrochen. [Bild 1/2](ui-audit/verwaltung/tarife.webp) |
| ✓ V | `/camps/1/finance-details/` → `/camps/1/tariff-groups/#tariff-groups` | M | ≈`node_11698028566270553134` | Name bereits vergeben. Nach Bildlauf zur Tarifgruppe steht die rote, 324 × 71 px große Meldung direkt am Namen. [Bild 1/3](ui-audit/verwaltung/finanzfehler.webp) |
| ✓ V | `/camps/1/finance-details/` | D M | `node_15967092655789628668` `node_13598438499723501426` | Eigene Kostenstelle mit Status und Auswertung. [Bild 2/2](ui-audit/verwaltung/tarife.webp) |
| ✓ V | `/camps/1/finance-details/` → `/camps/1/cost-centers/#custom-cost-centers` | M | ≈`node_13598438499723501426` | Doppelte Bezeichnung. Fehler im betroffenen Bereich. [Bild 2/3](ui-audit/verwaltung/finanzfehler.webp) |
| ✓ V | `/camps/1/export/finance/` | M | `node_547447747152904953` | Zeitraum vertauscht. Fehlerrückmeldung vor dem Finanzdownload. [Bild 3/3](ui-audit/verwaltung/finanzfehler.webp) |
| ✓ V | `/camps/7/export/kjfp/` | M | ≈`node_13674150878564804684` | Leeres Lager, Vorprüfung ohne Personen. [Bild 3/5](ui-audit/verwaltung/export.webp) |
| ✓ V | `/camps/1/export/kjfp/` | M | `node_13674150878564804684` | Listenende erreicht. Letzter Datensatz und Bearbeitungslink über der unteren Navigation. [Bild 4/5](ui-audit/verwaltung/export.webp) |
| ✓ V | `/camps/1/downloads/` | M | ≈`node_7644217041665680256` | Untere Downloadgruppe bei 390 px ohne verdeckte Aktionen. [Bild 5/5](ui-audit/verwaltung/export.webp) |

### Sitzungswechsel und Bedienung ohne JavaScript

| Status · Rolle | Route | Größe · Theme | Stitch | Geprüfter Zustand, Beobachtung und Beleg |
|---|---|---|---|---|
| ✓ V | POST `/camps/1/edit/` (403) | m | ≈`node_5511873839553338856` | Altes Formular nach Ab- und Wiederanmeldung in einem zweiten Tab abgeschickt. Die Schutzprüfung lehnt korrekt ab, die Fehlerseite enthält einen technischen Hinweis ohne Rückweg. A9, C3. [Bild](ui-audit/verwaltung/sitzungsfehler.webp) |
| ✓ V | POST `/logout/` → `/login/` | m | ≈`node_17345869126195791447` | Aus dem Profilmenü abgemeldet. Rückkehr zur Anmeldekarte, dunkles Schema bleibt erhalten. [Bild 1/2](ui-audit/verwaltung/sitzungswechsel.webp) |
| ✓ V | POST `/login/` → `/camps/` | m | `node_16983083423461306093` | Gast meldet sich am lokalen Leitungskonto an. Lagerliste mit den verfügbaren Aufgaben im dunklen Schema. [Bild 1/4](ui-audit/verwaltung/lager.webp) |
| ✓ V | `/participants/1/` | M | ≈`node_1255013651202069044` | Ohne Skript sind Archivierung und PIN-Sperre einzeln aufklappbar. Beide Warntexte und die jeweilige Bestätigung sind erreichbar. [Bild 1/4](ui-audit/verwaltung/ohne-skript.webp) |
| ✓ V | `/camps/new/` | M | ≈`node_9674236620082260890` | Ohne Skript steht die Warnung zu den Zugangsbeschränkungen direkt unter dem Schalter. [Bild 2/4](ui-audit/verwaltung/ohne-skript.webp) |
| ✓ B | `/account/profile/` | M | ≈`node_14480041288672197821` | Ohne Skript zeigt der Bereich „App“ einen Installationshinweis. [Bild 3/4](ui-audit/verwaltung/ohne-skript.webp) |
| ✓ V | `/camps/1/?bereich=teilnehmende` → `/camps/1/?bereich=teilnehmende#main-content` | M | ≈`node_4899659998631502666` | Ohne Skript per Tab und Eingabetaste zum Hauptbereich. Fokus dort, Aufgabennavigation steht im Seitenfluss vor der Liste. [Bild 4/4](ui-audit/verwaltung/ohne-skript.webp) |

### Betrieb, Vorschau und Versionskonflikt

| Status · Rolle | Route | Größe · Theme | Stitch | Geprüfter Zustand, Beobachtung und Beleg |
|---|---|---|---|---|
| ✓ V | `/settings/operator/retention/` | M | `node_2616709339691024790` | Kürzere Frist eingegeben. Die Vorschau nennt die Anzahl betroffener Datensätze, noch ohne Ausführung. [Bild 1/4](ui-audit/verwaltung/speicher.webp) |
| ✓ V | `/settings/operator/retention/` | M | ≈`node_2616709339691024790` | Explizite Bestätigung und erneutes Kennwort am Ende derselben Vorschau. [Bild 2/4](ui-audit/verwaltung/speicher.webp) |
| ✓ V | `/settings/operator/` | D | ≈`node_13404281371178053478` | Letzte Änderungen nach synthetischer Intervalländerung in isolierter Kopie. [Bild 2/2](ui-audit/verwaltung/betriebsdaten.webp) |
| ✓ V | `/settings/operator/passkeys/` | m | ≈`node_12929508610159472938` | Abgewiesenes Kennwort. Passkey-Bereich bleibt offen, Hinweis am Feld. [Bild 4/4](ui-audit/verwaltung/betreiber.webp) |
| ✓ V | `/settings/limits/` | M | ≈`node_12575093202591797077` | Letzte Grenzwerte nach Speichern in isolierter Kopie. [Bild 3/4](ui-audit/verwaltung/speicher.webp) |
| ✓ V | `/settings/limits/` | T | ≈`node_16384219519317620771` | Bestätigung abgelehnt. Meldung direkt am Kennwort. [Bild](ui-audit/verwaltung/grenzwerte.webp) |
| ✓ V | `/deployment/update/advanced/` | M | `node_11315121134778132069` | Freigabe und Prüfung mit aktueller und wirksamer Einstellung. [Bild 1/4](ui-audit/verwaltung/updateoptionen.webp) |
| ✓ V | `/deployment/update/advanced/` | M | `node_11315121134778132069` | Diagnose und Leistung aufgeklappt. [Bild 2/4](ui-audit/verwaltung/updateoptionen.webp) |
| ✓ V | `/deployment/update/advanced/` | M | `node_11315121134778132069` | Portainer und Start aufgeklappt. [Bild 3/4](ui-audit/verwaltung/updateoptionen.webp) |
| ✓ V | `/deployment/update/advanced/` | M | `node_11315121134778132069` | Wiederaufnahme aufgeklappt. Auch alle 14 feldbezogenen „Hinweis“-Ausklapper nacheinander geöffnet. [Bild 4/4](ui-audit/verwaltung/updateoptionen.webp) |
| ✓ V | `/deployment/update/advanced/` | M | `node_11315121134778132069` | Aktionsauswahl, Kennwort, Einwilligung und Bestätigung erreichbar. [Bild 2/2](ui-audit/verwaltung/updatehilfe.webp) |
| ✓ V | `/settings/limits/` | M | ≈`node_12575093202591797077` | Zwei offene Formulare. Der zweite Speicherversuch meldet veraltete Werte mit Link zum Neuladen. [Bild 4/4](ui-audit/verwaltung/speicher.webp) |
| ✓ V | `/deployment/update/advanced/` | M | ≈`node_11315121134778132069` | Aufgeklappte Feldhilfe zu Grenzwerten und Einheit. [Bild 1/2](ui-audit/verwaltung/updatehilfe.webp) |

**PWA und Sitzungsrahmen.** Prüfung ohne Anmeldung unter `/fehlende-seite/` mit gemeinsamer Installationshilfe, jeweils M hell und Muster `node_15565797096014379294`. [iPhone 1/3](ui-audit/verwaltung/plattformen.webp), [Android 2/3](ui-audit/verwaltung/plattformen.webp) und [Desktopkennung 3/3](ui-audit/verwaltung/plattformen.webp) zeigen verschiedene Anleitungen. Über `/login/`, `/kiosk/access/` und `/central/kiosk/access/` war nach der Registrierung im jeweiligen Scope bei Netztrennung jeweils die [Offline-Karte](ui-audit/verwaltung/swlogin.webp) erreichbar. Nach erneuter Verbindung gelang die Rückkehr. Diese Probe verwendete Chromium mit aktivem Service Worker.

## Dialoge der Verwaltung

Alle folgenden Fenster wurden unter Rolle **V** von der genannten Seite aus geöffnet. Die Größen sind Außenmaße **Breite × Höhe in CSS-px** aus dem ersten stabilen Prüflauf, in der Reihenfolge der angegebenen Viewports. Eine weitere Zahl nach `+` ist der maximal mögliche vertikale Scrollweg des Innenbereichs bzw. Fensters, keine zusätzliche Höhe. Die Bildauswahl kann wegen anderer Inhalte geringfügig abweichen. 38 Prüfgruppen ergaben 51 Öffnungen mit Messung. Tab, Mausrad und Escape wurden am offenen Fenster geprüft. Auf Mobil wurden die Schließen- bzw. Abbruchknöpfe zusätzlich angeklickt.

49 der 51 Öffnungen hatten einen nativen modalen Zustand und schlossen per Escape. Die beiden Ausnahmen betreffen dieselbe Familienrückfrage (A4). Bei Profil und Passkeys wird im eingeklappten Menü der sichtbare Profilknopf fokussiert, bei der Aktivierung das Kontrollfeld. Ein vorübergehender Fokus auf der Browseroberfläche bei nur einem fokussierbaren Knopf wurde nicht als Durchgriff auf die Hintergrundseite gewertet. Der eigentliche Fehler in A4 ist der nachgewiesene Fokus auf einem echten Hintergrundlink.

| Status · Rolle | Auslöser und Route | Größe · Theme | Fenster und Scrollweg | Stitch | Beobachtung und Beleg |
|---|---|---|---|---|---|
| ✓ V | Profil · `/camps/1/` | D m | 576×823 / 366×828 +214 | `node_15435849071504712742` `node_3989709347552824613` | Erstes Feld. Fokus nach Schließen im Profilkopf. [Bild 1/5](ui-audit/verwaltung/profilfenster.webp) |
| ✓ V | Passkey-Verwaltung · `/camps/1/` | M | 366×431 | `node_5407067575740588854` | Entfernen und Eingabe in der Verwaltung. Fokus zurück im Profilkopf. [Bild 2/5](ui-audit/verwaltung/profilfenster.webp) |
| ✓ V | Installationshilfe · `/account/profile/` | m | 358×359 | `node_9896575864162737944` | Anleitung und Textknopf. Querformat C10. [Bild 3/5](ui-audit/verwaltung/profilfenster.webp) |
| ✓ V | Kategorien · `/notifications/` | D m | 896×235 / 358×483 | ≈`node_8705830977834640800` ≈`node_15036488638804179631` | Aktionen unten. Desktop für wenige Optionen breit, technisch zentriert. A10. [Bild 1/3](ui-audit/verwaltung/dialoge-gross.webp) |
| ✓ V | Gerät umbenennen · `/notifications/` | M | 358×244 | ≈`node_8705830977834640800` | Eingabe und Abbrechen ohne Zwischenraum. A10. [Bild 3/3](ui-audit/verwaltung/dialogkopf.webp) |
| ✓ V | Freigabe vormerken · `/camps/new/` | M | 366×478 | ≈`node_17720110256483752280` | Freigabe nur vorgemerkt. Abbruch führt zum Kontrollfeld. [Bild 4/5](ui-audit/verwaltung/profilfenster.webp) |
| ✓ V | Schalter bestätigen · `/camps/2/edit/` | D M | 576×220 / 366×218 | `node_17130183001438189400` `node_8313197843602980617` | Auswirkung und Abbruch eindeutig. Fokus zurück zum Schalter. [Bild 5/5](ui-audit/verwaltung/profilfenster.webp) |
| ✓ V | Registrierung prüfen · `/camps/1/registrations/` | D M | 576×390 / 366×543 | `node_2846327692212087558` `node_245073765750714470` | Ohne persönliche PIN ist die Freigabe gesperrt. Rückweg per X. [Bild 1/4](ui-audit/verwaltung/auswahl.webp) |
| ✓ V | Position buchen · `/participants/1/` | D m | 576×678 / 366×828 +231 | ≈`node_14915605020221833707` ≈`node_2976091998046864059` | Eigener Innenlauf, Kopf und Abschluss bleiben sichtbar. [Bild 2/3](ui-audit/verwaltung/dialoge-gross.webp) |
| ✓ V | Zahlung · `/participants/1/` | M | 366×701 | `node_14915605020221833707` `node_2976091998046864059` | Fokus im Betrag, eindeutige Person im Titelbereich. [Bild 2/3](ui-audit/verwaltung/dialogkopf.webp) |
| ✓ V | PIN setzen · `/participants/1/` | M | 366×371 | ≈`node_9816859159196263647` | Maskierte Eingabe. A1 betrifft den Auslöser. [Bild 1/4](ui-audit/verwaltung/personenfenster.webp) |
| ✓ V | PIN sperren · `/participants/1/` | D | 576×242 | ≈`node_9816859159196263647` | Konsequenz der Sperre vor der Entscheidung. [Bild 3/3](ui-audit/verwaltung/dialoge-gross.webp) |
| ✓ V | Archivierung · `/participants/1/` | m | 366×305 | ≈`node_1255013651202069044` | Wirkung auf Kioskzugang und erhaltene Daten benannt. [Bild 2/4](ui-audit/verwaltung/personenfenster.webp) |
| ✓ V | Abrechnungs-PDF · `/participants/1/` | Q | 812×374 | `node_2394405213725881337` | PDF-Rahmen, Direktlink und Download. Native Innenansicht siehe Grenzen. [Bild 1/5](ui-audit/verwaltung/weitere-querformate.webp) |
| ✓ V | Manuelle Buchung · `/participants/1/?section=bookings` | D M | 896×464 / 358×621 | ≈`node_2976091998046864059` | Formular mit Vollbreitenknopf zum Schließen. Fehler kehrt ins Fenster zurück. [Bild 3/4](ui-audit/verwaltung/personenfenster.webp) |
| ✓ V | Einzelbuchung bearbeiten · `/participants/1/?section=bookings` | M | 366×828 +207 | ≈`node_2976091998046864059` | Eingaben scrollen unabhängig vom Dialogkopf. [Bild 4/4](ui-audit/verwaltung/personenfenster.webp) |
| ✓ V | Abrechnungsänderung · `/participants/1/family/1/edit/` | D M | 896×148 / 358×247 | ≈`node_8313197843602980617` ≈`node_12123744653334236292` | Kein modaler Zustand, Escape unwirksam. Zurück funktioniert. A4. [Bild 1/2](ui-audit/verwaltung/familienentscheidung.webp) |
| ✓ V | Frühstücksdetails · `/camps/1/meals/` | M | 358×251 | ≈`node_4899659998631502546` | Leerer Frühstückstag. Schließen per Text. [Bild 1/5](ui-audit/verwaltung/mahlzeitenfenster.webp) |
| ✓ V | Abendessen · `/camps/1/meals/` | D t | 896×195 / 788×195 | ≈`node_4119674138745659014` ≈`node_11676650742268165903` | Tagesdetails ohne Bestellungen. Schließen rechts am Desktop. [Bild 1/2](ui-audit/verwaltung/tagesdetail.webp) |
| ✓ V | Dienstvorlage anlegen · `/camps/1/shift-templates/` | D M | 896×523 / 358×651 | ≈`node_16433149607708586569` | Keine programmatische Benennung, aus der Mitte verschoben. A5. [Bild](ui-audit/verwaltung/vorlage.webp) |
| ✓ V | Dienstvorlage ändern · `/camps/1/shift-templates/` | m | 358×651 | ≈`node_7481618148622552102` | Vorbelegte Felder, gleicher Versatz. A5. [Bild 3/5](ui-audit/verwaltung/mahlzeitenfenster.webp) |
| ✓ V | Einzelpreis · `/camps/1/prices/` | D M | 384×533 / 358×634 | `node_13046573533898840049` | X unter Titel und große Kontrollkästchen. A10. [Bild 2/4](ui-audit/verwaltung/auswahl.webp) |
| ✓ V | Getränk · `/camps/1/prices/` | m | 358×488 | ≈`node_13485362969482632835` | Kurzes Getränkefeldset, X unter dem Titel. A10. [Bild 4/5](ui-audit/verwaltung/mahlzeitenfenster.webp) |
| ✓ V | Tagespreis · `/camps/1/prices/` | T | 384×706 | ≈`node_13046573533898840049` | Preis mit Datums- und Mahlzeitenauswahl. Formular bleibt innerhalb des Rahmens. [Bild 1/2](ui-audit/verwaltung/preistyp.webp) |
| ✓ V | Preisänderung · `/camps/1/prices/` | M | 358×488 | ≈`node_13046573533898840049` | Bearbeiten mit vorhandenen Werten. X und Auswahlfelder A10. [Bild 5/5](ui-audit/verwaltung/mahlzeitenfenster.webp) |
| ✓ V | Auslage anlegen · `/camps/1/expenses/` | D M | 560×617 / 366×828 +109 | `node_16180782846871292787` `node_4121589493872088053` | Kopf und Fuß stehen, Inhalt bewegt sich, Klick auf Hintergrund schließt. [Bild 1/3](ui-audit/verwaltung/dialogkopf.webp) |
| ✓ V | Ablehnung · `/camps/1/expenses/` | m | 358×411 | ≈`node_8674490378708993052` | Endgültige Entscheidung im Fuß, Pflichtangabe A9. [Bild 1/2](ui-audit/verwaltung/ablehnung.webp) |
| ✓ V | Bildbeleg · `/camps/1/expenses/` | T | 788×989 | `node_10503722070814748308` | Testbild geladen. Schließen bleibt sichtbar. [Bild 2/2](ui-audit/verwaltung/preistyp.webp) |
| ✓ V | PDF-Beleg · `/expenses/2/approve/` | M | 374×828 | ≈`node_2394405213725881337` | PDF-Rahmen vom Beleg aus, Ausweichlink sichtbar. [Bild 1/3](ui-audit/verwaltung/vorschau.webp) |
| ✓ V | Details Kostenstelle · `/camps/1/finance-details/` | D m | 896×475 / 358×605 | ≈`node_15967092655789628668` ≈`node_13598438499723501426` | Tabellen im Dialog. Bei kurzer Höhe A5. [Bild 2/3](ui-audit/verwaltung/vorschau.webp) |
| ✓ V | Installation bestätigen · `/deployment/update/` | D M | 896×388 / 358×743 +57 | ≈`node_18333810108642302716` ≈`node_9454322252861276496` | Warnung und Risikoauswahl vor gesperrtem Start. Über Testadapter, nicht installiert. [Bild 3/3](ui-audit/verwaltung/vorschau.webp) |
| ✓ V | Gefüllter Abend · `/camps/1/meals/` | M | 358×391 | ≈`node_4899659998631502546` | Befüllter Abend, Filter und Tabelle. Anderer Inhalt als beim Leertag. [Bild 2/5](ui-audit/verwaltung/mahlzeitenfenster.webp) |
| ✓ V | Gefülltes Frühstück · `/camps/1/meals/` | T | 788×337 | ≈`node_4119674138745659014` | Frühstück mit Buchungen und Statuswerten. [Bild 1/2](ui-audit/verwaltung/mahlzeiten.webp) |
| ✓ V | Position quer · `/participants/1/` | Q | 576×374 +443 | ≈`node_2976091998046864059` | X unverändert bei y = 33. [Bild 1/3](ui-audit/verwaltung/querformat.webp) |
| ✓ V | Vorlage quer · `/camps/1/shift-templates/` | Q | 812×343 +285 | ≈`node_16433149607708586569` | Ganzes Fenster scrollt, Schließen oberhalb. A5. [Bild 2/5](ui-audit/verwaltung/weitere-querformate.webp) |
| ✓ V | Preis quer · `/camps/1/prices/` | Q | 384×374 +241 | ≈`node_13046573533898840049` | Preisformular scrollt, X bleibt bei y = 33. [Bild 3/5](ui-audit/verwaltung/weitere-querformate.webp) |
| ✓ V | Profil quer · `/camps/1/` | Q | 576×374 +540 | ≈`node_15435849071504712742` | X bleibt sichtbar, Fokus zurück in den Profilkopf. [Bild 4/5](ui-audit/verwaltung/weitere-querformate.webp) |
| ✓ V | Kostenstelle quer · `/camps/1/finance-details/` | Q | 812×343 +140 | ≈`node_15967092655789628668` | Schließen verlässt das Fenster. A5. [Bild 5/5](ui-audit/verwaltung/weitere-querformate.webp) |

### Native Bestätigungen

Die Bestätigung wurde jeweils ausgelöst und abgebrochen. Die Browserereignisse belegten den Gegenstand der Rückfrage und die Rückkehr zur Seite. Die verknüpfte Aufnahme zeigt das auslösende Muster oder die Ansicht nach Abbruch. Das native Fenster selbst ist im Seitenbild nicht enthalten. Die jeweilige Stitch-Referenz bezeichnet das umgebende Muster.

| Status · Rolle | Ausgangsroute | Größe · Theme | Stitch | Rückfrage und Beleg |
|---|---|---|---|---|
| ✓ V | `/passkeys/` | T | ≈`node_5407067575740588854` | Entfernen eines Passkeys · [Bild 2/2](ui-audit/verwaltung/tagesdetail.webp) |
| ✓ V | `/camps/1/kiosk-access/` | M | ≈`node_9816859159196263647` | Sämtliche Lagerzugänge widerrufen · [Bild 1/2](ui-audit/verwaltung/zugang.webp) |
| ✓ V | `/camps/1/registrations/` | m | ≈`node_245073765750714470` | Registrierungsanfrage ablehnen und entfernen · [Bild 2/4](ui-audit/verwaltung/anfragen.webp) |
| ✓ V | `/participants/1/` | M | ≈`node_2976091998046864059` | Geänderte Position beim Schließen verwerfen. Nach Abbruch bleibt die Eingabe bestehen · [Bild 1/4](ui-audit/verwaltung/rueckfragen.webp) |
| ✓ V | `/camps/1/registrations/` | M | ≈`node_245073765750714470` | Geänderte Prüfangaben verwerfen. Nach Abbruch kehrt der Fokus zum geänderten Feld zurück · [Bild 2/3](ui-audit/verwaltung/mobilbedienung.webp) |
| ✓ V | `/participants/1/?section=bookings` | M | ≈`node_2976091998046864059` | Markierte Buchungen löschen · [Bild 1/5](ui-audit/verwaltung/buchungen.webp) |
| ✓ V | `/participants/1/?section=bookings` | M | ≈`node_2976091998046864059` | Einzelbuchung löschen · [Bild 1/2](ui-audit/verwaltung/loeschen-hover.webp) |
| ✓ V | `/participants/1/?section=audit` | M | ≈`node_2976091998046864059` | Markierte Buchungen wiederherstellen · [Bild 5/5](ui-audit/verwaltung/buchungen.webp) |
| ✓ V | `/participants/1/?section=audit` | M | ≈`node_2976091998046864059` | Einzelbuchung wiederherstellen · [Bild 1/2](ui-audit/verwaltung/wiederherstellen.webp) |
| ✓ V | `/participants/1/?section=payments` | D | ≈`node_14915605020221833707` | Einzelzahlung löschen · [Bild 2/5](ui-audit/verwaltung/buchungen.webp) |
| ✓ V | `/participants/11/?section=payment-log` | T | ≈`node_14915605020221833707` | Zahlung wiederherstellen · [Bild 2/2](ui-audit/verwaltung/wiederherstellen.webp) |
| ✓ V | `/camps/1/shifts/` | M | ≈`node_5766521492612289029` | Ausgewählte Dienste löschen · [Bild 3/5](ui-audit/verwaltung/planung.webp) |
| ✓ V | `/camps/1/shift-templates/` | M | ≈`node_16433149607708586569` | Dienste aus Vorlagen für den gesamten Zeitraum erzeugen · [Bild 3/3](ui-audit/verwaltung/dienste.webp) |
| ✓ V | `/camps/1/prices/` | M | ≈`node_13046573533898840049` | Eigene Preisregel löschen · [Bild 2/4](ui-audit/verwaltung/rueckfragen.webp) |
| ✓ V | `/camps/1/emails/information/` | M | ≈`node_17492719594132958926` | Ankündigung löschen · [Bild 1/4](ui-audit/verwaltung/kommunikation.webp) |
| ✓ V | `/settings/legal/` | M | ≈`node_9807178074163534624` | Vorhandenen Rechtstext durch Beispiel ersetzen · [Bild 1/5](ui-audit/verwaltung/meldungen.webp) |
| ✓ V | `/camps/1/finance-details/` | M | ≈`node_13102485276743263899` | Neuen Abrechnungslauf erstellen · [Bild 2/3](ui-audit/verwaltung/finanzseiten.webp) |
| ✓ V | `/camps/1/finance-details/` | D M | ≈`node_5904359015788540681` ≈`node_11698028566270553134` | Förderberechnung für das gesamte Lager ändern · [Bild 3/4](ui-audit/verwaltung/rueckfragen.webp) |
| ✓ V | `/camps/1/finance-details/` | M | ≈`node_11698028566270553134` | Tarif einer Person zuordnen · [Bild 3/4](ui-audit/verwaltung/rueckfragen.webp) |
| ✓ V | `/camps/1/finance-details/` | M | ≈`node_11698028566270553134` | Verfügbarkeit der Tarifgruppe ändern · [Bild 3/4](ui-audit/verwaltung/rueckfragen.webp) |
| ✓ V | `/camps/1/finance-details/` | M | ≈`node_13598438499723501426` | Status der Kostenstelle ändern · [Bild 4/4](ui-audit/verwaltung/rueckfragen.webp) |

## Technische Verwaltung

Die Django-Ansichten verwenden einen eigenen Rahmen. Es gibt keine gesicherte technische Stitch-Vorlage. `node_2258941356605568230` dient als **≈** Navigation, `node_18128573611485072060` als **≈** Liste und `node_6517782070082115548` als **≈** Formular. Für die folgenden allgemeinen Ansichten und alle Modellzeilen gilt **V**, soweit nicht anders bezeichnet. Die eingeschränkte Staff-Ansicht und die anonyme Anmeldung sind extra aufgeführt.

Die letzten drei Zeilen dokumentieren echte Zusatzfenster aus `/admin/billing/participant/add/`. Die Links öffneten ein 800 × 500 px großes Browserfenster mit dem Parameter `_popup=1`. Tab, Mausrad und Schließen wurden darin geprüft. Das Dokument hatte jeweils 0 px horizontalen Überlauf. Nach Schließen bzw. Abbrechen erhielt das jeweilige Symbol im Ausgangsformular den Fokus zurück.

| Status · Rolle | Route | Größe · Theme | Stitch | Zustand und Beleg |
|---|---|---|---|---|
| ✓ V | `/admin/` | D m | ≈`node_2258941356605568230` | Technische Startseite. A11. [Bild 1/4](ui-audit/verwaltung/technik-zugang.webp) |
| ✓ V | `/admin/auth/` | D m | ≈`node_2258941356605568230` | Authentifizierung und Berechtigungen. A11. [Bild 1/3](ui-audit/verwaltung/technik-module.webp) |
| ✓ V | `/admin/billing/` | D m | ≈`node_2258941356605568230` | Abrechnungsmodelle. A11. [Bild 2/3](ui-audit/verwaltung/technik-module.webp) |
| ✓ V | `/admin/password_change/` | D m | ≈`node_10525131775212483781` | Eigenes Kennwort ändern. A11. [Bild 2/4](ui-audit/verwaltung/technik-zugang.webp) |
| ✓ V | `/admin/password_change/done/` | D m | ≈`node_10525131775212483781` | Erfolgsseite des Kennwortwechsels. A11. [Bild 3/3](ui-audit/verwaltung/technik-module.webp) |
| ✓ V | `/admin/auth/user/2/history/` | D m | ≈`node_18128573611485072060` | Verlauf eines Kontos. A11. [Bild 1/3](ui-audit/verwaltung/technik-kennwort.webp) |
| ✓ V | `/admin/auth/user/2/password/` | D m | ≈`node_10525131775212483781` | Kennwort eines anderen Kontos. A11. [Bild 2/3](ui-audit/verwaltung/technik-kennwort.webp) |
| ✓ V | `/admin/billing/camp/7/delete/` | D m | ≈`node_18099243520767366769` | Löschen eines Lagers vor Bestätigung. A11. [Bild 3/4](ui-audit/verwaltung/technik-zugang.webp) |
| ✓ G | `/admin/login/` | D m | ≈`node_3765208795769440323` | Technischer Login mit eigener Marke. A11. [Bild 1/2](ui-audit/verwaltung/technik-anmeldung.webp) |
| ✓ G | `/admin/login/` | M | ≈`node_3765208795769440323` | Abgewiesene Anmeldung mit Fehlermeldung im Rahmen. [Bild 4/4](ui-audit/verwaltung/technik-zugang.webp) |
| ✓ A | `/admin/` | T | ≈`node_2258941356605568230` | Staff ohne Superuser-Rechte. Abrechnungsmodelle mit unterschiedlichen Lese- und Änderungsrechten, keine globale Nutzerverwaltung. [Bild 1/3](ui-audit/verwaltung/technik-tablet.webp) |
| ✓ V | `/admin/billing/participant/` | M | ≈`node_16361899190574285263` | Modellliste im schmalen Ausschnitt. [Bild 1/4](ui-audit/verwaltung/technik-mobil.webp) |
| ✓ V | `/admin/billing/participant/1/change/` | M | ≈`node_12010117055182903422` | Modellbearbeitung mobil, Felder untereinander. [Bild 2/4](ui-audit/verwaltung/technik-mobil.webp) |
| ✓ V | `/admin/billing/participant/` | M | ≈`node_7644217041665680256` | Aufklappbare technische Navigation. [Bild 3/4](ui-audit/verwaltung/technik-mobil.webp) |
| ✓ V | `/admin/billing/participant/` | m | ≈`node_4899659998631502666` | Aufgeklappte Filter der Personenliste. [Bild 4/4](ui-audit/verwaltung/technik-mobil.webp) |
| ✓ V | `/admin/billing/participant/?status__exact=active` | T | ≈`node_16361899190574285263` | Voreingestellter Personenfilter, Statusbezug in der Liste. [Bild 2/3](ui-audit/verwaltung/technik-tablet.webp) |
| ✓ V | `/admin/billing/camp/1/change/` | M | ≈`node_4327539066545838110` | Kalender zum Datumsfeld geöffnet. [Bild 1/4](ui-audit/verwaltung/technik-popup.webp) |
| ✓ V | `/admin/billing/dailysettlementbackupsettings/1/change/` | T | ≈`node_13041789234481847120` | Auswahl der Uhrzeit geöffnet. [Bild 3/3](ui-audit/verwaltung/technik-tablet.webp) |
| ✓ V | `/admin/billing/camp/?_popup=1` | M | ≈`node_11850300215730521480` | Auswahl eines verknüpften Lagers im Popup-Modus. [Bild 2/4](ui-audit/verwaltung/technik-popup.webp) |
| ✓ V | `/admin/billing/camp/add/?_popup=1` | T | ≈`node_6517782070082115548` | Hinzufügen eines Lagers im Popup-Modus. [Bild 1/2](ui-audit/verwaltung/technik-auswahl.webp) |
| ✓ V | `/admin/billing/camp/` | D | ≈`node_18099243520767366769` | Mehrere Lager ausgewählt. Bestätigung vor Sammellöschung, nicht ausgeführt. [Bild 3/3](ui-audit/verwaltung/technik-kennwort.webp) |
| ✓ V | `/admin/auth/group/add/` | T | ≈`node_18128573611485072060` | Suchfeld der Rollenzuordnung eingegrenzt. Gemischte Sprache, A11. [Bild 2/2](ui-audit/verwaltung/technik-auswahl.webp) |
| ✓ V | `/admin/auth/group/add/` | M | ≈`node_18128573611485072060` | Fehler bei leerem Gruppennamen mit Fokus im Formular. [Bild 3/4](ui-audit/verwaltung/technik-popup.webp) |
| ✓ V | `/admin/billing/camp/1/history/` | M | ≈`node_18128573611485072060` | Änderungsgeschichte des Testlagers. [Bild 4/4](ui-audit/verwaltung/technik-popup.webp) |
| ✓ V | `/admin/auth/group/1/delete/` | m | ≈`node_18128573611485072060` | Löschvorschau mit verknüpften Objekten, nicht ausgeführt. A11. [Bild 2/2](ui-audit/verwaltung/technik-anmeldung.webp) |
| ✓ V | `/admin/auth/group/add/` | M | ≈`node_18128573611485072060` | Berechtigung gefiltert und per Pfeil in die Auswahl übernommen, ohne zu speichern. Fokus danach im Suchfeld. A11. [Bild 3/3](ui-audit/verwaltung/mobilbedienung.webp) |
| ✓ V | `/admin/billing/participant/add/` | T | ≈`node_6517782070082115548` | Lager ausgewählt. Bearbeiten, Hinzufügen und Anzeigen neben der Auswahl. [Bild 1/2](ui-audit/verwaltung/technik-verknuepft.webp) |
| ✓ V | `/admin/billing/participant/add/` | T | ≈`node_6517782070082115548` | Lokales Testkonto ausgewählt. Nach Abbruch der Löschvorschau liegt der Fokus auf dem zugehörigen Symbol. [Bild 2/2](ui-audit/verwaltung/technik-verknuepft.webp) |
| ✓ V | `/admin/billing/participant/add/` → `/admin/billing/camp/7/change/?_to_field=id` | T | ≈`node_6517782070082115548` | Anzeigen über das Augensymbol wechselt im gleichen Tab zum Stammdatenformular. [Bild](ui-audit/verwaltung/technik-anzeigen.webp) |
| ✓ V | `/admin/billing/camp/add/` (Popup) | T → 800 × 500 hell | ≈`node_6517782070082115548` | Lager anlegen. Beim Öffnen liegt der Fokus auf dem Namen. [Bild 1/2](ui-audit/verwaltung/technik-fenster.webp) |
| ✓ V | `/admin/billing/camp/7/change/` (Popup) | T → 800 × 500 hell | ≈`node_6517782070082115548` | Lager bearbeiten. Tab erreicht den Sprunglink. A11. [Bild 2/2](ui-audit/verwaltung/technik-fenster.webp) |
| ✓ V | `/admin/auth/user/7/delete/` (Popup) | T → 800 × 500 hell | ≈`node_18128573611485072060` | Verknüpftes Testkonto, Rückfrage abgebrochen. A11. [Bild](ui-audit/verwaltung/technik-abbruch.webp) |

### Technische Modellseiten

Jeder Pfad in der ersten Spalte ist die aufgerufene Liste. Die beiden nächsten Spalten nennen tatsächlich aufgerufene Unterpfade relativ zur jeweiligen Liste. `–` bedeutet, dass die Modellkonfiguration dort keine Neuanlage anbietet. Einsehbare und schreibgeschützte Detailformulare verwenden beide `change/`. Die Browserprobe enthält 27 Listen, 17 Anlageformulare und 27 Detailformulare. D = 1440 × 960 hell. Die wiederkehrenden Vorlagen sind pro Typ verlinkt. Die Modellzuordnung ist in allen Zeilen eine Annäherung. Lösch-, Auswahl-, Protokoll- und Kennwortmasken sind oben nach eigenständigem Muster geprüft.

| Liste | Anlegen | Detail | Prüfung | Stitch und Belegmuster |
|---|---|---|---|---|
| `/admin/auth/group/` | `add/` | `1/change/` | ✓ V · D | ≈`node_18128573611485072060` ≈`node_6517782070082115548` · [Formtyp 1/2](ui-audit/verwaltung/technik-rollen.webp) |
| `/admin/auth/user/` | `add/` | `1/change/` | ✓ V · D | ≈`node_18128573611485072060` ≈`node_6517782070082115548` · [Formtyp 2/2](ui-audit/verwaltung/technik-rollen.webp) |
| `/admin/billing/camp/` | `add/` | `4/change/` | ✓ V · D | ≈`node_18099243520767366769` ≈`node_17130183001438189400` · [Formtyp 1/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/participant/` | `add/` | `50/change/` | ✓ V · D | ≈`node_16361899190574285263` ≈`node_12010117055182903422` · [Formtyp 2/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/userprofile/` | `add/` | `1/change/` | ✓ V · D | ≈`node_16361899190574285263` ≈`node_12010117055182903422` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/participantfamilymember/` | `add/` | `2/change/` | ✓ V · D | ≈`node_16361899190574285263` ≈`node_12010117055182903422` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/participantbookinglink/` | – | `1/change/` | ✓ V · D | ≈`node_16361899190574285263` ≈`node_12010117055182903422` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/pricerule/` | `add/` | `1/change/` | ✓ V · D | ≈`node_2976091998046864059` ≈`node_14146406745288046720` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/charge/` | `add/` | `62/change/` | ✓ V · D | ≈`node_2976091998046864059` ≈`node_14146406745288046720` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/bookingauditlog/` | – | `2/change/` | ✓ V · D | ≈`node_2976091998046864059` ≈`node_14146406745288046720` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/payment/` | `add/` | `1/change/` | ✓ V · D | ≈`node_2976091998046864059` ≈`node_14146406745288046720` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/paymentauditlog/` | – | `1/change/` | ✓ V · D | ≈`node_2976091998046864059` ≈`node_14146406745288046720` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/creditpayout/` | – | `1/change/` | ✓ V · D | ≈`node_2976091998046864059` ≈`node_14146406745288046720` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/expense/` | `add/` | `4/change/` | ✓ V · D | ≈`node_2976091998046864059` ≈`node_14146406745288046720` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/dailysettlementbackupsettings/` | `add/` | `1/change/` | ✓ V · D | ≈`node_18333810108642302716` · [Formtyp 1/2](ui-audit/verwaltung/technik-modelle.webp) |
| `/admin/billing/dailysettlementbackuplog/` | `add/` | `1/change/` | ✓ V · D | ≈`node_18333810108642302716` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/mealsignup/` | `add/` | `18/change/` | ✓ V · D | ≈`node_4119674138745659014` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/mealorder/` | – | `1/change/` | ✓ V · D | ≈`node_4119674138745659014` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/mealbookingoverride/` | – | `1/change/` | ✓ V · D | ≈`node_4119674138745659014` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/mealplanentry/` | `add/` | `1/change/` | ✓ V · D | ≈`node_4119674138745659014` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/drinkentry/` | `add/` | `1/change/` | ✓ V · D | ≈`node_2976091998046864059` ≈`node_14146406745288046720` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/kioskactionauditlog/` | – | `1/change/` | ✓ V · D | ≈`node_18128573611485072060` ≈`node_6517782070082115548` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/settlementrun/` | – | `2/change/` | ✓ V · D | ≈`node_2976091998046864059` ≈`node_14146406745288046720` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/settlement/` | – | `2/change/` | ✓ V · D | ≈`node_2976091998046864059` ≈`node_14146406745288046720` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/dailyshifttemplate/` | `add/` | `1/change/` | ✓ V · D | ≈`node_5766521492612289029` ≈`node_13041789234481847120` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |
| `/admin/billing/shift/` | `add/` | `1/change/` | ✓ V · D | ≈`node_5766521492612289029` ≈`node_13041789234481847120` · [Formtyp 2/2](ui-audit/verwaltung/technik-modelle.webp) |
| `/admin/billing/shiftauditlog/` | – | `1/change/` | ✓ V · D | ≈`node_5766521492612289029` ≈`node_13041789234481847120` · [Listentyp 3/3](ui-audit/verwaltung/technik-lager.webp) |

## Unterlagen, Einwilligungen und Elternportal

### Prüfmatrix für die Unterlagen

Die Matrix folgt den Consent-Routen in `src/billing/urls.py`, den Templates `consent_*` und `kiosk_consent*` einschließlich der Teilvorlagen für Online-Felder, Zeichenfläche und Signaturvorschau sowie den Abläufen in `tests/test_consent_*` und `tests/test_kiosk_consent.py`. Die lokale Datenbank enthielt zusätzlich zum Demo-Lager unter anderem zwei Vertretungen für ein Kind, offene und abgelöste Fassungen, einen Verlauf mit 21 älteren Einreichungen und eine synthetische PDF-Datei. Der Versand lief einmal mit deaktivierter Zustellung und einmal über Djangos lokalen Speicher für Testmails.

✓ bedeutet in Chromium geprüft. Die Zahlen vor **h** (hell) und **d** (dunkel) stehen für die Breite in CSS-Pixeln. Getestet wurden 320×640, 390×844, 568×320, 740×390, 820×1024, 1024×768, 1280×900 und 1440×900. Bei ungestalteten Fehlerantworten gilt die angeforderte Darstellung. ≈ markiert die nächstliegende Vorlage bei fehlendem eigenem Screen. Bei nur einer Vorlage gelten weitere Breiten und Farbmodi als Übertragung des Musters. Die Belege zeigen je Gruppe den aussagekräftigsten Zustand. ✓ ohne Befundnummer bedeutet **akzeptabel**.

**Verwaltung** · Die Routen beginnen mit `/camps/{c}/consent/`, soweit kein führender Schrägstrich angegeben ist. `{v}` steht für die Fassung und `{e}` für die Einreichung.

| Prüfung und Rolle | Route und Zustand | Breite und Theme | Stitch | Erwartung, Beobachtung und Beleg |
|---|---|---|---|---|
| ✓ Leitung | `guardians/` und `rules/?edit={v}` · „Mehr“ und Gruppe Unterlagen | 390h | `node_7644217041665680256` | [Menü](ui-audit/consent/nav-m.webp) geöffnet und gescrollt. Ziele bleiben erreichbar. Escape gibt den Fokus an „Mehr“ zurück. Wechsel zur Prüfliste auch per Touch. |
| ✓ Leitung | `rules/` · neu, Feature aus, Entwurf ungültig und gespeichert | 1440h, 390d | `node_5616989819254477397` `node_13226483473167094407` | [Eingabe](ui-audit/consent/regeln-M.webp) mit beschrifteten Feldern, bei deaktiviertem Modul erscheint der Aktivierungshinweis. Feldgruppen gehen optisch ineinander über, C4. |
| ✓ Leitung | `rules/?edit={v}` · Editor, Pflichtfelder, Reihenfolge | 320h, 390h/d, 820h/d, 1440h | `node_5616989819254477397` `node_11769984229502984125` `node_4515805241276150503` `node_13226483473167094407` | [Feldeditor](ui-audit/consent/feld-T.webp) behält bei 6 → 2 → 6 den Inhalt. Der Fokus springt zum fehlenden Schlüssel. Verschieben speichert die Reihenfolge. Ohne JavaScript lädt der Speicherversuch sechs Felder mit Pflichtfehlern. C4. |
| ✓ Leitung | `rules/` · Fassungen, neue Version, Veröffentlichung, überholter Entwurf | 390h, 820d, 1440h | `node_5616989819254477397` `node_4515805241276150503` | [Fassungsliste](ui-audit/consent/fassung-m.webp) zeigt den Stand. Neue Version angelegt und optionalen Entwurf veröffentlicht. Beim Weitergehen wechselt die Statusbezeichnung, C7. |
| ✓ Leitung | `definitions/{v}/preview/` · veröffentlicht, optional, Pflicht, überholt, Vertretung | 390h/d, 820d, 1440h/d | ≈ `node_5616989819254477397` `node_17330114436683286324` `node_5033639164904405590` `node_17720110256483752280` `node_17666595800671052362` | [Auswirkung](ui-audit/consent/auswirkung-m.webp) vor Veröffentlichung separat lesbar. [Vorschau](ui-audit/consent/vorschau-m.webp) weicht im Status und im Seitenrand ab, C7 und C9. |
| ✓ Leitung | `overview/` · alle, Filter „Fehlt“, „Ungeklärt“ ohne Treffer, drei Seiten | 320d, 390h, 820h/d, 1440h | `node_7295479631302113642` `node_3538759087646945961` `node_18117650747690445182` `node_15146297739789477120` | [Mobile Karten](ui-audit/consent/liste-m.webp) passen in die Breite, Weiterblättern bis zur letzten Seite funktioniert. Die Statuswerte sind schwer vergleichbar, C6. |
| ✓ Leitung | `paper/` · eigener Scan und geprüfte Vertretung, Übernahme in die Prüfliste | 320d, 390h, 820h/d, 1440h | ≈ `node_7295479631302113642` `node_18117650747690445182` | [Erfassung](ui-audit/consent/papier-m.webp) und [Vertretungsnachweis](ui-audit/consent/vertreterpapier-T.webp) zeigen Rolle und Zuordnung. Felder und Außenrand folgen unterschiedlichen Rastern, C4 und C9. |
| ✓ Leitung | `paper/` · Textdatei, unpassende Rolle (400), doppelt (409), Funktion aus (403) | 390h, 820d, 1440h | ≈ `node_686606308070756306` `node_15054556745242121052` | [Dateifehler](ui-audit/consent/scan-err-m.webp) erscheint weit oberhalb des Uploads. Die übrigen Fehler verlieren den Seitenrahmen, C3. |
| ✓ Leitung | `submissions/` · leer, gefüllt, Filter, Folgeseite, Altlink `rules/?status=submitted&page=1` | 320d, 390h, 820h/d, 1440h | `node_10419971919089171800` `node_2712849890640404862` | [Kennzahlen](ui-audit/consent/pruefung-m.webp) wechseln von vier auf zwei Spalten. Vor und zurück geblättert, Altlink übernimmt Filter und Seite. |
| ✓ Leitung | `submissions/` · Details, Scan, Signatur, Antworten, `?history={e}&history_page=2`, abgelöste Version | 320h, 390h, 820d | `node_10419971919089171800` `node_2712849890640404862` | [Verlauf mit Zeichnung](ui-audit/consent/verlauf-m.webp) und zweite Verlaufsseite erreichbar, Aufklappen per Enter, Leertaste und Touch. [Abgelöste Fassung](ui-audit/consent/abgeloest-m.webp) ohne Entscheidungsbuttons, aber mit aktiv wirkendem Status, C7. |
| ✓ Leitung | `review/{e}/` · Freigabe, Rückgabe mit und ohne Grund, parallele Prüfung | 390h, 1440d | `node_2712849890640404862` `node_4655760098359241197` | Nach Freigabe [Fokus auf der nächsten Karte](ui-audit/consent/freigabe-m.webp). Ohne Grund bzw. bei veraltetem Stand fehlen Korrekturweg und Navigation, C3. |
| ✓ Editor | `submissions/` → `/login/` | 390h | ≈ `node_3765208795769440323` | [Anmeldung](ui-audit/consent/editor.webp) ohne geschützte Prüfdaten. Erwartete Rollenbegrenzung. |
| ✓ Leitung | `/consent/rules/{v}/pdf/` und `submissions/{e}/attachment/` | 390h | ≈ `node_10419971919089171800` `node_2712849890640404862` | [Dateilinks](ui-audit/consent/offen-m.webp) aus Vorschau und Prüfdetail ausgelöst. Beide Downloads vollständig, PDF mit gültiger Dateikennung. Kein eigener Dialog. |
| ✓ Leitung | `guardians/` · leer, Kontakte mit und ohne E-Mail, ungültiges Kind, Prüfnachweis | 320h, 390h/d, 820h/d, 1024h, 1280h, 1440h | `node_5512100478681399848` `node_11881261463528931085` `node_9975721103584699336` `node_6263174815733508416` | [Kontaktkarte](ui-audit/consent/offenerkontakt-m.webp) mit Prüfgrundlage, lange Testadresse bricht bei 320 um. Kind schwer zuzuordnen, ein Leerzeichen als Prüfgrund führt zu 400, C2 und C3. |
| ✓ Leitung | `guardians/` · senden, Versandfehler, erneuern während Sperrfrist, beide Widerrufe | 390h, 1440d | `node_5512100478681399848` `node_11881261463528931085` `node_9975721103584699336` | [Aktiver Zugang](ui-audit/consent/zugang-m.webp) mit zwei ähnlich wirkenden Widerrufen. Bestätigung fehlt, Fehler wie Erfolg eingefärbt, C1 und C2. |

**Elternportal** · Alle Pfade in diesem Block beginnen mit `/guardian/`.

| Prüfung und Rolle | Route und Zustand | Breite und Theme | Stitch | Erwartung, Beobachtung und Beleg |
|---|---|---|---|---|
| ✓ Gast | `access/code/` · leer, falsch formatiert, verbraucht, gültig, Aufruf von `portal/` ohne Sitzung | 320h, 390h/d, 820h/d, 1440d | `node_17891227097102199865` `node_1877829302933209739` | Ohne Sitzung führt die Route zum [Codeformular](ui-audit/consent/code-m.webp). Formatfehler erscheinen rot. Beim verbrauchten Code weichen Statusfarbe und Bannerbreite ab, C1 und C9. |
| ✓ Gast | `access/code/` · Darstellung und hoher Kontrast | 320h | ≈ `node_17891227097102199865` | [Darstellung](ui-audit/consent/kontrast-s.webp) per Tastatur umgeschaltet. Zustand und Fokus sichtbar. Escape schließt das Menü und stellt den Fokus wieder her. |
| ✓ Gast | `access/code/` · Installation für Computer, Android und iPhone | 390h, 568h, 740d | `node_15565797096014379294` `node_9896575864162737944` | [Dialog](ui-audit/consent/install-Q.webp) bei 740×390 zentriert, 560×336, Textbutton 94×44. Escape und Schaltfläche schließen. Bei geringer Höhe scrollt der Kopf mit, C10. |
| ✓ Eingeladene Person | `access/{ticket}/link/{token}/` → `access/confirm/` · gültig, bestätigt, erneut aufgerufen | 390h/d, 1440d | ≈ `node_3558716968095084518` `node_15657835658185943526` `node_7295479631302113912` `node_17193236429627533159` | [Zwischenschritt](ui-audit/consent/weiter-m.webp) vor geschützten Angaben. Erst Bestätigung öffnet die Erklärung. Wiederverwendung führt zum Codeformular. |
| ✓ Vertretung | `portal/` · Korrektur mit Vorbelegung, nur Upload, nur Online-Felder, Wahl zwischen beiden | 320h, 390h, 1440h | `node_3558716968095084518` `node_7295479631302113912` `node_468396720640899672` | [Grund und gespeicherte Antworten](ui-audit/consent/portal-m.webp) lesbar. Die Rückgabe ist schwach hervorgehoben. Die Kartenabstände addieren sich, C5 und C9. |
| ✓ Vertretung | `portal/submit/` · fehlendes Pflichtfeld, ungültige Datei (422), gemischte Eingabe (400), parallele Abgabe (409) | 390h, 820d | `node_686606308070756306` | [Übersicht](ui-audit/consent/correction-m.webp) nimmt den Fokus an, Link springt zum Eingabefeld, Testvermerk bleibt erhalten. Bei Misch- und Konfliktfällen fehlt die Formularseite, C1 und C3. |
| ✓ Vertretungen | `portal/` · nach Korrektur, Upload, in Prüfung, freigegeben, zweiter Kontakt | 320h, 390h/d, 820d, 1440d | `node_18139744515992162277` `node_3558716968095084518` `node_15657835658185943526` `node_17193236429627533159` | [Eingang](ui-audit/consent/eingereicht-T.webp) und Freigabe sperren erneutes Absenden. Zweiter Kontakt sieht keine fremden Antworten. Beschriftung und Raster siehe C7 und C9. |
| ✓ Vertretung | `portal/pdf/{v}/` und `portal/pdf/{v}/download/` · Vorschau und Download | 320h, 390h, 740d, 1280h, 1440h | `node_2394405213725881337` `node_4915787434970913159` | [Hochformat](ui-audit/consent/viewer-s.webp) und [Querformat](ui-audit/consent/viewer-Q.webp) zentriert. Inhalt scrollt im Rahmen, Schließen bleibt sichtbar. Escape und Klick geben den Fokus an „PDF ansehen“ zurück. Download erfolgreich. |

**Kioske** · P steht für `/kiosk/consent/`, Z für `/central/kiosk/consent/`. Beide verwenden dieselben Unterlagen- und Einstellungsvorlagen.

| Prüfung und Rolle | Route und Zustand | Breite und Theme | Stitch | Erwartung, Beobachtung und Beleg |
|---|---|---|---|---|
| ✓ Erwachsener | P · deaktiviert, keine Veröffentlichung, offene Pflicht nach Aufruf von `/kiosk/`, Freigabe | 320h, 390h, 1440d | `node_1254069492453958641` ≈ `node_17051829235404915629` | [Pflichtansicht](ui-audit/consent/k-pflicht-m.webp) lässt Abmeldung und Einstellungen zu. Nach der [Freigabe](ui-audit/consent/k-frei-m.webp) sind Kiosk und Navigation wieder da. Deaktivierter Direktaufruf ohne Rahmen, C3. |
| ✓ Kind | Z · Sperre ab `/central/kiosk/`, ausstehende Vertretung, offline unterschriebener Nachweis | 390h/d, 820d, 1024h | `node_1254069492453958641` `node_12433599128606373920` `node_3897917649478894206` `node_11514993700084923612` | [Upload](ui-audit/consent/vertretung-Tm.webp) trennt die Vertretung von der eingeloggten Person. Signaturname und PDF eingereicht. Danach „In Prüfung“. |
| ✓ Erwachsener | P · Bestätigung, Formular oder Datei, ungültige Antworten und Datei, Rückgabe und Korrektur | 390h/d, 1440d | `node_12433599128606373920` `node_3897917649478894206` `node_11514993700084923612` | [Rückgabe](ui-audit/consent/k-korrektur-m.webp) mit Text und erneutem Formular. Korrektur und gültiger PDF-Upload gelangen zur Leitung. Bei Fehlern fehlt die Orientierung, C4 und C5. |
| ✓ Angehörige und Person ohne Geburtsdatum | P · freiwillig, langer Regeltext, ungeklärte Pflicht | 320h/d | `node_1254069492453958641` ≈ `node_11514993700084923612` | [Lange Hinweise](ui-audit/consent/leser-s.webp) im 384 px hohen Lesebereich mit 1.760 px Inhalt per Rad und Ende-Taste bis zum letzten Satz gescrollt. Ungeklärte Vertretung ohne Abgabefeld. |
| ✓ Erwachsener, Angehörige, Kind | P und Z · `settings/` leer und mit Auswahl, große und kompakte Darstellung | 320h, 390h, 820d, 1024h | `node_4322434294431513833` | [Lesbarkeit](ui-audit/consent/k-einst-m.webp) gespeichert. Zurück bei den Regeln wächst Schrift/Zeilenhöhe von 15/24 auf 18/33,3 px. Der Kartenabstand sinkt von 16 auf 10,4 px. |
| ✓ Angehörige, Kind, Erwachsener | P und Z · `settings/` mit aufgeklappter Unterschrift, Zurücksetzen und Absenden | 320h, 390h, 820d | `node_4322434294431513833` | [Zeichenfläche](ui-audit/consent/touch-tick-m.webp) per Touch und Maus geprüft, zentrale Abgabe anschließend in der Verwaltung geöffnet. Ohne JavaScript führt der Alternativlink zur Checkbox. Freigabe des Buttons optisch unklar, C8. |
| ✓ Erwachsener und Kind | P und Z · `rules/{v}/pdf/` und `submissions/{e}/attachment/` | P 390h/d, Z 390h und 820h/d | `node_1254069492453958641` ≈ `node_2609972016635947890` | [Regel-PDF](ui-audit/consent/k-regeln-T.webp) in beiden Modi mit Status 200 und PDF-Kennung. Links und eigene Anhänge in beiden Modi heruntergeladen. Die zuvor privat eingereichte Datei ist auch zentral für dieselbe Person erreichbar. |

### Befunde und Prioritäten bei Unterlagen

**C1 · relevant · Fehler und Erfolg sehen gleich aus.** Die Vorlagen für Versand und Elternformular trennen Fehler und Erfolg durch Signalfläche, Symbol und Text. [Versand gescheitert](ui-audit/consent/versand-err-m.webp) und [Versand erfolgreich](ui-audit/consent/versand-ok-m.webp) nutzen beide `#075E45` auf `#ECFDF3`. In Dunkel gilt für [verbrauchten Zugang](ui-audit/consent/portal-banner-D.webp), Sperrfrist und Erfolgsbestätigung `#6BD7A3` auf `#193A2D`. Der Schriftkontrast ist mit 7,39∶1 bzw. 7,05∶1 gut. Die falsche Bedeutung entsteht durch die grüne Grundregel für `.message` in `app-v8.css` (Zeilen 2574 und 3854). Beim selben Pflichtfehler ist die [Übersicht grün](ui-audit/consent/correction-m.webp) und die [Feldmeldung rot](ui-audit/consent/feldfehler-m.webp). Meldungsarten zentral pro Theme mit eigenen Farbpaaren und passenden Symbolen auszeichnen. Die funktionierende Fokuskette beibehalten.

**C2 · relevant · Zuordnung und Widerruf sind schwer auseinanderzuhalten.** Die Vorlage `node_5512100478681399848` bietet eine Auswahl mit Namen und Lager sowie einen ausdrücklichen Widerruf mit Abbruchmöglichkeit. Das [Feld „Kind“](ui-audit/consent/kindfehler-m.webp) erwartet eine interne Nummer. Die Meldung zur ungültigen Nummer liegt 14 px unter dem vorherigen Auswahlfeld und 28 px über „Kind“. Eine nach Lager und Personentyp begrenzte Namensauswahl mit Fehler direkt am Feld würde Verwechslungen vermeiden. Auf der [Kontaktkarte](ui-audit/consent/zugang-m.webp) stehen „Zugang widerrufen“ und „Zuordnung widerrufen“ bei 390 px als gleich gestaltete neutrale Buttons von 320×44 px mit 14 px Abstand untereinander. Beide lösten bei Enter sofort den Widerruf aus. Den einzelnen Zugang und die gesamte Zuordnung getrennt gruppieren, jeweils Folge und Geltungsbereich nennen und vor Ausführung eine eindeutige Bestätigung mit Abbrechen anbieten.

**C3 · relevant · Fehler unterbrechen den Arbeitsablauf.** Die [Rückgabe ohne Grund](ui-audit/consent/rueckgabe-vor-m.webp) führt zu [unformatiertem Text](ui-audit/consent/rueckgabe-nach-m.webp) mit 8 px Browser-Rand. Auch die leere Prüfgrundlage, die falsche Nachweisrolle, Antworten zusammen mit einer Datei, doppelte Abgabe, veraltete Prüfung und deaktivierte Funktion liefern reine Fehlerseiten ohne Rückweg. Die Statuscodes sind sachgerecht. Im [Scanformular](ui-audit/consent/scan-err-m.webp) erscheint `['Erlaubt sind PDF-, JPEG- und PNG-Dateien.']` als einfache Textzeile bei y = 337, das Dateilabel erst bei y = 855. Person und Fassung sind zurückgesetzt. Fehler auf der Seite am auslösenden Feld anzeigen, Listen als Text ausgeben und zulässige Eingaben erhalten. Für Konflikte eine Aktion zum Neuladen und für gesperrte Funktionen einen sicheren Rückweg anbieten. Bei neuen Dateiversuchen die erneute Auswahl erklären.

**C4 · relevant · Beschriftungen stehen zwischen den Feldern.** `node_4515805241276150503` gruppiert Feld und Label mit 4 px, Gruppen mit 16 px und Abschnitte mit 24 px. Im [Editor](ui-audit/consent/regeln-M.webp) endet „Titel“ bei y = 432,4, „Regeltext“ beginnt bei y = 434,4. Am Desktop ebenfalls nur 2 px (358,5 → 360,5). Das zugehörige Feld folgt 2,5 px unter seinem Label. Im [Papierformular](ui-audit/consent/papier-m.webp) beträgt jeder Abstand 14 px, auch zwischen verschiedenen Gruppen. `includes/consent_online_fields.html`, Kiosk- und Papierformular sollten Label, Eingabe, Hinweis und Fehler jeweils zusammenfassen. Übergeordnete Abschnitte für Grunddaten, Geltungsbereich und Online-Felder mit größerem Abstand absetzen.

**C5 · relevant · Kioskfehler bleiben unter dem sichtbaren Bereich.** Nach einer ungültigen Antwort in der zweiten Karte landet der [erste Bildausschnitt](ui-audit/consent/k-online-err-M.webp) bei 390×844 wieder bei Scrollposition 0 mit Fokus auf `body`. Die [Fehlermeldung](ui-audit/consent/k-online-fehler-M.webp) beginnt erst bei y = 1.245 und wirkt mit 15 px in `#C1C6D3` wie ein normaler Hinweis. Auch der [Dateifehler](ui-audit/consent/k-upload-fehler-M.webp) und der [Korrekturgrund](ui-audit/consent/k-korrektur-m.webp) sind schwach hervorgehoben. Im [Elternportal](ui-audit/consent/portal-m.webp) fehlt der markante Korrekturblock aus `node_468396720640899672`. Nach ungültigem POST eine fokussierte Übersicht mit Feldlinks wie im Elternformular oder Fokus am ersten Fehler verwenden. Status und Rückgabegrund in beiden Ansichten als zusammenhängenden Warnhinweis vor die Bearbeitung setzen.

**C6 · relevant · In der Unterlagenübersicht lassen sich offene Pflichten schwer vergleichen.** `node_7295479631302113642` ordnet Rolle, Status und Warnungen in Spalten, `node_18117650747690445182` nutzt Statuskennzeichen in Karten. In der [Desktopansicht](ui-audit/consent/liste-d.webp) stehen in einer 1.078 px breiten Karte fünf je 45 px hohe Absätze direkt untereinander. „Fehlt“ und „Nicht erforderlich“ erscheinen beide in 15 px, `#414751` und mit wechselnder horizontaler Position. Pro Person sind verschiedene Fassungen möglich. Daher die flexiblen Karten beibehalten, darin Fassung, Rolle und Status auf Desktop spaltenweise ausrichten. Mobil mit 8–12 px Abstand pro Anforderung und einem beschrifteten Status wie in der Prüfliste arbeiten.

**C7 · geringfügig · Status und Überschrift widersprechen dem Kontext.** [Veröffentlicht](ui-audit/consent/fassung-m.webp) wird in der [Vorschau](ui-audit/consent/vorschau-m.webp) zu „Entwurfsvorschau“, die Feldtypen erscheinen als `textarea` und `checkbox`. Eine [abgelöste Fassung](ui-audit/consent/abgeloest-m.webp) trägt weiterhin das gelbe „In Prüfung“, obwohl die Leitung sie nicht mehr prüfen kann. Eine [zweite Vertretung](ui-audit/consent/anderer-D.webp) liest „Deine Einreichung“ zu einer Abgabe des ersten Kontakts. Dessen Antworten bleiben korrekt verborgen. Den tatsächlichen Versionsstatus und lokalisierte Feldtypen ausgeben, ersetzte Fassungen am Status markieren und bei anderem Kontakt neutral „Stand der Einreichung“ nennen.

**C8 · relevant · Die Unterschrift zeigt keinen erkennbaren Wechsel zur Freigabe.** `node_4322434294431513833` schwächt die inaktive Aktion sichtbar ab. [Vor Zeichnung und Bestätigung](ui-audit/consent/touch-off-m.webp) und [danach](ui-audit/consent/touch-tick-m.webp) ist der Button bei 390 px gleich blau (`#004480`, Deckkraft 1, Mauszeiger `pointer`, 300×44 px). Das Zurücksetzen sperrt ihn technisch korrekt. Die Zeichenfläche ist 300×91 px groß, im Entwurf 160 px hoch. Der einzeilige Aufklappbereich ist 22,5 px hoch, der Alternativlink 18 px und nur 2 px vom Absenden entfernt. Den deaktivierten Zustand mit erkennbarer Tonstufe und Hinweis zu den Voraussetzungen kennzeichnen. Zeichenfläche vergrößern und Bedienelemente mit eigenem Abstand und möglichst 44 px hoher Trefferfläche versehen. Die Bestätigung ohne Zeichnung bleibt eine wichtige Alternative.

**C9 · geringfügig · Seitenränder und Meldungen verlassen das Raster.** Bei 390 px hat die [Prüfliste](ui-audit/consent/pruefung-m.webp) 16 px Rand, [Papiernachweis](ui-audit/consent/papier-m.webp) und [Vorschau](ui-audit/consent/vorschau-m.webp) nur 8 px. Der Unterschied besteht bis 560 px. Bei 561 px haben alle drei 12 px. Die Sonderregel in `admin-redesign.css` (Zeile 1408) erfasst `.consent-review`. Die beiden Ausnahmen verwenden ein zweites `main` im vorhandenen Hauptbereich. Beide auf einen gemeinsamen Inhaltscontainer mit nur einer Hauptregion umstellen. Im [Elternbereich auf dem Desktop](ui-audit/consent/portal-banner-D.webp) beginnt die 1.180 px breite Meldung bei x = 130, die 600 px breite Karte bei x = 420. Auf dem [Tablet](ui-audit/consent/eingereicht-T.webp) sind es 788 gegenüber 600 px, mobil bündig 366 px. Zwischen benachbarten Karten addieren sich `gap: 16px` und `.panel + .panel` mit 24 px auf 40 px, gegenüber 16 px in `node_18139744515992162277`. Meldungen an der Lesespalte ausrichten und nur eine Abstandsregel im Kartenstapel nutzen.

**C10 · geringfügig · Installationshilfe verliert beim Scrollen die Schließen-Schaltfläche.** Mit iPhone-Kennung in Chromium und 568×320 px ist der [Dialogkopf anfangs sichtbar](ui-audit/consent/mobile-start-i.webp). Bei 424 px Inhaltshöhe und 286 px Innenhöhe verschwindet „Schließen“ [am Ende der Anleitung](ui-audit/consent/mobile-klein-i.webp) vollständig bei y = −52 bis −8. Zurückscrollen und Antippen funktioniert. Kopf mit Schließen oben rechts im gemeinsamen Dialograhmen halten und nur die Anleitung scrollen lassen. Die gerätespezifische Anleitung ist sinnvoll.

**Akzeptabel und beibehalten.** Der PDF-Rahmen ist bei 1280×900 mit 960×868 px etwas breiter als die 896 px aus `node_2394405213725881337`. Er bleibt zentriert mit 16 px vertikalem Rand, im Querformat bei 740×390 mit 708×374 px und auf 320×640 mit 304×624 px. Das Schließen-Ziel misst jeweils 44×44 px. Die zusätzliche Breite hilft der Lesbarkeit. Überprüft wurden auch die Tab-Reihenfolge in sechs Abläufen und die Umbrüche von Regeln, Papier und Prüfliste an 559/560/561, 767/768, 1023/1024 und 1100/1101 px. Es gab keinen horizontalen Überlauf des Dokuments. Die Touch-Prüfung verwendete Chromium-Emulation. Nach einem Zeichenstrich löste ein früher Tipp auf die Bestätigung bei 650 ms kein Klickereignis aus. Beim zweiten Tipp und nach 1.650 ms funktionierte es. Auf echter Hardware nachprüfen, bevor daraus ein eigener Fehler abgeleitet wird.

## Kiosk

### Prüfumfang und Leseschlüssel

Die Routen in `src/billing/urls.py`, die Vorlagen `billing/kiosk_*.html`, ihre Includes und die Dialogsteuerung in `kiosk_base.html` und `contextual-dialog.js` bilden das Inventar. Ergänzt wurden die Zustände aus den E2E-Fällen zu PIN, Profil, Förderung, Wartung, Saldo, Sitzungsende und mobilen Dialogen. Unterlagen und Vertretungslinks stehen im Abschnitt zu Einwilligungen. Die hier geprüften Partnervollmachten sind ein eigener Ablauf.

Die Tabellen verwenden **P** für `/kiosk/` und **Z** für `/central/kiosk/`. Die Schreibweise `P/login/` meint also `/kiosk/login/`, `P / Z +` bezeichnet einen unter beiden Basispfaden verfügbaren Restpfad. **Gast** hat noch keinen Lagerzugang, **Zugang** hat die Lager-PIN eingegeben, **Haupt** ist persönlich angemeldet. Jugend und Begleitung sind eigene Testkonten. Bei `/help/` bezeichnen P und Z den Einstieg. Formulare und Dialoge auf der Startseite behalten deren Pfad, soweit keine andere Zielroute angegeben ist.

**✓** bedeutet im Browser geprüft, **×** einen belegten Blocker. **≈** kennzeichnet ein übertragenes Muster mit unsicherer Detailzuordnung. Die IDs gehören zum oben genannten Stitch-Projekt. Bei älteren Vorlagen gelten die jüngeren Ablaufentscheidungen im [Stitch-Review](stitch-review/README.md), insbesondere beim mehrstufigen Antrag, beim PIN-Feld und bei der mobilen Reihenfolge. Die verlinkten Aufnahmen zeigen repräsentative Zustände. Synthetische Beträge, Namen, Freigaben und Listenlängen variieren zwischen den Prüfläufen. Aufnahmen mit der ganzen Seite können länger als der angegebene Viewport sein. Graue Masken verdecken lokale Zugangsdaten, Zahlungszeilen und die Fußzeilensignatur.

**S** 320×568 · **M** 390×844 · **Q** 844×390 · **T** 768×1024 · **W** 1024×768 · **L** 1280×900 · **D** 1440×960. **h** hell, **d** dunkel, **+** hoher Kontrast, **–** ohne App-Theme. Bei der Breitenprobe beträgt die Höhe 800 CSS-Pixel. Maße sind gerundet.

### Lagerzugang, Anmeldung und Wiederherstellung

| Status | Oberfläche und Zustand | Route · Rolle | Browserproben | Stitch | Ergebnis und Beleg |
|---|---|---|---|---|---|
| ✓ | Start, gemeinsame PIN, Tasten, Leeren, Löschen | `/ → P/access/ · Z/access/` · Gast | P Mh, Md · Z Td | `node_13480959153368497197` | Eigener Schritt vor der Personenauswahl. K9 [Bild](ui-audit/kiosk/access.webp) |
| ✓ | Falsche Lager-PIN und fehlendes aktives Lager | `P/access/ · Z/access/` · Gast | P Mh · Z Td | `node_13480959153368497197` ≈`node_11569550914788626337` | Eigene Fehlermeldung. Bei HTTP 503 entfällt das Formular. [1](ui-audit/kiosk/access-bad.webp) [2](ui-audit/kiosk/unavailable.webp) |
| ✓ | Darstellung öffnen und mit Escape schließen | `P/access/ · P/login/ · P/profile/{id}/` · Gast / Zugang / Haupt | P Mh, Md, Lh | ≈`node_6078964362253997589` | Schalter und Schließen geprüft. Weiterer Zugang im Desktop-Profil. [Bild](ui-audit/kiosk/appearance.webp) |
| ✓ | Lokale Testzugänge, aufklappen, Login auslösen | `P/access/ → P/login/` · Gast / Zugang | P Md, Mh | `node_2143252953634047373` | Beide Testeinstiege funktionieren. Getrennte Kopierflächen. [Bild](ui-audit/kiosk/demo-login-scroll.webp) |
| ✓ | Persönliche PIN, Auswahl, ausklappbare Hilfe und Sprunglink | `P/login/ · Z/login/` · Zugang | P Mh, Qd, Md, Lh · Z Td | `node_10537470429176962305` `node_13581475583690490387` | 8 px bis zum Tastenfeld, 56 px hohe Tasten. Zweispaltig im Querformat. [1](ui-audit/kiosk/auth.webp) [2](ui-audit/kiosk/authq.webp) |
| ✓ | Falsche PIN, noch keine PIN, zeitweise gesperrt | `P/login/` · Zugang | P Md | `node_13581475583690490387` ≈`node_11569550914788626337` | Rote Hinweise, bei falscher PIN springt der Fokus ins Feld. [Bild](ui-audit/kiosk/auth-bad.webp) |
| ✓ | Registrierung öffnen, Person leer oder ausgefüllt, schließen | `P/login/` · Zugang | P Mh, Sd, Lh | `node_12925142815783956664` `node_9187697359748313423` | Mobil Vollbild, auf S 137 px interner Scrollweg, L 560 px breit. Rückfokus am Einstieg. [Bild](ui-audit/kiosk/reg1.webp) |
| ✓ | Anreise, Abreise, Frühanreise, Tarif, Ermäßigung und PIN | `P/login/` · Zugang | P Mh | `node_12925142815783956664` | Mehrstufige Führung sinnvoll. K2 [1](ui-audit/kiosk/reg3.webp) [2](ui-audit/kiosk/reg2early.webp) |
| ✓ | PIN ungleich oder zu kurz, korrigiert absenden | `P/register/ → P/login/` · Zugang | P Lh, Mh | ≈`node_12925142815783956664` | HTTP 400 und Erfolgsrückkehr geprüft. K1, K2, C1 [1](ui-audit/kiosk/reg-err-tab-l.webp) [2](ui-audit/kiosk/reg-length.webp) |
| ✓ | PIN anfordern, leer absenden, Person auswählen | `P/pin/recovery/ · Z/pin/recovery/` · Zugang | P Mh · Z Td | `node_8186721498304609972` | Erklärung, Alternativen und Fehler erkennbar. K9 [Bild](ui-audit/kiosk/p-recover-err.webp) |
| ✓ | Versandhinweis | `P/pin/recovery/sent/ · Z/pin/recovery/sent/` · Zugang | Z Td · P Mh | `node_14967820863938712909` | Neutrale Bestätigung. Kein externer Versand. [Bild](ui-audit/kiosk/c-sent.webp) |
| ✓ | Neue PIN, Wiederholungsfehler, Erfolg | `P/pin/recovery/confirm/{token}/ · Z/pin/recovery/confirm/{token}/` · Zugang | P Mh · Z Td | `node_5944567689354394974` | Lokaler Einmallink, Validierung und Rückkehr zur Anmeldung. [Bild](ui-audit/kiosk/recover-confirm-err.webp) |
| ✓ | Ungültiger Link | `P/pin/recovery/confirm/{token}/ · Z/pin/recovery/confirm/{token}/` · Zugang | P Mh · Z Td | `node_12848238334024344838` | Eigenständiger Hinweis mit Rückweg. [Bild](ui-audit/kiosk/p-invalid.webp) |

### Start, Menü, Sitzung und Lagerphasen

| Status | Oberfläche und Zustand | Route · Rolle | Browserproben | Stitch | Ergebnis und Beleg |
|---|---|---|---|---|---|
| ✓ | Privater Start, kurze Liste, zwei Hinweise, Einladung, Scrollende | `P` · Haupt | P Mh, Sd, Md, Qh, Th, Dh, Ld | `node_9942821016988884108` `node_7988925493297571105` `node_7616560706951260963` `node_17306389401957674012` | Saldo vor Hinweisen, danach offene Entscheidungen und Buchungen. K4 [1](ui-audit/kiosk/view-m.webp) [2](ui-audit/kiosk/hints-m-scroll.webp) [3](ui-audit/kiosk/view-d.webp) |
| ✓ | Privater Start im Breitenwechsel | `P` · Haupt | P 781h, 360d, 767h, 768h, 780h, 1023h, 1024h, 1280h | `node_14884215242510420494` `node_9219086873668139896` `node_7616560706951260963` | Bis 780 px Fußnavigation, ab 781 px Bereiche im Kopf. Kein Dokumentüberlauf. [Bild](ui-audit/kiosk/break781.webp) |
| ✓ | Zentraler Start und Buchungsraster | `Z` · Haupt | Z Wh, Md, Th, Td | `node_17396671385462785341` `node_8474225942062131429` `node_12983891831494455098` `node_6671429459441026653` | Sichtbarer Timer. Buchung und Aufgaben teilen sich den verfügbaren Platz. [1](ui-audit/kiosk/central-w.webp) [2](ui-audit/kiosk/central-m.webp) |
| ✓ | Eigenes Jugendkonto und Begleitung | `P / Z` · Jugend / Begleitung | Z Md · P Wh, Mh | ≈`node_9942821016988884108` ≈`node_17396671385462785341` | Eigenständige Anrede und Rollenhinweis. Langer Name vergrößert den Kopf. [Bild](ui-audit/kiosk/c-comp-home.webp) |
| ✓ | Mehr, Bereiche und Darstellung bei normaler sowie kurzer Höhe | `P/#menu · Z` · Haupt | P Mh, Qd, Dh, Sh · Z Wh, Md | `node_6078964362253997589` `node_7620366190602158642` | Auf M bleibt der Kopf sichtbar, auf Q scrollt er mit. K3 [1](ui-audit/kiosk/more-scroll.webp) [2](ui-audit/kiosk/menu-short-scroll.webp) |
| ✓ | Hoher Kontrast ein und aus, Schalter und Startseite | `P/#menu → P` · Haupt | P Md+ | `node_6078964362253997589` ≈`node_926959457766211818` | Zustand mit Text und Schieber dargestellt. [Bild](ui-audit/kiosk/more-contrast.webp) |
| ✓ | Menü und Buchungsziel der Begleitperson | `P / Z` · Begleitung | P Wh · Z Md | ≈`node_6078964362253997589` ≈`node_13990773485673246973` | Reduzierte Verwaltungsoptionen, eigener Buchungseinstieg. [Bild](ui-audit/kiosk/p-comp-menu.webp) |
| ✓ | Fußnavigation, Essen, Dienste, Mehr, Escape und Tab | `P/#essen → P/shifts/ → P/#menu` · Haupt | P Mh | `node_6078964362253997589` `node_9942821016988884108` | Lokaler Dialog schließt zum Auslöser. Beim Seitenwechsel K10. [Bild](ui-audit/kiosk/menu-return-tab.webp) |
| ✓ | Installationsanleitung über Mehr | `P/#menu` · Haupt | P Mh | `node_15565797096014379294` | Browseranleitung öffnet und schließt. Keine Installation ausgeführt. [Bild](ui-audit/kiosk/install.webp) |
| ✓ | Kontakt zur Lagerleitung | `P/#menu` · Haupt | P Md | ≈`node_7620366190602158642` | Eigener kompakter Dialog, 359 px breit. K3 [Bild](ui-audit/kiosk/contact.webp) |
| ✓ | Eigene PIN ändern, ungleiche Wiederholung | `P/#menu → P` · Haupt | P Qd, Mh | ≈`node_5944567689354394974` | Kopf und X im kurzen Fenster erreichbar. Bei Fehlern öffnet sich der Dialog modal. [Bild](ui-audit/kiosk/pin-short-scroll.webp) |
| ✓ | Zentraler Countdown, Warnung, Tab, Ablauf | `Z → Z/logout/ → Z/login/` · Haupt | Z Wd | `node_11492554210435306570` ≈`node_13441872588048407175` | Warnstufen und Neustart bei Tab. Nach Inaktivität zurück zum Login. [Bild](ui-audit/kiosk/central-urgent.webp) |
| ✓ | Countdown im geöffneten Check-in | `Z → Z/login/` · Haupt | Z Td | ≈`node_12983891831494455098` ≈`node_10085656941139113751` | Zeit läuft verdeckt ab. K5 [1](ui-audit/kiosk/timer-cover.webp) [2](ui-audit/kiosk/timer-dialog-out.webp) |
| ✓ | Abmelden am privaten Gerät | `P/logout/ → P/login/` · Haupt | P Mh | ≈`node_10537470429176962305` | Rückkehr zur Personenauswahl. [Bild](ui-audit/kiosk/p-logout.webp) |
| ✓ | Vorlager, Anmeldung, Countdown und Menü | `P/login/ → P · Z/login/ → Z` · Zugang / Haupt | P Mh · Z Wd | `node_17202159709884474366` `node_10537470429176962305` | Vorlaufzeit und verfügbare Vorbereitung statt laufender Buchungsansicht. [Bild](ui-audit/kiosk/p-pre.webp) |
| ✓ | Vorlager, Frühstück, Abend, Begleitperson | `P / Z` · Haupt / Begleitung | Z Wd, Md · P Mh | `node_17202159709884474366` ≈`node_4476347352726241374` `node_6104304352916636253` | Vorbestellung erreichbar, Auslagen-Direktpfad der Begleitung führt zum Start. K8 [Bild](ui-audit/kiosk/c-pre-cal.webp) |
| ✓ | Check-in innerhalb und außerhalb des Zeitfensters | `P` · Haupt | P Mh | `node_17202159709884474366` `node_10085656941139113751` ≈`node_804728258671490810` | Bei einem Tag Vorlauf und zwei Tagen Nachlauf möglich. Bei fünf Tagen Vorlauf und zehn Tagen Nachlauf entfällt die Karte. [Bild](ui-audit/kiosk/pre1-scroll.webp) |
| ✓ | Nachlager mit Abschluss, Archiv, Menü, Spende und Auslagen | `P / Z` · Haupt | P Mh, Lh · Z Wd, Mh | `node_804728258671490810` `node_17322186413626069668` | Archiv erst nach Aufklappen. Zentraler Kopf bricht mit Timer um. K3 [1](ui-audit/kiosk/p-post-archive.webp) [2](ui-audit/kiosk/c-post.webp) |
| ✓ | Nachlager, noch kein Abschluss, eingeschränkte Aktionen | `P/shifts/ · P/shared-expenses/request/ → P` · Haupt | P Mh | ≈`node_804728258671490810` | Aktueller Stand als Ersatz, gesperrte Direktpfade zurück zum Start. C1 [Bild](ui-audit/kiosk/post-shifts.webp) |
| ✓ | Nachlager, Anmeldung und Begleitung | `Z/login/ → Z · Z/partners/` · Begleitung | Z Md | ≈`node_804728258671490810` ≈`node_17311508357282354966` | Selbstregistrierung entfällt, die Begleitung hat keine eigene Rechnung. [Bild](ui-audit/kiosk/post-comp.webp) |
| ✓ | Deaktivierte Module und reduzierte Menüs | `P / Z` · Haupt | P Md · Z Mh | `node_17780404481862872281` `node_8836896407049284390` | Buchungsflächen entfallen. Bestehende Belege und Freigaben bleiben zugänglich. [Bild](ui-audit/kiosk/p-off.webp) |
| ✓ | Direkteinstieg bei gesperrten Diensten oder Auslagen | `P / Z + shifts/ · shared-expenses/request/` · Haupt | P M– · Z M– | `node_17051829235404915629` `node_16192281910667765936` | Vier Aufrufe mit HTTP 403. K6 [Bild](ui-audit/kiosk/p-off-shift.webp) |
| ✓ | Rechnungen verborgen, Datum fehlt | `P / Z` · Haupt | P Md · Z Mh | ≈`node_17780404481862872281` ≈`node_8836896407049284390` | Details ausgeblendet. Fehlendes Datumsfenster mit eigener Check-in-Warnung. [Bild](ui-audit/kiosk/p-unknown-scroll.webp) |
| ✓ | Wartung, erneut prüfen, Freigabe und Rückkehr | `P / Z` · Haupt | P Md · Z Mh | `node_4442015004459912451` | 503 ohne Buchungsflächen. Statusprüfung bleibt gesperrt und führt nach Freigabe zurück. [Bild](ui-audit/kiosk/p-maintenance.webp) |

### Abrechnung, Buchungen und Check-in

| Status | Oberfläche und Zustand | Route · Rolle | Browserproben | Stitch | Ergebnis und Beleg |
|---|---|---|---|---|---|
| ✓ | Saldo, aktuelle Abrechnung, Einzelpositionen aufklappen und wischen | `P` · Haupt / Jugend | P Mh, Sh, Dh | `node_16235806973779013210` ≈`node_17823686359009139821` | Gutschrift und Einzelpositionen prüfen. K4 [1](ui-audit/kiosk/demo-live.webp) [2](ui-audit/kiosk/invoice-mask.webp) [3](ui-audit/kiosk/swipe.webp) |
| ✓ | Rechnungsleiste, ältere Abschlüsse und Archiv | `P / Z` · Haupt | P Mh · Z Wd | ≈`node_16235806973779013210` `node_804728258671490810` `node_17322186413626069668` | Getrennte Aufklappstufen, PDF je Eintrag. K10 [Bild](ui-audit/kiosk/archive-expanded.webp) |
| ✓ | PDF-Viewer für aktuelle, archivierte und Partnerrechnung | `P/export/settlement.pdf · P / Z + settlements/{id}/pdf/ · P/participants/{id}/export/settlement.pdf` · Haupt | P Md, Mh, Ld · Z Wd | `node_2394405213725881337` `node_4915787434970913159` | Native Seitenanzeige geladen. X schließt zum jeweiligen Link. Belegbild zeigt denselben Rahmen mit Test-PDF. [Bild](ui-audit/kiosk/receipt-pdf.webp) |
| ✓ | Spende aus Saldo und Nachlager | `P / Z` · Haupt | P Mh, Sd, Qh, Th, Dh · Z Wd | ≈`node_16235806973779013210` | Titel, Betrag, Abbruch und Bestätigung erreichbar. X konkurriert mit der Hauptaktion. K3 [Bild](ui-audit/kiosk/donate-m.webp) |
| ✓ | Buchungshilfe und Rücksprung | `P` · Haupt | P Mh | ≈`node_10975514254928693994` ≈`node_13990773485673246973` | Fokus am Titel, Tab zum X, Escape zurück zur Hilfe. [Bild](ui-audit/kiosk/help.webp) |
| ✓ | Artikel, Personen und Menge, leer, eigene Menge über Maximum | `P` · Haupt | P Md, Mh, Dh | `node_13990773485673246973` | Direktbuchung und native Mengenprüfung. K3, K7 [1](ui-audit/kiosk/quick-scroll.webp) [2](ui-audit/kiosk/quick-too-many.webp) |
| ✓ | Mehrfachbuchung und erneute Preisprüfung nach lokalem Tarifwechsel | `P` · Haupt | P Mh | ≈`node_13990773485673246973` | Neue Preise werden vor weiterer Bestätigung erklärt. Abbruch möglich. [Bild](ui-audit/kiosk/quick-reconfirm.webp) |
| ✓ | Letzte Schnellbuchungen, leer und befüllt, lange Kontonamen | `P/#menu` · Haupt | P Sh, Mh | ≈`node_13990773485673246973` ≈`node_16812979618033750335` | Listenraster und Schließen kollidieren bei knapper Breite. K7 [1](ui-audit/kiosk/quick-320.webp) [2](ui-audit/kiosk/quick-long.webp) |
| ✓ | Stornobestätigung öffnen und abbrechen | `P/#menu` · Haupt | P Mh | `node_9483487582109652059` | Abbrechen führt zur Liste und zum auslösenden Knopf zurück. [Bild](ui-audit/kiosk/cancel.webp) |
| ✓ | Snack, Frühstück und fehlende Person | `P` · Haupt | P Mh | ≈`node_13990773485673246973` | Roter Hinweis an der Zielauswahl. K3 [Bild](ui-audit/kiosk/breakfast-err.webp) |
| ✓ | Frühstück vorbestellen, Datum auswählen, Personen ändern | `P / Z` · Haupt | P Mh · Z Wd | ≈`node_4476347352726241374` ≈`node_6104304352916636253` | Ändern führt zum Ausgangsdialog zurück. Tage scrollen im Rahmen. [Bild](ui-audit/kiosk/breakfast-check.webp) |
| ✓ | Abendkalender über Karte, Fußnavigation, Hash und Query | `P/#essen · P/#meal-calendar · P/?dialog=meal-calendar · Z` · Haupt | P Mh, Sd, Qh, Th, Dh · Z Wh | `node_4476347352726241374` `node_6104304352916636253` | Status, Sperren, Rücknahmen und Tagesliste. K8 [1](ui-audit/kiosk/cal-m.webp) [2](ui-audit/kiosk/central-cal.webp) |
| ✓ | Tagesdetail mit und ohne Buchung, Rücknahme abbrechen | `P` · Haupt | P Mh, Md | `node_4476347352726241374` `node_12960244758194846935` | Zurück führt auf den Tag, Escape wieder in den Kalender. [1](ui-audit/kiosk/meal-linked.webp) [2](ui-audit/kiosk/meal-retract.webp) |
| ✓ | Abendessen anlegen, Datum, Personen, Varianten, Zurück, Validierung | `P` · Haupt | P Mh | `node_4476347352726241374` ≈`node_11836845025541068044` | Fehlende Person wird rot markiert. Schrittwechsel und Fokus K10. [1](ui-audit/kiosk/meal-error.webp) [2](ui-audit/kiosk/meal-dates.webp) |
| ✓ | Native Rückfrage beim Verwerfen geänderter Daten | `P` · Haupt | P Mh | ≈`node_4476347352726241374` | Escape mit Abbruch hält Auswahl. X mit Bestätigung führt in den Kalender. Bild vor der Browserrückfrage. [Bild](ui-audit/kiosk/meal-tab-none.webp) |
| ✓ | Check-in, eigene Person, Familie, Partner und lange Nachtliste | `P / Z` · Haupt | P Mh, Sh, Qd, Dh · Z Td | `node_10085656941139113751` `node_3585355482333266958` | Geöffnet, geändert, gescrollt und geschlossen. K3, K5 [1](ui-audit/kiosk/checkin.webp) [2](ui-audit/kiosk/checkin-scroll.webp) |
| ✓ | Check-in mit Abreise vor Anreise | `P` · Haupt | P Mh | `node_10085656941139113751` | Roter Alarm auf der Startseite bei geschlossenem Dialog entspricht der korrigierten Vorlage. [Bild](ui-audit/kiosk/checkin-err.webp) |

### Profile, Familie, Partner und Dienste

| Status | Oberfläche und Zustand | Route · Rolle | Browserproben | Stitch | Ergebnis und Beleg |
|---|---|---|---|---|---|
| ✓ | Eigenes Profil und Rückweg | `P/profile/{id}/ · Z/profile/{id}/` · Haupt | Z Lh · P Mh | `node_11264921325780023954` ≈`node_9361864154535287890` | Gruppierte Stammdaten. Speichern führt zurück zum Kiosk. [Bild](ui-audit/kiosk/central-profile.webp) |
| ✓ | Geburtsdatum in der Zukunft | `P/profile/{id}/` · Haupt | P Mh | `node_1139998551486738502` | Feld fokussiert, roter Rahmen und Text plus Zusammenfassung. [Bild](ui-audit/kiosk/profile-err.webp) |
| ✓ | Förderfaktoren und Preisregeln | `P/profile/{id}/` · Jugend | P Mh | ≈`node_11264921325780023954` | Lange Regelübersicht bis zur letzten Zeile scrollbar. [Bild](ui-audit/kiosk/youth-profile-scroll.webp) |
| ✓ | Kind aus dem Hauptkonto | `P / Z + family-members/{id}/profile/` · Haupt | Z Lh · P Md | `node_5634303803992371958` `node_9361864154535287890` | Identität des Kindes vom angemeldeten Konto getrennt. [Bild](ui-audit/kiosk/central-child.webp) |
| ✓ | Eigenes Begleitprofil | `P / Z + family-members/{id}/profile/` · Begleitung | P Wh · Z Md | `node_1355466874726232260` | Eigenes Formular, begrenzte Verwaltungsoptionen. [Bild](ui-audit/kiosk/p-companion.webp) |
| ✓ | Lesemodus für eigene Daten und Kind | `P / Z + profile/{id}/ · family-members/{id}/profile/` · Haupt | P Md · Z Mh | `node_13560003857261036030` | Lesemodus explizit angezeigt, Felder gesperrt. [Bild](ui-audit/kiosk/p-readonly.webp) |
| ✓ | Fremdes Begleitprofil aus dem Hauptkonto | `P/family-members/{id}/profile/` · Haupt | P M– | ≈`node_17051829235404915629` | HTTP 403 außerhalb der autorisierten Bearbeitung. K6 [Bild](ui-audit/kiosk/forbidden-family.webp) |
| ✓ | Familienliste, leer, Kind, Begleitung, aufgeklappte PIN und Fehler | `P/#menu → P` · Haupt / Jugend | P Mh, Md | ≈`node_9361864154535287890` ≈`node_5095121445922976369` | Fehler öffnet beim betroffenen Mitglied. K3, K10 [Bild](ui-audit/kiosk/family-err.webp) |
| ✓ | Familienhilfe und Mitglied anlegen, PIN falsch wiederholt | `P/#menu → P` · Haupt | P Md, Mh | ≈`node_12374140985524703134` ≈`node_5095121445922976369` | Anlage als eigener Dialog. Rollenauswahl und Fehler sichtbar. K3 [Bild](ui-audit/kiosk/family-add-err.webp) |
| ✓ | Partnerübersicht mit und ohne Freigaben, Begleitperson und deaktivierte Einladungen | `P/partners/ · Z/partners/` · Haupt / Jugend / Begleitung | P Mh, Lh, Wh, Md · Z Lh, Md, Mh | `node_7980801617973570103` `node_17311508357282354966` | Leere Bereiche benannt. Bei deaktivierter Funktion entfällt das Einladungsformular. [Bild](ui-audit/kiosk/partner-none-scroll.webp) |
| ✓ | Einladung, Annahme und Aktivitätsverlauf | `P/partners/` · Haupt | P Mh | `node_7980801617973570103` | Rollen und Handlung sichtbar. Rohwerte im Verlauf K11. [Bild](ui-audit/kiosk/partner-trail-scroll.webp) |
| ✓ | Widerruf öffnen und abbrechen | `P/partners/` · Haupt | P Mh | ≈`node_7980801617973570103` | Gefahr eindeutig hervorgehoben. Schließen und Abbrechen doppeln sich. K3 [Bild](ui-audit/kiosk/partner-revoke.webp) |
| ✓ | Dienstplan leer, Angebote, offene und eigene Dienste, Mehrfachauswahl | `P/shifts/ · Z/shifts/` · Haupt / Begleitung | P Dh, Md, Mh, Wh · Z Lh, Md | `node_5725111169200797267` `node_7777535848111610954` `node_14652323892800581734` `node_16812979618033750335` | Spalten auf breiten Geräten, Karten mobil. Text ergänzt Belegungsfarben. [1](ui-audit/kiosk/shifts-d.webp) [2](ui-audit/kiosk/shifts-scroll.webp) |
| ✓ | Filter aufklappen, anwenden und Tausch anbieten oder zurückziehen | `P/shifts/` · Haupt | P Mh, Md | `node_5725111169200797267` `node_14652323892800581734` | Statuswechsel und neue Aktion im eigenen Abschnitt sichtbar. [Bild](ui-audit/kiosk/shift-offer-scroll.webp) |
| ✓ | Dienstinfo, Hilfen für offene und eigene Dienste | `P/shifts/` · Haupt | P Mh | `node_9896575864162735182` ≈`node_5725111169200797267` | Drei Inhalte, gleicher Hilferahmen. Escape zurück zum jeweiligen Auslöser. [Bild](ui-audit/kiosk/shift-detail.webp) |

### Auslagen, Benachrichtigungen und Information

| Status | Oberfläche und Zustand | Route · Rolle | Browserproben | Stitch | Ergebnis und Beleg |
|---|---|---|---|---|---|
| ✓ | Gemeinschaftsauslagen, leer und befüllt, Hilfedialog | `P/#menu` · Haupt / Jugend | P Mh | `node_10821369593454351215` | Leere Liste erklärt, Hilfe öffnet aus der Liste. K3 [Bild](ui-audit/kiosk/shared-expenses.webp) |
| ✓ | Ablehnungsgrund und Belegansicht | `P/#menu · /expenses/{id}/receipt/` · Haupt | P Md | `node_10821369593454351215` `node_1018513490740573973` `node_4915787434970913159` | Bild und PDF im eigenen Rahmen. Nach Schließen ist der Beleglink wieder fokussiert. K10 [1](ui-audit/kiosk/rejection.webp) [2](ui-audit/kiosk/receipt.webp) |
| ✓ | Auslage beantragen, Typfehler beim Upload | `P / Z + shared-expenses/request/` · Haupt | P Mh, Md · Z Lh | `node_12925142815783958342` `node_14525674430496009042` | Nicht zugelassene Textdatei führt zum Dateifeld. Speichern und Abbrechen erreichbar. [Bild](ui-audit/kiosk/expense-err.webp) |
| ✓ | Benachrichtigungen ohne Konfiguration und mit leerer Geräteliste | `P/notifications/` · Haupt | P Mh, Md | `node_4961697243320231168` `node_15018820714526701489` | Fehlende Konfiguration bzw. deaktiviertes Modul. C1, K9 [Bild](ui-audit/kiosk/notifications.webp) |
| ✓ | Geräte einrichten, Browser blockiert, aktive und inaktive Geräte | `P/notifications/ · P/notifications/subscriptions/{id}/revoke/` · Haupt | P Sd, Mh, Lh | `node_4961697243320231168` `node_15018820714526701489` | Anleitung und Gerätezustände sichtbar, Entfernen aktualisiert die Liste. [Bild](ui-audit/kiosk/notify-long.webp) |
| ✓ | Nachrichten auswählen, leer speichern, korrigieren, abbrechen | `P/notifications/subscriptions/{id}/preferences/` · Haupt | P Mh, Qh, Sd | ≈`node_4961697243320231168` ≈`node_15018820714526701489` | 400 bei leerer Wahl, gültige Auswahl schließt. C1, K3 [1](ui-audit/kiosk/notify-prefsubmit.webp) [2](ui-audit/kiosk/prefs-landscape-scroll.webp) |
| ✓ | Gerät umbenennen und übernehmen | `P/notifications/subscriptions/{id}/rename/` · Haupt | P Md | ≈`node_15018820714526701489` | Fokus im Namen, nach Speichern wieder am Knopf. K3 [Bild](ui-audit/kiosk/notify-rename.webp) |
| ✓ | Anleitung vor und nach persönlicher Anmeldung, langer Text | `/help/` · Zugang / Haupt / Begleitung | Z Md · P Wh, Mh | `node_10975514254928693994` `node_5049908931572004599` | Kontextabhängiger Rückweg, langer Inhalt vertikal bis zum Ende lesbar. [1](ui-audit/kiosk/c-help.webp) [2](ui-audit/kiosk/p-publichelp.webp) |
| ✓ | Impressum und Datenschutz innerhalb des Kiosks | `P / Z + legal/impressum/ · legal/datenschutz/` · Haupt | P Mh · Z Lh | `node_2165007242975123229` `node_15784273747158570448` `node_294860917162600634` | Gemeinsamer Unterseitenkopf, Text bricht um, Rückweg erhalten. [Bild](ui-audit/kiosk/legal-privacy.webp) |
| ✓ | Unveröffentlicht, allgemeiner Zugriff und fehlender Lagerzugang | `P/legal/impressum/ · /legal/{slug}/` · Gast / Haupt | P Mh, Md | `node_2396101517820079658` `node_7366926205350320806` | Global 403 mit zwei Wegen, ohne Zugang im Kiosk Weiterleitung zur Lager-PIN. [Bild](ui-audit/kiosk/legal-empty.webp) |

### Abgegrenzte Kioskfälle

| Status | Oberfläche und Zustand | Route · Rolle | Browserproben | Stitch | Ergebnis und Beleg |
|---|---|---|---|---|---|
| × | Ältere Frühstückskalender- und Tagesdialoge | `P/#breakfast-meal-calendar` · Haupt | P Mh | ≈`node_4476347352726241374` | Kein Auslöser. Die Hash-Navigation öffnet keinen Dialog. Bild zeigt den erreichbaren Ersatz. [Bild](ui-audit/kiosk/breakfast-check.webp) |
| × | Native App-Installation und Geräte-Push | `P/notifications/subscriptions/ · P/notifications/subscriptions/{id}/test/ · P/#menu` · Haupt | P Sd | `node_4961697243320231168` `node_15565797096014379294` | Chromium meldet „Im Browser blockiert“. Anleitung geprüft. Keine echte Installation, Systemberechtigung, Zustellung oder Push-Testnachricht. [Bild](ui-audit/kiosk/notify-long.webp) |

Der Altpfad steht in `kiosk_home.html` bei `#breakfast-meal-calendar` und `#breakfast-meal-day-detail-…`. Die vorhandenen Klickpfade rufen `#breakfast-meal-dialog` auf. Die alten Elemente wurden nicht künstlich eingeblendet. Die native Rückfrage zum Verwerfen von Änderungen wurde mit beiden Antworten geprüft. Die Oberfläche des Browsers selbst, eine echte Bildschirmtastatur und Screenreader wurden nicht bewertet.

### Kiosk-Befunde und Empfehlungen

**K1 · relevant · Selbstregistrierung nach Fehler nicht mehr modal.** Beim ersten Öffnen sitzt der Dialog auf L mittig bei x = 360 mit 560 px Breite. Nach einem POST mit ungleichen PIN-Feldern liefert `kiosk_login.html` den [Dialog mit dem Attribut open](ui-audit/kiosk/reg-err-tab-l.webp) aus. `:modal` ist dann falsch, der Fokus liegt auf `body`. Escape schließt nicht, zweimal Tab erreicht über den Sprunglink die verdeckte Personenauswahl. Der Rückpfeil schließt ohne Fokusrückgabe. Dasselbe passiert auf M, wo das Vollbild die fremde Auswahl komplett verdeckt. Nach Fehlern über `kioskDialogs.open` öffnen, das fehlerhafte Feld im richtigen Schritt fokussieren und nach Abbruch zur Registrierungsschaltfläche zurückkehren. Die grüne Fehlermeldung im Hintergrund gehört zu C1.

**K2 · relevant · Registrierung führt bei PIN und Tarif in die Irre.** Schritt vier erklärt vier bis zwölf Ziffern. Eingabefeld und `validate_personal_kiosk_pin` geben sechs bis zehn Ziffern für die persönliche PIN vor. Der [abgewiesene Antrag](ui-audit/kiosk/reg-length.webp) zeigt beide Vorgaben gleichzeitig. Hilfetext aus derselben Regel ableiten und die Länge der gemeinsamen Lager-PIN separat halten. In [Schritt drei](ui-audit/kiosk/reg3.webp) bleiben von 324,8 px innerer Breite zwei Spalten à 157,4 px mit 10 px Lücke. Alle drei Optionen sitzen links, ein 44 px großes Kontrollkästchen lässt dem Text kaum 95 px. Das Anmerkungsfeld in [Schritt zwei](ui-audit/kiosk/reg2early.webp) nutzt ebenfalls nur die halbe Zeile. Optionsgruppe und Anmerkung über beide Spalten führen. Je Option den gesamten Text samt kompakter Checkbox als mindestens 44 px hohe Trefferfläche erhalten.

**K3 · relevant · Schließen und Scrollen in gemeinsam genutzten Dialogen.** Der [PIN-Wechsel](ui-audit/kiosk/pin-short-scroll.webp) und das [Mehr-Menü im Hochformat](ui-audit/kiosk/more-scroll.webp) halten Titel und 44 × 44 px großes X beim Scrollen sichtbar. Bei der [Spende](ui-audit/kiosk/donate-m.webp) füllt ein blaues X unter dem Titel 304,8 × 44 px, wirkt wie die Hauptaktion und verdrängt das Formular. In Kontakt, Familienanlage, Installation und Verpflegung folgt ein eigener Textknopf unter dem Titel. Familien- und Auslagenliste stellen Schließen sogar unter die eigentliche Aktion. Bei [Umbenennen](ui-audit/kiosk/notify-rename.webp) berühren sich Feld und Abbrechen bei y = 419,4, ohne Fuge. Den gemeinsamen Dialogkopf mit rechtsbündigem X und zugänglichem Namen einsetzen. Zwischen Formular und Aktionen 8–12 px sichtbar lassen.

Beim [Check-in](ui-audit/kiosk/checkin.webp) sind auf M 358 × 812 px und 26 px Innenabstand plausibel. Vier Personen mit je 18 Nächten erzeugen legitime Länge. Nach 6.047 px Scrollen verläuft das X jedoch bei y = −6.004 und am [Listenende](ui-audit/kiosk/checkin-scroll.webp) bleibt nur Speichern. Bei [Artikel buchen](ui-audit/kiosk/quick-scroll.webp) genügen 195 px, bei den Gemeinschaftsauslagen sind es im langen Fall 2.378 px. Inhalt getrennt scrollen und im langen Editor zusätzlich Abbrechen neben Speichern anbieten. Auf Q scrollt das [Mehr-Menü](ui-audit/kiosk/menu-short-scroll.webp) laut Regel für Höhen bis 480 px bewusst vollständig, das X liegt am Ende bei y = −724. Ein kompakter fixer Kopf bei mitscrollenden Darstellungsschaltern würde Schließen auch dort erreichbar halten. Die gemessene Hintergrundposition blieb beim Scrollen im Dialog stabil.

**K4 · relevant · Saldobezeichnung und Zuordnung der Einzelpositionen.** Dasselbe synthetische Guthaben steht auf der [Startseite](ui-audit/kiosk/demo-live.webp) als „Guthaben“ und im [Detail](ui-audit/kiosk/invoice-mask.webp) unter „Noch offen“. Farbe und Vorzeichen stimmen überein. Für die Schlusszeile denselben zustandsabhängigen Text wie auf der Startseite verwenden. Die Detailtabelle erreicht bei kurzen Daten 503 px und in einer zweiten Stichprobe mit längeren Positionen 693 px Breite in 302 px Platz. Ein [Touch-Wisch um 268 px](ui-audit/kiosk/swipe.webp) zeigt Mengen und Werte, während die Position verschwindet. Tab und viermal Pfeil rechts scrollten um 160 px. Dadurch fehlt beim Lesen der Beträge die Zuordnung zur Zeile. Laut DESIGN.md auf kleine Karten umstellen oder eine schmale erste Spalte fixieren und die Beschriftung sinnvoll umbrechen.

**K5 · relevant · Zentrale Abmeldung bleibt im Dialog unsichtbar.** Ohne Dialog wechselt der Timer bei 30 und 10 Sekunden die Warnstufe, Tab setzt die Zeit auf 120 Sekunden zurück. Auf T liegt die Timerfläche um x = 520, y = 23. Der Hit-Test auf ihren Mittelpunkt trifft den [Check-in](ui-audit/kiosk/timer-cover.webp). Bei 11 Sekunden Rest setzte eine Mausradbewegung im Dialog die Zeit nicht zurück. Auch bei 8 Sekunden blieb der Hinweis verdeckt. Ein zweiter Lauf mit vorgestellter Browseruhr endete im [Login](ui-audit/kiosk/timer-dialog-out.webp). Die Warnung zusätzlich im geöffneten Dialog anzeigen und für assistive Technik zugänglich machen. Echte Interaktion mit dem inneren Scrollbereich bei der bestehenden Inaktivitätsprüfung berücksichtigen und den Schutz des gemeinsam genutzten Geräts beibehalten.

**K6 · relevant · Funktionssperre endet in einer ungestalteten 403-Seite.** Die Vorlagen für deaktivierte Funktionen bieten Kontext und Rückweg. Nach Abschaltung liefern private und zentrale Direktpfade für [Dienste](ui-audit/kiosk/p-off-shift.webp) und Auslagen nur einen Satz auf weißer Seite, selbst bei dunklem Geräteschema. Das [nicht bearbeitbare Begleitprofil](ui-audit/kiosk/forbidden-family.webp) zeigt denselben Darstellungsbruch. Gemeinsame 403-Vorlage mit knapper Erklärung, Thema, Rückweg und bei gültiger Sitzung Abmelden verwenden. Statuscode und Zugriffsgrenzen erhalten.

**K7 · relevant · Letzte Schnellbuchungen vermischen Konto und Menge.** Bei [320 px](ui-audit/kiosk/quick-320.webp) verteilt `.quick-booking-row__meta` die Daten auf drei 62,7 px breite Spalten mit 10 px Abstand. Der lange synthetische Name belegt x = 56 bis 184, die Menge beginnt bei x = 128,7. Die Textboxen überlagern sich um 55,3 px. Auch auf [390 px](ui-audit/kiosk/quick-long.webp) läuft das Wort in die Nachbarspalte. Auf S ragt zudem „Schließen“ um 12 px aus der 44 px breiten Schaltfläche. Dem Namen eine eigene Zeile geben, die Beträge mit passenden Mindestbreiten anordnen, lange Wörter umbrechen und das X aus K3 einsetzen.

**K8 · geringfügig · Abendkalender sitzt über dem oberen Rand.** Die sichtbare 57 px hohe Fußnavigation ist beabsichtigt. Der private [Kalender](ui-audit/kiosk/cal-m.webp) ist bei M aber 812 px hoch und endet bei y = 787. Dadurch beginnt er bei −25 px, die erste Textzeile erst 2 px unter dem Bildschirmrand. S zeigt dieselbe Verschiebung. „Zurückgenommen“ bricht mitten im Wort. Die maximale Höhe aus der sichtbaren Höhe abzüglich Navigation und oberem Rand ermitteln. Lange Zustände in eine eigene Zeile setzen.

**K9 · geringfügig · Leere Zeilen strecken Einstieg und Benachrichtigungen.** Der [Lagerzugang](ui-audit/kiosk/access.webp) reserviert 136,6 px Kopfhöhe. Unter der 55,6 px hohen Marken- und Darstellungszeile verbraucht eine leere `.kiosk-header-actions` weitere 36 px plus 16 px Abstand. Auch die Wiederherstellung beginnt unter einem 139 px hohen Kopf. Nur belegte Aktionszeilen ausgeben. Bei den [leeren Benachrichtigungen](ui-audit/kiosk/notifications.webp) beträgt die Höhe der zweizeiligen Meldung 146 px trotz 22,5 px Zeilenhöhe und 11 px vertikalem Padding. Die folgende Überschrift erreicht 102 px statt der 25 px in der gefüllten Liste. Die Zeilen im Grid mit `align-content: start` am Anfang bündeln und den freien Raum hinter der Geräteliste belassen.

**K10 · geringfügig · Tastaturübergänge und kleine Trefferflächen.** Auf der Startseite kehrt der Fokus von Mehr zum Auslöser zurück. Aus dem Dienstplan führt Mehr über `#menu` auf eine neue Seite. Nach Escape landet der Fokus auf `body`, [Tab dann auf „Details öffnen“](ui-audit/kiosk/menu-return-tab.webp). Den entsprechenden Navigationseintrag als Rücksprung angeben. Beim Schrittwechsel im Abendessenformular verschwindet der fokussierte Knopf. Die neue Personenliste startet mit zwei geschachtelten Scrollbereichen von 110 und 112 px. Die Überschrift im neuen Schritt fokussieren, die Scrollposition zurücksetzen und einen gemeinsamen Inhaltsbereich nutzen. Bei M sind „PIN ändern“ in der Familie und der Ablehnungsgrund 22,5 px, die Archivzeile 21,6 px und die Beleglinks 18 px hoch. Zu den 44 px hohen Nachbaraktionen passende Touch-Flächen ergänzen. Dies ist eine Komfortempfehlung, bei der Beurteilung zählen auch die Abstände zwischen den Zielen.

**K11 · geringfügig · Sprach- und Symbolwechsel.** Der [Aktivitätsverlauf](ui-audit/kiosk/partner-trail-scroll.webp) zeigt nach Annahme interne englische Statuswerte. Im [Dienstplan](ui-audit/kiosk/shift-offer-scroll.webp) wechseln farbige Kalender- und Uhr-Emojis mit den einfarbigen Linienicons der Navigation. Status in deutscher Anzeigefassung ausgeben und für wiederkehrende Symbole die vorhandenen SVGs nutzen.

**C1 · gemeinsamer Befund.** Bei der Registrierung ist `.message.error` trotz HTTP 400 grün, mit Text `#075e45` auf `#ecfdf3` und Rahmen `#abefc6`. Das wiederholt sich bei [ungültigen Benachrichtigungskategorien](ui-audit/kiosk/notify-prefsubmit.webp) und beim [gesperrten Nachlagerpfad](ui-audit/kiosk/post-shifts.webp). [Check-in](ui-audit/kiosk/checkin-err.webp) und [Geburtsdatum](ui-audit/kiosk/profile-err.webp) zeigen korrekte Fehlerfarben mit `#ba1a1a` auf `#ffdad6` und 5,00∶1 Kontrast. In die gemeinsame Korrektur der Meldungen aufnehmen.

### Akzeptable Anpassungen im Kiosk

- Auf M beginnt der [Saldo](ui-audit/kiosk/view-m.webp) bei x = 16 und y = 80 unter dem 64 px hohen Kopf. Die 358 px breite Karte hat 16 px Padding und 12 px Spaltenabstand. Ankündigungen und offene Freigaben ändern die vertikale Länge. Auf T stehen die Buchungsbereiche mit je 360 px und 16 px Abstand nebeneinander. Auf D beginnen Getränke, Essen und Saldo im [befüllten Fall](ui-audit/kiosk/view-d.webp) gemeinsam bei y = 671. Das erfüllt die aktuelle Hierarchie trotz unterschiedlicher Inhaltsmengen.
- Der Kiosk nutzt Archivo 18 px für Abschnittstitel und Lato 15 px im Text. Die Saldokarte hat 12 px, kleine Aktionsknöpfe 6 px und Standarddialoge 8 px Radius. Das weicht stellenweise von Inter und den 8/4-px-Radien im allgemeinen System ab. Die Hierarchie bleibt lesbar. Die Bedienprobleme haben Vorrang.
- Gemessener Textkontrast des Sprunglinks im dunklen Lagerzugang 7,69∶1, der inaktiven Fußnavigation 9,35∶1 hell und 9,99∶1 dunkel, des grünen Guthabens 5,69∶1 hell und 9,66∶1 dunkel. Die 57 px hohe mobile Navigation hat 44 px hohe Ziele. Die Nachtwahl im mobilen Check-in bietet 60 px hohe Beschriftungsflächen.

## Quellenverzeichnis der Oberflächen

Die Zuordnung erfasst die **202 URL-Einträge**, **138 HTML-Dateien** und **38 Playwright-Spezifikationen** je einmal unter ihrem Hauptzweck. Die erste Spalte verlinkt auf die Zeilen der URL-Konfiguration im geprüften Stand. Die zweite führt zur passenden Prüfmatrix. Mehrfach verwendete Teilansichten sind beim gemeinsamen Muster oder beim fachlichen Hauptweg aufgeführt. Die Testnamen zeigen, woher Prüffälle stammen. Die Tabelle ist kein Testlaufprotokoll.

Die [Projekt-URLs](../../src/config/urls.py#L9-L29) ergänzen Anmeldung, Abmeldung, technischen Admin und 404. Gesundheitstest und Plattformsymbole haben keine Bedienoberfläche. Abgekürzt sind die Dateinamen unter [src/templates](../../src/templates/) ohne `.html` und unter [tests/e2e](../../tests/e2e/) ohne `.spec.js`. Das Verzeichnis der Fachvorlagen ist `billing/`, die allgemeinen Vorlagen liegen direkt unter `src/templates/`. `~/` bezeichnet hier `includes/`, `+/` steht für `billing/includes/`.

| Zeilen in billing.urls | Prüfweg | Vorlagen und Teilansichten | E2E-Bezug |
|---|---|---|---|
| [Projekt](../../src/config/urls.py#L12-L29) | [Einstieg, Abmeldung, globale Leiste, Darstellung, lokale Konten und 404](#navigation-recht-und-system) | `404`, `base`, `~/appearance_switches`, `~/camp_directory_link`, `~/camp_nav_count`, `~/camp_nav_link`, `~/camp_task_nav`, `~/global_settings_links`, `~/global_settings_nav`, `~/local_demo_logins`, `~/theme_toggle`, `~/user_directory_link`, `registration/login` | `accessibility_navigation_focus`, `admin_accessibility`, `admin_mobile`, `admin_redesign`, `contrast_mode` |
| [Admin](../../src/config/urls.py#L16) | [Technischer Admin mit Django-Standardmasken und drei Projektanpassungen](#technische-verwaltung) | `admin/base_site`, `admin/change_list`, `admin/index` | – |
| gemeinsam | [Gemeinsames Formular, Kontextdialog, Schließen, Vorschau und Installation](#dialoge-der-verwaltung) | `form`, `~/contextual_dialog`, `~/dialog_close_icon`, `~/pdf_preview_dialog`, `~/pwa_install_dialog`, `~/receipt_preview_dialog`, `~/system_form_heading` | `mobile_overlay_scroll`, `mobile_touch_form_metadata` |
| [29–46](../../src/billing/urls.py#L29-L46) | [Profil, neue Anmeldeadresse, Abbruch, Bestätigungslink und erneute Identifikation](#zugang-konten-und-rückmeldungen) | `account_email_change`, `account_email_change_confirm`, `account_email_change_invalid`, `own_profile` | `login_email_change`, `own_profile` |
| [47–68](../../src/billing/urls.py#L47-L68) | [Elternzugang per Code oder Link, Portal, Einreichung und PDF](#prüfmatrix-für-die-unterlagen) | `consent_guardian_portal`, `consent_guardian_redeem`, `~/guardian_portal_header` | `guardian_code`, `guardian_correction` |
| [69–93](../../src/billing/urls.py#L69-L93) | [Zuordnung, Regeln, Vorschau, Prüfung, Papier, Online-Felder, Anhänge und Signatur](#prüfmatrix-für-die-unterlagen) | `consent_definition_preview`, `consent_guardians`, `consent_overview`, `consent_paper_intake`, `consent_rules_manage`, `consent_submissions`, `+/consent_online_fields`, `+/consent_sign`, `+/consent_signature_preview` | `consent_checkbox_visual`, `consent_live_fields`, `consent_review_resume` |
| [94–117](../../src/billing/urls.py#L94-L117), [489–512](../../src/billing/urls.py#L489-L512) | [Beide Kioske mit Unterlagen, Einstellungen, Regeln und Dateizugriff](#prüfmatrix-für-die-unterlagen) | `kiosk_consent`, `kiosk_consent_settings` | `consent_locked_navigation` |
| [118–124](../../src/billing/urls.py#L118-L124) | [Wiederherstellung einschließlich falscher Links](#zugang-und-system) | `account_recovery_confirm`, `account_recovery_invalid`, `account_recovery_request`, `account_recovery_sent` | `account_recovery_csrf` |
| [125–139](../../src/billing/urls.py#L125-L139) | [Versandkonfiguration und Recht für Verwaltung und beide Kioske](#navigation-recht-und-system) | `email_settings`, `legal_access_required`, `legal_page`, `legal_page_settings` | `email_provider`, `legal_pages` |
| [140–165](../../src/billing/urls.py#L140-L165) | [Information, Aushang, Rechnung, Versandlauf und erneuter Versand als Zeilenaktion](#planung-und-kommunikation) | `announcement_edit`, `email_batch_detail`, `information_email_compose`, `settlement_email_compose` | – |
| [166–191](../../src/billing/urls.py#L166-L191) | [Passkeys, Registrierung, Anmeldung und Entfernen](#zugang-konten-und-rückmeldungen) | `passkey_management` | – |
| [192–195](../../src/billing/urls.py#L192-L195) | [Betreiber, Abschnitte, Grenzwerte und Ersteinrichtung](#betrieb-vorschau-und-versionskonflikt) | `limit_settings`, `operator_settings`, `setup`, `~/limit_fields`, `~/operator_form`, `~/setting_field` | `limit_settings` |
| [196](../../src/billing/urls.py#L196), [198–218](../../src/billing/urls.py#L198-L218), [418](../../src/billing/urls.py#L418), [436–460](../../src/billing/urls.py#L436-L460) | [Geräte, Kategorien, Umbenennen, Abonnement, Widerruf und Test](#zugang-konten-und-rückmeldungen) | `+/notification_settings_content`, `kiosk_notification_settings`, `notification_settings` | – |
| [197](../../src/billing/urls.py#L197), [269–276](../../src/billing/urls.py#L269-L276) | [Vorbestellung, altes Lesezeichen, Funktionen, Lagerdaten und Schalter](#lager-und-personen) | `camp_edit`, `camp_features`, `camp_switch_confirm`, `preorder_settings`, `~/camp_settings_field`, `~/camp_switch_dialog`, `~/camp_switch_forms`, `~/camp_switch_toggle` | `camp_feature_controls`, `camp_setting_switches` |
| [219–223](../../src/billing/urls.py#L219-L223) | [Nutzerliste, Konten, Kennwort, Timeout](#zugang-konten-und-rückmeldungen) | `user_list` | – |
| [224–238](../../src/billing/urls.py#L224-L238) | [Version, Prüfung, Status, Installationsrückfrage, Sicherung und Neustart](#betrieb-vorschau-und-versionskonflikt) | `deployment_update`, `updater_settings` | – |
| [239–241](../../src/billing/urls.py#L239-L241) | [Zwei Handbücher. IP-Diagnose liefert Daten](#zugang-und-system) | `admin_guide`, `user_guide` | – |
| [242–245](../../src/billing/urls.py#L242-L245), [410–411](../../src/billing/urls.py#L410-L411), [542–545](../../src/billing/urls.py#L542-L545) | [Stammroute zum Kiosk, Offline-Seite, Manifest und Service Worker je Bereich](#zugang-und-system) | `offline`, `~/local_live_ui` | `pwa` |
| [246–247](../../src/billing/urls.py#L246-L247), [256](../../src/billing/urls.py#L256) | [Lagerliste, Anlage, Phasenübersicht und Teilnehmerbereich](#lager-und-personen) | `camp_create`, `camp_detail`, `camp_list`, `camp_participants`, `~/dashboard_finance` | `camp_list_and_create`, `dashboard` |
| [248–255](../../src/billing/urls.py#L248-L255) | [Abrechnung, Tarifgruppen und Kostenstellen](#finanzen-und-exporte) | `camp_finance_details`, `camp_participant_settlements`, `+/tariff_groups` | `cost_centers`, `tariff_groups` |
| [257](../../src/billing/urls.py#L257), [293](../../src/billing/urls.py#L293), [390–409](../../src/billing/urls.py#L390-L409) | [Downloadseite, Auswertung, Finanz- und KJFP-Export einschließlich Dateiaktionen](#finanzen-und-exporte) | `camp_downloads`, `camp_kjfp_export`, `camp_position_report`, `finance_export` | `finance_export`, `kjfp_export` |
| [258–267](../../src/billing/urls.py#L258-L267) | [Lagermatrix, Legende, Status und Export](#planung-und-kommunikation) | `camp_attendance_overview`, `~/attendance_legend`, `~/attendance_status` | – |
| [268](../../src/billing/urls.py#L268), [479–488](../../src/billing/urls.py#L479-L488) | [Registrierung prüfen, freigeben, ablehnen](#dialoge-der-verwaltung) | `camp_registrations` | – |
| [277–291](../../src/billing/urls.py#L277-L291) | [Lagerzugang, Wartung und Widerruf](#lager-und-personen) | `camp_kiosk_access` | – |
| [292](../../src/billing/urls.py#L292), [294–300](../../src/billing/urls.py#L294-L300) | [Verpflegung, Richtzeit, Bestellstatus und Buchungssperre](#planung-und-kommunikation) | `camp_meal_overview` | `admin_meal_overview` |
| [301–310](../../src/billing/urls.py#L301-L310), [324–352](../../src/billing/urls.py#L324-L352) | [Person, Stammdaten, Anwesenheit, Familie, Archiv, Buchungen, Zahlungen, Protokolle und PIN](#lager-und-personen-im-ablauf) | `participant_detail`, `participant_family_member_edit`, `~/participant_attendance`, `~/participant_confirm`, `~/participant_profile`, `~/person_links` | `admin_table_tools`, `fliegerlager` |
| [311–323](../../src/billing/urls.py#L311-L323) | [Abrechnungslauf, Detail, Tabellendownloads und PDF](#finanzen-und-exporte) | `settlement_run_detail` | – |
| [353–356](../../src/billing/urls.py#L353-L356) | [Preisbereiche, Einzelregel, Löschrückfrage und Leseansicht](#planung-kommunikation-und-abrechnung-im-ablauf) | `+/price_rules_readonly`, `price_rule_table`, `price_rules_manage` | – |
| [357–378](../../src/billing/urls.py#L357-L378) | [Dienste, Schichtvorlagen, Bericht, Besetzung und Sammelaktionen](#planung-und-kommunikation) | `shift_edit`, `shift_manage`, `shift_report`, `shift_templates_manage` | `admin_shift_assignments` |
| [379–383](../../src/billing/urls.py#L379-L383) | [Auslagen, Beleg, Umlage und Ablehnung](#planung-kommunikation-und-abrechnung-im-ablauf) | `camp_expenses`, `shared_expense_approve`, `~/expense_receipt_link` | – |
| [384–389](../../src/billing/urls.py#L384-L389) | [Import, Beispielvorlage, Vorschau und Übernahme](#lager-und-personen-im-ablauf) | `import_preview` | – |
| [412–417](../../src/billing/urls.py#L412-L417), [419–435](../../src/billing/urls.py#L419-L435), [532–533](../../src/billing/urls.py#L532-L533), [546–551](../../src/billing/urls.py#L546-L551), [589–613](../../src/billing/urls.py#L589-L613) | [Lagerzugang, Kioskanmeldung, persönliche PIN, Wiederherstellung und Registrierung](#lagerzugang-anmeldung-und-wiederherstellung) | `kiosk_access`, `kiosk_login`, `kiosk_recovery_confirm`, `kiosk_recovery_invalid`, `kiosk_recovery_request`, `kiosk_recovery_sent`, `~/kiosk_pin_pad` | `kiosk_login_layout`, `kiosk_pin_pad` |
| [461–478](../../src/billing/urls.py#L461-L478), [513](../../src/billing/urls.py#L513), [541](../../src/billing/urls.py#L541), [552–570](../../src/billing/urls.py#L552-L570), [621](../../src/billing/urls.py#L621) | [Beide Startseiten, Sitzung, Wartung, Schnellbuchung, Dialoge, PDF und Abmeldung](#start-menü-sitzung-und-lagerphasen) | `+/kiosk_announcements`, `+/kiosk_quick_targets`, `kiosk_base`, `kiosk_home`, `kiosk_maintenance`, `kiosk_subpage`, `~/kiosk_countdown`, `~/kiosk_post_balance`, `~/kiosk_shift_progress` | `kiosk_maintenance`, `kiosk_mobile_balance_session` |
| [514–531](../../src/billing/urls.py#L514-L531), [534](../../src/billing/urls.py#L534), [571–588](../../src/billing/urls.py#L571-L588), [614](../../src/billing/urls.py#L614) | [Eigene und Familienprofile, Vertretungen, Dienste und Hilfefenster](#profile-familie-partner-und-dienste) | `+/kiosk_partner_authorization_scope`, `+/kiosk_pending_invites`, `+/kiosk_profile_field`, `kiosk_partner_activity`, `kiosk_profile`, `kiosk_shifts`, `~/shift_info_button` | `kiosk_profile_stammdaten`, `kiosk_profile_subsidy` |
| [535–540](../../src/billing/urls.py#L535-L540), [615–620](../../src/billing/urls.py#L615-L620) | [Auslage beantragen in beiden Kiosken](#auslagen-benachrichtigungen-und-information) | `kiosk_shared_expense_request` | – |

## Weitere Zuordnungen im Stitch-Inventar

Die Matrizen nennen je Test die passende Vorlage. Die folgende Ergänzung ordnet auch alle übrigen Fassungen des Projektabrufs zu. Zusammen decken beide Verzeichnisse 316 unterschiedliche IDs ab. Ältere Screens und Farbgeschwister sind Vergleichsmaterial. Sie erzeugen keine zusätzliche erreichbare App-Ansicht und belegen keinen gesonderten Browserlauf. Ein gemeinsames Präfix vor mehreren IDs gilt für die ganze Zeile.

| Ergänzendes Muster | Weitere Screen-IDs | Zuordnung zum heutigen Prüfweg |
|---|---|---|
| Erste Lagerübersicht, dunkle Fassung und CT21 | `node_16575472322395816165` `node_45061816285300937` `node_3755117026499098273` | `/camps/1/` und `finance-details/`. Aufgaben und Kennzahlen nach Phase, Abrechnung und Kostenstellen heute als eigener Bereich. |
| Erste mobile Übersicht mit Menü | `node_4320142381498204411` `node_13140429071437563645` | Mobile Lagerübersicht und „Mehr“. Aktuelle Aufteilung nach `node_7644217041665680256` und `node_6475822740903585688`. |
| Kiosk, frühe private Startseite und dichte Desktop- bzw. Mobilfassung | `node_13242958034343578708` `node_2179492758670592327` `node_611149200005658947` | `/kiosk/`, angemeldet. Zusätzlich die jüngeren Varianten für Hinweise, Saldo und Menü in der Kioskmatrix. |
| Zentraler Tabletmodus, Zeitwarnung sowie breite und schmale Kopfzeile | `node_4886366754149304610` `node_74564697081696184` `node_8013740817810683368` `node_13620202267998688864` | `/central/kiosk/`, Hauptkonto, laufende Sitzung. K5 benennt die Einschränkung im geöffneten Fenster. |
| Profil, Vertretungen und Auslagen | `node_17312252268694962916` `node_9393574825620080016` | Frühere Sammelansicht. Heute getrennte Profil-, Partner- und Auslagenwege unter beiden Kioskpräfixen. |
| Essenskalender hell und dunkel | `node_4150132850943969003` `node_7828587812042583469` | Abendkalender und Details in beiden Kiosken. Für Frühstück siehe abgegrenzte Kioskfälle. |
| Kiosk-Fußmenü und Dienstinfo | `node_17522302820537830053` `node_14884948923202552752` | `/kiosk/#menu` bzw. `/kiosk/shifts/`. Jüngere Menüanordnung hat Vorrang. |
| Getrennte Zugänge | `node_9256563777426212313` `node_4770443470142041528` | Sechsstelliger Lagerzugang an `/kiosk/access/`. Bestätigung des Vertretungslinks am ehesten unter `/guardian/access/confirm/`, keine unbestätigten persönlichen Angaben. |
| Dunkle Listen | `node_11195698697503179692` `node_2806671756130974432` `node_2737930143106409554` `node_3693422575259330653` | In dieser Reihenfolge Lager, Auslagen, Teilnehmerverzeichnis und Dienste mit Essen. Die jüngeren Mobilansichten bestimmen den Seitenaufbau. |
| Dunkle Detailmuster | `node_18226436420536745167` `node_105800579697906092` `node_3550721605632543100` `node_5419861244701314073` `node_5712261929184968389` | Abrechnung und Versand, Versandlauf, Aushang, Umlage, Dienstbearbeitung. Die zugehörigen Routen stehen in den jeweiligen Finanz- und Kommunikationszeilen. |
| Lagerdaten früh, Mobil dunkel und Anlage dunkel | `node_8529695568829523054` `node_7362080785721099285` `node_8897553965877910507` `node_11586854899142249284` | `/camps/1/edit/` und `/camps/new/`. Für die Schalter gelten die späteren Bestätigungs- und V2-Entwürfe. |
| Nutzerfunktionen mobil, Desktop hell und dunkel, CT21 | `node_13886252965914628636` `node_7132402113345803466` `node_14724587643210870629` `node_4697264494472083955` | `/camps/1/features/`. Gruppierung nach CT22, Bestätigung und eingeschalteter Zustand als eigene Proben. |
| Anwesenheit mobil und dunkel | `node_11263507613059360273` `node_15036691408122172703` | `/camps/1/attendance/`. CT24 trennt inzwischen Lagertabelle und einzelne Haushaltskalender. |
| Vorbestellung, Push und Updates, globale Vorbestellungsregeln | `node_11825216463052787482` `node_4911805230955101037` `node_8066688549601872484` `node_15925290758877758983` | Historische Sammelseite. `/settings/preorders/` leitet zur Lagerliste weiter. Getrennte Bereiche `/camps/1/preorders/`, `/notifications/` und `/deployment/update/`. |
| Recht, Texte, Import und Update in Dunkel | `node_16766261096606187492` `node_11735589636009473513` `node_15718176905624119611` `node_12852186616403690499` | Datenschutz, globaler Editor, Importvorschau und Versionsstatus. Zusätzliche Farbvorlagen zu den geprüften Abläufen. |
| Neues Passwort dunkel, ungültiger Link hell und Profil dunkel | `node_10145581513342345321` `node_5386291393006377131` `node_12796170505154093703` | `/account/recovery/confirm/{token}/` und `/account/profile/`. Die Adresse wird im neueren Self-Service differenziert. |
| Ersteinrichtung, frühere Fassungen mit Grenzwerten | `node_2837921004550265924` `node_5719150337286358523` `node_14476265148164742805` `node_9132699333228653555` | `/setup/` heute für das erste Konto. Grenzwerte im Betreiberbereich, Einrichtung nach `node_10078568656566937240` und `node_18432077003518549496`. |
| Grenzwerte und spätere MiB-Fassungen | `node_17345126885887347656` `node_13601336293307480535` `node_5061393254799421167` `node_13727242743944213168` | `/settings/limits/`. V2, Historie und Konflikt zustandsbezogen geprüft. |
| Erster Betreiberbereich, Aufbewahrung mobil, Web Push am Desktop | `node_16409794931343619875` `node_16305078166634572449` `node_2616709339691024790` `node_5407504599309987492` | `/settings/operator/`, V2-Rahmen. Aufbewahrung mit Verkürzungsvorschau und separater Bestätigung. |
| Erweiterte Sicherungs- und Aktualisierungseinstellungen | `node_3590938364892006364` `node_9379786972312750655` | `/deployment/update/advanced/`. Präzisere Konfiguration und Neustart separat zugeordnet. |
| Erste Fassungen der eigenen Tarifgruppen | `node_2538048626925620536` `node_13198824130051325770` | `/camps/1/finance-details/`. V2 mit Zuordnung und Rückfragen im laufenden Lager. |
| Aufbewahrung einzelner Nachweise einschließlich Löschfehler | `node_3021881608298290097` `node_6482355868486772002` `node_17250888944423647810` `node_16631927178172631779` | **Keine eigene erreichbare Webmaske.** [Verwaltungsbefehl](../../src/billing/management/commands/delete_consent_evidence.py) und [Dienst](../../src/billing/consent_retention.py) sind vorhanden. In URL-Konfiguration und Unterlagentemplates fehlt dieser eigenständige Löschdialog. Die Änderung der systemweiten Aufbewahrungsfrist ist ein anderer Vorgang. Der Verwaltungsbefehl wurde nicht ausgeführt. |

## Grenzen und Abschluss

| Status | Konkrete Grenze | Nachweis und Umgang |
|---|---|---|
| × | Fachinhalt von Buchungs- und Zahlungsprotokoll mit entferntem Bearbeiter | A7, reproduzierbarer HTTP 500 in beiden Abschnitten. Je eine Gegenprobe mit Konto und die neutrale Fehlerantwort wurden aufgenommen. |
| × | Historische Frühstücksdialoge im Kiosk | Im Markup vorhanden, ohne erreichbaren Auslöser. Das heute aufrufbare Vorbestellformular wurde bedient. Siehe abgegrenzte Kioskfälle. |
| × | Native Installation, System-Push, Hardware- bzw. Betriebssystemdialoge | Die App-Anleitungen, blockierte Berechtigung, fehlende Unterstützung, Installationshinweis, Passkey-Formulare, erfolgreiche virtuelle Anmeldungen und lokale Fehlerpfade wurden geprüft. Kein physischer Sicherheitsschlüssel, keine echte Installation, Mail- oder Push-Zustellung. Die drei Plattformhinweise stammen aus Chromium mit geänderter Gerätekennung. |
| ✓ | Eingebettete Dokumente | Bildbeleg, fehlendes Bild, PDF-Rahmen, Direktlink, Download und Schließen geprüft. Chromium lud die PDF-Erweiterung. Der eingebettete Inhalt blieb im kopflosen Lauf teils dunkel, deshalb keine Aussage über das visuelle Ergebnis im nativen PDF-Betrachter. |
| ✓ | Geschützte Betriebswege | Direkte 403-Antwort und berechtigte Ansicht über lokalen Testadapter getrennt geprüft. Keine reale Aktualisierung, kein Neustart, keine externe Verbindung zum Versand- oder Sicherungsdienst. |

Das ist ein visueller, interaktiver Audit des bezeichneten Builds. Touch und Gerätekennungen sind emuliert. Die Sprach- und Datumsformate nativer Browserfelder richten sich teils nach der Testumgebung. Echte Bildschirmtastatur, Vorlesen mit Screenreader, native Browserfenster, andere Browserengines und Druckausgabe sind nicht als bestanden gewertet. Keine Aussage über die Korrektheit einzelner Abrechnungen, Inhalte von Exportdateien oder externe Zustelldienste.

**Abschlussprüfung.** Die Matrix wurde gegen die Routen, verwendeten Formulare und Dialogauslöser abgeglichen. Die Stichproben zu Grenzen, Kontrast, Scrollen und Fokus wurden den gruppierten Befunden zugeordnet. Alle verwendeten Screen-IDs wurden gegen das Projektinventar und alle lokalen Beleglinks gegen vorhandene, lesbare Dateien geprüft. Details zur Herleitung der Abdeckung stehen im [Quellenverzeichnis](#quellenverzeichnis-der-oberflächen). Die 32 Tabellen wurden als GitHub-Flavored Markdown gerendert und auf Spaltenzahl und Verlinkung geprüft. Die 378 Aufnahmen der Verwaltung wurden auch nach der Zusammenstellung als WebP auf Übereinstimmung mit den ausgewählten Browserbildern geprüft. Für die 101 Kiosk- und 50 Unterlagenbelege wurde die Dateiübereinstimmung geprüft. Die Änderung umfasst ausschließlich diesen Bericht und seine Bildbelege. Es wurde keine Korrektur an der Anwendung umgesetzt.
