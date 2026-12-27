# Launch-Roadmap für CampTower 1.0

**Der erste Marktstart ist ausschließlich SaaS.** Auf [Main `47540f6`](https://github.com/Camptower/camptower/commit/47540f6cc1608a570fb79a81ab2bb94957ee1a15) funktionieren Kernabläufe einer Einzelinstallation. Externe Piloten mit Echtdaten und der Verkauf bleiben gesperrt. Der nächste technische Auftrag nach Abnahme der [Architektur](adr-tenant-isolation.md) ist die Umsetzung der Vereinsgrenze mit zwei unabhängigen synthetischen Mandanten.

**Stand 27.12.2026.** [Milestone 4](https://github.com/Camptower/camptower/milestone/4) enthält 39 offene Einträge. [#154](https://github.com/Camptower/camptower/issues/154) führt die Planung. Die 38 Arbeitspakete umfassen #669, #691–#722, #340, #636, #649, #758 und #799. Für mehrere Pakete fallen frühe Entscheidungen, Umsetzung und Freigabe zu verschiedenen Zeitpunkten an. Dadurch entstehen 48 nummerierte Ergebnisse. Ein erledigtes Teilergebnis schließt kein gesamtes Issue.

[Reihenfolge](#bearbeitungsreihenfolge) · [Kritischer Pfad](#kritischer-pfad-und-kapazität) · [Pilot und Verkauf](#pilot-und-verkauf) · [Änderungen für Jan](#änderungen-für-jan)

## Was jetzt entschieden werden kann

1. **Die beauftragte PR-Folge ist Nr. 1 → 2 → 14.** Bestandsaufnahme und Bereinigung wurden mit [#827](https://github.com/Camptower/camptower/pull/827) und [#828](https://github.com/Camptower/camptower/pull/828) integriert. [#830](https://github.com/Camptower/camptower/pull/830) aktualisierte die Agentenregeln. [Tests](https://github.com/Camptower/camptower/actions/runs/52029991829) und [Docker](https://github.com/Camptower/camptower/actions/runs/52031946718) sind für die gemeinsame Basis grün. Das zusätzliche Ziel, die vollständige Testsuite um Faktor 100 zu beschleunigen, wurde verfehlt. Daraus folgt keine Kürzung der geforderten Nachweise.
2. **Die ADR wählt eine Datenbank und fest gebundene Prozesse je Verein.** Das vereinfacht die Übernahme des heutigen Datenmodells. Kosten, Kapazitätsgrenze und Wiederherstellung müssen vor Aufnahme eines externen Vereins belegt sein. Nr. 17 ist separat zu beauftragen.
3. **Die erste Pilotgruppe erhält individuelle Freigaben.** Im Plan gibt es zunächst keine echten Lizenzzahlungen. Ein Interessent kann Kontakt aufnehmen, der Betreiber richtet einen geprüften Pilotverein ein und der Verein verwaltet Teilnehmeranträge. Die öffentliche Organisationsaufnahme und der Zahlungsweg werden separat erprobt. Eine neue Self-hosted-Edition entfällt. Alte Rechte, lokale Entwicklung und bestehende Upgradepfade bleiben geschützt.

4. **Schlüsselkontrolle und Support sind Teil der Mandantentrennung.** Kundeneigene Schlüssel (BYOK) als optionale Funktion, ausdrücklich erteilte, zeitlich begrenzte Profil- bzw. Instanz-Supportfreigaben und Krypto-Agilität mit standardisierten Post-Quantum-Verfahren in der [ADR](adr-tenant-isolation.md) und den [ergänzenden Abnahmen](tenant-verification.md#ergänzende-abnahmen-byok-support-und-post-quantum) berücksichtigen. Keine Zusage für einen Provider oder vollständige PQ-/BYOK-Unterstützung vor den konkreten Integrations- und Betriebsnachweisen. Die Aufwandsschätzungen in Nr. 17–19 und 23 bei der fachlichen und technischen Detailplanung erneut bewerten; die zusätzliche Anforderung ist nicht schon eingepreist.

## Bearbeitungsreihenfolge

„Vorher“ nennt ausschließlich die direkt erforderlichen Ergebnisse für die Abnahme der Zeile. Weitere Vorgänger ergeben sich über die Kette. Ein Strich erlaubt den unabhängigen Beginn. Der Entwurf einer Schnittstelle, eine fachliche Frage oder ein Testplan kann vor der technischen Abnahme entstehen. Externe Freigaben gelten stets **vor** der betroffenen Verarbeitung, Veröffentlichung oder Verpflichtung. Keine Zeile erlaubt eigenständig den Zugriff auf echte Daten.

„Alt“ verweist auf die [Nummer mit Einzelkriterien, Codepfaden und Tests aus #712](launch-gap-analysis.md#vorschlag-für-154-und-milestone-4). Die damalige Nummerierung und Schätzung sind historisch. Die aktuellen Ergebnisse aus #669 und #830 sind eingearbeitet. „Geliefert“ gilt für den gemergten Umfang, „teilweise“ für vorhandene Teilfunktionen, „offen“ für fehlende Ergebnisse und „nicht verifiziert“ für ausstehende externe Belege. I1–I12 und M1–M6 verweisen auf den [Prüfplan](tenant-verification.md).

**P0** ist im jeweiligen Umfang erforderlich. Bei **P1 Kern** ist nur die genannte Mindestentscheidung oder Pflicht vorgezogen. **Bedingt** gilt bei der ausdrücklich genannten Nutzung, **später** liegt außerhalb des Basisstarts. Die Einstufungen von #340, #636, #649 und #799 sind Planungsvorschläge. T steht für Technik, B für Betrieb, R für Recht und Kaufmännisches, M für Markt und Produkt. Die Rollen koordinieren die Abnahme. PT sind eigene Personentage zu acht Stunden einschließlich fachnaher Tests.

### Grundlage und frühe Entscheidungen

| Nr. | Paket · Prio · Ist | Alt | Vorher | PT | Verantwortung · Abnahme und offene Bedingung |
| ---: | --- | ---: | --- | ---: | --- |
| 1 | [#712 Bestandsaufnahme](https://github.com/Camptower/camptower/issues/712) · P0 · geliefert | 1 | – | 0 | T · [#827](https://github.com/Camptower/camptower/pull/827) enthält den Code- und Testabgleich. Offene Übernahme in #154 bei Jan. |
| 2 | [#669 Bereinigung](https://github.com/Camptower/camptower/issues/669) · P0 · geliefert | 2 | 1 | 0 | T · [#828](https://github.com/Camptower/camptower/pull/828) erhält Finanz- und Testverträge. Zurückgestelltes und verfehltes Laufzeitziel im [Bericht](repo-cleanup-report.md) belassen. |
| 3 | [#722 Entwicklungsregeln](https://github.com/Camptower/camptower/issues/722) · P0 · teilweise | 4 | – | 2–4 | B · [#830](https://github.com/Camptower/camptower/pull/830) ist integriert. Verbleibende Lücken zwischen AGENTS, CLA, Beitragsregeln, PR-Vorlage und tatsächlichen Reviewrechten beheben. Prüfumfang je Änderungsart belegen. |
| 4 | [#710 Produktgrenze](https://github.com/Camptower/camptower/issues/710) · P1 Kern · teilweise | 5 | 1 | 1–2 | M · Campkern und Änderungskriterien aus #722 bestätigen. Website und Handbuch grenzen Mitgliederverwaltung, Vollbuchhaltung und eigenes Zahlungsdienstgeschäft aus. |
| 5 | [#691 Rechte und Distribution](https://github.com/Camptower/camptower/issues/691) · P0 · nicht verifiziert | 6 | – | 3–8 | R · Rechtekette, Altverträge, Tags, Beiträge, CLA, Abhängigkeiten und neue Aussagen fachkundig prüfen. Bestehende Rechte schützen. Neuer Self-hosted-Vertrag entfällt. |
| 6 | [#695 Rechtskataster](https://github.com/Camptower/camptower/issues/695) · P0 · nicht verifiziert | 7 | 4 | 4–8 | R · CRA, Data Act, AO, KassenSichV, TSE, GoBD, Datenschutz und Barrierefreiheit je Betriebsform und Kioskablauf klären. Quellen, Anwendbarkeit, Zuständigkeit und Fristen belegen. |
| 7 | [#692 Kalkulation](https://github.com/Camptower/camptower/issues/692) · P0 · nicht verifiziert | 8 | – | 4–8 | M · Fix-, Grenz- und Arbeitskosten je Camp und Verein einschließlich Betrieb, Support, Akquise und Historie ausweisen. Tarife, Steuern, große Camps, Saison und Cloud-Wechsel auf Tragfähigkeit prüfen. |
| 8 | [#694 Pilotdesign](https://github.com/Camptower/camptower/issues/694) · P0 · nicht verifiziert | 9 | – | 2–4 | M · Stichprobe, Leitfaden, Einwilligung, Nenner und Ausfallgründe vor Erhebung bestimmen. Alternativen und Preispräferenzen aller drei Tarife erfragen. |
| 9 | [#699 Namensprüfung](https://github.com/Camptower/camptower/issues/699) · P1 Kern · nicht verifiziert | 30 | – | 1–3 | R/M · Namen, Gebiete, Klassen und Logo prüfen. Wesentliche Konflikte vor Marktauftritt lösen. Markenanmeldung gesondert entscheiden. |
| 10 | [#717 Vertragspartner](https://github.com/Camptower/camptower/issues/717) · P0 · nicht verifiziert | 28 | – | 2–4 | R · Rechtsform, Vertretung, Nebentätigkeit, Rechte, Steuer, Konto, Versicherung und Anbieterrollen klären. Vor jedem Geschäft die dafür nötigen Voraussetzungen nachweisen. |
| 11 | [#703 Bedrohungsmodell](https://github.com/Camptower/camptower/issues/703) · P0 · teilweise | 10 | 4 | 2–4 | T/B · Flüsse, Schutzbedarf, Missbrauch, Verantwortliche und Gegenproben je Vertrauensgrenze bestätigen. Offene Prozessannahmen zu Portal, Aufnahme und Zahlung kennzeichnen. |
| 12 | [#696 Datenklassen](https://github.com/Camptower/camptower/issues/696) · P1 Kern · teilweise | 15 | – | 1–2 | T/R · Zweck, Eigentümer, Anlage, Zugriff, Frist, Archiv und Löschweg für Entwurf, Demo, aktive und historische Daten erfassen. Finanzbelege und sensible Angaben getrennt führen. |
| 13 | [#698 Notfallziele](https://github.com/Camptower/camptower/issues/698) · P1 Kern · teilweise | 16 | – | 4–8 | B · Auswirkungen und Abhängigkeiten bewerten. RTO, RPO, Eskalation, Vertretung sowie Export, Übergang und Löschung bei Aufgabe verbindlich festlegen. |
| 14 | [#713 Architekturentscheidung](https://github.com/Camptower/camptower/issues/713) · P0 · zur Abnahme | 3 | 2 | 0 | T · [ADR](adr-tenant-isolation.md), [Prüfplan](tenant-verification.md) und diese Reihenfolge abnehmen. Nur Planung. Umsetzung braucht einen eigenen Auftrag. |

### Umsetzung nach gesondertem Auftrag

| Nr. | Paket · Prio · Ist | Alt | Vorher | PT | Verantwortung · Abnahme und offene Bedingung |
| ---: | --- | ---: | --- | ---: | --- |
| 15 | [#705 Release und Meldungen](https://github.com/Camptower/camptower/issues/705) · P0 · teilweise | 14 | 3, 6, 11 | 4–9 | B · Meldewege, Supportfristen, Versionsmatrix und Rückfall regeln. CI-Pflichtprüfungen, Branchschutz, Artefaktherkunft, SBOM, Sicherheitsausnahmen und deren Fristen nachweisen. |
| 16 | [#720 Abnahmematrix](https://github.com/Camptower/camptower/issues/720) · P0 · teilweise | 29 | 11 | 2–3 | T/B/R/M · Pro Kriterium Revision, Rolle, Testdaten, Umgebung, erwartetes Ergebnis und Freigabe erfassen. Fachnachweise verlinken. Pflichtprüfungen aus Nr. 15 vor Freigabe abgleichen. |
| 17 | [#713 Isolationsfundament](https://github.com/Camptower/camptower/issues/713) · P0 · offen | 11 | 3, 11, 12, 14 | 25–50 | T · Bindung vor Sessionzugriff, getrennte Datenbanken und Prozesse, Register, Modellintegrität, Dienstkontext, Jobs, Storage, Cache und Suchgrenzen belegen. Zwei Vereine, fehlende Bindung und generische Migration der vorhandenen Pfade prüfen. Spätere Integrationsfälle in Nr. 31 und 38. |
| 18 | [#714 Identitäten und Rechte](https://github.com/Camptower/camptower/issues/714) · P0 · teilweise | 12 | 17 | 10–20 | T · Rollenmatrix, MFA, Recovery, Sperre, Support und Mandantenwechsel mit den verfügbaren IAM-Fällen aus I4–I6 prüfen. Pilotanlage folgt in Nr. 24. Bestehende Anmeldung einschließlich #125 bewerten. Fremde Identitäten und abgelaufene Rechte ablehnen. Profil- und Instanz-Supportfreigabe, Scope, MFA, Widerruf, Kundenaudit und getrennte Supportidentität nachweisen. |
| 19 | [#715 Betriebsumgebung](https://github.com/Camptower/camptower/issues/715) · P0 · teilweise | 13 | 13, 14, 15 | 12–24 | B · Standort, Sicherung vor Buchungsbestätigung und Budget bestätigen. Netze, Umgebungen, Rollen, Konfiguration und Schlüssel trennen. Standarddomain, TLS, Mail, externe Alarme, Restore, Rückfall und Standortwechsel praktisch prüfen. KMS/HSM-Optionen für BYOK, Schlüsselverlust und isolierten Restore, PQ-/Hybrid-Profile sowie Krypto-Inventar und Migrationsfähigkeit belegen. |
| 20 | [#696 Datenlebenszyklus](https://github.com/Camptower/camptower/issues/696) · P1 Kern · teilweise | 15 | 6, 7, 17 | 3–7 | T/R · Fristen, Löschsperren, Exit, Betroffenenexport, Wiederherstellung und Löschaufträge je Verein prüfen. Quoten auf Kosten und Last stützen. Kein verstecktes Veranstaltungslimit. |
| 21 | [#697 Tarifregeln](https://github.com/Camptower/camptower/issues/697) · P1 Kern · teilweise | 17 | 6, 7 | 3–7 | R/M · Fallmatrix für Vorauszahlung, Schätzung und Abgleich, Rechnungsausnahme, Verschiebung, Wechsel, Storno, Erstattung und Verlängerung freigeben. Endpreise folgen erst in Nr. 33. |
| 22 | [#704 Freischaltungen](https://github.com/Camptower/camptower/issues/704) · P0 · offen | 20 | 18, 21 | 6–12 | T · Einzelcamp, Teilnehmertage, Jahr und individuelle Pilotfreigabe serverseitig durchsetzen. I10 für Entwurf, Voranmeldung, Jahreswarnungen, Ablauf, Verlängerung und Nachbereitung prüfen. |
| 23 | [#701 Betreiberportal](https://github.com/Camptower/camptower/issues/701) · P0 · teilweise | 18 | 22 | 6–12 | T · Vereinsstatus, Camps, Nutzung und Rechnungsstatus minimal anzeigen. Supportzugang, Rechnungsausnahme, Sperre, Export, Restore und Korrektur nur bestätigt und auditiert. Keine allgemeine Teilnehmersicht. Supportzugriff ausschließlich über gültige Kundendelegation; widerrufbare Freigaben und Kundenaudit im Profil und in den Instanzeinstellungen. |
| 24 | [#702 Pilotanlage und Anmeldung](https://github.com/Camptower/camptower/issues/702) · P0 · teilweise | 19 | 10, 23 | 5–10 | T/R · Interessent, manuelle Anlage nach geprüftem Vertrags- und AVV-Entwurf sowie Teilnehmerantrag trennen. Vertretung, Einladung, Minderjährige, Wiederholung, Ausfall und synthetische Demo prüfen. Noch kein Echtbetrieb. |
| 25 | [#718 Finanzintegrität](https://github.com/Camptower/camptower/issues/718) · P0 · teilweise | 21 | 6, 18 | 5–10 | T · Centabgleich mit Einzelbuchungen und Export, paralleler Kiosk, Zahlungen, Storno, Auslagen, Guthaben und Nachträge samt Audit gemäß I11. Steuerliche Kioskfragen vor tatsächlichem Einsatz klären. |
| 26 | [#693 Notbetrieb](https://github.com/Camptower/camptower/issues/693) · P0 · teilweise | 22 | 19, 22, 25 | 4–10 | B/T · Mit Nr. 19, 22 und 25 Ausfall, Teilnetz, verlorenes Gerät, Ablauf, Wiederanlauf und Doppelmeldung üben. Unabhängigen Kontakt aus #708 und nachvollziehbaren Buchungsabgleich belegen. |

### Pilot, Übernahme und Bezahlstart

| Nr. | Paket · Prio · Ist | Alt | Vorher | PT | Verantwortung · Abnahme und offene Bedingung |
| ---: | --- | ---: | --- | ---: | --- |
| 27 | [#706 Pilotanleitungen](https://github.com/Camptower/camptower/issues/706) · P0 · teilweise | 25 | 24, 26 | 4–8 | B/M · Versionierte Anleitung von Einladung bis Export und Nachbereitung, Notfallkarte, Betreiberverfahren und Supportweg bereitstellen. Verständlichkeit in Nr. 32 beobachten. |
| 28 | [#707 Kundenimport](https://github.com/Camptower/camptower/issues/707) · P1 bedingt · teilweise | 36 | 20, 24 | 4–9 | T · Nur bei fehlendem sicheren Pilotweg vorziehen. Format, Zuordnung, Dubletten, Rücknahme, Löschung temporärer Daten und Exportrücklauf je Verein nachweisen. |
| 29 | [#721 Eigene Domains und Gestaltung](https://github.com/Camptower/camptower/issues/721) · P1 bedingt · offen | 31 | 19, 24 | 6–12 | T/B · Vor Zusage Domainbesitz, eindeutige Bindung, DNS, Zertifikatswechsel, Cookies, Links, Entzug und Rückkehr zur Standarddomain prüfen. Logo, Farben, Kontrast, Vorschau und Rücksetzen separat bewerten. |
| 30 | [#716 Echtdatenfreigabe](https://github.com/Camptower/camptower/issues/716) · P0 · nicht verifiziert | 23 | 5, 19, 20, 24, 25 | 6–12 | R/B · Rollen, Rechtsgrundlagen, AVV, Verarbeitungsverzeichnis, TOMs, DSFA-Bedarf, Minderjährige, Gesundheitsdaten, Unterauftragnehmer, Regionen, Betroffenenrechte und Vorfallverfahren fachkundig freigeben. |
| 31 | [#703 Technische Pilotfreigabe](https://github.com/Camptower/camptower/issues/703) · P0 · offen | 10 | 16, 20, 24, 26 | 4–8 | T/B · I1–I12 im Pilotumfang, öffentliche Pfade, Rechte, Restore, Last, Notbetrieb und unabhängige Sicherheitsbewertung zusammenführen. Hohe und kritische Sicherheits- oder Integritätsbefunde beheben und erneut prüfen. |
| 32 | [#694 Externer Pilot](https://github.com/Camptower/camptower/issues/694) · P0 · nicht verifiziert | 26 | 8, 27, 30, 31 | 3–6 | M · Freigabe je Verein. Einrichtung, Registrierung, Kiosk, Verpflegung, Dienste, Familien, Abrechnung, Förderung, Export, Ablauf, Notbetrieb, Nachlauf und zweites Camp durchlaufen. Aufwand und Kaufabsicht auswerten. |
| 33 | [#692 Preisentscheidung](https://github.com/Camptower/camptower/issues/692) · P0 · nicht verifiziert | 27 | 32 | 1–3 | M · Pilotbelege mit Vollkosten und geplanten Leistungen abgleichen. Je Tarif Preis und Bedingungen freigeben oder Angebot zurückstellen. Offene Tragfähigkeit stoppt den Verkauf. |
| 34 | [#702 Öffentliche Kundenaufnahme](https://github.com/Camptower/camptower/issues/702) · P0 · offen | 19 | 19, 20, 24 | 4–7 | T/R · Vertretung, verifizierte Adresse, Vertrag und AVV mit Textversion und Zeitpunkt, idempotente Bereitstellung sowie Abbruch und Wiederanlauf synthetisch prüfen. Öffnung erst mit Nr. 38. |
| 35 | [#704 Zahlung und Rechnung](https://github.com/Camptower/camptower/issues/704) · P0 · offen | 20 | 10, 19, 23 | 6–12 | T/M · In isolierter Zahlungsumgebung Zuordnung, Signatur, Dublette, Reihenfolge, Ablehnung, Rückzahlung, Rechnung und Preisstand je Tarif prüfen. Lizenzgelder strikt von Vereinsgeldern trennen. |
| 36 | [#719 Bestandsprobe](https://github.com/Camptower/camptower/issues/719) · P0 · offen | 24 | 5, 19, 20, 24, 25 | 8–16 | T/B · Quellversion, besondere Rechte, Zuordnung und Rückfall mit synthetischen Daten nach M1–M6 prüfen. Null ungeklärte Abweichungen bei Beträgen, Historie, Dateien oder Rollen. |
| 37 | [#717 Kaufmännische Freigabe](https://github.com/Camptower/camptower/issues/717) · P0 · nicht verifiziert | 28 | 9, 33, 35 | 1–3 | R/M · Gewerbe, Steuer, Deckung, Zahlungsvereinbarungen, E-Rechnung, Impressum, Vertrags- und Preisstand sowie [Website #21](https://github.com/Camptower/camptower.com/issues/21) abgleichen. Vertrauliche Nachweise geschützt halten. |
| 38 | [#720 Öffentlicher Bezahlstart](https://github.com/Camptower/camptower/issues/720) · P0 · offen | 29 | 34, 36, 37 | 6–12 | T/B/R/M · Vollständige Abnahme einschließlich neuer Registrierungs- und Zahlungswege, Datenschutz, Sicherheit, Barrierefreiheit, aktualisierter Anleitungen und Rückfall. Freigabeprotokoll mit Stufen, Grenzen, Abbruch und Zuständigkeit. |
| 39 | [#719 Vereinsumstellung](https://github.com/Camptower/camptower/issues/719) · P0 bedingt · nicht verifiziert | 24 | 30, 31, 36 | 2–5 | B/R · Eigener Auftrag, Freigabe durch Verein und Betrieb, Datenschutzprüfung, Wartungsfenster, Schutz aktiver Camps sowie erneute M1–M6 am zulässigen Bestand. Eigene Rückfallentscheidung. |

### Nachgelagerte P1- und P2-Arbeiten

| Nr. | Paket · Prio · Ist | Alt | Vorher | PT | Verantwortung · Abnahme und offene Bedingung |
| ---: | --- | ---: | --- | ---: | --- |
| 40 | [#636 Erweiterter Mailbetrieb](https://github.com/Camptower/camptower/issues/636) · P1 später · nicht verifiziert | 32 | – | 1–4 | B · Auftrag unklar. Zusätzlichen Umfang eingrenzen und Zustell- sowie Fehlerfälle je Anbieter prüfen. Pflichtteil in Nr. 19. |
| 41 | [#708 Statusseite](https://github.com/Camptower/camptower/issues/708) · P1 später · offen | 33 | 26 | 2–5 | B · Nur bei Bedarf unabhängige Anzeige, Wartung, Ersatzweg und Abschlussmeldung ohne Kundendetails prüfen. Grundkommunikation in Nr. 26. |
| 42 | [#340 Review-Instanzen](https://github.com/Camptower/camptower/issues/340) · P1 später · offen | 34 | 3 | 2–5 | B · Je PR isoliert mit synthetischen Daten aufbauen, Zugriff begrenzen und vollständigen Abbau prüfen. Staging bleibt in Nr. 19. |
| 43 | [#649 Stripe-Alternative](https://github.com/Camptower/camptower/issues/649) · P1 später · nicht verifiziert | 35 | 6 | 3–8 | M/T · Zuerst Zahlungszweck und Anbieterrolle klären. Erst bei Auftrag Zahlung, Wiederholung, Korrektur und Erstattung getrennt prüfen. Keine Vorbedingung für Nr. 35. |
| 44 | [#709 Kennzahlenübersicht](https://github.com/Camptower/camptower/issues/709) · P1 später · offen | 37 | 32 | 3–6 | M/B · Nur bei Bedarf die erhobenen Kennzahlen mit Zeitraum, fehlenden Werten, Berechnung und datensparsamer Aggregation nachvollziehbar darstellen. |
| 45 | [#700 Vertrieb](https://github.com/Camptower/camptower/issues/700) · P1 später · nicht verifiziert | 38 | 33 | 3–6 | M · Beschaffungsrollen, Interessenkonflikte, Konkurrenz, Akquise und Wiederbuchung prüfen. Vorführung für zwei Vereine und Geschäftsstelle auswerten. |
| 46 | [#711 Tink](https://github.com/Camptower/camptower/issues/711) · P1 später · offen | 39 | 38 | 8–18 | T/R · Anbieter, Kosten, Datenrollen und PSD2/ZAG fachlich prüfen. Optionaler Lesezugang nur nach Auftrag. Widerruf, Ausfall, Dubletten und manuellen Abgleich testen. |
| 47 | [#758 Verbandslizenz](https://github.com/Camptower/camptower/issues/758) · P2 später · offen | 40 | 38, 45 | 8–15 | M/T · Bedarf belegen. Kostenübernahme ohne Zugriffsrecht, unabhängige Vereine, Austritt, Doppelabrechnung und reproduzierbare Fördervorlagen prüfen. Kein Aufpreis für KJFP im Kern. |
| 48 | [#799 REST und MCP](https://github.com/Camptower/camptower/issues/799) · P2 später · offen | 41 | 18 | 8–16 | T · Nur bei validiertem Bedarf. Standardmäßig aus, lesend, aggregiert und nach Rolle und Camp begrenzt. Widerruf, Audit und Fremdzugriff je Schnittstelle prüfen. |

Auch bei Nr. 4, 9, 12, 13, 20 und 21 bleiben weitergehende P1-Arbeiten nachgelagert. Dazu zählen Markeneintragung, zusätzliche Automatisierung, erweiterte Betriebsredundanz und über den Kern hinausgehende Produktwünsche. Ohne nachgewiesenen Bedarf keine neuen Launch-Pakete für native Apps, Internationalisierung, Verbandsverwaltung, zusätzliche DATEV-Formate oder Kunden-SSO.

## Kritischer Pfad und Kapazität

Der Basisfall rechnet ab Abnahme der ADR. Nr. 1, 2 und 14 haben daher null Restaufwand. Die frühere ADR-Schätzung betrug 3–6 PT. Die 36 Ergebnisse für den regulären Start einschließlich dieser drei Schritte benötigen **154–316 PT**. Davon liegen **72–146 PT** auf der längsten Kette bei ausreichender paralleler Kapazität. Die Spanne beschreibt Arbeit. Kalenderdauer, externe Wartezeiten und freie Campfenster kommen hinzu.

**1 → 4 → 11 → 17 → 18 → 22 → 23 → 24 → 30 → 32 → 33 → 37 → 38**

Vom bestätigten Umfang geht es über das Bedrohungsmodell zu Isolation, IAM, Lizenzentscheidung und Betreiberportal. Erst die konkrete Pilotanlage ermöglicht die abschließende Datenschutzprüfung. Danach folgen Pilot, Preisentscheidung, kaufmännische Freigabe und Gesamtentscheidung. Dieselbe Kette ist bei unteren, mittleren und oberen Schätzungen am längsten. Externe Wartezeiten oder Befunde aus Nr. 31 können den Engpass verschieben.

| Entscheidung im Basisfall | Kumulierte eigene PT | Längste Kette in PT |
| --- | ---: | ---: |
| Technische Pilotfreigabe Nr. 31 | 109–222 | 59–118 |
| Ausgewerteter Pilot Nr. 32 | 127–260 | 64–128 |
| Öffentlicher Bezahlstart Nr. 38 | 154–316 | 72–146 |

**Vier parallel bearbeitbare Stränge**

- Technik kann ab Nr. 1 Rollenmatrix, Lebenszyklus und Schnittstellen für Nr. 17, 18 und 22–24 gemeinsam entwerfen. Nach Nr. 18 laufen die Finanzprüfungen in Nr. 25 parallel zur Freischaltung in Nr. 22. Nach der Pilotanlage können Nr. 34–36 mit synthetischen Daten parallel zu den Pilotvorbereitungen laufen, sobald ihre jeweiligen Vorgänger vorliegen.
- Betrieb kann Nr. 3 und 13 unabhängig beginnen. Nr. 15 und 19 laufen neben Nr. 17 und 18. Die Standortentscheidung braucht Angaben zu Region, Strom, Internet, physischer Sicherheit und Vertretung. Nr. 26 verbindet die technische Wiederherstellung mit dem Notbetrieb im Camp.
- Recht und kaufmännische Planung beginnen mit Nr. 5, 9, 10 und 12. Vertrags- und Datenschutzentwürfe entstehen früh. Ihre Abnahme bezieht sich auf die tatsächlichen Abläufe. Nr. 30 läuft parallel zu Nr. 27 und 31.
- Markt und Produkt können Nr. 4, 7 und 8 parallel vorbereiten. Messdefinitionen für Nr. 44 und Fragen zur Konkurrenz aus Nr. 45 gehören schon in den Leitfaden. Die Freigabe für echte Interviews und Kontakte ist vor der Erhebung einzuholen.

**Annahmen der Schätzung.** Übernommen sind die Spannen aus #712 für unveränderten Umfang. Bei geteilten Paketen werden Vorarbeit und Abschluss getrennt gezählt. Zusätzlich zur alten Planung berücksichtigen Nr. 17 die festen Prozess- und Datenbankgrenzen, Nr. 18 den durchgängigen Widerruf, Nr. 19 die Betriebsarbeit je Verein, Nr. 22 die Abstimmung zweier Datenbanken, Nr. 24 die getrennten Registrierungen und Nr. 31 die Wiederholung der integrierten Nachweise. Nr. 39 setzt eine bestandene Probe ohne weitere Datenbereinigung voraus und wird nach Nr. 36 neu geschätzt. Die Untergrenze nimmt vorhandene Werkzeuge und einen geeigneten Anbieter an, die Obergrenze zusätzliche Integrations- und Korrekturschleifen. Beratung, unabhängige Prüferstunden und nicht planbare Altlasten sind ausgenommen. Bei beispielhaft zwei eigenen PT pro Woche entsprechen allein 154–316 PT rund 77–158 Arbeitswochen. Nach der ersten lauffähigen Trennung, den Betriebsproben und dem Pilotfeedback neu schätzen.

**Rechenweg.** Die Tabelle hat 48 eindeutige Nummern und 81 direkte Kanten. Jeder Vorgänger existiert und hat eine kleinere Nummer. Für jede Zeile in aufsteigender Reihenfolge zum eigenen Aufwand das Maximum der bisherigen Pfadlängen ihrer Vorgänger addieren, für Startpunkte null. Vom Ziel jeweils zum maximalen Vorgänger zurückgehen. Für den Gesamtaufwand alle erreichbaren Vorgänger einschließlich Ziel genau einmal addieren. Getrennt für Untergrenze, Mittelwert und Obergrenze rechnen. Die mittlere Kette bis Nr. 38 ergibt 109 PT.

<details>
<summary>Abhängigkeiten, Summen und kritischen Pfad mit Python 3 nachrechnen</summary>

Im Repository-Stamm ausführen. Für die Bedarfsfälle die angegebenen zusätzlichen Vorgänger in der Tabelle einer Arbeitskopie ergänzen. Die Basiswerte oben gelten für die unveränderte Tabelle.

```python
from pathlib import Path
import re

rows = Path("docs/architecture/launch-roadmap.md").read_text().splitlines()
steps = {}
for row in rows:
    if re.match(r"^\| \d+ \| \[#", row):
        number, package, old, before, days, note = map(str.strip, row.split("|")[1:-1])
        parents = [int(x) for x in re.findall(r"\d+", before)]
        low, *rest = map(int, days.split("–"))
        high = rest[0] if rest else low
        assert int(number) == len(steps) + 1 and set(parents) <= steps.keys()
        steps[int(number)] = parents, (low, (low + high) / 2, high)

print(len(steps), sum(len(p) for p, _ in steps.values()))
for scenario in range(3):
    reach, longest = {}, {}
    for n, (parents, effort) in steps.items():
        reach[n] = {n}.union(*(reach[p] for p in parents))
        days, path = max((longest[p] for p in parents), default=(0, []))
        longest[n] = days + effort[scenario], path + [n]
    for gate in (31, 32, 38):
        print(gate, sum(steps[p][1][scenario] for p in reach[gate]), longest[gate])
```

</details>

| Geänderte Annahme | Zusätzliche Bedingung | Gesamt-PT | Längste Kette in PT |
| --- | --- | ---: | ---: |
| Pilot benötigt Import | 28 vor 30 und 31 | 158–325 | 76–155 |
| Pilot benötigt eigene Domain | 29 vor 30 und 31 | 160–328 | 78–158 |
| Import und Kundendomain bereits im Pilot | 28 und 29 vor 30 und 31 | 164–337 | 78–158 |
| Eigene Domain erst als Verkaufszusage | 29 vor 38 | 160–328 | 72–146 |

Die Rechnung setzt bei Nr. 29 vorsichtig den vollständigen Paketumfang an. Bei einer Freigabe nur für die Standarddomain bleibt die Option deaktiviert. Für die Pilotvarianten sind sowohl die technische Prüfung als auch die Datenschutzprüfung des jeweiligen Zusatzpfads eingerechnet. Bei einer zwingenden Kopplung an die bestehende Instanz Nr. 39 als eigene Freigabe vor den betroffenen Umschaltpunkt ziehen und den Plan dafür neu ordnen.

## Pilot und Verkauf

**Vor dem ersten externen Pilotbetrieb** müssen Nr. 8, 27, 30 und 31 erfüllt sein. Auch ohne Lizenzzahlung braucht es geklärte Vertragsgrundlagen, ausreichende Deckung und ein vollständiges Freigabeprotokoll für genau diese Verarbeitung. Ein öffentlicher Test mit echten Kontakten braucht bereits vorab geklärte Datenverwendung, Widerruf, Aufbewahrung, Empfängerkreis und Missbrauchsschutz. Die Basisschätzung setzt individuelle Ansprache und Freischaltung voraus. Falls der Pilot eine öffentliche Registrierung oder echte Lizenzzahlungen umfasst, Nr. 34 bzw. 35 samt einschlägigen Vertrags-, Datenschutz-, Anbieter- und Versicherungsfreigaben vorziehen. Einen gesondert genehmigten Pilotpreis verwenden. Die spätere Preisentscheidung für den Markt bleibt eigenständig.

**Messplan für #694 und #692.** Die Zielwerte sind Hypothesen. Ergebnisse je Organisationsart, Zähler, Nenner, Ausfälle, fehlende Antworten und Messzeitraum getrennt berichten. Kleine Stichproben erlauben keine allgemeine Nachfrageprognose.

| Frage | Erhebung und Entscheidung |
| --- | --- |
| Nachfrage | Vorschlag aus #694 mit 20 Interviews, 5–10 externen Pilotorganisationen und mindestens drei Organisationsarten. Mindestens fünf unabhängige Interessenten sollen eine konkrete Zahlungsbereitschaft für einen benannten Tarif und Umfang belegen. Frühere kostenlose Nutzung reicht dafür nicht aus. |
| Selbstständigkeit | Ziel über 80 % abgeschlossene Einrichtungen ohne persönliche Hilfe unter allen eingeladenen, zur Einrichtung zugelassenen Pilotvereinen. Den Startzeitpunkt der Einladung und die erste einsatzfähige Campkonfiguration erfassen. Manuelle Betreiberanlage und Abbrüche separat ausweisen. Die vollständige öffentliche Aufnahme zusätzlich mit Nr. 34 prüfen. |
| Aufwand und Bindung | Ziel unter 30 Minuten persönliche Supportzeit pro Camp. Gesamte Supportminuten durch die Zahl gestarteter Pilotcamps teilen und Streuung angeben. Ziel über 80 % Wiederbuchungsabsicht bezogen auf alle für die Abschlussbefragung vorgesehenen Vereine. Auch Abbrüche und Nichtantworten angeben. |
| Preisgrenzen | [Website #21](https://github.com/Camptower/camptower.com/issues/21) nennt als Entwürfe 39 € für 1–4, 79 € für 5–10 und 129 € für 11–21 Tage oder 0,20 € je tatsächlichem Teilnehmertag ab 19 € Mindestpreis. Jahrespreis, Sonderfälle über 21 Tage, Zählweise, Steuern, Zahlungsfristen und Tragfähigkeit bleiben offen. Unbegrenzte Veranstaltungen je Rechtsträger und gleiche Funktionen in allen Tarifen erhalten. |

Werden Ziele verfehlt, Abweichungen und Folgen vor Nr. 33 bewerten. Eine Preis- oder Leistungsänderung verlangt einen neuen Abgleich. Eine Freigabe trotz ungeklärter Rechte, Isolation, Sicherheits- oder Integritätsrisiken ist ausgeschlossen.

**Vor dem Verkauf** führt #720 die freigegebenen Versionen von Produkt, rechtlichen Texten, Website, Rechnung, Hilfen und Supportzusagen zusammen. Die [Abnahmematrix](tenant-verification.md#entscheidung-und-belegformat) muss alle aktivierten Wege einschließlich Zahlungsfehler, Nachbereitung und Barrierefreiheit abdecken. Zuständige Stellen bestätigen die betrieblichen, rechtlichen, kaufmännischen und technischen Nachweise. Für öffentliche Belege genügen Entscheidung, Datum, verantwortliche Funktion und Verweis auf den geschützten Nachweis. E-Mail und Dokumentation sind die regulären Supportwege. Telefonische Betreuung bleibt auf Piloten begrenzt. Keine allgemeine 24/7-Zusage.

**Nach der Entscheidung** jeweils nur eine vorher begrenzte Gruppe öffnen. Nach jeder Stufe Verbrauch, Erreichbarkeit, Vorfälle, Zahlungsabgleich und Support prüfen. Bei unklarer Trennung, falschen Buchungen oder überschrittenen Betriebsgrenzen Neuanlagen und betroffene Schreibwege stoppen, laufende Camps schützen und den geübten Notfall- und Rückfallweg einsetzen. Erst nach Ursachenklärung und erneuter Abnahme fortsetzen.

## Änderungen für Jan

**Text für [#154](https://github.com/Camptower/camptower/issues/154) nach Abnahme**

> Der Start von CampTower 1.0 erfolgt ausschließlich als SaaS. Die [nummerierte Roadmap](https://github.com/Camptower/camptower/blob/main/docs/architecture/launch-roadmap.md) ersetzt die vorläufige Monatsplanung. Milestone #4 gruppiert die Arbeiten. #712 und #669 sind über #827 und #828 integriert. Für #713 liegt die Architekturentscheidung vor. Die Umsetzung und sämtliche Nachweise für den Mehrmandantenbetrieb bleiben offen. Als Nächstes den Umfang und Schutzbedarf bestätigen und das Isolationsfundament separat beauftragen. Pilotfreigabe, Preisentscheidung, öffentlicher Bezahlstart und Überführung der Bestandsinstanz brauchen jeweils eine eigene Entscheidung.

Die folgenden Änderungen sind zur Übernahme in die jeweiligen Beschreibungen vorbereitet. Für die operative Pflege je Issue auf die betroffenen Zeilen dieser Roadmap verweisen und den Status an der konkreten Abnahme fortschreiben.

| Betroffene Einträge | Korrektur der bisherigen Abhängigkeiten |
| --- | --- |
| #154, #712, #669, #713 | Die ersten beiden Nachweise verlinken. #669 berücksichtigt ältere und geplante Funktionen als Schutzumfang. Der Cleanup wartet auf keine künftige Implementierung. Zu #713 nur Entscheidung und Prüfplanung abhaken. Technische Abnahmen und Beauftragung offen lassen. |
| #154, #691, #692, #695, #702–#706, #714–#717, #720 | Neue Self-hosted-Verträge, Preisannahmen, Produktkanäle und Lizenzdurchsetzung aus dem Launch entfernen. Alte Distributionen und Rechte gesondert prüfen. Die bestehende Vereinsinstanz bleibt bis zur freigegebenen Umstellung geschützt. |
| #701–#704, #713, #714 | Portal, Aufnahme und Lizenzlogik liefern frühe Anforderungen. Nr. 11 und 12 bestätigen die Risiken und Datenklassen vor Umsetzung. Abnahmefolge 17 → 18 → 22 → 23 → 24. Die erneute unabhängige Prüfung folgt in Nr. 31. |
| #692, #694, #697, #704 | Kalkulation und Vertragsfälle ermöglichen eine Pilotfreigabe ohne endgültigen Preis. Preisentscheidung nach Pilotauswertung. Nr. 35 verwendet versionierte Testpreise und prüft den freigegebenen Stand vor Nr. 38 erneut. |
| #693, #698, #705, #708, #715 | Notfallziele und Vertretung in Nr. 13. Technische Ausfall- und Wiederanlaufprobe in Nr. 19. Ersatzverfahren und unabhängige Kommunikation in Nr. 26. Dieselben Nachweise für Release und Abnahme verwenden. |
| #695, #696, #716, #717 | Anwendbarkeit früh prüfen. Die konkrete Verarbeitung erst nach überprüften Verträgen, Fristen, Löschwegen, Sicherheitsmaßnahmen und Zuständigkeiten freigeben. Änderungen vor Aktivierung neu bewerten. |
| #706, #707, #718, #719 | Anleitungen vor dem Pilot bereitstellen und danach verbessern. Allgemeiner Kundenimport nur bei Bedarf. Der Bestandsprobe geht ein vollständiger Finanzabgleich voraus. Keine automatische produktive Migration mit dem SaaS-Start. |
| #720, #722, #710 | Prüfkriterien und verpflichtende CI-Verträge einmal pflegen. Neue Wünsche nur mit dokumentiertem Nutzen, Pflicht oder Risiko, Abhängigkeiten und Aufwand aufnehmen. Reine Dokumentation gemäß bestehender Klassifizierung prüfen. |
| #340, #636, #649, #721 | Unklare Detailaufträge eingrenzen. Staging, funktionierende Mailzustellung, Lizenzzahlung und sichere Standarddomains gehören in die Kernpakete. Zusätzliche Angebote werden erst bei Zusage oder nachgewiesenem Bedarf verbindlich. |

**Historische Verweise.** Die [Abgleiche mit Code und Tests](launch-gap-analysis.md#korrekturen-am-bisherigen-planungsstand) zu #595/#666 und #668 als geliefert markieren. #679 wurde ohne Merge geschlossen, das Redesign aus #673 kam über #781 und Folgearbeiten. #688 bleibt teils offen. #188/#683 betreffen den dokumentierten Einwilligungsumfang. #675–#678 einschließlich #690 als vorhandene Fachfunktionen im Pilot prüfen. Die offenen #348, #350, #523 und #524 nach belegter Barriere in Kernabläufen bewerten. #733, #736 und #740 bleiben getrennte Qualitätsfragen. Die Versions-PRs #821–#826 sind am Stichtag offen. Bei Übernahme die betroffenen Nachweise aktualisieren. [Website #21](https://github.com/Camptower/camptower.com/issues/21) bleibt externe Abstimmung vor Veröffentlichung. Änderungen in GitHub und verbindliche Preis- oder Rechtsentscheidungen stehen aus.
