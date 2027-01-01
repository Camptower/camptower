# Prüfung der Navigation und Bedienelemente

[Ergebnisse je Befund](README.md) · [Bildpaare](bilder.md) · [Messwerte](messungen.csv) · [Vorlagen](vorlagen.csv) · [Testkarte](../../../../tests/TEST_MAP.md)

## Rahmen und Reproduktion

Die erste Fehlerprobe lief nach #861 auf `f1c9785`, der dokumentierte Vorher-Vergleich auf [6fc420a0652d699045307073c2b17367a9760f6e](https://github.com/Camptower/camptower/commit/6fc420a0652d699045307073c2b17367a9760f6e) nach #857. Die Aktualisierung war ein Fast-Forward vor dem lokalen Commit. Der bereits vorhandene Produktpatch blieb bytegleich. Das DATEV-Profil samt Revisionierung, Migration und Berechtigungen ist Teil der Basis. Die Nachher-Bilder und die Prüfungen beziehen sich auf den in der [Übersicht](README.md) genannten Quellbaum. Die Bilder stammen aus der laufenden lokalen Anwendung. Das eingesandte Gerätebild wurde weder weitergegeben noch als Testdatei verwendet.

Die Browser liefen mit je einem Worker, isolierten Django-Testservern, separaten SQLite-Kopien eines leeren migrierten Schemas und `migrate --noinput` je Lauf. Eingesetzt wurden Python 3.13.5, Django 6.1.4, Node 24.22.1 und Playwright 1.66.1. Die Rollen, Konten, PINs, Berechtigungen, Lager und Bewegungen sind synthetisch. Die regulären Prüfungen verwenden die vorhandenen Testadapter. Für den Cachewechsel liefen eigene lokale Ursprünge mit echten Service-Workern. Es gab keinen Kontakt zu produktiven Buchungs-, Benachrichtigungs- oder Staging-Diensten.

Die folgende Auswahl lässt sich aus dem Projektverzeichnis mit den eingerichteten Testabhängigkeiten ausführen. Die Befehle verwenden das reguläre Projektsetup. Für die lokalen Messreihen wurde die Schemaerstellung durch eine leere, je Lauf aktualisierte Kopie beschleunigt. Projekt, Zeitgrenzen, Fixtures und Erwartungen der Browserprüfungen blieben erhalten. Die zusätzlichen Messreihen für Bildpaare, Grenzwerte und Geräteprofile ergänzen die dauerhaft eingecheckten Regressionen.

~~~sh
.venv/bin/python -m pytest \
  tests/test_admin_mobile.py tests/test_admin_redesign.py \
  tests/test_participant_sections.py tests/test_camp_detail_finance_table_contract.py \
  tests/test_admin_accessibility.py tests/test_motion_audit.py \
  tests/test_camp_setting_switches.py tests/test_camp_list_and_create_design.py \
  tests/test_camp_settings_design.py tests/test_global_settings_navigation.py \
  tests/test_design_admin_repair.py tests/test_accessibility_navigation_focus.py \
  tests/test_visible_branding.py tests/test_pwa.py tests/test_design_kiosk_repair.py

CAMPTOWER_UI_EVIDENCE=1 npx playwright test --workers=1 \
  navigation_controls.spec.js accessibility_navigation_focus.spec.js \
  kiosk_mobile_balance_session.spec.js offline_shifts.spec.js \
  -g 'navigation_controls.spec.js|skip link|Skip-Link|Rubber-band|playful category|Alte Installation' \
  --project=chromium --project=firefox --project=webkit
~~~

## Menü, Kontrast und Seiteneinstieg

Die [Browserregressionen](../../../../tests/e2e/navigation_controls.spec.js) führen über die Lagerkarte und die Personenliste. Im Fehlerfall auf Main blieb die Seite horizontal ruhig, während links Teile des Menüs fehlten. Für die Prüfung zählen daher sichtbarer Bereich, tatsächliche Textrechtecke und erreichbare Trefferflächen. Der alte PDF-Test bleibt erhalten.

| Szenario | Prüfung |
|---|---|
| A1 · Person und Archiv | Leitung mit gesperrter PIN, archivierte Person, Bearbeitung mit eingeschränkter Auswahl. Reguläre Person zusätzlich im Bildvergleich. Archivieren, Timeout, PIN setzen und sperren, Wiederherstellen und Einzel-PDF je nach Rolle. Dialog öffnen und per Escape abbrechen, Fokus erst zur Aktion, dann zum Menüauslöser. Kein schreibender Request auf diesem Weg. |
| A1 · Ränder | Je Engine 74 Menülagen mit 258 Aktionszeilen. Linker und rechter Rand, oben, unten jeweils 4 px einwärts sowie Mittelpunkt per `elementFromPoint`, Text per `Range`, Innenbreite und Hit-Test nach Scrollen. 320 × 640, 375 × 812, 390 × 844, 430 × 932 sowie 568 × 320, 667 × 375, 844 × 390 und 932 × 430. Helle und dunkle Kontrastvarianten, zusätzlich Dunkel bei 767, 768, 780, 781, 900, 901, 1024, 1100, 1101 und 1440 px. Getrennte Probe mit verlängerten Testbeschriftungen bei 100 und 200 % Schriftgröße an neun Breiten. |
| A1 · Kopf und Fuß | Je Engine 52 Prüfpositionen für Profil, Kopfmenü und sichtbare Fußauslöser. Zusätzlich „Rechtliches“ und „Aktionen“ als innere Menüs für Leitung und Bearbeitung. Erster Escape lässt den äußeren Bereich offen, zweiter Escape gibt den Fokus zurück. Tab aus dem Menü, Touch außerhalb, erneutes Öffnen und Tab zum ersten Schalter. |
| A1 · Gäste | Je Engine 40 Prüfpositionen bei `/login/`, `/account/recovery/`, direktem 403 für `/legal/impressum/`, einer echten 404 und beiden Kiosk-Anmeldungen. 404 mit lokaler Fehlerseite bei deaktivierter Debug-Ausgabe. `Darstellung` und Schalter nur dort prüfen, wo sie tatsächlich angeboten werden. |
| A1 · Sicherheitsränder | Chromium mit simulierten Randwerten. Hochformat 390 × 844 mit oben 34 und unten 28 px. Querformat 844 × 390 mit seitlich 44 und unten 21 px, 667 × 375 mit links 32 und unten 21 px. Sprunglink vor und nach Tab, Ziel nach Enter, Menü vor und nach Wischgeste bis zur PDF-Aktion. Der niedrigste Textkontrast des fokussierten Sprunglinks betrug 7,69 ∶ 1. |
| A8 · Verwechselbare Zustände | Essensdatum, Archiv, Wiederherstellung, Buchung und weitere Löschaktionen gegen gewöhnlichen Link und Preiszugang. Neun Ziele mit Ruhe, Fokus, Hover und Druck, zwei gesperrte Kontrollen in vier Farbschemata, zusammen 152 Messpunkte je Engine. Druck außerhalb loslassen. Getrennte Kontrollen im privaten und zentralen Kiosk mit Abgleich der Datenbank. |
| A2 · Wechsel der Navigation | Kaltstart, sichtbare erste Aufgabe und Wechsel bei 900/901, 1024 × 768, 1100/1101 sowie 1440 × 960. Einstiege mit und ohne Person. Derselbe Aufgabenbaum, je Gruppe ein Zustand, Fokus nach dem Wechsel, getrennte Scrollpositionen, feste Gruppen und aufklappbare Bereiche, aktive Ziele und berührbare Symbole. Gegenprobe ohne Skripte. |
| A6 · Einzüge | Je Engine 112 Ansichten. 18 Seiten an vier mobilen Breiten, vier Seiten an sechs Tablet- und Desktopbreiten und vier Seiten für die Bearbeitung an vier mobilen Breiten. Beide Kanten des Hauptbereichs, Überschrift, Zähler bei zwölf offenen Anfragen und Dokumentüberlauf. |
| A11 · Technische Verwaltung | Gruppenwahl über Suche, Übernehmen und Zurücknehmen, Filter leeren, ohne Speichern. Die Teilnehmerliste horizontal mit beiden Pfeiltasten, Suche, Rückkehr und unveränderte Datensätze. Löschprüfung als GET, keine Bestätigung. Geschützte Objekte, fehlende Rechte und reguläre Ansicht getrennt. Unberechtigte erhalten keinen Formulareinstieg. |

**Touch und Druck bei 390 × 844.** Beim Halten eines synthetischen Fingers meldete Chromium zwar `pointerdown` und `touchstart` am gewünschten Ziel, in dieser Phase jedoch kein `:active`. Erst nach `touchend` war der Druckzustand bei `mousedown` und `click` beobachtbar. Für ein stabiles Bild wurde deshalb die Maustaste im mobilen Layout gehalten und außerhalb gelöst. Das Datum stieg dabei von 1,00 auf 5,98 ∶ 1, „Löschen“ von 1,14 auf 8,13 ∶ 1. Getrennt davon öffnete ein Tipp in jeder Engine die Essensdetails, die sich per Schaltfläche schließen ließen. Ein zweiter Test wies beim Tipp auf „Löschen“ die native Rückfrage nach und brach sie ab. Weder POST noch Änderung an Buchung, Zahlung, Essen oder Teilnahme. Diese Trennung lässt das Verhalten beim Halten auf einem physischen iPhone offen.

**Löschprüfung.** Die erste Gegenprobe erwartete für ein geschütztes Kioskprotokoll den reinen Schutzhinweis. Django prüft zuvor das Löschrecht für verbundene Objekte. Deshalb erscheint beim unveränderlichen Protokoll korrekt der Rechtehinweis. Eine zweite, getrennte Testanlage mit reinem Batch-Datensatz ohne Empfänger oder Zustellung deckt die eingeschränkte Relation ab. In allen drei Engines und bei 320, 390 und 1440 px waren der Schutzfall, das Protokoll und die Teilnehmerbindung mit Rechtehinweis ohne Löschbestätigung. Beide Meldungen waren deutsch, Lager- und Protokollbestand gleich, keine Zustellung und keine Schreibanfrage.

Für den Zoom wurde ein 1280 × 1024 großes Fenster im Browser auf 200 % gestellt. In allen drei Engines wurden 640 × 512 CSS-Pixel und `devicePixelRatio = 2` geprüft. Vier Wege je Engine umfassten Verwaltung, Gast und beide Kioske. Chromium verwendete die lokale Zoom-Schnittstelle eines Test-Add-ons, Firefox und WebKit die Zoomfunktion des Browserprotokolls. Firefox setzte den Zoom bei einem Seitenwechsel zurück. Die Messung wurde nach erneutem Setzen und Prüfen der tatsächlichen Größe wiederholt. Die zusätzliche Schriftvergrößerung der langen Aktionsnamen war ein eigener Versuch.

## Schalter und Speicherung

**Anlage.** Aus „Lager anlegen“ das Label „Selbstregistrierung“ mit Touch bei 390 × 844 oder das Feld mit der Leertaste bei 1280 × 1024 wählen. Hell, dunkel, beide hohen Kontraste und erzwungene Systemfarben, jeweils mit und ohne Bewegungsreduktion. Pro Engine 20 Reihen mit je vier Änderungen, einzeln hin und zurück sowie rasch in Gegenrichtung. Alle 15 Label werden auf Überstand und Zielgröße geprüft. Das Umschalten sendet keinen POST und verändert weder Lager noch Nutzerfunktionen in der Datenbank.

1. Das native Feld, das Wort und die Transformation von `::before` werden zu jedem `change` im ersten Animationsbild und während des weiteren Verlaufs gelesen. Dazu kommen `transitionrun`, `transitionstart`, `transitionend` und `transitioncancel`.
2. Bei normaler Bewegung sind Dauer und Kurve der Schiene und der Kugel 100 ms und `ease-out`. Für die Einzelwechsel sind die Endereignisse der Kugel geprüft. Die Endposition wurde nach 185 ms kontrolliert. Bei reduzierter Bewegung und erzwungenen Farben gab es keine Übergangsereignisse. Das erste Bild folgte dem Feld ohne Zwischenposition.
3. WebKit blendet unter erzwungenen Farben die CSS-Kugel aus und nutzt das native Feld mit 20 × 20 px. Hier zählen das native Häkchen, das Wort und das umgebende Label. Die verdeckte Kugel muss ausgeblendet bleiben. Der Systemmodus im Browser ist eine Emulation.
4. Eine frühe Fassung wechselte den Inhalt des Zustandsworts. WebKit benötigte bei schneller Umkehr über 300 ms für das nächste Bild. Auch ein fester Platz allein behob das Problem nicht. Jetzt liegen zwei kurze Wörter in derselben Gitterzelle und nur das zutreffende ist sichtbar. Ein separates Nachmessen der ersten Umkehr ergab 11 ms auf dem hellen Desktop. Das ist ein beobachteter Einzelwert, keine Laufzeitzusage.
5. In einer WebKit-Reihe lagen die dritte und vierte Eingabe im selben Bild. Die Einzelbildprobe trennte sie durch genau einen Bildwechsel. Die direkte Umkehr bleibt zusätzlich im Browsertest. Firefox meldete den CSS-Wert `0.1s` im Ereignis als `0.10000000149011612`. Die ergänzende Messung vergleicht exakt mit `Math.fround(0.1)` und prüft weiter die deklarierte Dauer. Die ursprünglichen Zeitgrenzen blieben unverändert.

**Sofortschalter als Gegenprobe.** Über „Nutzerfunktionen“ das vorhandene Feld „Getränke buchen“ ändern. Je Engine einmal mit Touch bei 390 px und einmal per Tastatur bei 1280 px. Vier verzögerte Antworten pro Profil. Im Wartezustand bleibt der bestätigte Wert sichtbar, der andere Schalter löst keine zweite Anfrage aus. Bei Verbindungsabbruch, HTTP 503 und HTTP 200 mit falschem Zielwert bleiben die gespeicherten Daten unverändert. Die Anzeige meldet die Unsicherheit und setzt den Fokus auf „Stand prüfen“. Nach dessen Betätigung ist der tatsächliche Wert wieder bedienbar. Der Erfolgsfall schreibt den Wert und lädt ihn erneut. Die Gegenrichtung stellt den Ausgangswert über die Oberfläche wieder her. Pro Profil genau fünf POSTs an den vorgesehenen Endpunkt, mit CSRF-Prüfung bei den abgefangenen Antworten.

## Teilnahme und Cachewechsel

In beiden Kiosken führt der Einstieg über den Zugang, die synthetische Person und die PIN. Saldo, Kategorien, Buchungshilfe und „Partner & Aktivitäten“ im modalen Menü werden mit der tatsächlichen Rollenansicht geprüft. Die private Fußleiste zeigt die vier Textziele. Im zentralen Kiosk bleibt die Fußleiste aus. Nach „Schließen“ oder Escape muss der sichtbare Auslöser wieder den Fokus erhalten. Mit den beiden Kiosken ergeben sich je Engine 74 Ansichten. Vier Farbvarianten bei den acht mobilen Fenstergrößen und bei 1024 × 768 sowie Systemfarben bei 390 × 844. Für die Ansichtsprüfung bleiben Buchungen, Zahlungen, Protokolle, Essen und Dienste in der Datenbank gleich.

| Bereich | Main | Paket 6 | Bei getrennter Verbindung nach Aktualisierung |
|---|---|---|---|
| Basis | 100 | 101 | getrennte Worker je Bereich |
| Verwaltung | `fliegerlager-admin-v104` | `fliegerlager-admin-v105` | HTTP 503, Hinweis `card-v1` |
| Privates Gerät | `fliegerlager-kiosk-v102-private-v2` | `fliegerlager-kiosk-v103-private-v2` | HTTP 200, private Oberfläche `private-v2` |
| Zentraler Kiosk | `fliegerlager-central-v101` | `fliegerlager-central-v102` | HTTP 503, Hinweis `card-v1` |

**Alle drei Bereiche.** Die Zugänge `/central/kiosk/access/`, `/kiosk/access/` und `/login/` verwenden dieselben Ursprünge und Browserprofile vor und nach dem lokalen Versionswechsel. Pro Worker wurden der steuernde Bereich, der effektive Name, die Prüfsummen von fünf geänderten Assets und das Offline-Dokument verglichen. Nur der private Cache enthält die private Oberfläche. Der getrennte Aufruf erzeugte keine Buchung und keinen POST.

**Bereits vorhandener Auftrag.** In einem eigenen Lauf auf Main erst die private Installation starten, dann ohne Verbindung einen synthetischen Auftrag über Wasser für 1,50 € vorbereiten. Nach dem Wechsel nur den privaten Worker aktualisieren. Die anderen beiden Caches müssen ihre vorherigen Versionen behalten. Gespeicherter Datensatz und Chiffrat blieben gleich. Der Schlüssel war nicht exportierbar. Bis zum Abgleich lag keine Buchung vor. Nach erneutem Verbinden, bestätigtem Abgleich und Wiederöffnen standen einer Anfrage genau eine Annahme, ein Beleg und eine Buchung gegenüber. Warteschlange leer, kein Klartext im gespeicherten Auftrag, keine zweite Buchung.

Chromium installierte und startete eine eigene lokale Test-PWA und entfernte nur diese Testinstallation. Firefox und WebKit nutzten echte Worker und persistente lokale Profile mit simuliertem Standalone-Modus. Dabei wurden keine vorhandenen Nutzerdaten gelöscht.

## Gezielte lokale Läufe

Die Fälle in den folgenden Zeilen überschneiden sich. Ihre Summen sind keine Gesamtzahl unterschiedlicher Tests. Jede Zeile enthält nur Prüfungen für die geänderten Bereiche oder konkrete Regressionen. Die vollständige Testsuite und die für einen PR vorgesehenen Gates gehören in die spätere GitHub-CI.

| Django und Quellprüfung | Ergebnis |
|---|---|
| 15 Module aus dem obigen Befehl | Main 183 bestanden, Paket 6 186 bestanden. Die drei zusätzlichen Fälle prüfen Löschvorschau und Filter sowie zwei Varianten des Instanznamens. 173 bzw. 176 Hinweise auf das fehlende lokale Sammelverzeichnis `src/staticfiles/`. |
| DATEV nach #857 | 14 bestanden aus `test_datev_profile_model`, `test_datev_profiles` und der zugehörigen Migrationsprobe. Einschließlich Zugriffsgrenze, Revisionsbindung und erneuter Rechteprüfung. Keine Änderung an diesen Dateien. |
| Cachewechsel, Branding, Offline | 13 bestanden aus `test_branding`, `test_offline_shifts` und `test_pwa`. |
| Kiosk, technische Verwaltung, Tabtitel und Worker | 25 bestanden aus fünf Modulen. Gegenprobe der Kataloge, der Anlage und der gemeinsamen Schaltervorlage in acht Fällen bestanden. |
| Statische Prüfung | Ruff und Format für die sechs geänderten Python-Dateien, mypy für die beiden geänderten Python-Quelldateien, `node --check` für geänderte JavaScript-Dateien und Django-Systemprüfung ohne Befund. |
| Deutsche Projektkataloge | Je sieben Einträge für `django` und `djangojs`. Abgleich des kompilierten Katalogs mit dem Text, der deutschen Pluralregel und den Platzhaltern. Kein Änderungsschritt beim Start oder während einer Anfrage. |

Die Übersetzungen liegen unter [`src/locale/de/LC_MESSAGES`](../../../../src/locale/de/LC_MESSAGES). Django 6.1.4 lieferte die betroffenen Texte im lokalen Test auf Englisch. Die Projektkataloge sind in `LOCALE_PATHS` eingebunden. Die Binärdateien wurden lokal mit der vorhandenen separaten Babel-Werkzeugumgebung und den Kopfzeilen der Textquellen erzeugt und mit Python-`gettext` gegengelesen. GNU `msgfmt` stand lokal nicht zur Verfügung. Das Projekt bekommt keine zusätzliche Laufzeitabhängigkeit.

## Browserläufe im Repository

| Auswahl | Chromium | Firefox | WebKit |
|---|---|---|---|
| Neun Fälle in `navigation_controls`, drei zum Sprunglink, zwei zu den Kiosk-Kategorien und einer zur alten Offline-Installation | 15/15 | 15/15 | 15/15 |
| `admin_accessibility`, `admin_mobile`, `admin_redesign` und `admin_table_tools` | 44/45 im ersten Lauf. Sechs gezielte Fälle nach Korrektur einschließlich des fehlgeschlagenen Falls bestanden. | 45/45 | 45/45 |
| `camp_feature_controls`, `camp_list_and_create`, `camp_setting_switches` und `contrast_mode` | 18/20, beide betroffenen Einstiege danach 2/2 | 19/20, betroffener Kontrastfall danach bestanden | 20/20 |
| `pwa` für private Installation und zentralen Zugang, in Chromium zusätzlich Ausfälle und Verwaltung | 5/5 | 2/2 | 2/2 |
| Gezielte Regressionen aus Paket 1 bis 5 und DATEV | 23/23 | 23/23 | 23/23 |

Die 23 Fälle je Browser decken drei Versandwege ohne ungewollten Versand, zwei Validierungs- und Sitzungswege, zwei Profilwege, je zwei Vertretungs- und Unterlagenwege, sechs Wege zur Selbstregistrierung, zwei Kioskwege einschließlich des veralteten Abmelde-Timers, drei Verwaltungsdialoge und das DATEV-Profil ab. Die [Testkarte](../../../../tests/TEST_MAP.md) verknüpft die dauerhaften Prüfungen mit den betroffenen Komponenten.

**Erstbefunde und Nachprüfung.** Vor den Produktänderungen schlugen unter anderem die Tests für linke Menükante, Außenklick, Datumskontrast, sichtbares Zustandswort, Sprunglink, Tabletstart, Kommunikation, Registrierungszahl, Kiosk-Kategorien, Tabtitel und technische Filter fehl. Beim Prüfen des Zwischenstands fanden die vorhandenen Tests eine um 2 px versetzte Aktionsgruppe, einen nicht mehr passenden Einstieg über „Aktiv“ und einen auf das frühere Textzeichen ausgerichteten Kontrasttest. Die Gruppe wurde ausgerichtet. Die Beschriftung trägt wieder allein den Feldnamen, das Zustandswort liegt im getrennten Pseudoelement. Der unveränderte Selektor für „Aktiv“ trifft wieder genau ein Feld. Die Kontrastprüfung verlangt jetzt das tatsächlich verwendete SVG und dessen Kontrast. Die ursprünglichen fachlichen Prüfungen bleiben erhalten.

**Ergänzende Messreihen.** Die WebKit-Gegenprobe nach Touch und der Umbruch bei doppelter Schrift führten zum direkten Text des Auslösers und zur Korrektur des Scrollabstands. Die betroffenen 20 Fälle bestanden anschließend. Die Chromium-Gegenprobe mit den korrigierten Kiosk-Erwartungen und Menükanten bestand in 22 Fällen. In einem frühen Messaufbau wurde vor dem Vorhandensein des Dokuments gemessen. Die Wiederholung wartete auf den Seiteninhalt. Die Prüfung ohne JavaScript verwendete nach einem Stillstand auf der leeren Startseite die im Projekt vorhandene Navigation mit deaktivierten Skripten. Alle drei Engines bestanden die Prüfung bei 320 px. Je Berührung wechselte genau ein Wert. Die Datenbank blieb gleich, es gab keine Schreibanfrage. Diese Anpassungen betreffen den lokalen Versuchsaufbau. Die Anwendung prüft weiterhin dieselben Rechte und Validierungsregeln.

## Vergleich mit Main

| Bestand | Main | Paket 6 |
|---|---|---|
| Python-Testmodule und Testfunktionen | 185 und 2832 | 185 und 2834 |
| Python-`assert` und `pytest.raises` | 12 949 und 487 | 12 967 und 487 |
| Playwright-Spezifikationen und direkte Testdeklarationen | 49 und 284 | 50 und 295 |
| `expect` inklusive `poll` und `soft` in den E2E-Dateien | 3700 | 3827 |
| Ausgeführte Anweisungen in `src/billing` bei den 15 Modulen | 7216 von 21 315 | 7258 von 21 315 |
| Ausgeführte Verzweigungen derselben Auswahl | 607 von 6746 | 619 von 6746 |

Die statische Zählung verwendet die Python-Syntaxbäume von `test_*.py` und direkte `test`-, `directPostTest`- und `expect`-Aufrufe in `tests/e2e/*.js`. Parameter und Schleifen können mehr ausführbare Fälle ergeben. Im Abgleich der Anweisungen und Verzweigungen entfiel kein bisher ausgeführter Pfad. Hinzu kamen beim Profilaufruf zwei Anweisungen und ein Zweig in `email_delivery.py`, 28 und acht in `login_email_change.py` und zwölf und drei in `own_profile_views.py`. Das sind Werte der fokussierten Auswahl.

Die alte feste Produktbezeichnung wird durch den konkreten Tabtitel und die sichtbare Marke ersetzt. Bei 901 und 1100 px sind nun der verborgene Seitenträger, die Zuordnung zur Menüschaltfläche und der einzige Aufgabenbaum zu prüfen. Bei 1101 px bleibt die offene Seitenspalte Pflicht. Die zwei Python- und zwei Browserprüfungen des privaten Cache-Namens erwarten den nächsten exakten Wert. Für das Symbol von „Darstellung“ bleiben mindestens 3 ∶ 1 gegen die Fläche gefordert, zusätzlich Name, Höhe und SVG-Maske. Die übrigen Erwartungen und der bisherige PDF-Weg bleiben bestehen.

## Grenzen und nächste Abnahme

- Ein physisches iPhone mit der gemeldeten Installation, frisches Safari auf diesem Gerät, echtes elastisches Scrollen, Softwaretastatur, VoiceOver und TalkBack waren nicht verfügbar. Auf dem Gerät „Teilnehmende → Person → Weitere Aktionen“ im dunklen Design öffnen, im Querformat bis zur letzten Zeile wischen, außerhalb schließen und denselben Weg nach dem Drehen prüfen. Am oberen Seitenrand ziehen, dann per externer Tastatur den Sprunglink fokussieren. Ohne Fokus bleibt er verborgen, mit Tab muss er sichtbar sein.
- Die Browserläufe prüfen Texte, zugängliche Namen, Rollen, Fokusrückgabe, sichtbare Ziele und technische Kontraste. Sie belegen weder das Vorlesen noch die subjektive Wirkung von Farben oder die konkrete Emoji-Schrift eines Geräts. Auf Nutzergeräten bleiben außerdem Standalone-Start und das Verhalten der Systemleisten zu prüfen.
- [#836](https://github.com/Camptower/camptower/issues/836) bleibt vom Produktbefund getrennt. Die eingebetteten Vorher- und Nachher-Bilder sind Chromium-Originale. Für ergänzende WebKit-Aufnahmen wurde die projektübliche Screencast-Methode aus [#842](https://github.com/Camptower/camptower/pull/842) verwendet. Kein globaler Fehlerfilter.
- A3 und die Festsetzung von Tabellenspalten werden separat bearbeitet. Die vorhandenen Tabellenprüfungen sind Gegenproben. Die technische Verwaltung enthält weiterhin einzelne englische Modell-, Rechte- und Relationsnamen. Ungeprüft sind weitere Fremdmodule und alle nicht genannten Plattformen.
- Vor einer Veröffentlichung Main, den nächsten freien Cachewert und Überschneidungen erneut prüfen. [#858](https://github.com/Camptower/camptower/pull/858) verwendet bei `7df5675` ebenfalls die Basis 101. Sobald eine der Änderungen auf Main liegt, braucht die zweite die dann nächste freie Version und die zugehörige Upgradeprüfung. Die vollständigen Tests einschließlich GitHub-Gates und Image-Nachweis stehen bis zur gesonderten Draft-Freigabe aus.
