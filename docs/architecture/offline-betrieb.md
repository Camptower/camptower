# Offline-Betrieb auf installierten Geräten

**Entscheidungsvorlage für 1.0** · geprüft gegen [Main 24ebcba](https://github.com/Camptower/camptower/tree/24ebcba74fb72ae09b79511344e86f2c8b2b9b45) nach [#840](https://github.com/Camptower/camptower/pull/840). Alle neuen Oberflächen, Fristen, Tabellen und Endpunkte unten sind Vorschläge. Der [Papier-Notbetrieb](../pwa-push.md) gilt weiter. Die Planung enthält keine Terminzusage für V0.2, erteilt keine Pilotfreigabe und schließt [#693](https://github.com/Camptower/camptower/issues/693) nicht ab.

## Entscheidung in Kürze

**Empfehlung für den ersten Ausbau** – Die private Kiosk-PWA zeigt einen vorab gespeicherten, stark verkürzten Dienstplan. Ein angemeldeter Erwachsener kann bei einem kurzen Netzausfall einen eigenen Dienstwunsch zur automatischen Übermittlung freigeben. Die App speichert den Auftrag lokal. Erst der Server vergibt den Platz. Bleibt die Verbindung länger weg, kann die Person ihren Wunsch nach erneuter Anmeldung prüfen und erneut bestätigen. Das Camp kann unabhängig davon auf Papier weiterarbeiten.

**Beispiel.** Um 11:00 Uhr aktualisiert die Teilnehmerin den Plan. Um 11:04 Uhr fällt das Netz aus. Sie wählt „Küche, 18–19 Uhr“ und tippt „Bei Verbindung verbindlich anfragen“. Die Anzeige lautet „Auf diesem Gerät gespeichert · Platz offen“. Um 11:08 Uhr kommt das Netz zurück. Bei gültiger Sitzung und unverändertem Angebot sieht sie nach Serverbestätigung „Dienst übernommen“. Hat jemand den letzten Platz belegt, erscheint „Kein Platz mehr · Plan ansehen“. Ging die Antwort verloren, steht dort „Ergebnis offen · Status prüfen“. Ein zweiter Tipp erzeugt keinen zweiten Auftrag.

### Was vor dem ersten Umsetzungs-PR zu entscheiden ist

| Entscheidung | Vorschlag und Konsequenz |
| --- | --- |
| Welche Ausfälle sollen überbrückt werden? | Zuerst kurze Unterbrechungen auf privaten, gesperrt aufbewahrten Geräten. Für verbindliche, gemeinsame Platzvergabe bei stundenlangem WAN-Ausfall wäre ein eigener lokaler Betrieb zu bewerten. |
| Welche Daten dürfen nach Neustart sichtbar bleiben? | Nur ausdrücklich als unkritisch freigegebene Dienstkategorien und Zeitfenster für heute, ohne Namen, Freitext, Belegung oder Ort. Ohne Freigabe bleibt nach Kaltstart nur die Notfallkarte. |
| Darf eine Anfrage später eine Bindung auslösen? | Nur nach sichtbarer Einzelbestätigung für die eigene Person, maximal zehn Minuten ab Online-Vorbereitung. Ohne Zustimmung zur Automatik bleibt der Entwurf bis zur Online-Bestätigung lokal. |
| Wer entscheidet bei Papierbetrieb und Verlust? | Campleitung übernimmt die Koordination, eine zweite berechtigte Person prüft Abweichungen. Vor Pilot Zuständigkeit, Vertretung, Löschfristen und Ausfallziele festlegen. |
| Wie weit geht die Freigabe? | Zunächst synthetischer Versuch mit standardmäßig deaktivierter Funktion. Finanzvorgänge und weitere Rollen benötigen eine eigene Entscheidung und Nachweise. |

## Wahl der Architektur

| Ansatz | Was ohne Internet gelingt | Kosten und Grenze | Wann wählen? |
| --- | --- | --- | --- |
| Installierte PWA, IndexedDB, lokaler Ausgangskorb und Serverjournal | Plan nach Vorbereitung öffnen, Wunsch vormerken, im Vordergrund automatisch abgleichen | Bestehende Installation und Web-UI bleiben nutzbar. Speicher kann verschwinden. Geräte sehen Änderungen anderer erst nach Serverkontakt. | Kleinste Lösung für Lesen und verzögert bestätigte Einzelaktionen. |
| Lokaler Server im Camp mit eigenem WLAN | Bei Strom und LAN eine gemeinsame lokale Sicht für mehrere Geräte | Betrieb, TLS, Backups, Updates, Schlüssel, Ausfall des Geräts und Rückübertragung. Ein zwischenspeicherndes Gateway löst die Rechtefrage nicht. | Bei belegtem Bedarf an gemeinsamer Offline-Koordination. Vor verbindlichen Änderungen alleinige Schreibzuständigkeit, Sperren gegen parallele Cloud-Schreiber und Änderung der [ADR](adr-tenant-isolation.md) entscheiden. |
| Native App | Geschützte lokale Datenbank, bessere Einbindung von Gerätesperre und Schlüsselverwaltung | Zusätzliche Releases und Plattformtests. Auch native Hintergrundarbeit, Fernlöschung und Netz sind nicht jederzeit verfügbar. | Wenn verwaltete Geräte, nachgewiesene Hardwarebindung oder persönliche Offline-Daten nach Neustart zwingend sind. Serverjournal weiter nötig. |

### Umfang pro Ablauf

| Ablauf | Lokal erlaubt | Was online bleibt |
| --- | --- | --- |
| Privater Kiosk | Neutrale Karte, freigegebener Tagesplan. Optional später ein preisloser Artikelkatalog ohne Kundendaten. | PIN, Kontostand, Familienauswahl, Getränkekauf, Spende, Preis und Zahlungsbestätigung. Kein Warenkorb mit späterer automatischer Belastung. |
| Dienste | Eigener Wunsch für einen offenen, eindeutig bezeichneten Dienst mit Start und Ende. Maximal ein ungeklärter Wunsch pro Person und Gerät im ersten Ausbau. | Vergabe, Vertretung, Tausch, Rückgabe, Sammelbuchung, Soll-Berechnung, Zuteilung durch Leitung. |
| Essen | Später allenfalls freigegebene Ausgabezeiten. Bei Ausfall gilt die Küchenkarte. | An-/Abmeldung, Storno, Bestellung und Änderungen an Frist, Preis oder Menge. Eine spätere Vormerkung muss Änderungen und abgelaufene Bestellfristen anzeigen und neu bestätigen lassen. |
| Anwesenheit | Zählen und getrennte Jugend-/Begleitcodes auf kontrolliertem Papier. | Personenliste, Check-in, Nächte und Abrechnung. Für einen späteren Ausbau Beobachtung und Änderung der gebuchten Tage trennen. Vor Übernahme Differenz zur aktuellen Version zeigen. |
| Zentralkiosk und Verwaltung | Nur neutrale Hilfe und unabhängiger Kontakt. | Personendaten, Rechte, Einwilligungen, Stammdaten, Einstellungen, Mailversand, Exporte und Freigaben. Gemeinsame Geräte behalten die automatische Abmeldung. |
| Finanzen | Hinweise zum Stopp und zur Klärung offener Vorgänge. | Buchung, Zahlung, Auszahlung, Storno, Auslagen, Korrektur und Abschluss. Keine lokale Kasse. |

## Anschluss an den heutigen Stand

| Bestand am geprüften Commit | Änderung im vorgeschlagenen Ausbau |
| --- | --- |
| [PWA-Konfiguration](../../src/billing/pwa_views.py) und [Routen](../../src/billing/urls.py) trennen Verwaltung (Start `/camps/`, Scope `/`, v99), privat (`/kiosk/`, v97) und zentral (`/central/kiosk/`, v96). | Manifest-ID, Start-URL, Push und Scopes beibehalten. Nur privater Modus bekommt den Einstieg „Offline vorbereiten“ unter [Dienste](../../src/templates/billing/kiosk_shifts.html). Installation erkennt die UI, Vertrauen schafft erst die Registrierung. |
| [Worker](../../src/templates/billing/service_worker.js) lädt statische Dateien und neutrale Karte vor. Er versucht Navigationen einmal und liefert bei Netzfehler oder 5xx die Karte, behält `X-CampTower-Notice` bei. Statische Treffer über `caches.match(url.pathname)` können aus anderen Caches kommen. Lokaler Live-UI-Modus umgeht diesen Cache. | Versionierte, anonyme Hülle ohne Cookies vorladen. Nur für exakte private GET-Navigationen auf `/kiosk/` und neu `/kiosk/offline/` bei fehlender Verbindung anbieten. Asset und Hülle nur im benannten, passenden Versionscache suchen. Login, 403, Wartung, 5xx und unklare POSTs behalten ihren bisherigen Schutz. Keine Wiederholung eines Formulars. |
| [pwa.js](../../src/static/billing/pwa.js) ersetzt bei Netzverlust den gesamten Inhalt und stoppt Offline-POSTs. Die [Notfallkarte](../../src/templates/includes/offline_card.html) ist der sichere Rückweg. | Den privaten Einstieg als expliziten GET-Link ergänzen. Nur die neue Hülle hat eine eigene Zustandssteuerung. Alte Formulare und Dialoge weiter verwerfen. Keine generische Warteschlange im Worker. |
| [Kiosk-Zugang](../../src/billing/kiosk_access.py) und [Views](../../src/billing/views.py) prüfen Geräte-Cookie, Generation, Camp, persönliche Sitzung, PIN-Stand und Zugehörigkeit. Die [Konfiguration](../../src/config/settings.py) hat heute eine Standarddatenbank, die [Modelle](../../src/billing/models.py) höchstens ein aktives Camp. | Neue Routennamen `kiosk-offline-*` unter denselben Prüfungen inklusive Wartung und Einwilligung. API-Fehler strukturiert zurückgeben. Das langlebige Geräte-Cookie genügt weder zur Identifikation der Person noch zur Offline-Freigabe. |
| `_book_open_kiosk_shifts` sperrt Identität und Dienste und prüft Kapazität und Tausch. `kiosk_shifts` kennt auch einen Tauschpfad. `Shift.assignment_revision` erfasst allein nicht alle angezeigten Eigenschaften. | Den engen Pfad für offene Plätze mit der Online-Ansicht teilen. Nie einen Wunsch automatisch in einen Tausch umdeuten. Alle Schreiber einschließlich Verwaltung und Bulk-Änderungen auf dieselben Sperren und Versionsregeln prüfen. |
| `_update_kiosk_checkin_dates` ändert Tage und Nächte. `_book_meal_for_target`, `MealSignup` und [Fachdienste](../../src/billing/services.py) verknüpfen Fristen, Preise und Kosten. `kiosk_home` und Schnellbuchung haben eigene Bestätigungen. | Bestehende signierte Kurzzeitformulare, Fingerprints, `retraction_version` und Nonces bleiben zweckgebunden. Keine gespeicherten POST-Körper oder Verlängerung abgelaufener Bestätigungen. |

## Vertrauen und lokale Aufbewahrung

**Online vorbereiten.** Die Person aktiviert die Funktion bewusst im privaten Kiosk. Server prüft aktive persönliche Anmeldung, aktuelle Einwilligung, PIN- und Gerätegeneration, Camp, Modul und Rolle. Volljährigkeit serverseitig aus verlässlichem Alter prüfen, bei fehlender Angabe sperren. `is_youth_group` ist dafür ungeeignet. Kein Geburtsdatum aufs Gerät übertragen. Ein Schlüssel pro Registrierung und Konto belegt den Besitz dieser Installation. Registrierungswechsel erfordert erneute Anmeldung.

**Bindung.** Jeder private Datensatz gehört zum Tupel `(tenant, generation, camp, subject, device, surface, schema)`. `subject` ist eine pseudonyme Referenz auf genau die angemeldete Person. Der Server leitet Verein und Generation aus vertrauenswürdigem Host, Register und lokaler Identität **vor** Sitzungszugriff ab. Er vergleicht alle Fremdbeziehungen innerhalb des Camps. Keine Datenbankwahl per Clientfeld. Nach Restore die Generation außerhalb des Backups erhöhen und alte Aufträge isolieren. Die Umsetzung von [#713](https://github.com/Camptower/camptower/issues/713) und [#714](https://github.com/Camptower/camptower/issues/714) ist dafür Voraussetzung. Im Labor isolierte Testinstanzen mit festen, getrennten Identitäten verwenden.

**Zeit.** Ein signierter Vorbereitungsnachweis bindet Tupel, Schlüssel, Planrevision, erlaubte Aktion, Rechte- und Einwilligungsrevision, Ausgabe und Ende. Er ist kein Anmeldemittel. Vorschlag für den Pilot sind zehn Minuten ab Serverzeit, höchstens bis zum frühesten Ende von Sitzung, Freigabe, Camp, lokalem Tag oder Angebotsfrist. Das begrenzt die Wirkung eines unbemerkten Widerrufs bei kurzen Funklöchern und orientiert sich an den bestehenden Kurzzeitbestätigungen. Keine lokale Verlängerung. Für [#704](https://github.com/Camptower/camptower/issues/704) gilt Beginn inklusive, Ende exklusiv, letzter Camptag bis zum folgenden lokalen Tagesanfang in `Europe/Berlin`. Keine pauschalen 24 Stunden über die Zeitumstellung. Bestehende Regeln der Einzelinstallation für Vorbestellungen bleiben unberührt.

- Ablauf in der laufenden Seite konservativ aus bestätigter Serverzeit, Laufzeit der Anfrage und monoton verstrichener Zeit berechnen. Wanduhr und letzten Höchststand auf Rücksprünge prüfen. Bei Abweichung, unklarer Schlafdauer oder Neustart lokale Eingabe sperren. [Monotone Browserzeit](https://developer.mozilla.org/en-US/docs/Web/API/Performance/now) läuft im Schlaf je nach Plattform unterschiedlich. Kein Browserwert beweist den Erfassungszeitpunkt.
- Nach Kaltstart offline höchstens die freigegebene, unpersönliche Projektion mit absolutem Datum und „Stand … · Aktualität unbekannt“ zeigen. Erkennbar veraltete Tagesstände löschen. Bei Netz zuerst Sitzung und Serverzeit prüfen. Ein vor dem Schließen ausdrücklich freigegebener Auftrag darf nur innerhalb seiner ursprünglichen Frist und mit derselben noch gültigen Sitzung automatisch weiterlaufen. Nach neuer persönlicher CampTower-Anmeldung nur den Status automatisch abrufen und bisher nicht übernommene Wünsche nochmals vorlegen.
- Nach Fristende bleibt die Statusklärung möglich, soweit aktuell erlaubt. Vor neuer Bestätigung alten Vorgang endgültig klären oder serverseitig abbrechen. Bei fehlender Freigabe oder nicht erreichbarer Autorität bleibt die Änderung gesperrt.

### Speicher und Verlust

| Speicher | Vertrag und Löschung |
| --- | --- |
| Cache Storage | Nur öffentliche statische Dateien, neutrale Offline-Hülle und Karte. Keine Sitzungsdaten, PINs, CSRF-Werte, personenbezogenen Antworten, Buchungsformulare oder API-Antworten. Auch keine Ausweichkopien in Local Storage, URLs, Push-Nachrichten oder Logs. |
| IndexedDB `plan` | Eine freigegebene Tagesprojektion mit Stand, lokaler Tagesgrenze und Kategorien aus fester Liste. Kein Durchreichen von `Shift.name` oder `description`. Nur eindeutig abbildbare Dienste anbieten. Bei Wechsel, Logout und erkanntem Ablauf entfernen. |
| IndexedDB `keys` und `outbox` | Nicht exportierbarer Signaturschlüssel per Web Crypto. Außen zufällige Fach- und Auftragskennung, Format, Sperrmarke für konkurrierende Tabs und verschlüsselter Inhalt. Inhalt umfasst Bindung, Ziel, Version, Freigabe zur Übermittlung und Zustand. Keine personenbezogenen Klartextindizes. |
| Arbeitsspeicher | Persönliche Zuordnung, lesbarer Inhalt und Datenschlüssel nur für die aktive Berechtigung. Pro Fach zufälliger AES-GCM-Schlüssel, je Schreibvorgang frischer, eindeutiger Initialisierungsvektor, Bindung und Auftrags-ID als authentisierte Zusatzdaten. Server verwahrt den Schlüssel geschützt je Fach und gibt ihn nur nach erneuter passender Prüfung aus. Bei Sperre Referenzen verwerfen, Anzeige und Zurück-Navigation absichern. |

Mit „Fach“ ist der isolierte lokale Speicher einer Registrierung gemeint. Nach Anmeldung liefert der Server die zum Konto gehörende Fachkennung. Damit findet die App die lokalen verschlüsselten Datensätze. Der Schlüsselzugriff erfordert zusätzlich den Gerätebeweis. Nach Verlust dieses Schlüssels kann die Leitung nur bereits übermittelte Aufträge am Server nachvollziehen. Bei Schlüsselverlust keine Rekonstruktion aus PINs. Nach bestätigtem Abgleich lokale Nutzdaten löschen. Als Löschvorschlag ungeklärte lokale Inhalte spätestens nach 24 Stunden beim nächsten Lauf entfernen, serverseitige Schlüsselfreigabe spätestens dann sperren. Zuvor Status und Verlustweg anbieten. Für nie übertragene Wünsche kann dann jeder Nachweis fehlen. Serverjournal, Audit und Abbruchvermerke unterliegen einer eigenen Aufbewahrungsregel.

**Logout und Verlust.** Vor Logout offene Vorgänge anzeigen, ohne Abmeldung zu verhindern. Sofort lokal sperren, alle Tabs informieren, lesbare Daten und private Geräteschlüssel entfernen, ausstehende Sendungen stoppen. Bereits gestartete Requests können angekommen sein. Ungeklärte IDs geschützt zur autorisierten Online-Klärung behalten, nie im nächsten Konto anzeigen. Offline bleibt die Serversitzung möglicherweise aktiv. Lokale Abmeldemarke vor jeder Wiederaufnahme prüfen, beim ersten Kontakt Sitzung und Registrierung widerrufen, vor nächstem persönlichen Zugriff eine Anmeldung verlangen. Bei Verlust über unabhängigen Kontakt melden, Gerät, Sitzungen und Freigabe serverseitig sperren, offene Vorgänge anhand der Registrierung abgleichen. Ein entsperrtes Gerät kann bis zur Sperre missbraucht werden.

**Grenzen.** Worker-Scopes isolieren Daten desselben Origins nicht. [Web Crypto](https://www.w3.org/TR/WebCryptoAPI/) garantiert hier keine Hardwarebindung. Schadcode im Origin kann zugängliche Daten lesen oder Schlüssel verwenden. [IndexedDB als unvertrauenswürdige Eingabe behandeln](https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html), strikte CSP und sichere Ausgabe erzwingen. Lokale Manipulation kann Daten löschen. Weder zuverlässige Fernlöschung noch eine Löschung zum Stichtag auf einem ausgeschalteten Gerät zusagen. [WebKit kann Speicher verwerfen](https://webkit.org/blog/14403/updates-to-storage-policy/). `persist()` anfragen, Kapazität und Schreib-/Lesetest prüfen, Fehler sichtbar machen. Bei fehlender Unterstützung, Löschung oder beschädigter Datenbank auf Papier verweisen. Eine leere lokale Liste beweist keinen vollständigen Abgleich.

## Datenfluss und Verträge für den Dienstwunsch

### Private API v1

Vorgeschlagene Basis `/kiosk/offline/v1/`, gleicher Origin, TLS, Django-Sitzung, CSRF bei POST, `Cache-Control: private, no-store`. Login-Weiterleitungen, HTML, abweichende Schemas und fremde Origins nie als Bestätigung auswerten. Kleine, strikt validierte JSON-Objekte, ein Auftrag je Aufruf. Keine allgemeine Schreib-API.

| Aufruf | Eingabe und Ergebnis |
| --- | --- |
| `POST devices` | Nach frischer persönlicher Authentisierung öffentlichen Schlüssel registrieren und Server-Challenge signieren. Ergebnis sind zufällige Geräte- und Fachkennung. `POST devices/revoke` entzieht die eigene Registrierung. Ein gesondert berechtigter Verlustweg funktioniert ohne verlorenes Gerät. |
| `GET context` | Liefert nach Sitzungsprüfung Serverzeit, aktuelle Bindung, Berechtigungsstand, kurzlebige Challenge, aktuellen CSRF-Wert und erlaubte Aktionen. CSRF-Wert nur im Arbeitsspeicher verwenden. Sonst gesperrt. Keine Erneuerung eines bestehenden Auftrags. |
| `POST prepare` | Gerätebeweis und gewünschter Tag. Liefert signierte Vorbereitung, aktuelle Zeitgrenzen, minimierte Dienstliste mit opaken Referenzen und Versionen sowie geschützten Schlüsselzugang. `POST unlock` erlaubt nur Zugriff auf das eigene noch gültige Fach nach aktueller Authentisierung. |
| `POST operations/status` | Auftrags-ID und Gerätebeweis. Nur mit Leserecht für genau diese Bindung. Ergebnis `not_seen`, `pending` oder ein Endzustand. Keine fremden Existenzhinweise. |
| `POST operations` | Unveränderlicher Auftrag wie unten, dazu frischer Gerätebeweis über Challenge, Pfad und Inhalt. Signatur und kurzlebige Transportwerte bei Wiederholung erneuern. Den fachlichen Inhalt unverändert lassen. |
| `POST operations/abort` | ID und Inhaltsbindung unter denselben Sperren klären. Bereits festgeschriebenes Ergebnis liefern oder endgültigen Abbruch auch für eine bisher unbekannte ID sichern. Kein Rückgängigmachen bestätigter Dienste. |

Beispiel für einen Eintrag in der Antwort von `prepare`. Die Oberfläche übersetzt `kitchen` über eine feste Liste. Nur Kategorie und Zeitfenster gelangen in die unpersönliche Projektion. Signatur, Referenzen und Angebotsdetails bleiben beim Vorbereiten im Arbeitsspeicher und werden bei Auswahl im verschlüsselten Auftrag gesichert.

```json
{
  "preparation_id": "prep_41",
  "issued_at": "2027-07-12T09:00:00Z",
  "expires_at": "2027-07-12T09:10:00Z",
  "offer": {
    "shift_ref": "shift_18",
    "version": "v27",
    "category": "kitchen",
    "starts_at": "2027-07-12T16:00:00Z",
    "ends_at": "2027-07-12T17:00:00Z"
  }
}
```

Synthetisches Beispiel für den fachlichen Teil des Auftrags. `preparation_id` referenziert den serverseitig gebundenen Stand. Die signierte Vorbereitung und der Gerätebeweis reisen getrennt mit.

```json
{
  "schema": 1,
  "operation_id": "f815e004-262f-4f4d-b132-aa92632dec2b",
  "preparation_id": "prep_41",
  "kind": "claim_own_open_shift",
  "shift_ref": "shift_18",
  "expected_version": "v27",
  "submit_on_reconnect": true
}
```

Beispiel nach Commit oder bei identischer Wiederholung mit aktueller Leseberechtigung.

```json
{
  "schema": 1,
  "operation_id": "f815e004-262f-4f4d-b132-aa92632dec2b",
  "state": "committed",
  "receipt": "assignment_92",
  "result_version": "v28",
  "committed_at": "2027-07-12T09:08:00Z"
}
```

`200` mit passender ID und gültigem Endzustand auswerten. `202 pending` führt zur Statusprüfung. `401/403` sperren, `409` unterscheidet `version_changed`, `full`, `already_assigned` und `key_reused`. `410` meldet abgelaufene Vorbereitung, `422` einen ungültigen Auftrag. Fehler enthalten einen stabilen Code und nur bei geprüfter Zuordnung den Journalzustand. Fehler bei Wiederholung sagen allein nichts über den ersten Versuch aus. `429` mit `Retry-After`, Timeout, 5xx und ungültige Antwort lassen das Ergebnis offen.

### Wenn Cloudflare Access abläuft

Bei vorgeschaltetem Access gibt es zwei getrennte Prüfungen. Access lässt die Anfrage zur Anwendung durch. Nur CampTower darf die konkrete Aktion für das aktuelle Konto erlauben.

1. Beim Abgleich Weiterleitungen der API abfangen und keinen POST an eine Login-Seite weiterreichen. Redirect, undurchsichtige Weiterleitung, HTML mit Status 200, 401 oder 403 lassen den Auftrag verschlüsselt offen. Automatische Sendeversuche pausieren. „Zugang prüfen · Auftrag noch offen“ und „Erneut anmelden“ anzeigen. Bei eindeutig verweigertem Zugriff den Sperrgrund statt einer Anmeldeschleife zeigen.
2. Anmeldung als eigene Navigation zu einem festen Einstieg starten. Keine Auftragsdaten in Rücksprung-URLs übernehmen. Bei Rückkehr CampTower-Kontext, Gerätebindung, Sitzung, Rolle und Freigabe erneut prüfen. Ein anderes Konto darf den Auftrag weder sehen noch senden. Bei gültigem Access und gesperrter CampTower-Rolle bleibt die Übermittlung blockiert.
3. Für dieselbe berechtigte CampTower-Identität zuerst den Status der ursprünglichen ID abrufen. Nach bloßer Access-Erneuerung bei fortbestehender CampTower-Sitzung und gültiger Frist automatisch fortsetzen. Nach Wechsel der CampTower-Sitzung oder Fristablauf gelten die Regeln für erneute Bestätigung und Abbruch. Eine bereits bestätigte Übernahme nur anzeigen. Genau eine fachliche Wirkung ist das Ziel, auch wenn mehrere Netzwerkversuche nötig sind.

### Zustände auf dem Gerät

1. **Vorbereitet → lokal gespeichert.** Vor dem ersten Sendeversuch zufällige UUID erzeugen. Vollständigen Auftrag und Beleg der ausdrücklichen Auswahl in einer IndexedDB-Transaktion speichern. Erst nach Abschluss „Auf diesem Gerät gespeichert“ anzeigen. Ein reiner Entwurf ohne Sendefreigabe wird nie gesendet. Seine spätere Bestätigung erzeugt erst nach Online-Prüfung den endgültigen Auftrag. Doppeltipp führt zum offenen Wunsch. Bei Schreibfehler keine Übermittlung aus diesem Ablauf.
2. **Lokal gespeichert → wird geprüft.** Beim Öffnen, `pageshow`, Rückkehr in den Vordergrund, `online` und „Jetzt abgleichen“ denselben Ablauf auslösen. Bei offener App und unsicherem Netz mit zunehmenden Pausen und Zufallsanteil bis höchstens einer Minute erneut prüfen. [Netzstatus](https://developer.mozilla.org/en-US/docs/Web/API/Navigator/onLine) ist ein Hinweis. Entscheidend ist die Antwort des eigenen Servers. [Background Sync](https://developer.mozilla.org/en-US/docs/Web/API/Background_Synchronization_API) wird nicht vorausgesetzt. Bei geschlossener iPhone-App kann der Abgleich bis zur Wiederaufnahme warten.
3. **Wird geprüft → Ergebnis offen.** Pro Fach in IndexedDB atomar einen kurz befristeten Sender wählen. Auch bei abgelaufener Tabsperre bleibt die Server-ID maßgeblich. Zuerst Kontext, dann Status prüfen. Vor dem Sendestart den möglichen Versand dauerhaft vermerken. Nach Absturz oder verlorener Antwort denselben Statuspfad verwenden. `not_seen` schließt einen verspäteten Request nicht aus. Nur denselben gültigen Auftrag erneut senden. Kein Wechsel zu einer neuen UUID aufgrund eines Timeouts.
4. **Bestätigt, Konflikt, gesperrt oder abgebrochen.** Nur `committed` mit passendem Beleg bestätigt den Dienst. Danach Plan erneut abrufen und spätere Änderungen getrennt anzeigen. `conflict` zeigt aktuellen Stand und erfordert eine neue Auswahl. `aborted` beendet die Übermittlung. Bei Widerruf, Ablauf, unklarer Uhr oder Identitätswechsel pausiert die Automatik. Keine persönlichen Details bis zur zulässigen Klärung. Bei Abbruchwunsch sofort lokal pausieren, bis zur Serverantwort „Abbruch offen“ zeigen.

### Serverjournal und Konkurrenz

Vorgeschlagenes additives Schema in der Vereinsdatenbank. Besitzketten, Eindeutigkeit und Löschregeln auch außerhalb von Django-Formularen erzwingen.

| Tabelle | Wesentliche Felder und Bedingungen |
| --- | --- |
| `OfflineDevice` | Zufällige ID, Verein, Generation, Camp, persönliche Referenz, öffentlicher Schlüssel, Fachkennung, geschützte Schlüsselreferenz, Status, Widerruf und Ablauf. Index auf Camp, Person und Status. |
| `OfflinePreparation` | ID, gebundene Registrierung, Sitzungsrevision, Rechte-/Freigaberevision, Angebotsversionen, Ausgabe, Ende, erlaubter Zweck. Unveränderlich. Kein Sitzungstoken. |
| `OperationJournal` | Eindeutig `(tenant, generation, operation_id)`, Camp, Person, Gerät, Vorbereitung, Aktion, kanonischer Inhaltsdigest, Zustand, Grund, Belegreferenz, Zeitpunkte. Index für offene Fälle nach Camp, Zustand und Alter. Endzustände bleiben unveränderlich. |
| Dienst und Zuordnung | Bestehende Eindeutigkeit je Dienst und Person erhalten. Angebotsversion aus verbindlicher Dienstrevision und `assignment_revision` bilden. Änderungen an Datum, Zeiten, Aufgabe, Kapazität, Tausch oder Besetzung müssen sie auch über Sammelpfade erhöhen. |

**Ablauf je Übernahme**

1. Server authentisiert die Sitzung erneut, prüft Gerätebeweis und Besitzkette und berechnet den Digest aus exakt definierten, typisierten Feldern einschließlich Bindung und Version. Nur serverseitig hinterlegte Angebote dieser Vorbereitung zulassen. Unbekannte Felder ablehnen. Die Challenge je Übertragung nur einmal verbrauchen. Der lokale Zustimmungswert dokumentiert die Bedienung, beweist aber keine Benutzerpräsenz auf einem kompromittierten Gerät. Bei identischer ID und gleichem Inhalt nach aktueller Leseberechtigung vorhandenes Resultat zurückgeben. Anderer Inhalt ergibt Konflikt. Andere Identität erhält keine Auskunft. Ein zweites Gerät mit neuer ID trifft zusätzlich auf die fachliche Eindeutigkeit.
2. Für neue produktive Änderungen die einmalige aktuelle Portalzulassung nach [ADR, gleichzeitige Buchung und Sperre](adr-tenant-isolation.md) für ID, Inhalt, Revision und Generation anfordern. Sperre und Vergabe dort serialisieren. Lokale Vorbereitung ersetzt diese Prüfung nie. Bei Teilnetz zum Portal bleibt die Vergabe aus.
3. In `transaction.atomic` Freigabe-, Camp-, Berechtigungs- und Gerätezeilen in vereinbarter Reihenfolge sperren, dann eindeutigen Journaleintrag anlegen oder sperren, anschließend den Dienst. Dieselbe Reihenfolge für Online-Schreiber, Widerruf und Abbruch festlegen. Nach Wartezeiten unmittelbar vor Änderung mit verlässlicher aktueller Serverzeit erneut alle Fristen, Sitzung, Rolle, Archivierung, Einwilligung, Revisionen, Angebot, Start, Kapazität und bestehende Zuordnung prüfen. Keine Übernahme auf Basis einer alten Sicht.
4. Zuordnung, Versionsfortschreibung, Audit und Ergebnis gemeinsam festschreiben. Externe Wirkungen nur über deduplizierte Aufträge nach Commit. Bei fachlicher Kollision endgültigen Konflikt ohne Zuordnung sichern. Bei technischem Rollback bleibt die ID bis zur Klärung offen. Fehlende Abschlussmeldung mit dem Portal abgleichen. Bei Abbruch auch ohne frühere Journalzeile einen endgültigen Sperreintrag erzeugen, den ein später Schreiber nicht überschreiben kann.
5. Nur für berechtigte Rollen offene Vorgänge mit Alter, Grund und nächstem Schritt anzeigen. Keine Nutzdaten im Betriebsprotokoll. Sperreinträge und Zuordnung von IDs mindestens über alle gültigen Übermittlungs-, Wiederanlauf- und Restorefenster erhalten. Vor Löschung muss ein erneutes Annehmen derselben Vorbereitung unmöglich sein. Fristen mit Betrieb und Datenschutz festlegen.

**Finanzgrenze.** Der Pilot erzeugt keine Kostenposition. Für spätere kostenwirksame Abläufe Preis- und Angebotsstand, zahlendes Konto, empfangende Person und genauen Gesamtbetrag online neu bestätigen. `Charge.kiosk_confirmation_nonce`, `entry_nonce` in `create_participant_entry` einschließlich gelöschter Einträge und das [Auszahlungsjournal](../adr-443-credit-payout.md) erhalten. Beträge in EUR dezimal, bestehende Rundung und Historie beibehalten. Saldo = Soll − Zahlungen − anerkannte Auslagen + Auszahlungen. Für [#718](https://github.com/Camptower/camptower/issues/718) müssen Buchung, Audit, Journal, [Export](../../src/billing/finance_export.py) und Abschluss übereinstimmen. Finanzbestätigung auch über Status oder Outbox erst nach nachgewiesener dauerhaft wiederherstellbarer unabhängiger Kopie gemäß ADR. Bei Unsicherheit bleibt der Vorgang offen.

## Papierbetrieb und Wiederanlauf

- Vor Schichtbeginn [Notfallkarte und Originale](../notbetrieb.pdf) nach [Textfassung](../notbetrieb.txt) vorbereiten. Persönlichen Treffpunkt, externe Rufnummer, Zuständigkeit und Vertretung ohne App erreichbar halten. Bei Stromausfall, leerem Speicher oder ungeklärter Identität sofort auf diesen Weg wechseln.
- Bei Ausruf des Papierbetriebs digitale Vergabe soweit erreichbar sperren, vor Ort das Vormerken stoppen und Zeitpunkt dokumentieren. Eine Offline-Anweisung erreicht getrennte Geräte nicht sicher. Dienstvertretung vor Ort bleibt vorläufig. Bei Netzrückkehr Sperre zuerst setzen und bis zum Abgleich halten. Bereits durchgelaufene Anfragen einzeln prüfen.
- Leitung gleicht Serverbelege, offene IDs je Gerät und nummerierte Papiermeldungen zu zweit ab. Gleiche ID nur einmal zählen. Bei unterschiedlichen IDs dieselbe Person, Zeit und Aufgabe fachlich prüfen. Fehlt eine ID, anhand der autorisierten Historie klären. Weder Papier noch ein leerer Browser lösen automatisch eine Nachbuchung aus. Abweichungen mit verantwortlicher Person und Entscheidung festhalten.
- Probe A17 aus #840 unverändert durchführen. J01–J06 auf Seite 1, J07 und B01 getrennt auf Seite 2. Gleiche Frist und Rolle, eine Ausgabe. Fehlende oder doppelte Seite oder unvollständige Vernichtung hält den Fall offen. Auch dann vorhandene Blätter fristgerecht vernichten und offene Fälle vorher geschützt übergeben. Freigabe erst nach vollständigem Abgleich.

## Umsetzung in drei aufeinanderfolgenden PRs

| PR und Verantwortung | Lieferumfang | Abnahme und Rückweg |
| --- | --- | --- |
| 1 · PWA, UX und Datenschutz | Private Hülle, Vorbereitung, minimierter Tagesplan, Speicherprüfung, Status und Papierlink. Cacheversionen und Tests der betroffenen Oberflächen gemeinsam anheben. Noch keine Sendefunktion. | Offline-Start über installiertes Symbol, kalter Neustart, Zugriffstrennung und leere Datenbank zeigen. Schalter aus und Hülle auf Karte zurückführen. |
| 2 · Django, IAM und Datenbank | Enger Dienstbefehl, additive Revisionen, Registrierung, Journal, Status und Abbruch. Neue Logik in eigenen Modulen unter `src/billing/`. Bestehenden Webablauf gezielt gemeinsam testen. Nur synthetische Zulassungen im Test, kein produktiver Ersatz bei fehlender Autorität. | Konflikte, parallele Schreiber und verlorene Antwort reproduzieren. Vor Migration vorhandene Zuordnungen prüfen, Revisionen befüllen, Constraints validieren. Schreibzugang separat deaktivierbar halten. |
| 3 · PWA, Betrieb und Qualitätssicherung | Bestätigungsdialog, verschlüsselter Ausgangskorb, automatischer und manueller Abgleich, Verlustweg, Fehleransichten, Geräteprobe und Anleitung für [#706](https://github.com/Camptower/camptower/issues/706). | Gesamte Matrix unten mit Belegen. Bei Rücknahme zuerst neue Aufträge stoppen, Status und Abbruch bis zur Klärung erhalten, dann lokale Bestände entfernen. Kein Rückbau belegter Journaltabellen. |

**Versionswechsel.** Erst rückwärtskompatible Leser ausrollen, dann neue Schreiber aktivieren. Alte Worker und neue Tabs parallel prüfen. IndexedDB-Upgrades transaktional durchführen, bei blockierter Migration andere Tabs schließen lassen. Unbekannte Versionen sperren und vor Löschung klären. Ein alter Client darf nach Abschaltung keinen neuen Auftrag annehmen lassen. Bei Rollback auf eine Version ohne Statusweg vorher alle offenen IDs abgleichen oder einen kompatiblen Klärungsweg weiterbetreiben.

**UI-Abstimmung.** Im [UI-Audit](../design/ui-audit.md) sind die Karten `node_15405931217189857364` und `node_875968379310870993` im Stitch-Projekt `10047472687122415544` belegt. Für Vorbereitung, offene Anfrage, Verlust und Konflikt vor Umsetzung eigene Ansichten nach [UI-Vertrag](../../context/agent-engineering.md#ui-and-stitch) abstimmen. Neue Elemente auf die private Dienstansicht begrenzen. Mit den Audit-Paketen für Validierung, Sitzungen, Dialoge und Navigation koordinieren.

- N2 und N9 schützen. Bestehende Buchungsdialoge, unklare Schalterzustände, Mailvorschau und Erfolgsanzeige für Spenden bleiben getrennt. Kein Erfolgseffekt für Wartende.
- K4/K7/K13 trennen handelnde und betroffene Person sowie Konto. K5/K6 erhalten Timeout und Zugriffsfehler. K8 betrifft Essensänderungen. Für K3/A5/C10, K10/K12 und A9/C1/C5 lange Inhalte, Fokus, sichtbare Fehlermeldungen, Tastatur und schmale Ansichten prüfen.
- Stand, „Offen auf diesem Gerät“, letzte Serverprüfung und „Jetzt abgleichen“ in Textform anzeigen. Statuswechsel zugänglich ansagen. Helle und dunkle Ansichten auf Mobilgerät und Desktop mit synthetischen Daten dokumentieren. Vorhandene WebKit-Prüfungen für CSP und geladene Schriften aus #842 und #843 erhalten.

## Abnahmeplan für die spätere Umsetzung

**Aufbau.** Nur synthetische Daten. Zwei getrennte Vereine mit absichtlich gleichen lokalen IDs, zwei Camps, zwei Erwachsene, eine gesperrte Person, ein Familienmitglied, zwei private Geräte, ein gemeinsamer Kiosk und ein Dienst mit einem freien Platz. Zeit, Portal und Netzausfälle kontrolliert simulieren. SQLite und PostgreSQL als parallele Testjobs mit getrennten Datenbanken. Für Rennen auf PostgreSQL echte parallele Verbindungen mit definierten Haltepunkten verwenden. SQLite belegt funktionale Ergebnisse, seine Schreibsperren belegen keine PostgreSQL-Zeilensperren.

| Probe über den realen Einstieg | Erwarteter Nachweis |
| --- | --- |
| Installieren, `/kiosk/` → `/kiosk/shifts/` → vorbereiten, offline gehen, App schließen und über Symbol wieder öffnen | Tagesstand mit Datum oder Karte. Keine fremde Sitzung, keine persönlichen Inhalte nach Kaltstart. Beim Wiederöffnen online automatischer Statusabruf. Unvorbereitetes Gerät bleibt sicher. |
| Verbindung vor Versand, nach Versand und direkt nach Commit trennen. App beenden, neu starten, Netz wechseln, automatisch und manuell erneut prüfen | Dieselbe Auftrags-ID, genau eine serverseitige Dienstzuordnung, ein fachlicher Auditvorgang und derselbe Beleg. Kein Erfolg vor Bestätigung. Bei nie angekommenem Auftrag höchstens eine Wirkung nach gültigem Retry. |
| Zwei Tabs, zwei Geräte, letzte Kapazität, Online-Buchung gegen Sync, gleiche ID mit anderem Inhalt, Tausch oder geänderte Uhrzeit | Höchstens eine Vergabe, eindeutiger Konflikt für den Verlierer. Keine automatische Umbuchung, kein Tausch, keine zusätzliche Kostenposition. |
| Access-Ablauf vor Versand und nach Commit lokal simulieren. 302/307, 401, 403 und HTML-Login mit 200 einzeln prüfen. Als andere Person, dann als dieselbe berechtigte Person zurückkehren | Anmeldung sichtbar, Auftrag bleibt offen, keine Nutzdaten am Login-Ziel. Konto B sieht nichts. Konto A klärt zuerst den Status. Bei gültiger Frist und fortbestehender Sitzung genau eine Zuordnung, auch bei mehrfacher Rückkehr. Nach Fristablauf keine automatische Neuvergabe. |
| Access gültig, CampTower-Rolle im Offline-Zeitraum entzogen oder abgelaufen | Auch nach Access-Neuanmeldung und manuellem Retry keine neue Zuordnung, keine fremden Belege, keine Schleife. Eventuell schon verbuchte ID durch eine berechtigte Stelle klären. |
| DNS-Ausfall, Captive Portal mit HTML 200, 403, 429, 5xx, Wartung, Portal getrennt, instabiles Netz, Hintergrund ohne Sync | Kein Erfolg aus HTML oder Netzsignal. Bestehende Hinweise sichtbar, begrenzte Wiederholungen, Fortsetzung im Vordergrund. |
| Uhr vor und zurück, Schlafmodus, Frist exakt erreicht, Sommerzeit, abgelaufene Sitzung, Widerruf während Sperrwartezeit, fehlender Journalstand bei Abbruch | Keine neue Wirkung nach Ablauf oder endgültigem Abbruch. Frühere Wirkung bleibt unter aktuellem Leserecht klärbar. |
| Falscher Verein, Camp, Rolle, Generation, PIN-Wechsel, Einwilligungsentzug, Geräteverlust, Offline-Logout, Kontowechsel, manipulierte Datensätze | Keine fremden Antworten, kein Replay nach Restore. Inhalt von Cache, IndexedDB, Verlauf, Logs und Vorschauen prüfen. Verlustweg ohne betreffendes Gerät durchspielen. |
| Speicher voll, Browserdaten gelöscht, Worker-Wechsel, Stromausfall und Rückkehr zum Papier | Keine falsche Speicherbestätigung. A17 mit fehlender Seite bleibt offen. Papier-Doppelmeldung und verspäteter digitaler Auftrag führen zu einem dokumentierten Ergebnis. |
| Online-Regressionsprobe für Kiosk, Essen, Nächte, Dienst, Verwaltung, Zahlung und Export | Bestehende Freigaben gelten weiter. Beim simulierten Antwortverlust plus Retry einer bestehenden idempotenten Buchung genau eine Buchung. Journal, Salden, Audit und Export vor und nach Restore vergleichen. |

### Prüforte und Belege

- [Tests der PWA](../../tests/test_pwa.py), [Zugang](../../tests/test_kiosk_access.py), [Dienste](../../tests/test_kiosk_shifts.py) und [Konkurrenz](../../tests/test_security_concurrency.py) erweitern. Zusätzlich [Anwesenheit](../../tests/test_kiosk_profile_attendance.py), [Essen](../../tests/test_meal_booking_overrides.py), [Einzelbuchungen](../../tests/test_participant_entries.py) und [Export](../../tests/test_finance_export.py) absichern.
- [pwa.spec.js](../../tests/e2e/pwa.spec.js) überspringt mehrere Ausfallfälle außerhalb von Chromium. [fliegerlager.spec.js](../../tests/e2e/fliegerlager.spec.js) verwendet auch Kontexte mit gesperrten Workern. Neue Fälle mit aktivem Worker und steuerbarer lokaler Netzunterbrechung in Chromium, Firefox und WebKit ausführen. Für die [CI](../../.github/workflows/ci.yml) mit `@cross-browser` markieren und PostgreSQL-Fälle explizit in den Testlauf aufnehmen. Bestehende Tests, Schwellwerte und Browser beibehalten. Lokal `npm run test:local` und `.venv/bin/python -m mypy src` ergänzend ausführen.
- **Echtes iPhone** mit iOS-Version, Home-Screen-Installation, Flugmodus, Prozessende, Kaltstart, Entsperren, Wiederverbindung bei geschlossener und offener App und Speicherverlust separat protokollieren. WebKit-Emulation reicht für diesen Nachweis nicht.
- Pro Lauf Commit, Versionen, Störzeitpunkt, Auftrags-ID aus Testdaten, Zustände, Anzahl der Serverzeilen und Belege, Screenshots, Abweichungen und verantwortliche Abnahme dokumentieren. Keine echten Zugänge, Belege oder externen Sendungen.

**Vor einem Pilot fehlen** die beschlossenen Ausfall- und Datenverlustziele samt Vertretung aus [#698](https://github.com/Camptower/camptower/issues/698), der getestete Wiederanlauf je Verein aus [#715](https://github.com/Camptower/camptower/issues/715), Isolation, Rechte, Freigaben, Finanzabgleich und die unabhängige Kontakt- und Papierprobe nach dem [Prüfplan](tenant-verification.md#last-und-notbetrieb). Keine dieser Betriebsproben wird durch die Prüfung dieses Dokuments erbracht.
