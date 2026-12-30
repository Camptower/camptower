# Persönliche CampTower-App bei einer Netzpause

**Stand für 1.0 · isolierter Test von [#693](https://github.com/Camptower/camptower/issues/693).** Wer die persönliche App installiert und einmal online angemeldet hat, kann nach dem ersten erfolgreichen automatischen Laden Getränke, Essen und Dienste für sich anfragen. Ein eigener Einrichtungs- oder Vorbereitungsschritt entfällt. Eine Buchung entsteht erst bei der Serverprüfung. In der Standardinstallation bleibt die Funktion bis zur fachlichen und technischen Freigabe gesperrt.

[Ansichten der laufenden App](../design/stitch-review/offline-844/README.md) · [Papierverfahren](../pwa-push.md) · [Notfallkarte](../notbetrieb.pdf) · [Architekturentscheidung zur Mandantentrennung](adr-tenant-isolation.md)

## Vom App-Symbol zum Beleg

1. **Einmal online starten.** Die private PWA startet unter `/kiosk/`. Nach der regulären Anmeldung lädt sie die zulässigen Angebote im Hintergrund. Erst **Buchungen · Offline bereit** zeigt an, dass der aktive Service Worker die anonyme Ansicht gespeichert hat und der Gerätespeicher geprüft wurde. Die normale Startseite und die Online-Formulare bleiben verfügbar.
2. **Bei Ausfall auswählen.** Die App öffnet die lokal verfügbare Ansicht auch nach Schließen und Neustart. Bei einer Störung nur der Schnittstelle führt der feste Status auf der Startseite zu **Meine Buchungen**. **Offline · Anfragen lokal speicherbar** zeigt, dass lokale Eingaben möglich sind. Der Stand, die Grenze für den Abgleich und der Vorbehalt früherer Sperren stehen bei den Angeboten.
3. **Jede Absicht einzeln bestätigen.** Auswahl allein bewirkt nichts. Der Knopf nennt bei Kosten Menge beziehungsweise Mahlzeit, Datum, Variante, Betrag und den verbindlichen Auftrag bei Verbindung. Dienste werden ausdrücklich angefragt. Erst nach erfolgreichem lokalem Schreiben zählt die App die Anfrage als offen. Zwei bewusst bestätigte Wasser für je 1,50 € sind zwei Vorgänge. Ein erneuter Übertragungsversuch bleibt derselbe Vorgang.
4. **Offen lassen oder erneut öffnen.** Die App prüft beim Öffnen, bei Rückkehr in den Vordergrund, bei einer Netzmeldung und nach Wartezeiten erneut. **Jetzt abgleichen** startet die Prüfung sofort. Die App setzt keinen Hintergrunddienst auf iOS voraus. Bei geschlossener App kann der Abgleich bis zum nächsten Öffnen warten.
5. **Ergebnisse prüfen.** Ein offener Vorgang kann bereits angekommen sein. Bei unklarem Ausgang keine Ersatzbuchung anlegen. Ein lokaler Abbruch verhindert einen neuen Versand dieses Wunschs. Bei einem bereits angekommenen Auftrag hat der Beleg Vorrang. Ein Abbruch storniert keine Buchung.

| Dauerhafter Status | Bedeutung und nächster Schritt |
| --- | --- |
| **Offline · Eingaben gesperrt** | Gemeinsame Notfallkarte. Letzte Übertragung klären, Papierverfahren beachten. |
| **Offline · nur Notfallhilfe** oder **nur gespeicherte Daten** | Kein nutzbarer lokaler Auftrag möglich. Erst online neu laden. |
| **Offline · 2 Anfragen offen** | Im Ausgangskorb liegen zwei ungeklärte IDs. Nach Neustart erscheinen ohne Anmeldung nur Kurzkennungen und Anzahl zum eindeutigen aktiven Stand. |
| **Zugang prüfen** | Access oder CampTower verlangt eine neue Anmeldung oder hat die Berechtigung verweigert. Nur dasselbe berechtigte Konto kann die eigenen Vorgänge klären. |
| **Abgleich läuft** | Der Server ist erreichbar. Der Zähler bleibt bis zum passenden Ergebnis sichtbar. |
| **Getränk gebucht**, **Essen gebucht**, **Dienst übernommen** | Für die jeweilige ID liegt ein geprüfter Serverbeleg vor. Bei späterer Stornierung gilt der aktuelle Serverstand. |
| **Angebot geändert**, **Essen gesperrt**, **Dienst nicht mehr verfügbar** | Die betreffende Anfrage blieb ohne Wirkung. Aktuelles Angebot prüfen oder mit der Lagerleitung klären. Andere Aufträge haben eigene Ergebnisse. |
| **Bestätigung abgelaufen** oder **Ergebnis unklar** | Bei abgelaufener Zulassung keine nachträgliche Ausführung. Bei unklarem Ergebnis erst den Status mit der Leitung klären. |

Ein gewöhnlicher Tab, erstmals offline gestartete Geräte, gelöschter Speicher oder noch fehlende Dateien bieten keine Garantie für einen Offline-Start. Auch eine Android-Verweisadresse belegt keine Installation. Die Oberfläche nutzt den eigenständigen Anzeigemodus oder das iOS-Merkmal `navigator.standalone`. Diese Merkmale steuern die Anzeige. Zugriff und Wirkung entscheidet immer der Server.

## Umfang und fachliche Grenzen

Der Test gilt für volljährige, registrierte oder aktive Hauptpersonen im laufenden Camp mit privater Anmeldung, aktueller PIN und erfüllten Pflichten. Freigaben gelten getrennt für `drinks`, `meals` und `shifts`. Der bestehende Adaptervertrag gewährt ohne ausdrückliche Erweiterung höchstens Dienste.

| Bereich | Lokal verfügbar | Serverentscheidung |
| --- | --- | --- |
| Getränke | Höchstens 24 eindeutige, neutral benannte Angebote der regulären Erwachsenenpreisliste. Pro Anfrage eine Einheit zum angezeigten Preis. | Dieselbe aktive Regel am aktuellen Camptag, unveränderter Preis und Anwendbarkeit. Die UUID ist zugleich `Charge.kiosk_confirmation_nonce`. |
| Essen | Frühstück und Abendessen für heute und morgen innerhalb des Camps. Datum, Variante und Preis, keine Menüfreitexte. | Aktuelle Regel einschließlich Tagespreis und Sperrstatus. Kein Überschreiben bereits bearbeiteter oder zurückgenommener Anmeldungen. Eine einzelne Offline-Anfrage betrifft genau eine Mahlzeit an einem Datum. |
| Dienste | Bis zu 32 heutige, eindeutig benannte und minutengenaue Zeitfenster aus einer festen Liste ohne Freitext, Belegung oder Namen. | Unveränderter Dienst einschließlich `assignment_revision`. Offener eigener Platz, noch kein Beginn, keine Doppelbelegung, kein Tausch. |
| Alle weiteren Wege | Unabhängige Notfallkarte und kontrollierte Papierunterlagen | Zentralkiosk, Verwaltung, Anwesenheit, fremde Konten, Familienbuchungen, Freigaben, sensible Stammdaten, Storno, Tausch, Spenden, Zahlungen und Abrechnung bleiben online. |

Die bestehenden [Online-Regeln](../../src/billing/services.py) bleiben maßgeblich. `meal_booking_cutoff_time` ist eine Richtzeit. Ist das Angebot unverändert und die Mahlzeit weiter offen, kann die Anmeldung nach der Richtzeit gelingen. Eine versandte Bestellung oder ein manueller Abschluss sperrt das betroffene Abendessen. Weder die bestellte Menge noch die Kosten ändern sich durch die abgewiesene Anfrage. Das bestehende Online-Formular für mehrere Tage bleibt atomar. Bei einer gesperrten Auswahl wird kein Teil daraus gebucht. Die PWA zerlegt dieses Formular nie.

Getränke und Mahlzeiten erzeugen bei Erfolg reguläre Kostenpositionen im persönlichen Konto. CampTower rechnet diese nachgelagert ab. Ein verfügbares Guthaben von 0 € sperrt die heutige Online-Buchung nicht. Die PWA hält keinen lokalen Saldo, reserviert kein Guthaben und führt keine Zahlung aus. Bei einer späteren Guthabenpflicht muss die Zulassung vor dem Schreiben die neue Regel unter denselben Sperren prüfen. Bis dahin darf dafür keine automatische Freigabe erteilt werden.

### Zeitpunkt, Preise und Verfügbarkeit

Ein Browser kann nach einem Neustart keine beweiskräftige Offline-Uhrzeit liefern. Die App sendet deshalb weder einen Buchungszeitpunkt noch einen frei wählbaren Preis. Sie zeigt den Serverstand und die obere Grenze des Abgleichs. In der Testumgebung gilt die Zulassung höchstens eine Stunde ab Ausgabe des Angebotsstands, längstens bis zum nächsten Berliner Tagesbeginn. Diese Stunde dient der Simulation von Funklöchern einschließlich Neustart. Für echte Camps ist die Dauer offen. Live prüft die Seite Datum, monotone Laufzeit und Abweichungen zur Geräteuhr ab zwei Sekunden. Eine Uhrkorrektur kann die Eingabe lokal sperren, aber nie die Serverfrist verlängern.

**Nachweis über das gesamte Intervall.** Zum Ausgabezeitpunkt T0 speichert der Server den Angebotsstand samt Preisregel, Version, Datum und den für die Mahlzeit maßgeblichen Menü-, Bestell- und Sperrmerkmalen. [Signale](../../src/billing/signals.py) und [ORM-Sammelschreibwege](../../src/billing/offline_versions.py) markieren die erste zwischenzeitliche Änderung pro Camp und Angebotsgruppe. Das gilt auch bei zeitweise abgeschaltetem Adapter. Ein Preiswechsel von 1,50 € auf 1,85 € und zurück ist dadurch erkennbar. Beim Abgleich T1 muss das Angebot für den gesamten nachweisbaren Zeitraum gelten. Zusätzlich prüft der Server die aktuellen Daten, Rechte und Fristen unter Sperren. Eine Abfrage heutiger Zeilen mit einer alten Uhrzeit reicht dazu nicht.

Diese Prüfung ist konservativ. Auch Änderungen an einem anderen Getränk desselben Camps können eine Getränkebuchung zur Klärung stellen. Eine reine Getränkepreisänderung lässt unabhängige Essensanfragen zu. Direkte SQL-Eingriffe, unkontrollierte Datenimporte und ein Wiederherstellen der Datenbank liegen außerhalb dieses Nachweises. Vor solchen Eingriffen die Zulassung sperren, die Generation wechseln und offene Vorgänge abgleichen. Ohne nachvollziehbaren Stand gibt es keine Rückdatierung, Ersatzmenge oder automatische Preisänderung. Eine Ausnahme nach echter Sperre oder Frist wäre eine neue fachliche Entscheidung.

## Daten und Zuständigkeiten

| Ort | Inhalt und Grenzen |
| --- | --- |
| [Service Worker](../../src/templates/billing/service_worker.js) | Getrennte Caches je Oberfläche. Nur geprüfte statische Dateien, die allgemeine Karte und bei zugelassenem Test die anonyme [App-Ansicht](../../src/templates/billing/offline_shifts.html) mit `X-CampTower-Shell: private-v2`. Keine persönlichen HTML-Seiten, API-Antworten, Sitzungsdaten, Formulare oder POST-Wiederholungen. |
| [PWA](../../src/static/billing/offline-shifts.js) | Der aktive Speicher enthält die aktuelle Verfügbarkeit, lokale Beschriftungen, CSRF-Wert und geprüfte Belegdetails. Beim Verlassen verwirft die App diese Daten. |
| IndexedDB | `camptower-private-shifts-v1/day`, eine Zeile pro pseudonymer Eigentümerkennung. Neutraler Katalog mit Zeitgrenzen, freie Einmal-IDs und nicht exportierbare Schlüssel. Im Ausgangskorb liegen je ID der verschlüsselte Wunsch, der Initialisierungsvektor, ein Vergleichswert und der Nachweisschlüssel. Keine PIN, Namen, Salden, Belegtexte, Sitzungstoken oder Belegungsdaten. |
| [Servermodell](../../src/billing/models.py) | `OfflineCatalog` bindet Camp, Angebotsreferenzen, Ausgabe, Ende, Änderungspunkte und Widerruf. `OfflineShiftOperation` behält seine UUID, Bindungen und den eindeutigen Endzustand. Ein erfolgreicher Beleg hat genau eine Zuordnungs- oder Kosten-ID. Abbruch und Konflikt haben keine Wirkung. |
| [Zulassung und Journal](../../src/billing/offline_shifts.py) | Aktuelle private Sitzung, Lagerzugang und Geräteschlüssel, Camp, Einwilligungen, PIN, Generation, Rolle und Module. Die Zielperson ergibt sich ausschließlich aus der Anmeldung. Die Autorität entscheidet über jede neue Wirkung. |
| [Angebote und Fachbefehle](../../src/billing/offline_catalog.py) | Eingeschränkte Projektion für die persönliche App, Versionsvergleich sowie bestehende Dienste-, Essens- und Kostenpfade aus [Kiosk](../../src/billing/views.py) und [Services](../../src/billing/services.py). |

Der Eigentümerwert bindet Verein, Wiederherstellungsgeneration, Camp, Lagerzugangsgeneration, Person, signierte Gerätefreigabe und private Oberfläche. Die Berechtigungskennung umfasst zusätzlich Revision, PIN-Stand, Schalter, zugelassene Bereiche und Einwilligungen. Nach Ablauf einer Sitzung kann dieselbe Person mit unverändertem Zugang auf demselben Gerät erneut einsteigen. Ein anderes Konto sieht weder fremde offene IDs noch Belege. Ein Kaltstart ohne Netz verwendet nur einen eindeutigen aktiven Katalog. Auch eigene und volle Dienste und bereits bearbeitete Mahlzeiten bleiben darin neutral sichtbar, um persönliche Belegung nicht durch Auslassungen zu verraten. Die Online-Ansicht beschränkt die Auswahl auf aktuell nutzbare Einträge. Nur der Server kann die Verfügbarkeit bestätigen.

Die Auswahlreferenz bindet die Katalog-ID und genau die sichtbaren Felder `[Art, Bezeichnung, Detail, Datum, Betrag]`. Der Browser verschlüsselt die Referenz mit AES-GCM, zufälligem 96-Bit-IV und Zusatzdaten aus Schema, Eigentümerkennung und UUID. Der lokale Schlüssel erlaubt nur Verschlüsselung. Der Server leitet zwei getrennte Schlüssel je Vorgang ab und gibt den Entschlüsselungsschlüssel erst nach erneuter Prüfung eines offenen, zugelassenen Vorgangs heraus. Der HMAC zum Vergleich eines Belegs bindet ID und Auswahl. Ein Web Lock schützt konkurrierende Fenster. Das Entfernen der freien ID und das Einfügen des verschlüsselten Auftrags geschehen in einer IndexedDB-Transaktion. Ein anderes Fenster darf keine Bestätigung auf eine neue ID oder einen höheren Preis übertragen.

## API und Abgleich

Die [Routen](../../src/billing/urls.py) liegen unter `/kiosk/offline/v1/`. Gleicher Origin, persönliche Sitzung, bestehender [Lagerzugang](../../src/billing/kiosk_access.py), CSRF für POST, `private, no-store`, kleine JSON-Objekte bis 1.024 Byte und genau die erwarteten Felder. Antworten tragen `schema=1`. Die App akzeptiert keinen frei bestimmten Betrag, Kontoinhaber, Zeitpunkt oder Buchungspfad.

| Befehl | Anfrage | Antwort |
| --- | --- | --- |
| `GET context/` | Aktuelle Cookies | `owner`, `logout_tag`, `csrf` und `server_time` |
| `POST catalog/` | `{}` oder `{"known":"…"}` mit Katalog-ID | `owner`, `logout_tag`, `catalog`, `server_time`, `expires_at`, `items`, `available`, `unchanged` und `tickets`. Je neuem, nicht leerem Stand zwölf getrennte UUIDs mit `device_key` und `data_key`. Bei unverändertem, ausreichend lang gültigem Stand bleiben die IDs erhalten und die Schlüssel werden nicht erneut ausgegeben. |
| `POST challenge/` | `operation` | Dieselbe ID und eine frische, höchstens 60 Sekunden gültige `challenge` |
| `POST status/` | `operation`, `challenge`, `proof`, leeres `choice` | Bestehender Beleg, `review` zur Klärung oder `prepared` mit Datenschlüssel |
| `POST claim/` | Wie Status, genau eine Angebotsreferenz in `choice` | Passender Endzustand oder Fehler. Die Übertragung derselben ID mit abweichender Auswahl wird zurückgewiesen. |
| `POST abort/` | Wie Status mit eigenem Nachweis | Endgültiger Abbruch oder schon festgeschriebenes Ergebnis |

`proof` ist ein HMAC über `1:operation:challenge:action:choice`. Die App stellt nach jedem Verbindungswechsel zuerst den Kontext fest. Sie fragt vor einer erneuten Übertragung den Status ab. Bei `prepared` entschlüsselt und prüft sie die Auswahl und fordert mit einer neuen Challenge die Buchung an. Nach Ablauf oder Widerruf bleibt eine neue Buchung gesperrt. Ein alter `prepare/`-Vertrag aus Migration 0117 bleibt ausschließlich für die Kompatibilität der ersten Testversion mit eigener zehnminütiger Sitzungsbindung erhalten. Die neue Oberfläche ruft ihn nie auf.

Die synthetische Auswahl unten zeigt, wie die App den Beleg zuordnet. `choice` sind die ersten 32 kleinen Hexzeichen von SHA-256 über das kompakte UTF-8-JSON-Array `[catalog, ...item]`. Der Referenzwert ersetzt keinen Zugangs- oder Gerätenachweis. Die API nimmt die ID nur an, wenn sie diese selbst ausgegeben hat.

```json
{
  "catalog": "eda6905fd26145fab94471abac2a8daa",
  "item": ["drink", "Wasser 0,5 l", "1 ×", "2027-07-12", "1.50"],
  "choice": "b47d73e9ae86d624407106eaba9fc3ee"
}
```

```json
{
  "schema": 1,
  "operation": "f815e004262f4f4db132aa92632dec2b",
  "state": "committed",
  "kind": "drink",
  "item": ["drink", "Wasser 0,5 l", "1 ×", "2027-07-12", "1.50"],
  "reason": "",
  "choice": "b47d73e9ae86d624407106eaba9fc3ee",
  "resolved_at": "2027-07-12T06:08:00Z"
}
```

### Verarbeitung eines Auftrags

1. **Prüfen.** `Authority.current` muss einen gültigen `Grant` für Verein, Generation, Revision, Camp, Person, Umfang und Frist liefern. Für eine neue Wirkung fordert Django außerhalb der lokalen Schreibtransaktion über `Authority.admit` eine einzelne Zulassung für genau diesen Inhalt und diese ID an. Sie endet spätestens in 30 Sekunden, mit der Sitzung oder mit dem Angebot.
2. **Festschreiben.** Unter `transaction.atomic` sperrt Django Camp, Zugang, Person, PIN, Sitzung, Schalter, Journal und die erforderlichen Fachdaten. Nach Wartezeiten prüft es die Rechte erneut. Scheitert die abschließende Prüfung, werden Wirkung und Journal zusammen zurückgerollt. Benachrichtigungen hängen am Commit. Die Datenbank verhindert zwei Wirkungen für dieselbe ID.
3. **Ergebnis verifizieren.** `committed`, `conflict` und `aborted` sind endgültig. ID, Zustand, Auswahlbindung, Art, sichtbarer Eintrag und Abschlusszeit müssen passen. Erst dann entfernt die App den verschlüsselten Auftrag. Ein Abbruch hat eine leere Auswahl. Ein Beleg mit falscher ID oder falschem Preis bestätigt nichts. Bei späterer Stornierung kann ein Retry die ursprüngliche Buchung nicht wieder anlegen.
4. **Weiter abgleichen.** Die App prüft im Vordergrund regelmäßig den Kontext und aktualisiert den Angebotsstand nach drei Minuten, nach einer Klärung oder bei Bedarf. Bei Netzausfall folgen weitere Versuche mit wachsendem Abstand von etwa vier bis 60 Sekunden. Höchstens zehn neue Sätze in zehn Minuten je Eigentümerkennung. Ein bereits verbrauchter Platz bekommt beim Retry keine neue ID.

Eine Navigation per GET auf `/kiosk/` oder `/kiosk/offline/` ohne Suchparameter kann bei Verbindungsfehler, Timeout nach acht Sekunden oder HTTP 5xx auf die lokale Ansicht fallen. Wartung mit `X-CampTower-Notice` hat Vorrang. Ein verlorener normaler Formular-POST bleibt im Notbetrieb von #840 ungeklärt. Die App legt daraus nie einen zweiten Auftrag an.

Ein Cloudflare-Access-Redirect, 401, 403 oder HTML trotz 200 ist kein Beleg. Die App folgt bei den API-Aufrufen keinen Login-Weiterleitungen, sperrt die Auswahl und behält den verschlüsselten Auftrag bis zur erneuten Berechtigungsprüfung. Ein gültiger Access-Zugang ersetzt die CampTower-Prüfung nicht. Bei fehlender Freigabe, gesperrtem Zugang, Wartung oder offener Pflicht darf nichts ausgeführt werden. Verlorene Antworten nach einem erfolgreichen Commit werden über das Journal geklärt.

## Verlust, Aufbewahrung und Rücknahme

- **Abmelden.** Die App sperrt weitere Fenster über BroadcastChannel, bricht laufende Anfragen ab und verwirft bei verfügbarem Speicher zugehörige Angebote, freie Schlüssel, Belege und verschlüsselte Wünsche. Für ungeklärte Vorgänge bleiben ID, Nachweis und Vergleichswert für Status und Abbruch. Der Server widerruft bei expliziter Abmeldung die betreffenden Kataloge unter der Camp-Sperre. Vor Weitergabe des Geräts die Abmeldung online bestätigen. Eine Netzpause beendet keine Sitzung.
- **Verlust melden.** Die Leitung muss Sitzungen und Lagerzugang sperren und den letzten Serverstand prüfen. Ein entsperrtes Gerät kann bis zur erneuten Prüfung neutrale Angebote zeigen und lokal Wünsche erfassen. Der Widerruf wirkt beim nächsten Serverkontakt. Es gibt keine garantierte Fernlöschung. Eine bereits übertragene Anfrage kann vor der Sperre angekommen sein.
- **Grenzen des Speichers.** [WebKit](https://webkit.org/blog/14403/updates-to-storage-policy/) kann Daten entfernen. Bei fehlendem Speicher, Web Locks oder Schlüsselfunktionen gibt es keine verlässliche Vormerkung. [Web Crypto](https://www.w3.org/TR/WebCryptoAPI/) schützt vor einfachem Auslesen der Auswahl. Code mit Zugriff auf denselben Origin kann nicht exportierbare Schlüssel verwenden und mögliche Eingaben durchprobieren. Gerätebindung im Browser ist kein Hardware-Nachweis. Ein kompromittiertes Gerät oder eine kompromittierte Anwendung bleibt ein Risiko.
- **Aufbewahrung.** Verifizierte lokale Belegverweise kann die Person ausblenden. Bei erfolgreichem Serverkontakt berücksichtigt die App höchstens die letzten 24 Stunden. Ein abgelaufener Vorgang kann noch eine ungeklärte lokale Absicht enthalten. Der Test löscht dafür keine ausgestellte Katalog-ID allein wegen ihres Alters. Die produktive Aufbewahrung, Kapazitätsgrenzen und sichere Bereinigung verwaister Vorgänge sind vor Freigabe zu entscheiden.
- **Migration.** [0117](../../src/billing/migrations/0117_offline_shift_operation.py) führt das Journal ein. [0118](../../src/billing/migrations/0118_private_offline_catalog.py) ergänzt Typ, Katalog, Kostenreferenz und Ergebnisgrund. Der Rückweg auf 0117 bricht bei ausgestellten Katalogen ab. Bei Rücknahme zuerst neue Zulassungen stoppen und bestehende Belege und Abbrüche klären, danach Worker und lokalen Bestand zurücknehmen. Eine getrennte produktive Stilllegung mit fortbestehender Statusauskunft ist noch nachzuweisen. Das vollständige Entfernen des Adapters sperrt heute alle Endpunkte.

## Papierbetrieb und Wiederanlauf

Die [Notfallkarte und nummerierten Rollenblätter](../notbetrieb.pdf) mit [Textfassung](../notbetrieb.txt) bleiben unabhängig verfügbar. Bei Stromausfall, fehlendem Speicher oder unklarer Freigabe den Meldeweg vor Ort verwenden. Ein lokaler Wunsch berechtigt weder zur Ausgabe noch zur Änderung einer bestätigten Catering-Menge. Beim Ausrufen des Papierbetriebs muss die Leitung neue digitale Zulassungen bis zum Abgleich sperren. Getrennte Geräte empfangen diesen Hinweis nicht zuverlässig. Die betriebliche Sperre ist Teil der noch offenen zentralen Zulassung.

Zwei Berechtigte vergleichen Belege, offene IDs und nummerierte Papiermeldungen. Eine ID zählt einmal. Bei unterschiedlichen IDs Person, Zeitpunkt und Inhalt fachlich prüfen. Zwei gleiche Getränke können bewusst getrennt angefragt worden sein. Eine leere lokale Liste beweist keine vollständige Rückgabe oder Klärung. Jede Seite des ausgegebenen Satzes einzeln zurücknehmen und die Vernichtung erfassen. Bei einer fehlenden zweiten Seite bleibt der Satz offen. Kein automatischer Papierimport.

## Reproduzierbare Abnahme

Ausschließlich synthetische Daten und getrennte, leere Testdatenbanken nach [CONTRIBUTING](../../CONTRIBUTING.md) und [Testleitfaden](../../tests/README.md) verwenden. Der [Browserprüfstand](../../tests/e2e/offline_shifts.spec.js) verwendet eine lokale Django-Instanz, einen Störungsproxy am selben Origin und eine kontrollierte Uhr. Nur seine [isolierten Testeinstellungen](../../tests/e2e/server_settings.py) und pytest stellen eine [synthetische Autorität](../../tests/offline_authority.py) bereit. In der Standardkonfiguration fehlen Einstiegslink, zusätzliche Worker-Ressourcen und API. Die Testautorität nie in eine laufende Installation einbinden.

```bash
.venv/bin/python -m pytest -q tests/test_offline_bookings.py tests/test_offline_shifts.py tests/test_pwa.py
CAMPTOWER_UI_EVIDENCE=1 npx playwright test tests/e2e/offline_shifts.spec.js tests/e2e/pwa.spec.js --project=chromium
npx playwright test tests/e2e/offline_shifts.spec.js tests/e2e/pwa.spec.js --project=firefox --project=webkit --grep @cross-browser
```

| Nachweis | Prüfort |
| --- | --- |
| Standard gesperrt, CSRF, Identität, Alter, Rechte, PIN, Lagerzugang, Einwilligung, Serverfrist, Generation, Abbruch, konkurrierende Dienstvergabe und unveränderte Finanzdaten beim Dienst | [Dienstfälle](../../tests/test_offline_shifts.py) |
| Zwei Wasser zu 1,50 € mit verlorener Antwort ergeben zwei Kostenpositionen und 3 €. Keine Zahlung. Tagespreis, zwischenzeitlicher Wechsel, Richtzeit, Versand, manuelle Sperre, Wiederanmeldung, Widerruf, Journal, Migration und Rücknahme | [Buchungsfälle](../../tests/test_offline_bookings.py) auf SQLite und mit getrennten PostgreSQL-Verbindungen im [CI-Job](../../.github/workflows/ci.yml) |
| Unveränderte Mehrtages-Atomarität, Richtzeit, identische legitime Bestellungen und konkurrierender Abschluss | [Online-Kiosk](../../tests/test_kiosk.py) und [Nebenläufigkeit](../../tests/test_security_concurrency.py) |
| Tatsächliches Manifest in temporärem Chromium-Profil installieren, eigenständiges App-Fenster starten, schließen, offline öffnen und wieder online eine Buchung prüfen | [Chromium über die PWA-Befehle des DevTools-Protokolls](../../tests/e2e/offline_shifts.spec.js) |
| Start, vollständiger Profilneustart, offene App mit 502 oder Timeout ohne Netzsignal, verlorene Antwort, Access vor und nach Wirkung, 302/307, 401/403 und Login-HTML mit 200, abgelaufene Sitzung, Kontowechsel, entzogene Rolle, zwei Fenster, Manipulation, Speicherverlust, Zeitablauf und sichtbare Konflikte | [Drei Browser mit simuliertem iOS-Startmerkmal](../../tests/e2e/offline_shifts.spec.js) und [bestehender Notbetrieb](../../tests/e2e/pwa.spec.js) |

### Vor einer echten Freigabe

1. **Isolation und Rechte.** [#713](https://github.com/Camptower/camptower/issues/713), [#714](https://github.com/Camptower/camptower/issues/714) und [#704](https://github.com/Camptower/camptower/issues/704) müssen zwei getrennte Vereine mit gleichen lokalen IDs, Geräteentzug und aktuelle Rechte belegen. Die [ADR](adr-tenant-isolation.md) verlangt die tatsächliche Vereinsauflösung vor Sitzungszugriff, getrennte Datenbanken, persistente Serialisierung von Freigabe und Sperre im Portal und den Abgleich fehlender Abschlussmeldungen. Der Testadapter weist diese Dienste nicht nach.
2. **Echtes iPhone.** In einer freigegebenen isolierten Umgebung über Safari zum Home-Bildschirm hinzufügen. Online anmelden und ohne weitere Einrichtung den Bereitschaftshinweis abwarten. Im Flugmodus zweimal Wasser, eine Mahlzeit und einen Dienst bestätigen. Vollständig beenden und über das Symbol erneut öffnen. Keine Namen oder persönlichen Buchungsdetails vor erneutem Serverkontakt. Wieder verbinden und pro ID exakt einen passenden Ausgang prüfen. Wiederholen mit Rückkehr bei geschlossener App, abgelaufenem Access, neuer Anmeldung, Fristende, Sperrung, Geräteverlust und gelöschtem Speicher. Gerät, iOS-Version, Commit, Zeiten und Ergebnisse dokumentieren. Desktop-WebKit ersetzt diese Probe nicht.
3. **Betrieb und Datenschutz.** Produktive Zeitgrenzen, zulässige Angebote und Personengruppen, Schlüsselwechsel, Last, Aufbewahrung, Verlustweg, Vertretung und Ausfallziele aus [#698](https://github.com/Camptower/camptower/issues/698) freigeben. Wiederanlauf je Verein nach [#715](https://github.com/Camptower/camptower/issues/715) und unabhängigen Meldeweg in der [Betriebsprobe](tenant-verification.md#last-und-notbetrieb) prüfen. Die Anleitung geht an [#706](https://github.com/Camptower/camptower/issues/706).
4. **Finanzen.** [#718](https://github.com/Camptower/camptower/issues/718) verlangt nach Wiederherstellung den Abgleich von Kostenpositionen, Verlauf, Export und Abschluss. Die lokale Transaktion belegt keine unabhängige dauerhafte Sicherung nach einem Datenbankverlust. Die simulierte Generation ersetzt keinen Restore. `entry_nonce` und [Auszahlungsjournal](../adr-443-credit-payout.md) bleiben eigenständig. Vor einer produktiven Kostenbestätigung müssen die Anforderungen der ADR einschließlich Wiederherstellung erfüllt sein.

**Einordnung.** Die PWA nutzt den vorhandenen Einstieg und passt zu einzelnen persönlichen Anfragen bei einer Netzpause. Ein lokaler Server wäre für gemeinsame Koordination bei längerem Internetausfall zu bewerten und bräuchte Strom, LAN, TLS, Sicherung und Betrieb. Eine native App käme bei geforderter Hardwarebindung oder verwalteten Geräten in Betracht. Beide Varianten benötigen ebenfalls aktuelle Zulassung und einen verbindlichen Abgleich. Diese Erweiterungen gehören nicht zu #844. #693 bleibt offen. Es gibt keine Terminzusage für V0.2.
