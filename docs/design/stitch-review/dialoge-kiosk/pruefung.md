# Prüfwege für Dialoge und Kioskschritte

[Ausgangsstand nach #860](https://github.com/Camptower/camptower/commit/07a97df29e82860a5994facc3db083d1c56a418d) · [Befunde mit Vorlagen und Regeln](README.md) · [Bildpaare](bilder.md) · [Messreihe](messungen.csv)

## Rahmen

Der Vergleich nutzt dieselben synthetischen Rollen, Zustände und Fenster vor und nach der Änderung. Die Referenz stammt aus einem separaten Git-Archiv von `07a97df29e82860a5994facc3db083d1c56a418d`. Die Nachweise gehören zum lokalen Paket-5-Stand in diesem Verzeichnis. Die elf Befunde bleiben im Audit bis zur gemeinsamen Abnahme offen. A3 und die Navigation der Verwaltung haben eigene Zuständigkeiten.

- Isolierte SQLite-Datenbanken pro Browser-Worker. Für die fokussierten Reihen kam auch eine lokale Kopie des bereits migrierten leeren Testschemas mit erneutem `migrate` zum Einsatz. Für Konkurrenz- und Migrationsfälle diente zusätzlich eine eigene lokale PostgreSQL-Instanz. Alle Anmeldungen, personenbezogenen Felder, Bestellungen, Geräte und Belege waren synthetisch.
- Normale Anmeldung über die Benutzeroberfläche, echte Formulare, HTTP-Antworten und Datenbankprüfungen. Für die Geräteliste wurden Testabonnements unter `.test` angelegt. Kein Versand an reale Empfänger, keine Staging- oder Zahlungsaktion.
- Browser unter Linux. Die Touch-Eingaben stammen von Playwright oder dem Browserprotokoll. iOS- und Android-Profile prüfen den jeweiligen Anleitungszweig. Die Tests messen Fokus, Namen und Live-Regionen im DOM. Eine Ansage mit VoiceOver oder TalkBack auf echter Hardware wurde nicht abgehört.
- Es gab keinen sicheren Zugriff auf das betroffene iPhone. Der Vergleich der dort installierten PWA mit einer frischen Safari-Sitzung auf Staging bleibt aus. Keine vorhandene Installation, kein Kundenkonto und keine Browserdaten auf Staging wurden verändert. Die Ursache auf dem gemeldeten Gerät bleibt offen.

## Prüfungen am Einstieg

| Nr. | Weg und Risiko | Beobachtung oder geforderte Gegenprobe |
|---|---|---|
| 01 | Gast, Lagerzugang → persönliche Anmeldung, privat und zentral | Das Angebot erscheint nur im freigegebenen Lager. In der Nachphase, bei gesperrtem Merkmal und bei Direktaufrufen bleiben die bestehenden Grenzen wirksam. Die getrennte Vereinsanmeldung bleibt unberührt. |
| 02 | Meldung vom 28.12., langsames HTML | Das echte HTML vor dem Registrierungsdialog anhalten. Vor dem Empfang des Dialogs einmal tippen, Empfang beenden. Main verliert diesen Klick. Jetzt folgt ein modales Fenster mit Fokus und ohne POST. |
| 03 | Meldung vom 28.12., vollständiges HTML | Erster Tipp im leeren Browserprofil und nach erneutem Laden unter Kontrolle des Workers. Bereits auf Main öffnet sich das Fenster. Beim Wechsel der Assets beide Zustände prüfen. |
| 04 | Meldung vom 28.12., Farbe und Fläche | Normal, Tastaturfokus, Hover, gedrückt und künstlich deaktiviert. Der deaktivierte Zustand ist eine Stilprobe. Beim regulären Drücken muss die Schrift in hell, dunkel und hohem Kontrast mindestens 4,5 ∶ 1 erreichen. |
| 05 | K1, K2, K14, Entwurf | 1 → 2 → 1 → 2 → 3 → 4 → 3 einschließlich schneller Richtungswechsel. Kein verfrühter POST durch Enter. Genau ein aktiver Schritt, fortlaufende Ansage, Überschrift im Fokus. |
| 06 | K1, tatsächlicher Fehler | Zwei verschiedene zulässige PINs senden. HTTP 400, echter modaler Schritt 4, Fokus bei der Wiederholung, keine PIN im Antwortformular. Alle anderen eingegebenen Werte bleiben gebunden. Tab und Umschalt+Tab verlassen das Fenster nicht. |
| 07 | K1, Korrektur oder Abbruch | Bei Abbruch bleibt die Datenbank unverändert. Escape oder der Rückpfeil geben den Fokus zurück. Bei Korrektur entsteht genau eine noch freizugebende Teilnahme. Fehler und Erfolg bleiben getrennt von Anmeldung, Rate-Limit und CSRF. |
| 08 | K2, Tastatur und Touch | Persönliche PIN-Längen 5, 6, 10 und 11, triviale Eingabe, abweichende Wiederholung. Notiz und Tarifoptionen über die volle Breite. Den Text antippen. Beim Tabben prüfen, dass auch das letzte Feld oberhalb des Fußes erreichbar bleibt. |
| 09 | K3, private und zentrale Hauptperson | Check-in, Artikel, Spende, Abrechnung, Auslagen, Kontakt, Familie, Essen, Menü und Schnellbuchungen. Am Anfang, in der Mitte und am Ende X, innere Scrollposition und Hintergrund prüfen. Schließen, Fokus, erneutes Öffnen. |
| 10 | K3, K10, Wechsel und verspätete Antwort | Ein aktives Fenster, korrekter Rückweg aus einem Unterdialog. Keine Freigabe und kein Wiederöffnen nach abgebrochenem oder fehlgeschlagenem Abruf. Schließen, Ziehen und bewusstes Tippen auf den Hintergrund getrennt prüfen. |
| 11 | K3, K8, Frühstück | Vorausgewählte Buchung vor und während des Lagers nach #835, Rückweg und Scrollsperre. Vorhandene Buchungs- und Stornoaussagen bleiben erhalten. |
| 12 | K8, Abendessen | „Zurückgenommen“ und verknüpfte Personen. Ersten und letzten Tag tatsächlich antippen. Oberkante und Fußnavigation einschließlich der Sicherheitsränder messen. Zentrale Uhr und private Navigation getrennt prüfen. |
| 13 | K10, Essen und Menü | Person wählen, zurück zu den Tagen. Beide Überschriften erhalten Fokus und der Inhalt startet oben. Von „Dienste“ über „Mehr“ zurück zum sichtbaren Navigationsziel. |
| 14 | K10, getrennte Ziele | PIN-Änderung, Ablehnung, Beleg und Archiv. Mindestens 44 px hohe Ziele, eindeutiger Treffer, ausklappbarer Grund. |
| 15 | K9, Zugang, Wiederherstellung und Benachrichtigungen | Leere Aktionsgruppe und leere Liste mit befüllter Liste vergleichen. Bei vorhandenen Aktionen und ablaufender Sitzung Platz und Bedienung erhalten. |
| 16 | K11, Partner und Dienstplan | Bekannte Statusfolgen lesbar, Rohdaten nach erneutem Laden unverändert. Andere Aktionen und unbekannte Werte bleiben erkennbar. Zeit, Datum und Person ohne Emoji prüfen. |
| 17 | C10, Einladungsseite | Installation als Gast. Anleitung für iOS, Android und Desktop prüfen. Am Ende schließen, Fokus zum Auslöser, kein Codeversand. Auf dem privaten Gerät zusätzlich über „Mehr“ öffnen. |
| 18 | A5, Leitung und Bearbeitung | Neue und bestehende Dienstvorlage, kurze und lange Kostenstelle. Start, Mitte, Ende, erneutes Öffnen, Abbruch. Titelbezug, Tabelleninhalt, Vorzeichen und sichtbare Beträge. |
| 19 | A10, Verwaltung | Preisdialog, Einzelpreis, Benutzer bearbeiten, Essenseinstellungen, Aushang, Dienste, Teilnehmende und N9. Klick auf Markierung und Text. Schutz vor versehentlicher Auswahl, Versand und Löschung. |
| 20 | A10, K3, Geräte | Umbenennen und Benachrichtigungskategorien in Verwaltung und Kiosk. Fokus, Abstände, Widerruf und Abbruch ohne Speicherung. |
| 21 | Gemeinsame Regressionen | Gesperrte Ziele, Sitzung, Offline-Unterbrechung, installierte private PWA mit verschlüsseltem Auftrag. Zentrale Online-Pflicht und private Abgrenzung erhalten. |

## Reproduktion und Testschutz

- Zwei zunächst rote Tests in `kiosk_login_layout.spec.js` trennten den Einstieg vom fehlerhaften POST. Die zusätzliche Probe mit gestaffelter Antwort verlor auf Main den ersten Tipp. Bei vollständiger Antwort funktionierte der Dialog bereits. Die Gegenprobe prüft auch den zugehörigen aktiven Worker und die einzige Öffnung.
- Die vier ersten roten Browserproben für Rückkehr aus „Mehr“, Abendkalender, iOS-Hilfe und ein neu angemeldetes Gerät prüften jeweils den Ablauf über die Oberfläche. Bei den Tarifoptionen und bei der Tastaturbedienung ergänzten Messungen der tatsächlichen Trefferfläche und des sichtbaren Ausschnitts die DOM-Prüfung. Die Häkchen aus #854 und die Schaltflächen der Empfängerauswahl aus N9 waren bereits vorhanden und dienen als Regressionsschutz.
- Im ersten fokussierten Python-Lauf auf dem alten Produkt schlugen 14 von 18 Prüfungen fehl, im zweiten 3 von 3. Nach der Korrektur bestanden 18 von 18 und einschließlich einer ergänzten Gegenprobe 4 von 4. Beim ersten erweiterten Vergleich zeigten sechs vorhandene Prüfungen Abweichungen im Karten- und Schnellbuchungs-Markup. Die Vorlagen erhielten die vorgesehene Zuordnung und die bestehende Klasse zurück. Der Vergleich lief danach vollständig durch.
- Registrierung nach einem Fehler wird in der HTML-Antwort auf ein Merkmal zum Öffnen und ausdrücklich auf das Fehlen von `open` geprüft. Der Browser muss zusätzlich echte Modalität, Eingabefokus und Rückkehr nachweisen. Die alte Antwort konnte das trotz `open` nicht leisten.
- Für lange Dialoge fordert die bisherige Überlaufprüfung jetzt genau einen inneren Bereich mit dem erwarteten Klassennamen. Ein zweiter oder fehlender Bereich fällt auf. Die Tests messen die Bewegung innen und das feste X. Die unveränderten Datenprüfungen für Abwesenheit, Buchung, Autorisierung und Storno laufen weiter. Die Kontrastberechnung mit den drei bisherigen Erwartungen liegt in der gemeinsamen Fixture. Die erwarteten Cache-Namen werden weiterhin vollständig verglichen.

### Vom fehlerhaften Ablauf zur Gegenprobe

- Im ersten Zwischenstand nach dem POST war die Registrierung modal, die Tab-Reihenfolge verließ sie jedoch am letzten Bedienelement. Jetzt wechseln Tab und Umschalt+Tab zwischen der letzten Aktion und dem Rückpfeil. Das erste ungültige Feld hat beim Öffnen Vorrang.
- In zwei frühen Firefox-Fällen sah der an die Seite gebundene Beobachter die 400, nach der Korrektur fehlte die 302 in seiner Liste. Die Weiterleitung läuft beim aktiven Worker über den Navigationsabruf. Eine lokale HTTP-Gegenstelle protokolliert beide Statuscodes direkt vor der Weiterleitung an den Browser. Sie reicht Header, CSP, Cookies und Inhalt durch. Die Prüfung erwartet weiterhin exakt die Folge 400 und 302 und kontrolliert zusätzlich Teilnehmerauswahl und Datenbank.
- Bei der Hilfe im privaten Menü gab es anfangs zwei offene modale Fenster. Der bestehende Wechsel zwischen Kioskdialogen schließt das Menü jetzt vor der Anleitung und öffnet es bei der Rückkehr mit Fokus auf „Installieren“. Die erste Android-Messung erwartete bei 568 × 320 fälschlich einen positiven Scrollweg, obwohl alle drei Schritte sichtbar waren. Bei 320 px Höhe wird die vollständige Erreichbarkeit geprüft, bei 224 px Höhe zusätzlich ein echter positiver Scrollweg für beide Anleitungen.
- Beim Check-in erwartete die alte Prüfung einen scrollenden äußeren Dialog. Nach dem Einbau des festen Kopfes ist diese Erwartung in der Gegenprobe fehlgeschlagen. Die neue Prüfung verlangt einen beweglichen Inhalt und einen ruhenden Rahmen. Sie fällt auch bei zusätzlichen inneren Scrollbereichen durch.

### Gezielte Python-Läufe

| Lauf | Auswahl | Bestanden | Warnungen |
|---|---|---:|---:|
| Referenz | 189 benannte Tests vor Parametrisierung | 286 | 262 |
| Paket 5 | Alle 189 plus fünf weitere Namen, darunter vier neue Testfunktionen | 298 | 274 |
| Zusätzliche Regressionen | Weitere 66 Namen zu Schaltern, Phasen, Rechten, PINs, Buchungen und Fehlerwegen | 134 | 122 |
| Verwaltung | Auswahl für Dienstvorlagen, Kostenstellen, Preise und Formulare, teils überlappend | 63 | 48 |
| Nachprobe zu Login und Markup | 21 Namen aus der oberen Auswahl nach der Änderung an Fokus und Feldabstand | 33 | 33 |
| Gemeinsame Dialogvorlage | Erneute Auswahl für Dienstvorlagen, Kostenstellen, Einzelpreise, Kioskkarten und Geräteliste nach Zusammenführung des Schließen-Buttons | 21 | 19 |
| Nachprobe zu kurzen Kioskdialogen | 12 Namen zu Anmeldung, Spende, Sperre, Geräten und Worker nach der Desktopkorrektur | 24 | 24 |
| PostgreSQL 17.12 | Zwei Konkurrenzproben, Migration mit vorherigen Einträgen, nachträglich gesperrtes Merkmal, Drosselung, wartende Anmeldung und ungleiche PINs | 12 | 11 |

Die angegebenen Django-Warnungen betreffen das fehlende lokale Verzeichnis `src/staticfiles/` in der Testumgebung. Sie traten auch in der Referenz auf. Die Browser haben die betroffenen Ressourcen über den lokalen Django-Testserver geladen. Überlappende Läufe werden nicht zu einer Gesamtzahl addiert.

### Ausgeführter Python-Code

Derselbe abgegrenzte Bereich `src/billing` mit `coverage run --branch`, einmal mit der obigen Referenzauswahl und einmal mit den fünf ergänzten Namen. Ausgeführte Anweisungen und Zweige jeweils bezogen auf die instrumentierten Stellen. Diese Zahlen beschreiben den lokalen Ausschnitt.

| Datei | Anweisungen vorher → nachher | Zweige vorher → nachher |
|---|---|---|
| `forms.py` | 509/987 → 511/989 | 49/298 → 49/298 |
| `models.py` | 1 583/2 118 → 1 591/2 122 | 96/384 → 102/386 |
| `pwa_views.py` | 45/51 → 45/51 | 4/8 → 4/8 |
| `src/billing` | 8 053/20 941 → 8 063/20 947 | 1 102/6 632 → 1 108/6 634 |

Der zeilenweise Vergleich der unveränderten Blöcke findet keine zuvor erreichte Anweisung und keinen zuvor erreichten Zweig, die jetzt fehlen. Drei bestehende Anweisungen und drei Zweige kamen im Statuspfad hinzu. In den bearbeiteten Blöcken stehen einer ersetzten Anweisung acht ausgeführte Anweisungen und drei ausgeführte Zweige gegenüber. Die Konstanten für die persönliche PIN und die Fallunterscheidung für den Status erklären den Zuwachs.

### Statische Prüfungen

Ruff prüfte die zehn geänderten Python-Dateien auf Regeln und Formatierung. Django meldete keine Probleme und erkannte keine neuen Migrationen. Die Typprüfung von `src` mit mypy fand in 263 Dateien keinen Fehler. Bei vier vorhandenen Stellen in `importers.py`, `admin.py` und `views.py` weist mypy darauf hin, dass es Funktionskörper ohne Typangaben standardmäßig auslässt. Node prüfte die Syntax der elf betroffenen JavaScript-Dateien. Der Vergleich der bestehenden Vorlagen ließ die Anzahl der Verweise auf benannte Routen und die Vorkommen von Formularzielen, Feldnamen und HTTP-Methoden unverändert.

### Bestand im Repository

| Statische Zählung | Main | Paket 5 |
|---|---:|---:|
| Python-Testmodule / Testfunktionen | 180 / 2 793 | 180 / 2 797 |
| `assert` / `pytest.raises` | 12 723 / 470 | 12 768 / 470 |
| Playwright-Dateien / direkte Testdeklarationen | 47 / 270 | 48 / 283 |
| `expect` einschließlich `expect.poll` und `expect.soft` | 3 452 | 3 673 |

Die vier neuen Python-Testfunktionen prüfen die Längenregel, den Dialogaufbau, die Statusanzeige und die Zeit- und Personenangaben im Dienstplan. Die bestehende Prüfung für ungleiche PINs läuft auf beiden Kioskrouten. Die Zählung der Python-Tests basiert auf dem Syntaxbaum, die der Browseraufrufe auf den Quellstellen unter `tests/e2e` (direkte Deklarationen mit `test` oder `directPostTest`). Schleifen und parametrisierte Fälle erzeugen zur Laufzeit weitere Prüfungen. Die Abweichungen sind oben erklärt. Keine hinzugefügten Skips, gelockerten Grenzwerte, pauschalen Fehlerausnahmen oder geänderten CI-Gates.

## Offline-Upgrade

Die [Worker-Konfiguration](../../../../src/billing/pwa_views.py) verwendet die nächste freie Basis 100 nach 99. Die Prüfung über alle drei Worker-URLs mit ein- und ausgeschaltetem privaten Offline-Modus ergab sechs passende Gültigkeitsbereiche und Cache-Namen.

| Bereich | Main | Paket 5 |
|---|---|---|
| `/` | `fliegerlager-admin-v103` | `fliegerlager-admin-v104` |
| `/kiosk/` | `fliegerlager-kiosk-v101` | `fliegerlager-kiosk-v102` |
| `/kiosk/` mit persönlicher Offline-Funktion | `fliegerlager-kiosk-v101-private-v2` | `fliegerlager-kiosk-v102-private-v2` |
| `/central/kiosk/` | `fliegerlager-central-v100` | `fliegerlager-central-v101` |

Ein eigener Chromium-Lauf installierte die tatsächliche PWA über `PWA.install` und öffnete sie über `PWA.launch` im Testprofil. Auf Main entstand offline ein verschlüsselter Auftrag mit nicht exportierbarem Schlüssel. Beim Update wechselte der private Worker von v101 auf v102. Die letzte Gegenprobe nach der Korrektur der Systemfarben verglich für sechs Dateien den vollständigen SHA-256-Wert der Cache-Antwort mit der jeweiligen Quelldatei. Hier stehen die ersten zwölf Stellen. Der separate Verwaltungs- und der Zentralcache behielten beim privaten Wechsel ihre alten Namen.

| Datei im privaten Cache | Main | Paket 5 |
|---|---|---|
| `app-v8.css` | `a4ee9a48207d` | `cb39b8e75de2` |
| `contextual-dialog.js` | `f92c6a9f0aa7` | `815ee3e959d4` |
| `kiosk-shell-layout.css` | `34a538e93db9` | `a82219ded5a1` |
| `admin-redesign.css` | `71a8aabc50ef` | `12c9e1f531c6` |
| `pwa.js` | `2796f8f31b27` | `0d7bbfccfea7` |
| `theme.js` | `481ae66ca415` | `481ae66ca415` |

Unmittelbar nach dem Wechsel waren Datensatz und verschlüsselter Inhalt bytegleich, die Zahl der Abholungen und Buchungen lag bei null. Nach Wiederverbinden und erneutem Öffnen gab es eine Abholung, eine Annahme, genau einen Datenbankeintrag, einen passenden Beleg und eine leere Warteschlange. Keine Klartextkopie im Auftrag, keine Wiederholung und kein Browserfehler. Nur die temporäre lokale Testinstallation wurde anschließend entfernt.

## Browser und Diagnose

Die ergänzenden Aufnahmen und Messungen liefen mit Playwright in lokalen Testprofilen. Für WebKit wurden die Abhängigkeiten von 23 ELF-Dateien lokal geprüft und die fehlenden Laufzeitbibliotheken über den Bibliothekspfad verfügbar gemacht. Der auf das Systemverzeichnis beschränkte automatische Host-Check erkennt diese Kopien nicht. Firefox benötigte die freigegebene lokale Ausführung außerhalb der Prozesssandbox. Die Testseiten und Datenbanken blieben lokal.

### Gezielte Browserauswahl im Repository

Zählung nach Testdatei, vollständigem Testnamen und Engine. Für denselben Fall zählt die letzte zugehörige Prüfung, auch bei einer gezielten Nachprobe. Enthalten sind die ursprünglichen Verwaltungsläufe und die nach den Änderungen erneut geprüften Pfade. Hauptzweig, Vorversuche, die gesonderten Messprogramme und Mehrfachläufe erhöhen die Zahl nicht. Die gezielte Auswahl umfasst 324 unterschiedliche Kombinationen. Die folgende Tabelle zeigt bestandene Fälle. Ein Strich bedeutet, dass die Auswahl für diese Datei auf Chromium beschränkt war.

| Datei | Chromium | Firefox | WebKit |
|---|---:|---:|---:|
| [`accessibility_navigation_focus.spec.js`](../../../../tests/e2e/accessibility_navigation_focus.spec.js) | 5 | 5 | 5 |
| [`admin_dialog_layout.spec.js`](../../../../tests/e2e/admin_dialog_layout.spec.js) | 5 | 5 | 5 |
| [`admin_redesign.spec.js`](../../../../tests/e2e/admin_redesign.spec.js) | 1 | 1 | 1 |
| [`camp_feature_controls.spec.js`](../../../../tests/e2e/camp_feature_controls.spec.js) | 2 | – | – |
| [`contrast_mode.spec.js`](../../../../tests/e2e/contrast_mode.spec.js) | 6 | 5 | 5 |
| [`cost_centers.spec.js`](../../../../tests/e2e/cost_centers.spec.js) | 1 | 1 | 1 |
| [`fliegerlager.spec.js`](../../../../tests/e2e/fliegerlager.spec.js) | 39 | 16 | 16 |
| [`kiosk_login_layout.spec.js`](../../../../tests/e2e/kiosk_login_layout.spec.js) | 9 | 9 | 9 |
| [`kiosk_mobile_balance_session.spec.js`](../../../../tests/e2e/kiosk_mobile_balance_session.spec.js) | 16 | 16 | 16 |
| [`manual_email.spec.js`](../../../../tests/e2e/manual_email.spec.js) | 7 | 7 | 7 |
| [`mobile_overlay_scroll.spec.js`](../../../../tests/e2e/mobile_overlay_scroll.spec.js) | 15 | 15 | 15 |
| [`offline_shifts.spec.js`](../../../../tests/e2e/offline_shifts.spec.js) | 3 | 2 | 2 |
| [`participant_entries.spec.js`](../../../../tests/e2e/participant_entries.spec.js) | 6 | 3 | 3 |
| [`pwa.spec.js`](../../../../tests/e2e/pwa.spec.js) | 11 | 8 | 8 |
| [`validation_paths.spec.js`](../../../../tests/e2e/validation_paths.spec.js) | 4 | 4 | 4 |
| **Zusammen** | **130** | **97** | **97** |

Im ersten Chromium-Block zu Dialogen und Sitzung bestanden 51 von 52 Fällen. Nach dem unten beschriebenen Fehler beim Aktivieren eines Geräts liefen dessen sieben gezielte Gegenproben durch. Die vier nachgezogenen Preisfälle bestanden ebenfalls. Die unveränderten Fälle für das Frühstück liefen in allen drei Engines mit aktiviertem Bildmodus. Das gilt auch für die beiden Varianten vor und während des Lagers. Für den Offline-Wiederanlauf werden die bisherigen Cache-Namen zusätzlich als Altstände geprüft. Die Datenbank- und Synchronisationsprüfungen blieben erhalten. Die Wartebedingungen für das geladene Teilnehmerlayout und die Abmeldung aus [#859](https://github.com/Camptower/camptower/pull/859) bleiben bestehen. Die gesamte GitHub-Suite steht bis zur Freigabe des Draft-PRs aus.

### Laufzeit der bestehenden Login-Prüfungen

Der ursprüngliche Ablauf ist gegenüber `07a97df` im Quelltext unverändert. Jedes Gerät durchläuft nacheinander 1280 × 900, 844 × 390, 740 × 390 und 390 × 844, einschließlich Lager-PIN, Registrierung öffnen und abbrechen, Darstellungseinstellungen, Tastatur, Screenshot und Anmeldung. In Firefox und WebKit erreichten beide Fälle zunächst die 30-Sekunden-Grenze. Die Abbrüche lagen an unterschiedlichen Stellen. In einer gesonderten Firefox-Messung ohne automatische Vorschaubilder der Ablaufspur bestand der zentrale Fall in 26,0 s. Der private Fall erreichte nach allen vier expliziten Screenshots das Zeitlimit. Keine Änderung an der Testkonfiguration des Repositorys.

| Gerät | Firefox auf Main | Firefox nach Korrektur | WebKit auf Main | WebKit nach Korrektur |
|---|---:|---:|---:|---:|
| Privat | 23,5 s | 17,9 s | 27,5 s | 24,8 s |
| Zentral | 16,4 s | 15,9 s | 25,4 s | 24,0 s |

Die angegebenen Läufe verwenden wieder die normale Aufzeichnung für den jeweiligen Bildmodus. Nach der Fokuskorrektur bestand Firefox die vollständige Auswahl aus der Login-Datei. In WebKit bestanden zunächst die sieben Fälle für Selbstregistrierung. Die beiden ursprünglichen Layoutfälle erreichten nach je vier Bildern erneut das Zeitlimit. Der gezielte Lauf der beiden Fälle mit einem zusätzlichen Zeitprotokoll des Testreporters wies alle acht abschließenden Anmeldungen nach. Die vier Abschnitte ab der jeweiligen Viewport-Änderung dauerten privat etwa 8,8, 5,2, 4,3 und 4,4 Sekunden, zentral 7,7, 4,5, 4,9 und 5,1 Sekunden. Die Laufzeit schwankt. Die Messung erlaubt keine sichere Zuordnung zu einer einzelnen Systemursache. Die gesondert reproduzierte Sichtbarkeitsabweichung im Tarif war keine Zeitüberschreitung.

### Verwaltung

Die Auswahl mit je zwölf Fällen umfasst [die neuen Dialogprüfungen](../../../../tests/e2e/admin_dialog_layout.spec.js), die vorhandenen Fälle für Kostenstellen, Preise und Dienstvorlagen, den Fehlerweg beim Speichern und die gesperrte Speicherung nach einer Abmeldung im zweiten Tab. Chromium bestand 12/12, Firefox 12/12 und WebKit zunächst 11/12.

Der WebKit-Fall „Shift template time fields remain stacked on mobile“ prüfte den Überlauf beim Wechsel von 390 × 844 dunkel nach 844 × 390 hell. Auf der Referenz bestand er im Einzellauf. Im neuen Layout hatten Fenster und Visual Viewport im Moment der Zwischenabfrage bereits die neue Breite. Die alte Mitte 195/422 und das dunkle Thema standen noch im Dokument. Die linke Kante des Dialogs lag bei −93 px. Erst das folgende Resize-Ereignis setzte die Mitte auf 422/195. Bei fünf beobachteten Wechseln lagen Position und Thema jeweils im ersten Animationsframe richtig und blieben stabil.

Der betroffene Test misst jetzt im ersten Frame die neue Mitte, alle vier Kanten, die Größe und Erreichbarkeit der Schließen-Schaltfläche. Danach läuft die bisherige Überlaufprüfung unverändert. Gezielte Gegenprobe je 1/1 in Chromium, Firefox und WebKit. Kein fester Wartewert und keine Änderung am gemeinsamen Positionierungsskript.

Auf dem geänderten Stand wurden pro Browser acht Darstellungen mit je 15 Varianten geprüft. Die 360 Ansichten umfassen darunter auch Formulare außerhalb der Dialoge. Für die Gegenprobe auf Main dienten dieselben Fälle in zwei Darstellungen und zusätzliche Desktopbeispiele in Chromium. In den 192 Dialogansichten blieben die Schließen-Flächen beim Scrollen an Ort und Stelle. Das X erreichte mindestens 7,98 ∶ 1, der Fokus darauf 9,82 ∶ 1. Bei 84 gesonderten Bildmessungen an leeren Kästchen über sieben Verwaltungswege in hell, dunkel und mit hohem Kontrast lag die schwächste sichtbare Kante bei 4,06 ∶ 1 in Chromium und Firefox und 3,78 ∶ 1 in WebKit. Bei der Radioauswahl erhielt das gewählte Feld auch dann eine Tastaturkontur, wenn WebKit nach einer Pfeiltaste kein `:focus-visible` meldete.

Eine weitere Tastaturprobe im Zwischenstand der Dienstvorlage zeigte im Querformat 568 × 320 eine teilweise abgeschnittene Beschreibung. Bei Tastaturfokus verschiebt sich der Inhalt jetzt nur so weit, bis das Feld mit etwas Rand sichtbar ist, sofern es in den Ausschnitt passt. Die Höhe von 108 px bleibt erhalten. Das native Zeitfeld in WebKit erhielt beim Tabben Fokus, jedoch keine Kontur über `:focus-visible`. Hier greift die gleiche Kontur zusätzlich bei `:focus`.

Beim Prüfen eines bereits gespeicherten Tagespreises blieb im Datumsfeld des Editors auf beiden Ständen das Datum leer. Die Bearbeitung übergibt ein Datum im Format Tag.Monat.Jahr an ein natives Datumsfeld, das eine ISO-Angabe erwartet. Die isolierte Gegenprobe mit dem Testdatum 17.09.2026 und dem Betrag 7,80 € zeigte nach Escape auf beiden Ständen unveränderte Daten. Der eigenständige Altbefund bleibt offen. Diese Änderung betrifft Darstellung und Bedienung der Dialoge und ändert keine Datumsübernahme.

In den zusätzlichen Prüfungen zur Verwaltung bestanden zuletzt 366 unterschiedliche Abläufe, 124 in Chromium und je 121 in Firefox und WebKit. Für die Tastaturfolge gab es insgesamt 21 sichtbare Feldwechsel. Beim WebKit-Lauf parallel zu einer weiteren Browserprüfung reichten 30 Sekunden für die Aufnahmen nicht aus. Die Einzelprobe ohne konkurrierenden Browser bestand in 9,8 Sekunden. Der zweiteilige Text blieb bis zur letzten Eingabemarke sichtbar. Der Abbruch löste keinen POST aus.

### Nachprüfungen zu K1, K2, K3, K10 und A10

1. In der ursprünglichen Registrierung und in beiden Varianten der Geräteumbenennung erzeugte das Ziehen von x = 15 nach x = 260 bei y = 3 ein Klickereignis auf dem Hintergrund. Chromium schloss das Fenster. Der gemeinsame Schutz erfasste im Zwischenstand nur den beim Seitenaufruf vorhandenen Gerätedialog. Die Anmeldung und der nach Aktivierung hinzugefügte Gerätedialog verwenden jetzt dieselbe Unterscheidung zwischen Ziehen und Tippen. Drei rote Prüfungen im Repository liefen nach der Korrektur grün. Ein bewusster Klick schließt weiterhin.
2. Im ersten Chromium-Lauf für Sitzung und Dialoge blieb ein widerrufenes Testgerät nach dem erneuten Aktivieren scheinbar inaktiv. Die simulierte Erfolgsantwort lag vor. Die im Test vorhandene ältere Seite enthielt keine Vorlage für den neuen Schließen-Button. Das Lesen von `content` an der fehlenden Vorlage brach das Aktualisieren der Zeile ab. Jetzt erhält eine neue Zeile das X aus der Vorlage, sofern sie vorhanden ist. Ältere Seiten behalten „Abbrechen“ und Escape. Die Gegenprobe prüft zusätzlich die Fehlermeldung, den Eingabefokus und die Rückkehr mit weiterhin aktivem Gerät. Die ursprüngliche Prüfung „Nicht aktiv“ vor der Neuanmeldung bleibt bestehen.
3. Der Rückweg von „Dienste“ über „Essen“ gab den Fokus zunächst an die Kachel statt an das angetippte Navigationsziel zurück. Nach der Korrektur erhält der sichtbare Navigationseintrag den Fokus. Beim Desktop-Einstieg dient die direkt erreichbare Aktion als Rückkehrziel.
4. In WebKit blieb im zentralen Kiosk bei der Tarifwahl nach dem Wechsel von 390 × 844 auf 568 × 320 das erste Kästchen hinter dem Aktionsbereich. Die Tastatur hatte den Fokus bereits richtig gesetzt. Die Aktionsgruppe verschob sich beim Scrollen von y = 245,7 auf 176 px, das Kästchen endete bei y = 224,5. Die Position vor dem Scrollen unterschätzte also den nötigen Platz. Dieser Zwischenstand versagte in drei gezielten Abläufen. Der Dialog reserviert jetzt die Höhe des gesamten Aktionsbereichs an seiner festen Endposition. Er prüft den Platz bei Fokus und bei Größenwechsel. Mit Drehung vor oder nach Tab und beim Wechsel zur nächsten Zeile endete das Kästchen jeweils bei y = 154,5. Die Zeile, die Mitte des Feldes und der Rückweg waren in allen drei Abläufen erreichbar. Die neue Drehprobe im Repository prüft die gesamte Labelzeile und den tatsächlichen Treffer mit `elementFromPoint`.
5. Die Begrenzung des neuen Rahmens auf den sicheren Bildausschnitt ersetzte im Zwischenstand die bisherige Maximalbreite zweier kurzer Kioskdialoge. Die neue Spendenprüfung meldete bei 1280 px Breite 1177,59 statt höchstens 560 px. Die private Nachrichtenauswahl erreichte bei 1440 px sogar 1324,8 px. Bei 390 px bestand die Spendenprobe dagegen bereits. Jetzt gilt die bisherige Breite für beide Kioskdialoge auch bei großem Fenster. Beim Spenden dient die vorhandene Aktionsgruppe zugleich als gemeinsame Regel für Abstand und Zielgröße. Die eigene Layoutprüfung misst Schließen, Abbrechen und Speichern. Sie ergänzt den vorhandenen Ablauf mit ungültigem Betrag, Erfolg, Konfetti, verringerter Bewegung und Rückkehr.

### Wischen und Sicherheitsränder

Zwölf Chromium-Abläufe mit über das Browserprotokoll vorgegebenen Sicherheitsrändern prüfen Check-in, Abendkalender und „Mehr“ jeweils privat und zentral. 390 × 844 mit 34 px oben und 28 unten sowie 844 × 390 mit 44 px links und rechts und 21 unten. Alle drei Dialogtypen lassen Berührungen am X zu, der Ausschnitt bewegt sich und die Seite im Hintergrund bleibt stehen. Der private Kalender auf dem schmalen Gerät reicht von y = 42 bis 759. Die Navigation hat eine Höhe von 85 px einschließlich der 28 px am unteren Rand. Im Querformat reichen die 44 px an jeder Seite plus die 8 px Außenabstand.

Die ersten acht Menü- und Kalenderfälle bestanden. Die vier Check-in-Fälle warteten auf ein freigegebenes Kästchen in einer bislang leeren Anmeldung. Die Nächte sind erst nach Angabe eines gültigen Aufenthalts wählbar. Die ergänzende Gegenprobe prüft die Sperre vor und nach Eingabe der Anreise, setzt dann die Abreise und tippt tatsächlich auf die erste freigegebene Nacht. Die vier Abläufe bestanden mit erhaltenen Daten und unverändertem Auswahlzustand nach Wischen im Inhalt und am Rand. Das Schließen löste keinen POST aus.

### Bildmodus

[#836](https://github.com/Camptower/camptower/issues/836) ist der separate historische Fehler im optionalen WebKit-Bildmodus. Die bestehende Lösung aus [#842](https://github.com/Camptower/camptower/pull/842) bleibt erhalten. Beim direkten Aufruf von `page.screenshot()` im ersten externen Vergleichsprogramm trat die bekannte Ablehnung des von Playwright eingefügten Stils erneut auf. Auch die Ablaufspuren der älteren Login-Layoutfälle mit direktem Screenshot zeigen diese Meldung bei der Bildaufnahme in WebKit. Die direkten Aufnahmen dienen nicht als Beleg. Für die ergänzenden WebKit-Bilder verwendet der Vergleich deshalb ebenfalls einen einzelnen Frame über `page.screencast` nach dem Laden der Schriften. Keine Änderung der CSP und kein Ausfiltern der Meldungen. Die eingebetteten Bildpaare stammen aus Chromium.

### Ergänzende Messungen an der Anmeldung

- Beim vollständigen Laden und bei aktiver Cache-Kontrolle gab es je 24 erfolgreiche Öffnungen über den sichtbaren Auslöser. Die zugehörige Notiz und die Tarifzeilen hatten in allen 24 Ansichten dieselbe Breite. Kein waagerechter Überlauf. Die Tarifmarkierungen waren jeweils 18 × 18 px groß und sämtliche gemessenen Zeilen mindestens 44 px hoch.
- Eine getrennte Messung der Eingabe erfasst beide Kioskarten, je zwei Farbschemata und Kontraststufen in drei Engines. Die 24 Tipps ergaben pro Browser 56 vertrauenswürdige Einzelereignisse. In jeder Folge gab es genau ein `touchstart`, ein `touchend` und einen Klick. Der Textrahmen blieb bei allen 168 Ereignissen vollständig innerhalb der Schaltfläche, die Deckkraft lag bei 1 und das geringste Kontrastverhältnis bei 5,98 ∶ 1. Firefox meldete während der protokollierten Touch-Ereignisse kein `:active`. Die gesonderte Probe mit gedrückter Maustaste prüfte `:active` auch dort. Keine Registrierungsanfrage beim Öffnen oder Schließen.
- Vor der Messung im hellen hohen Kontrast behielt Chromium in einer Variante vom vorherigen Tipp den Hover-Zustand. Der Zeiger wird bei der getrennten Stilprüfung vor der Messung aus der Fläche bewegt. Die Prüfung kontrolliert den jeweiligen Pseudozustand. In dieser Variante sind es in Ruhe 21 ∶ 1 und beim Drücken 11,30 ∶ 1.
- Im WebKit-Vergleich mit der Referenz erreichte einer von zwölf Fällen beim Dokumentieren des Entwurfs im zentralen Kiosk mit 1440 px Breite das Zeitlimit. Die Ablaufspur zeigte nach rund 28,4 Sekunden Schritt 2 mit ausstehender Layoutmessung. Die Einzelprobe auf der Referenz bestand in 18,3 s, der entsprechende Fall mit der Korrektur in 20,0 s. Auf dem neuen Stand liefen alle zwölf Fälle durch.
- Nach einer zweiten Anfrage an dieselbe Adresse lief die Schriftprüfung des Messprogramms gelegentlich noch im abgelösten Dokument. Betroffen waren zwei WebKit-Proben zur Drosselung und eine Chromium-Probe zur Rückkehr aus der zentralen Offline-Sperre. Die Gegenproben warten auf das neue Hauptdokument und bei den Formularen zusätzlich auf die zugehörige POST-Antwort. Die Fälle liefen mit unveränderten Prüfungen in 8,6 s, 9,1 s und 14,4 s durch. Es gab keine Änderung am gemeinsamen Testhelfer oder an den Zeitgrenzen.

Die ergänzenden Messungen trennen den ersten Tipp vom POST. Bei gestaffeltem HTML erhielten beide Routen in allen drei Browsern jeweils genau einen Klick vor der Initialisierung. Bei zwölf PIN-Fehlern je Stand (390 und 1440 px Breite) war der HTTP-Status stets 400. Nur nach der Korrektur war der Dialog in allen zwölf Fällen modal, mit Fokus auf der Wiederholung und leeren PIN-Feldern. Die Gegenproben zum gesperrten Merkmal lieferten sechsmal 403. In sechs weiteren Fällen folgte auf 400 die Drosselung mit 429. Chromium und WebKit meldeten zu jedem dieser Statuscodes zusätzlich die entsprechende HTTP-Fehlermeldung in der Konsole. Firefox meldete nur die HTTP-Antwort. Die Einzelprotokolle enthalten diese Meldungen.

### Dialoge und Vergrößerung

Die Messung im privaten und zentralen Kiosk umfasst 15 Dialogtypen bei 320 × 640, 390 × 844, 568 × 320, 820 × 1024, 844 × 390 und 1440 × 960. Die Fenster und verfügbaren Aktionen unterscheiden sich je nach Gerät. Die 362 Zustände verteilen sich auf 174 in Chromium und je 94 in Firefox und WebKit. In 238 Fällen gab es einen inneren Scrollweg. Am Anfang, in der Mitte und am Ende blieb jeweils genau ein modales Fenster sichtbar. Das X war an derselben Höhe erreichbar und maß 44 × 44 px. Beim erneuten Öffnen starteten 69 zuvor geprüfte Inhalte bei Position 0. In 23 Wechseln zwischen Tagen und Personen begann der Inhalt oben mit Fokus auf der jeweiligen Überschrift.

Im privaten Kiosk dienten Check-in, Kontakt, Spende, Familienverwaltung, Installationsanleitung, Abendkalender, „Mehr“, PIN-Wechsel, Schnellbuchung und Auslagen als Stichprobe bei 200 % Browserzoom. Bei 1280 × 1024 ergaben sich in allen drei Engines 640 × 512 CSS-Pixel und ein Pixelverhältnis von 2. Die Vergrößerung erfolgte über `chrome.tabs.setZoom` im lokalen Chromium-Profil, `Page.setZoom` in Firefox und `Playwright.setPageZoomFactor` in WebKit. In WebKit wurde für die Berührung der Skalierungsfaktor des Fensters berücksichtigt. Alle 30 Auslöser erhielten je ein vom Browser als vertrauenswürdig erkanntes `touchstart`. Die größte Abweichung von der Mitte betrug horizontal 1 px und vertikal 0,7 px. Die Dialoge öffneten sich modal und ließen sich mit Escape schließen.

### Übergang auf die neuen Assets

Über zwei lokale Django-Server lieferte derselbe Ursprung zuerst die vorherige Fassung, dann neues HTML mit dem alten Worker und zuletzt den neuen Worker. Auf dem alten Stand war der Auslöser als `button-link` gerendert. Schon vor der Aktualisierung des Workers erschien der neue sekundäre Button. Die Prüfung verglich die geladene `app-v8.css` und die Antwort aus dem Cache mit dem vollständigen SHA-256 der jeweiligen Quelle. Beim dunklen Schema ergaben sich sowohl im Übergang als auch nach der Aktualisierung rund 7,98 ∶ 1 beim Drücken. In allen sechs Kombinationen aus Browser und Kiosk war ein Tipp ausreichend. Escape und Abbrechen führten zum Auslöser. Die einzige POST-Anfrage ging an den Lagerzugang.

Im ersten privaten Firefox-Lauf war auf Main nach der Lager-PIN `navigator.serviceWorker.ready` erfüllt. Die Login-Seite hatte dennoch keinen `controller`. Die URL-Prüfung scheiterte vor dem Umschalten auf den neuen Stand. Die genaue Reihenfolge der internen Aktivierung ist damit nicht geklärt. Die gezielte Gegenprobe für ein bereits kontrolliertes Profil prüfte schon vor der Lager-PIN die URL und den Zustand `activated` sowie den Cache. Direkt nach dem Wechsel zur Login-Seite mussten Controller, Geltungsbereich und Hash erneut passen. Diese Probe bestand einschließlich beider Versionswechsel in 7,1 s. Die Tests der erstmaligen Anmeldung im leeren Profil bleiben davon getrennt.

### Fokus und Markierungen bei erzwungenen Systemfarben

In Firefox waren die Konturen vorhanden und drei Pixel stark. Bei der Prüfung der tatsächlichen Bildpunkte lag der Fokus an „Selbst registrieren“, am Tarifkästchen und am X der Schnellbuchung dennoch knapp unter 3 ∶ 1. In der hellen Systempalette des lokalen Firefox entsprach `Highlight` einem `#3399ff` auf `#ffffff`. Die isolierte Auswahl einer Preisart verwendete dieselbe Kombination für den markierten Radiobutton.

Drei neu ergänzte Prüfungen scheiterten in diesem Zwischenstand. Die Preisprüfung maß 2,94066 ∶ 1, der Tarif nach dem Drehen des Fensters und das X im Menü verwendeten weiterhin das helle Blau. Die betroffenen Dialoge und die Registrierung übernehmen jetzt `CanvasText` für den Fokus. Bei den selbst gezeichneten Kästchen und Radiobuttons kommen `CanvasText` und `Canvas` als Paar zum Einsatz. Die Farben folgen weiter der Palette des Betriebssystems.

| Fokussiertes Element in Firefox bei 390 × 844 | Zwischenstand | Mit Korrektur |
|---|---:|---:|
| Selbst registrieren | 2,94 ∶ 1 | 21 ∶ 1 |
| Erste Tarifoption | 2,94 ∶ 1 | 21 ∶ 1 |
| X in „Artikel buchen“ | 2,94 ∶ 1 | 21 ∶ 1 |
| Auswahl in „Artikel buchen“ | 21 ∶ 1 | 21 ∶ 1 |

Die Messung vergleicht Bildpunkte entlang der oberen Kontur mit der angrenzenden Fläche und verwendet den Median im mittleren Abschnitt. Die Werte gelten für das geprüfte Browserprofil. Die elf gezielten Fälle einschließlich Tarif, Rückkehr aus dem Menü, Preiswahl, erstem Tipp, Fehlerantwort sowie privatem und zentralem Kalender bestanden anschließend in Chromium, Firefox und WebKit. Diese 33 Kombinationen sind in der Browserauswahl oben enthalten.

Bei denselben vier Zielen in Chromium lagen die Mediane ebenfalls bei 21 ∶ 1. In WebKit erreichten die Bildpunkte des komprimierten Screencast-Frames zwischen 18,85 und 21 ∶ 1. Alle drei Browser prüften zusätzlich im eigenen Fenster für Preisregeln die Tastaturwahl von „Getränk“ und „Sonstiges“ sowie die Markierung „Für Kinder“. Die Systemfarbe des Texts zeichnet die Auswahlkante, die Fläche bildet das Gegenstück. Die Pfeiltaste, Tab, Umschalt+Tab und Leertaste blieben wirksam. Es gab keine Speicherung.

Die ergänzenden Bedienproben zu den Systemfarben ergeben 24 Kombinationen aus Anmeldung oder Schnellbuchung, privatem oder zentralem Kiosk, angefordertem hellem oder dunklem Schema und drei Browsern. Jede Prüfung verlangt sichtbaren Tastaturfokus, die tatsächliche Trefferfläche, das Umschalten der Auswahl ohne POST und eine leere Liste unerwarteter Fehler. In der Anmeldung wird zusätzlich die Schrift in Ruhe und beim Drücken gegen 4,5 ∶ 1 geprüft. Der letzte Cache-Wechsel verwendete in allen sechs Kombinationen dieselbe CSS-Prüfsumme wie die aktualisierte private Testinstallation.

### Abgleich mit den nachgerückten Änderungen

Die lokale Änderung bleibt auf der beauftragten Basis `07a97df`. Beim erneuten Vergleich war [Main auf `5de38a7`](https://github.com/Camptower/camptower/commit/5de38a7ea74416cb15fa3fcd2a04b28785339e08) nach [#855](https://github.com/Camptower/camptower/pull/855) und [#849](https://github.com/Camptower/camptower/pull/849). Die beiden Änderungen betreffen Tests und CI. Die Cachebasis auf Main blieb bei 99. In zwei Dateien treffen die Änderungen zusammen. In `tests/TEST_MAP.md` liegen die Ergänzungen an verschiedenen Stellen. Der Spendentest aus #855 in `tests/e2e/fliegerlager.spec.js` blieb im gemeinsamen Vergleich bytegleich. Die zusätzliche Messung der Spendenaktionen liegt in `kiosk_mobile_balance_session.spec.js`.

In getrennten Git-Indizes ließen sich beide Patches in beliebiger Reihenfolge anwenden. Beide Wege ergaben denselben Dateibaum. Eine eigene Arbeitskopie mit den kombinierten Änderungen diente der zusätzlichen Spendenprobe. In Chromium, Firefox und WebKit bestanden je zwei Fälle mit #855. Diese sechs Fälle sind separat gezählt. Die Spendenprobe lief in Chromium und Firefox vor der letzten CSS-Korrektur und in WebKit danach. Diese Korrektur betrifft ausschließlich erzwungene Systemfarben. Der Spendenablauf verwendet in allen drei Browsern das normale Farbschema. Die gezielten Prüfungen mit erzwungenen Systemfarben liefen anschließend in allen drei Browsern. Vor einer Veröffentlichung muss der dann aktuelle Main erneut abgeglichen werden.

### PR #861 · Schnellbuchung im gedrehten Fenster

Der normale Merge von [Main nach #856](https://github.com/Camptower/camptower/commit/a30c349edb91d97ee29540e42f07371ea68d5a25) ergab denselben Git-Baum wie die vorab geprüfte Kombination. Der Spendenfall aus #855 blieb bytegleich. Beim [ersten vollständigen CI-Lauf](https://github.com/Camptower/camptower/actions/runs/53035074057/job/164220776554) meldete Chromium nach dem Wechsel von 390 × 844 auf 844 × 390 in beiden Versuchen neun überstehende Bedienelemente der Schnellbuchung. Das Fenster hatte bereits die neue Breite. Der Dialog verwendete noch die alte Mitte von 195 px.

Bei drei lokalen Durchläufen mit der bisherigen Prüfung blieb das Zeitfenster unauffällig. Eine Messung beim Zurückdrehen zeigte dagegen eine rechte Dialogkante bei 601 px in einem 390 px breiten Fenster. Die Schließen-Schaltfläche war in diesem Moment unerreichbar. Die neue Prüfung erfasste schon beim ersten Größenereignis einen versetzten, abgeschnittenen Dialog und schlug vor der Korrektur fehl.

Bei übereinstimmendem Layout und sichtbarem Bereich zentriert CSS den Dialog sofort. Nur bei abweichenden Maßen oder Versatz überschreibt das Skript die entsprechende Achse. In Chromium lagen bei acht Richtungswechseln alle 57 Messungen im Fenster, Schließen war jedes Mal erreichbar. Bei zweifacher Vergrößerung folgte die Dialogmitte dem 195 × 422 px großen sichtbaren Ausschnitt. Nach dem Zurücksetzen griff wieder die CSS-Position. Eine physische Bildschirmtastatur war nicht Teil dieser Messung.

Der bestehende Test prüft den Überlauf weiterhin unmittelbar nach dem Drehen und nun auch beim Zurückdrehen. Dazu kommen die erste Position, die Kanten und der Treffer auf Schließen. Auswahl, Bestätigung, genau ein Buchungs-POST und Storno blieben erhalten. Nach der Korrektur bestanden lokal je 16 gezielte Fälle in Chromium, Firefox und WebKit. Darunter waren beide Kioske mit früher Berührung, wiederholtem Einstieg und PIN-Korrektur sowie die zwei im ersten CI-Lauf erst beim zweiten Versuch bestandenen Fälle für Kontaktpersonen und Profilmenü.

Die erneute lokale Installation mit Main nach #856 und das Upgrade auf den korrigierten Stand bestätigten den privaten Cachewechsel von v101 auf v102. Die oben dokumentierte Prüfsumme von `contextual-dialog.js` gehört zum Stand vor der Drehkorrektur. Danach lautet ihr Anfang `9eb1647a90e0`. Alle zwölf Vergleiche der sechs Dateien vor und nach dem Wechsel stimmten mit den Quelldateien überein. Der verschlüsselte Auftrag blieb offline bytegleich. Nach Wiederverbindung und erneutem Öffnen gab es genau einen Eintrag, einen Beleg und keine offenen Aufträge.
