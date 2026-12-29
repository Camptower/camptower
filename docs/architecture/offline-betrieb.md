# Offline-Betrieb auf privaten Geräten

**Stand für 1.0 · nur im isolierten Test verfügbar.** Der [private Kiosk](../../src/templates/billing/kiosk_shifts.html) kann eine kurze Netzpause beim Dienstplan überbrücken. Die App merkt sich die heutigen Zeiten und auf ausdrücklichen Wunsch eine einzelne Anfrage für die angemeldete Person. Der Platz bleibt offen, bis CampTower die Vergabe bestätigt. Ohne Zulassungsdienst bleiben der Einstieg verborgen und die neuen Endpunkte gesperrt. Es gibt keinen Schalter für eine produktive Freischaltung.

[Beispielansichten](../design/stitch-review/offline-844/README.md) · [Papierverfahren](../pwa-push.md) · [Notfallkarte](../notbetrieb.pdf) · [Abnahme von #693](https://github.com/Camptower/camptower/issues/693)

## Was die Person sieht

1. Im privaten Kiosk über **Dienste → Offline vorbereiten → Tagesplan speichern** den heutigen Stand online laden. Das Gerät muss einen aktiven privaten Service Worker und funktionsfähigen lokalen Speicher haben. Die Vorbereitung läuft höchstens zehn Minuten ab Serverzeit. Ein früheres Ende der Sitzung, der Zulassung oder des lokalen Tages verkürzt diese Zeit.
2. In der geöffneten Ansicht genau einen Dienst auswählen. Allein die Auswahl löst nichts aus. **Bei Verbindung verbindlich anfragen** gibt den automatischen Versand frei. Ist das Netz bereits verfügbar, beginnt die Prüfung sofort. Die App zeigt erst nach dem lokalen Speichern einen offenen Vorgang an.
3. Bei fehlender Verbindung kann man die App schließen. Beim erneuten Start über `/kiosk/` zeigt sie höchstens die gespeicherten Kategorien und Uhrzeiten mit Datum und Hinweis zur Aktualität. Eine neue Auswahl erfordert nach diesem Start wieder eine Online-Vorbereitung. Eine bereits bestätigte Anfrage kann innerhalb ihrer ursprünglichen Frist weiterlaufen.
4. Bei Rückkehr ins Netz prüft die geöffnete App den Serverstand. **Jetzt abgleichen** löst dieselbe Prüfung aus. **Dienst übernommen** nennt den Zeitpunkt der Vergabe. Den aktuellen Stand nach späteren Änderungen zeigt der reguläre Dienstplan. Bei Konflikt muss die Person neu auswählen.
5. Bei **Ergebnis offen** keine zweite Anfrage stellen. **Anfrage abbrechen** entfernt den verschlüsselten Wunsch lokal vor dem nächsten Netzversuch. Bis zur Serverantwort bleibt der Abbruch offen. Eine bereits erfolgte Vergabe bleibt bestehen. Wer die Frist verpasst oder sich bei CampTower neu anmeldet, klärt den alten Vorgang zuerst und kann anschließend neu auswählen.

Beispiel mit Testdaten. Um 08:00 Uhr lädt Mira die heutigen Zeiten. Um 08:04 Uhr bestätigt sie ohne Netz die Anfrage für den Küchendienst um 18:45 Uhr. Um 08:08 Uhr kommt das Netz zurück. Wenn die Sitzung, die Rechte und das Angebot noch gelten, kann CampTower den Platz einmal vergeben. Erreicht der Auftrag den Server erstmals um 08:10 Uhr, ist die Zehn-Minuten-Frist abgelaufen. Ging zuvor nur die Antwort verloren, kann der Server die frühere Vergabe weiterhin belegen.

### Dauerhafter Status

Die Statuszeile bleibt beim Scrollen sichtbar. Eine Netzmeldung des Browsers veranlasst eine Prüfung. Erst eine gültige Antwort von CampTower belegt die Erreichbarkeit. Die Vergabe verlangt zusätzlich den passenden Beleg.

| Anzeige | Was jetzt möglich ist |
| --- | --- |
| **Offline · Eingaben gesperrt** | Verwaltung, Zentralkiosk und regulärer privater Kiosk zeigen die Notfallkarte. Nach Klärung über den angebotenen Link neu öffnen. |
| **Offline · nur gespeicherte Zeiten** oder **nur Notfallhilfe** | Nach dem Neustart ohne geprüfte Identität bleiben Auswahl, Zähler und persönliche Angaben verborgen. |
| **Offline · Wunsch lokal speicherbar** | Nur in der noch gültigen vorbereiteten Seite einen Dienst auswählen und den späteren Versand ausdrücklich erlauben. |
| **Offline · 1 Anfrage offen** oder **1 Abbruch offen** | Der Wunsch oder sein Abbruch ist lokal gespeichert. Das Ergebnis ist ungeklärt. |
| **Zugang prüfen · 1 Anfrage offen** | Die Anmeldung oder Freigabe prüfen. Die bisherige Anfrage bleibt erhalten. |
| **Abgleich läuft · 1 Anfrage offen** | CampTower prüft den Vorgang. Auch ein wieder erreichbarer Server hat damit noch keinen Platz bestätigt. |

Ein persönlicher Zähler gehört nur zur zuvor verifizierten Ansicht. Er umfasst höchstens einen Vorgang. Der private Kiosk zeigt beim Wiederöffnen den Abgleich auch über den Link zum Dienstplan. Eine erneut ergebnislose Verbindungsprüfung mit unverändertem Status löst keine weitere Statusansage aus.

## Entscheidung und Grenzen

| Ansatz | Geeignet für | Grenze |
| --- | --- | --- |
| Bestehende PWA mit IndexedDB und Serverjournal | Kurze Unterbrechungen bei einer einzelnen, später bestätigten Anfrage. Das bestehende Symbol, die Anmeldung und der Dienstplan bleiben nutzbar. | Lokaler Speicher kann verloren gehen. Gleichzeitige Geräte sehen einander erst nach Serverkontakt. |
| Lokaler Server im Camp | Gemeinsame Koordination bei langem Ausfall des Internetzugangs, solange LAN und Strom verfügbar sind. | Eigener Betrieb mit TLS, Sicherung und Wiederanlauf. Für verbindliche Vergaben müssten alleinige Schreibzuständigkeit und Sperren gegenüber der Cloud in der [ADR](adr-tenant-isolation.md) geregelt werden. |
| Native App | Verwaltete Geräte, besondere Anforderungen an Hardwarebindung oder persönliche Offline-Daten nach Neustart. | Zweite Auslieferung und eigene Gerätetests. Auch hier bleiben Serverjournal, Bestätigung und Verlustweg nötig. |

Für diese begrenzte Aufgabe reicht die PWA. Die Frist umfasst kurze Funklöcher und begrenzt das Zeitfenster zwischen Vorschau und Wirkung. Weder ein Gateway noch eine native App ersetzt die aktuelle Prüfung der Rechte.

| Bereich | Während einer Netzpause | Ausschließlich online |
| --- | --- | --- |
| Privater Kiosk | Notfallkarte und im Test die anonyme Tagesansicht | PIN, Kontostand, Ziele und Familienauswahl, Kauf, Spende und Kosten |
| Dienste | Im Test ein eigener Wunsch in der vorbereiteten Seite. Bei Papierbetrieb koordiniert die Leitung die Vertretung. | Verbindliche Vergabe, Tausch, Rückgabe, Sammelbuchung, Zuteilung und Fortschritt |
| Essen | Bestätigte Mengen nach Küchenkarte | Anmeldung, Storno, Bestellung, Preise, Fristen und Zusatzkosten |
| Anwesenheit | Zählen und getrennte Kürzel auf kontrolliertem Papier | Personenliste, Check-in, gebuchte Tage und Nächte |
| Verwaltung und Zentralkiosk | Notfallhilfe und unabhängiger Kontakt | Stammdaten, Rechte, Freigaben, Einwilligungen, Mail, Export und gemeinsame Geräteanmeldung |
| Abrechnung | Originale sichern, ungeklärte Vorgänge melden | Buchungen, Zahlungen, Auszahlungen, Korrekturen und Abschluss |

Die drei Teile des Versuchs gehören zusammen. Die PWA zeigt die minimale Tagesansicht. Django verwaltet den Vorgang und entscheidet über einen offenen Platz. Die App gleicht die verschlüsselte Anfrage nach Netzrückkehr ab. Weitere Bereiche brauchen nach dieser Abnahme eine eigene Entscheidung.

## Was wo liegt

| Ort | Inhalt und Lebensdauer |
| --- | --- |
| [Service Worker](../../src/templates/billing/service_worker.js) | Statische Dateien und gekennzeichnete anonyme Seiten im [Versionscache der jeweiligen Oberfläche](../../src/billing/pwa_views.py). Keine persönlichen Seiten, API-Antworten, Sitzungstoken, PINs, CSRF-Werte oder POST-Daten. Der Worker prüft beim Installieren Status, Weiterleitungen, Dateityp und bei HTML die Kennzeichnung der Seite. |
| [Tagesansicht](../../src/templates/billing/offline_shifts.html) | Nur der private Worker darf bei einem Netzfehler für exakt `GET /kiosk/` oder `GET /kiosk/offline/` ohne Suchparameter die Hülle aus seinem eigenen Cache verwenden. Wartung, Login, Fehlerantworten und unklare POSTs behalten den bisherigen Schutz. [pwa.js](../../src/static/billing/pwa.js) verwirft bei Netzausfall weiterhin offene Formulare. |
| [IndexedDB](../../src/static/billing/offline-shifts.js) | Datenbank `camptower-private-shifts-v1`, Store `day`, ein Datensatz je undurchsichtiger Eigentümerkennung. Er enthält Stand, Zeiten und eine Löschmarke für die Sitzung. Bei verfügbaren Angeboten kommen Vorgangs-ID und ein nicht exportierbarer HMAC-Schlüssel hinzu. Erst nach Freigabe speichert die App IV, chiffrierte Auswahl und deren Prüfsumme. Keine Namen, Belegungen, Freitexte, Orte, rohen Kontonummern oder Sitzungsgeheimnisse. |
| Arbeitsspeicher der Seite | Die aktiven Angebote, der AES-Schlüssel, der aktuelle CSRF-Wert und die laufende Zeitmessung. Bei Fristende, Seitenwechsel, Abmeldung oder gesperrtem Zugriff verwirft die App die aktive Auswahl. |
| [Serverjournal](../../src/billing/models.py) | `OfflineShiftOperation` mit serverseitig erzeugter UUID, Eigentümer- und Berechtigungsdigest, Angebotsreferenzen samt Versionsstand, einmaliger Challenge, Fristen, Zustand, Auswahl, historischer Zuordnungs-ID und Abschlusszeit. Die [additive Migration](../../src/billing/migrations/0117_offline_shift_operation.py) erzwingt konsistente Endzustände und vergibt keine Verwaltungsrechte. |

**Datenminimierung.** Der Server berücksichtigt nur kommende, eindeutig unterscheidbare Zeitfenster des aktuellen Tages mit minutengenauem Beginn und Ende, leerer Beschreibung und einer fest zugelassenen Bezeichnung wie „Küche“ oder „Abwasch“. Die gespeicherten Zeiten sind für alle Personen gleich. Auch eigene, volle oder zum Tausch angebotene Dienste erscheinen darin ohne Angaben zur Belegung. So kann selbst eine fehlende Zeile keinen eigenen Dienst verraten. Nur die aktive Auswahl im Arbeitsspeicher lässt solche Plätze aus. Die anonyme Tagesansicht bleibt nach Kaltstart schreibgeschützt. Bei mehreren gespeicherten Konten wählt die App ohne Serverkontext keinen Plan aus.

**Bindung.** Der Server berechnet die Eigentümerkennung aus Verein, Wiederherstellungsgeneration, Camp, Lagerzugangsgeneration, Hauptperson, signierter Gerätefreigabe und privater Oberfläche. Die Berechtigungskennung bindet zusätzlich die Sitzung, den PIN-Stand, Schalter, aktuelle Einwilligungen und die Revision der Zulassung. Das Gerät bestimmt weder Datenbank noch Zielperson. Ein getrennter HMAC-Wert erlaubt der Abmeldung, die lokalen Daten dieser Sitzung auch bei gestörter API zu finden. Der Server akzeptiert ihn niemals als Nachweis.

**Schlüssel.** Der Server leitet für jeden Vorgang getrennte Schlüssel mit zweckgebundenem HMAC ab. Der Browser importiert den Nachweisschlüssel als nicht exportierbaren Web-Crypto-Schlüssel. Er verschlüsselt die zufällige 128-Bit-Auswahlreferenz mit AES-GCM, frischem 96-Bit-IV und authentisierten Zusatzdaten aus Schema, Eigentümerkennung und Vorgangs-ID. Nur der Server kennt die Zuordnung zum Dienst. Er gibt den Datenschlüssel erneut nur für den passenden, noch gültigen Vorgang nach Sitzungs- und Geräteprüfung heraus. Der Digest der Auswahl dient auch bei verlorenem Ergebnis oder abgebrochenem Versand zum Vergleich mit dem Beleg.

**Zeit.** Der Server misst die zehn Minuten in UTC. Das Ende ist exklusiv. Der lokale Tag in `Europe/Berlin` endet am nächsten Tagesanfang. Bei abweichendem Kalendertag auf dem Gerät sperrt die App die Vorbereitung. Zeiten, die beim Wechsel der Uhrzeit ausfallen oder doppelt vorkommen, scheiden für die kurze Tagesansicht aus. Im Browser zählt die Zeit bereits ab Beginn der Vorbereitung. Die Seite vergleicht [monotone Laufzeit](https://developer.mozilla.org/en-US/docs/Web/API/Performance/now) und Wanduhr. Ab zwei Sekunden Abweichung oder bei Neustart sperrt sie die Eingabe. Die Geräteuhr belegt niemals den Zeitpunkt einer Anfrage. Am Server werden auch Dienstbeginn und Frist direkt vor und nach der Änderung geprüft.

## Abgleich und API

Die [Routen](../../src/billing/urls.py) liegen unter `/kiosk/offline/v1/` und verwenden denselben Origin, die bestehende [Kiosk-Zugangsprüfung](../../src/billing/kiosk_access.py), die persönliche Django-Sitzung, CSRF für POST und `private, no-store`. Der [Dienstbefehl](../../src/billing/offline_shifts.py) akzeptiert nur kleine JSON-Objekte bis 1.024 Byte mit den exakt erwarteten Feldern. Die Antwort muss Schema 1 tragen. Der Client übernimmt keine Anmeldeinformationen in URLs oder in den Ausgangskorb.

| Pfad | Eingabe | Ergebnis |
| --- | --- | --- |
| `GET context/` | Aktuelle Cookies | `owner`, `csrf` und `server_time` nach erneuter Prüfung |
| `POST prepare/` | `{}` | `owner`, `logout_tag`, `server_time` und `schedule` mit neutralen Kategorien und Zeiten. Bei `state=empty` bleibt die Ansicht schreibgeschützt. Sonst zusätzlich `operation`, `offers`, `expires_at`, `device_key` und `data_key`. Maximal zehn Vorbereitungen mit Vorgangs-ID pro Eigentümerkennung in zehn Minuten. |
| `POST challenge/` | `operation` | Dieselbe ID und eine frische, höchstens 60 Sekunden gültige `challenge` |
| `POST status/` | `operation`, `challenge`, `proof`, leeres `choice` | Stand des Journals. Nur `prepared` enthält einen Datenschlüssel. `review` erfordert Klärung. |
| `POST claim/` | Dieselben Felder mit genau einer angebotenen Referenz als `choice` | Vergabe, fachlicher Konflikt oder vorhandener Beleg. Kein Tauschpfad. |
| `POST abort/` | Wie `status/` mit eigenem Nachweis | Endgültiger Abbruch oder bereits festgeschriebenes Ergebnis |

`operation`, `challenge` und die nichtleere `choice` bestehen jeweils aus 32 kleinen Hexzeichen. `proof` enthält den HMAC-SHA-256 über die UTF-8-Kodierung von `1:<operation>:<challenge>:<action>:<choice>` als 64 kleine Hexzeichen. Jede Anfrage für Status, Vergabe oder Abbruch holt einen frischen Nachweis. Die API erzeugt für eine unbekannte ID keinen Vorgang.

Beispiel für ein gekürztes Angebot und den passenden Beleg. Die synthetische Referenz entspricht genau der ursprünglich bestätigten Auswahl.

```json
{
  "choice": "dc35caa00bd846a4a8f3781ce51e46c9",
  "category": "Küche",
  "start": "18:45",
  "end": "19:00"
}
```

```json
{
  "schema": 1,
  "operation": "f815e004262f4f4db132aa92632dec2b",
  "state": "committed",
  "choice": "dc35caa00bd846a4a8f3781ce51e46c9",
  "resolved_at": "2027-07-12T06:08:00Z"
}
```

### Wann gesendet wird

- Erst die ausdrückliche Bestätigung speichert die verschlüsselte Auswahl in einer abgeschlossenen IndexedDB-Transaktion. Bei fehlendem Speicher oder fehlenden Browserfunktionen bleibt die Vergabe aus. Web Locks koordinieren Tabs desselben Origins. Das Serverjournal entscheidet auch bei doppelt zugestellten HTTP-Anfragen.
- Beim Öffnen, bei `pageshow`, Rückkehr in den Vordergrund, Netzwechsel und manuellem Wiederholen gilt dieselbe Reihenfolge. Die App prüft die Identität, fragt den Stand der ursprünglichen ID ab und entschlüsselt eine Anfrage nur bei `prepared`. Die persönliche Kioskseite stößt den Abgleich ebenfalls an. Bei Netzfehlern wartet die geöffnete App mit steigenden Abständen von etwa vier Sekunden bis etwa einer Minute. Das Netzsymbol ist kein Beleg. [Background Sync](https://developer.mozilla.org/en-US/docs/Web/API/Background_Synchronization_API) wird nicht vorausgesetzt.
- Login-Redirect einschließlich 307, undurchsichtige Weiterleitung, HTML mit 200, 401 und 403 lösen keinen Erfolg aus. Die App folgt keinem API-Redirect und übergibt keinen Auftrag an ein Login-Ziel. Sie zeigt **Zugang prüfen** an und lässt die Anfrage offen. Bei einer erneuten Anmeldung über die feste Kioskroute wird zuerst die persönliche CampTower-Identität geprüft. Ein anderes Konto kann den Wunsch weder sehen noch senden.
- Hat nur Cloudflare Access die Anmeldung erneuert, kann dieselbe noch berechtigte CampTower-Sitzung innerhalb der Frist fortfahren. Eine abgelaufene oder widerrufene CampTower-Freigabe blockiert auch bei gültigem Access. Eine neue CampTower-Sitzung kann mit passender Zuordnung den Status klären und abbrechen. Sie kann eine frühere Sendefreigabe nicht wiederverwenden.
- Fehlerhafte Belege, Zeitüberschreitung, 429 oder 5xx beweisen weder Vergabe noch Abbruch. Der nächste Versuch verwendet dieselbe ID. Bei geändertem Inhalt einer abgeschlossenen ID liefert `claim` einen Fehler 409, bei ungültiger Auswahl im offenen Vorgang 422. Die App akzeptiert eine Übernahme ausschließlich mit passender ID, Auswahl, gültigem Abschlusszeitpunkt und `state=committed`. Auch bei Antwortverlust genügt der Abruf des Belegs.

### Was der Server entscheidet

1. **Vorbereiten.** Die serverseitige Zeile startet als `prepared`. Sie bindet jede zufällige Auswahl an genau einen Dienst und dessen Stand einschließlich Zeitfenster, Bezeichnung, Beschreibung, Kapazität, Änderungszeit und `assignment_revision`. Der Client kann keine freie Dienst-ID oder fremde Person angeben.
2. **Zulassen.** `Authority.current(camp_id, participant_id)` muss einen aktuellen `Grant` mit Verein, Generation, Revision, passendem Camp und Person sowie Zeitzone und Ende liefern. Vor einer neuen Vergabe prüft der Server Identität und Nachweis. Außerhalb der lokalen Schreibtransaktion muss `Authority.admit(claim)` genau die eingegrenzte Zulassung für ID, Inhaltsdigest und diese Bindung erteilen. Sie gilt höchstens 30 Sekunden und nie über die Vorbereitung hinaus. Fehlende, abweichende oder abgelaufene Zulassung sperrt den Schreibzugriff.
3. **Erneut prüfen.** Innerhalb von `transaction.atomic` sperrt Django Camp, Lagerzugang, Hauptperson, PIN, Sitzung und relevante Schalter, danach Journal und Dienst. Es prüft Wartung, aktuelle Rolle, Alter, Archivierung, Einwilligungen, Gerätegeneration, Fristen, Nachweis und Version. Ein zweiter Dienst mit inzwischen identischer Bezeichnung und Uhrzeit ergibt einen Konflikt. Auch nach Wartezeiten gelten die aktuellen Werte. Eine neue Sitzung oder geänderte Berechtigung gibt für einen noch offenen Vorgang höchstens `review` zurück.
4. **Festschreiben.** Der [vorhandene Befehl für offene Dienste](../../src/billing/views.py) prüft unter Sperre nochmals Kapazität, Identität, Doppelbelegung und Tausch. Ein abweichendes Angebot ergibt `conflict`. Bei Erfolg schreibt dieselbe Transaktion Zuordnung, Revisionsänderung und Beleg. Bei abgelaufener Zulassung rollt sie beides zurück. `committed`, `conflict` und `aborted` sind fachliche Endzustände. Eine Wiederholung kann keine weitere Zuordnung anlegen. Ein bestätigter Beleg dokumentiert die damalige Wirkung, auch wenn die Leitung den Plan später geändert hat.

**Betriebsgrenze.** Die normale Anwendung hat keinen Adapter. Auch eine bloße Klasse oder ein Objekt ohne aufrufbares `current` und `admit` sperrt Einstieg, Offline-Seite, Aufnahme in den Cache und API. Ausschließlich [isolierte Testeinstellungen](../../tests/e2e/server_settings.py) und pytest stellen eine [synthetische Autorität](../../tests/offline_authority.py) bereit. Damit lassen sich die Prüfung des Vertrags und das Verhalten bei Ausfall testen. Die [ADR](adr-tenant-isolation.md) verlangt zusätzlich die tatsächliche Auflösung des Vereins vor Sitzungszugriff, getrennte Datenbanken, persistente Serialisierung von Freigabe und Sperre im Portal und den Abgleich fehlender Abschlussmeldungen. Diese Dienste fehlen weiterhin. Die Testautorität darf dafür nie verwendet werden.

## Abmeldung, Verlust und Rücknahme

Die Abmeldung im privaten Kiosk sperrt die geöffneten Ansichten über BroadcastChannel und bricht laufende Browseranfragen ab. Bei verfügbarem Speicher entfernt die App Zeiten, IV und verschlüsselten Wunsch der betreffenden Sitzung. Ein ungeklärter Vorgang behält ID, Nachweisschlüssel und Vergleichsdigest für Status und Abbruch. Eine laufende Anfrage kann bereits angekommen sein. Die Abmeldung am Server muss gelingen, bevor das Gerät weitergegeben wird. Eine Offline-Seite beendet keine Serversitzung.

Nach bestätigtem Endzustand löscht die App die lokale Zeile. Beim nächsten erfolgreichen Kontextabruf entfernt sie Einträge, deren Stand mehr als 24 Stunden zurückliegt. Bei einem eigenen ungeklärten Eintrag verweist sie auf die Leitung. Beim erneuten Vorbereiten mit Angeboten räumt der Server ungenutzte, seit mehr als einem Tag abgelaufene Vorbereitungen derselben Eigentümerkennung auf. Für verwaiste Kennungen, historische Belege und gesperrte Geräte fehlen noch verbindliche Löschfristen und ein unabhängiger Löschlauf.

Der Browser kann Daten auch vorzeitig verlieren. [WebKit](https://webkit.org/blog/14403/updates-to-storage-policy/) entscheidet über die Speicherzuteilung. `persist()` ist eine Anfrage. Die verschlüsselte Auswahl schützt vor dem bloßen Lesen der Datenbank. Die übrigen Kennungen sind pseudonym und bleiben schutzbedürftig. Ein kompromittierter Origin kann [Web Crypto](https://www.w3.org/TR/WebCryptoAPI/) verwenden. Gerätesperre, Hardwarebindung, zuverlässige Fernlöschung, vollständige Wiederherstellung und Löschung zum Stichtag auf ausgeschalteten Geräten sind nicht garantiert.

Bei Verlust die Leitung über den unabhängigen Kontakt informieren, Zugänge widerrufen und betroffene Sitzungen sperren lassen. Ein Widerruf greift bei der nächsten Serverprüfung. Offline kann ein entsperrtes Gerät die neutralen Zeiten noch zeigen. Den aktuellen Dienstplan und bereits bestätigte Vorgänge prüfen. Eine leere lokale Liste beweist keinen vollständigen Abgleich.

Bei späterer Rücknahme zuerst neue Vorbereitungen und Vergaben sperren. Status und Abbruch für bestehende IDs bis zur Klärung erhalten. Danach lokale Bestände entfernen und den Worker auf die neutrale Karte umstellen. Keine belegte Journaltabelle zurückmigrieren. Die aktuelle Standardkonfiguration sperrt alle neuen Endpunkte gemeinsam. Ein getrennter produktiver Rücknahmepfad muss vor Freigabe nachgewiesen sein.

## Papierbetrieb und Wiederanlauf

- Vor Schichtbeginn [Notfallkarte und Originale](../notbetrieb.pdf) nach [Textfassung](../notbetrieb.txt) vorbereiten. Treffpunkt, externe Rufnummer, Zuständigkeit und Vertretung müssen ohne App erreichbar sein. Bei Stromausfall, fehlendem Speicher oder ungeklärter Identität auf dieses Verfahren wechseln.
- Bei Ausruf des Papierbetriebs das Vormerken vor Ort stoppen. Die Leitung muss neue Vergaben sperren können und die Sperre bei Netzrückkehr bis zum Abgleich halten. Getrennte Geräte empfangen eine Sperranweisung nicht zuverlässig. Vorläufige Vertretungen und Zeitpunkt auf Papier festhalten. Schon vergebene Dienste einzeln prüfen.
- Zwei Berechtigte vergleichen Belege, offene IDs und nummerierte Papiermeldungen. Eine ID zählt einmal. Bei unterschiedlichen IDs Person, Zeit und Aufgabe fachlich prüfen. Fehlt ein Nachweis, bleibt der Vorgang offen. Kein automatischer Papierimport. Beim Satz A17 stehen J01 bis J06 auf Seite 1, J07 und die erwachsene Begleitperson B01 getrennt auf Seite 2. Fehlt Seite 2, bleibt A17 offen. Rücknahme und Vernichtung folgen [#840](https://github.com/Camptower/camptower/pull/840).

## Reproduzierbare Abnahme

Nur mit synthetischen Daten und den isolierten Testdatenbanken aus [CONTRIBUTING](../../CONTRIBUTING.md) und dem [Testleitfaden](../../tests/README.md) ausführen. Die neue Browserdatei aktiviert die Testautorität nur im eigenen Playwright-Worker. Ein lokaler Proxy unterbricht auch Verbindungen des Service Workers. Für reproduzierbare Zeitfenster starten die laufenden Testuhren in Django und im Browser am 12. Juli 2027 um 08:00 Uhr Berliner Zeit. Die Tests verwenden die echte Kiosk-Anmeldung, den Worker und die Django-Datenbank. Sie benötigen weder einen echten Verein noch Zugriff auf Cloudflare.

```bash
.venv/bin/python -m pytest -q tests/test_offline_shifts.py tests/test_pwa.py tests/test_kiosk_access.py tests/test_kiosk_shifts.py
npx playwright test tests/e2e/offline_shifts.spec.js
CAMPTOWER_UI_EVIDENCE=1 npx playwright test tests/e2e/offline_shifts.spec.js --project=chromium
npm run test:local
.venv/bin/python -m mypy src
```

| Nachweis | Prüfort |
| --- | --- |
| Standardmäßig gesperrt, CSRF, private Hauptperson, Mindestalter, PIN, Sitzung, Lagerzugang, Einwilligung, Frist, Wiederherstellungsgeneration, Freigabe und unveränderte Finanzdaten | [Serverfälle](../../tests/test_offline_shifts.py) mit SQLite und PostgreSQL |
| Parallele Übertragung desselben Befehls, zwei Geräte, reguläre Online-Buchung und Abbruch gegen Vergabe. Zuordnung und Journal müssen übereinstimmen. | Vier Rennen mit getrennten PostgreSQL-Verbindungen im [CI-Job für Konkurrenz](../../.github/workflows/ci.yml). SQLite überspringt nur diese Rennen in der neuen Datei. |
| Offline öffnen, Seite und ganzen Browser mit demselben Testprofil neu starten, Netz und Vordergrund wechseln, manuell wiederholen, Antwort nach Commit verlieren, falschen Beleg abweisen, belegten Platz schützen | [Playwright](../../tests/e2e/offline_shifts.spec.js) in Chromium, Firefox und WebKit, einschließlich Vergleich der Datenbankzeilen |
| Access vor und nach Vergabe, 302/307, 401/403, HTML mit 200, Teilnetz mit 503, wirksamer CampTower-Widerruf, Kontowechsel, Abmeldung mit zweitem Tab, Verlust des Lagerzugangs, manipulierte Uhr und verschlüsselter Inhalt, fehlender Speicher, ungeeignete Cache-Antwort | Dieselbe Browserdatei mit `@cross-browser`. Nur lokal simulierte Zugangsfehler. |
| Gemeinsame Notfallkarte, normale Kiosk- und Verwaltungswege, finanzielle Idempotenz, Export und Abrechnung | [PWA-Bestand](../../tests/e2e/pwa.spec.js), [Einzelbuchungen](../../tests/test_participant_entries.py), [Export](../../tests/test_finance_export.py) und unveränderte Gesamtsuite |

### Was vor einem echten Einsatz offen bleibt

1. **Isolation und Rechte.** [#713](https://github.com/Camptower/camptower/issues/713), [#714](https://github.com/Camptower/camptower/issues/714) und [#704](https://github.com/Camptower/camptower/issues/704) müssen zwei getrennte Vereine mit gleichen lokalen IDs, Geräteentzug, aktuelle Berechtigungen und eine einmalige Portalzulassung auch bei Teilnetz und paralleler Sperre belegen. Die simulierte Generation ersetzt keinen Restore.
2. **Echtes iPhone.** In einer freigegebenen isolierten Umgebung über Safari zum Home-Bildschirm hinzufügen, mit synthetischem Konto vorbereiten, im Flugmodus bestätigen, die App vollständig beenden und über das Symbol neu öffnen. Vor Netzrückkehr dürfen nur neutrale Zeiten erscheinen. Im Vordergrund wieder verbinden und genau eine Zuordnung prüfen. Wiederholen mit Netzrückkehr bei geschlossener App, neuer Anmeldung, Fristende, Geräteentzug und gelöschtem Speicher. Gerät, iOS-Version, Commit, Zeitpunkte und Ergebnisse dokumentieren. Desktop-WebKit deckt diese Probe nicht ab.
3. **Betrieb und Datenschutz.** Freigegebene Zeitfenster und Kategorien, Sperr- und Verlustweg, Aufbewahrung, Schlüsselwechsel, Rücknahme, Vertretung und Ausfallziele aus [#698](https://github.com/Camptower/camptower/issues/698) festlegen. Wiederanlauf je Verein nach [#715](https://github.com/Camptower/camptower/issues/715) und unabhängigen Meldeweg mit der [Betriebsprobe](tenant-verification.md#last-und-notbetrieb) prüfen. Die Anleitung geht an [#706](https://github.com/Camptower/camptower/issues/706).
4. **Finanzen.** [#718](https://github.com/Camptower/camptower/issues/718) verlangt nach Wiederherstellung den Abgleich von Buchungen, Verlauf, Export und Abschluss. `Charge.kiosk_confirmation_nonce`, `entry_nonce` und [Auszahlungsjournal](../adr-443-credit-payout.md) bleiben eigenständig. Der Dienstwunsch ist kein Verfahren für Zahlungen. Für eine spätere Finanzbestätigung gilt die unabhängige dauerhafte Sicherung der ADR.

[#693](https://github.com/Camptower/camptower/issues/693) bleibt bis zu diesen Nachweisen offen. Es gibt keine Terminzusage für V0.2 und keine produktive Freigabe.
