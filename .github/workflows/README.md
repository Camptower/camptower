# `.github/workflows`

GitHub-Actions-Workflows.

Beim Prüfen von Registry-Tags erkennen die Veröffentlichungsjobs sowohl HTTP-404
als auch die exakte Buildx-Meldung `ERROR: <angefragte Referenz>: not found`.
Authentifizierungs-, Netzwerk- und andere Fehler bleiben Abbruchgründe; bestehende
unveränderliche Tags mit abweichendem Digest werden weiterhin nicht überschrieben.

Die Docker-Test-Builds lesen vorhandene GitHub-Actions-Caches, exportieren aber
keine Cache-Layer. Bei `workflow_run` kann dem Laufzeittoken ein beschreibbarer
Cache-Scope fehlen; das darf die Containerabnahme nicht blockieren. Die
Publish-Builds behalten ihre Cache-Exporte.

## Optionales Staging nach der Main-Promotion

Der Job `deploy-staging` in [docker.yml](docker.yml) verwendet den
[Render Deploy Hook](https://render.com/docs/deploy-hooks#deploying-from-an-image-registry)
eines imagebasierten Staging-Dienstes. Dessen Image muss aus
`ghcr.io/camptower/camptower` stammen. Hinterlege die vollständige Hook-URL
ausschließlich als GitHub-Actions-Secret `RENDER_STAGING_DEPLOY_HOOK_URL`.
Ohne dieses Secret entfällt der Aufruf.

Der Job übernimmt den verifizierten App-Digest erst nach erfolgreicher
Promotion des Image-Paars. Er prüft für den auslösenden Push auf `main`
die vollständigen Jobs des auslösenden [Tests](ci.yml)-Versuchs sowie
[Security Scan](security.yml) mit Trivy und [DAST ZAP Scan](dast.yml)
mit dem vertrauenswürdigen ZAP-Job. Der separate PR-Job von ZAP bleibt
auf Main übersprungen. Alle drei Workflows müssen für dieselbe Commit-SHA
im Original-Repository erfolgreich sein. Bei reinen Dokumentationsläufen
ohne vollständige Tests entfällt das Deployment.

Bei noch laufenden Prüfungen fragt der Job den Status bis zu dreimal im
Abstand von 20 Sekunden ab. Fehlen eindeutige erfolgreiche Nachweise,
bleibt der Hook gesperrt. Nach Abschluss ausstehender Scans kann der
fehlgeschlagene Staging-Job erneut ausgeführt werden, solange der Commit
weiter auf `main` steht und der ursprüngliche Tests-Versuch aktuell ist.
Prüfe bei Änderungen an Jobnamen oder Matrizen die
[Staging-Tests](../../scripts/ci/test_deploy_staging.py).

Unmittelbar vor dem POST muss `main` noch auf den geprüften Commit zeigen.
`imgURL` enthält den URL-kodierten Image-Verweis mit SHA-256-Digest.
HTTP 200 bedeutet gestartet, 202 vorgemerkt. Ob die Revision tatsächlich
läuft, muss separat geprüft werden. Bei 409 ist der Dienst suspendiert oder
ein Deploy anderweitig blockiert. Der Job wiederholt den Aufruf nicht und
reaktiviert keinen Dienst. Bei einem Timeout zuerst den Deployment-Verlauf
prüfen, weil Render den Auftrag bereits angenommen haben könnte.

### Revisionsprüfung im privaten Startskript

Der App-Build schreibt die Revision aus demselben Build-Argument wie das
OCI-Label in die schreibgeschützte Datei `/usr/local/share/camptower-revision`.
Nach Umstellung auf ein Image mit dem neuen Prüfbefehl ausschließlich
den bisherigen Vergleich mit einer festen SHA durch diesen Block ersetzen.
`APP_REVISION` bleibt aus dem Image geerbt und darf in der Dienstkonfiguration
nicht überschrieben werden.

<!-- staging-revision-guard -->
```sh
/usr/local/bin/check-image-revision || exit 78
readonly APP_REVISION
```

Der [Prüfbefehl](../../docker/check-image-revision.sh) verlangt eine gültige
Git-SHA und identische Werte in Datei und Umgebung. Fehlt der Befehl oder
die Datei, bricht der Start ab. Entwicklungsimages mit der Standardrevision
`unknown` bleiben lokal startfähig und bestehen diese Staging-Prüfung nicht.
Die Prüfung ergänzt die Freigabe des Image-Digests in der Pipeline.
Alle bisherigen Prüfungen für Datenbank, Cloudflare und Anwendungssicherheit
bleiben erhalten. Der Start legt keine zusätzlichen Nutzer an.

## Veraltete Dev-Pointer einmalig migrieren

`dev-migration.yml` bietet einen manuellen Lauf auf `main`, um ausschließlich das
bekannte, unannotierte Legacy-Paar der beweglichen `:dev`-Tags zu ersetzen. Der
Lauf benötigt PR-Nummer und Run-ID eines erfolgreichen ersten `Tests`-Runs des
aktuellen Same-Repository-PR-Heads. Er verlangt den ersten Run-Versuch, da
unveränderliche Quelltags nach Run-ID statt Run-Versuch benannt sind. Er prüft
Workflow-ID und -Pfad, Status, Run-Event, PR-Zuordnung, beide
Quell-Run-ID-Annotationen und die tatsächlichen Plattform- und Revisionslabels
der Linux-amd64- und Linux-arm64-Images. Die erwarteten alten Digests sind auf
das zuvor geprüfte Paar begrenzt; vor der Migration müssen beide `:dev`-Tags
weiterhin genau darauf zeigen.

Normale PR-Promotionen bleiben provenance-strikt. Fehlende oder ungültige
Annotationen werden gemeldet und nicht als Run-ID `0` oder als geordnete
Version behandelt. Die manuelle Migration ist nur für dieses einzelne
Legacy-Paar vorgesehen. Sie läuft seriell zu normalen Dev-Promotionen und prüft
die alten Digests unmittelbar vor dem Schreiben erneut. GHCR bietet für zwei
Tags keinen gemeinsamen atomaren Compare-and-swap; externe Registry-Schreiber
bleiben daher eine Betriebsannahme. Bei einem Fehler während der zwei
Pointer-Schreibvorgänge versucht der Job, beide zuvor geprüften Digests
wiederherzustellen und verifiziert das Ergebnis.

Der manuelle Job ist in einem eigenen `workflow_dispatch`-Workflow isoliert,
checkt nur den vertrauenswürdigen Main-Commit aus, führt keine PR-Dateien aus
und erhält nur die für Paket-Push sowie Run-/PR-Lesezugriff benötigten
Berechtigungen. Der separate manuelle Produktions-Workflow wird nicht verwendet.

Direkte Pull-Request-Laeufe fuehren auch den Multiarchitektur-Export und den
Artefakt-Upload aus. Damit wird der komplette Build- und Testpfad vor einem
Merge mit der Workflow-Datei aus dem PR geprueft. Registry-Publikationen bleiben
an den erfolgreichen `workflow_run` gebunden.

## Playwright-Laufzeit

Bei Pull Requests teilen sich zwei isolierte Chromium-Jobs alle Tests mit
`--shard=1/2` und `--shard=2/2`. Jeder Job nutzt einen Worker und eine eigene
SQLite-Vorlage. Beide zählen zum `CI gate`. Bei Fehlern oder Abbruch enthält
der Artefaktname vor der Run-ID auch die Shard-Nummer, etwa
`playwright-report-chromium-2-<run_id>`. Firefox und WebKit prüfen auf PRs
weiterhin `@cross-browser`. Auf `main` läuft jede Engine vollständig in
einem Job mit dem von [Staging](../../scripts/ci/deploy_staging.py) erwarteten Namen.

Die Browser-Matrix verwendet das offizielle Playwright-Image mit einem
verifizierten SHA-256-Digest. Der Image-Tag muss zur Version von
`@playwright/test`, `playwright` und `playwright-core` in `package-lock.json`
passen; `scripts/check_playwright_image.py` prueft das vor der Installation
weiterer Abhaengigkeiten. Image-Tag und Digest werden gemeinsam aktualisiert.
Das Image enthaelt Node.js, Browser-Binaries und Playwright-Systemabhängigkeiten;
der Job installiert oder cached diese Laufzeitbestandteile nicht.
Der Job verwendet Ubuntu 24.04 passend zum Noble-Image, damit die von
`setup-python` bereitgestellte Python-Laufzeit dieselbe Systembibliotheksbasis
hat. Ein SSL-Importtest laeuft vor pip, damit eine ABI-Abweichung frueh
diagnostiziert wird. Im fehlgeschlagenen Ubuntu-26-Lauf war der konkrete
Bibliotheksfehler in den Logs nicht sichtbar; belegt waren aber die
Ubuntu-26-Runnerbasis und das Python-Image auf Noble.
`npm ci` und pip installieren weiterhin die durch die Projekt-Lock- bzw.
Requirement-Dateien festgelegten Anwendungstest-Abhaengigkeiten.
Der Browser-Testschritt setzt `HOME=/root`, passend zum Benutzer des offiziellen
Containers. Das von GitHub gemountete `/github/home` gehoert einem anderen
Benutzer; Firefox verweigert damit bereits den Start.

Externe Actions sind aus Supply-Chain-Sicherheitsgründen auf vollständige, lowercase
40-stellige Commit-SHAs gepinnt. Der lesbare Release-Stand steht als Kommentar neben
dem SHA; lokale `./`-Actions sind davon ausgenommen. Änderungen an Workflow-Dateien
werden durch `tests/test_workflow_action_pins.py` rekursiv geprüft.

- `ci.yml`: Fuehrt jeden relevanten Pull Request und Push nach `main` aus. Der Job `Change scope` klassifiziert deterministisch reine Dokumentations-, Changelog- oder Graphify-Aenderungen; nur dann werden Quality-, Python-, PostgreSQL- und Browser-Pruefungen sicher uebersprungen. Der Diff wird mit Status und ohne Rename-Erkennung gelesen, damit technische Loeschungen und beide Seiten technischer-to-docs-Renames Full CI erzwingen; leere oder all-zero Base-SHAs erzwingen ebenfalls Full CI. Andere gemischte oder technische Aenderungen starten alle Pruefungen. Quality (Ruff, `mypy src`), Python (Django und vollstaendige Pytest-Suite) und die fehl-fast-unabhaengige Browser-Matrix fuer Chromium, Firefox und WebKit sind getrennt diagnostizierbar. Der aggregierte Job `CI gate` ist der stabile Branch-Protection-Check und akzeptiert Skips nur nach erfolgreicher docs-only-Klassifikation. Die Browser-Matrix nutzt ein digest-gepinntes Playwright-Image; der Versionswächter vergleicht das Image mit der Lockdatei. Playwright-Browser und OS-Abhaengigkeiten werden nicht pro Lauf installiert oder gecacht. Node-Abhaengigkeiten werden mit `npm ci` installiert; Playwright-Reports und Testresultate werden nur bei Fehlern oder Abbruch und sieben Tage lang pro Browser und Run-ID archiviert. Veraltete PR-Laeufe werden abgebrochen.
- `docker.yml`: Baut und prueft alle PRs direkt unter `pull_request` ohne Schreibrechte oder Publikation, auch wenn die neue `workflow_run`-Definition noch nicht auf `main` liegt. Im lesenden `docker-test`-Job prueft eine OCI-SBOM-Probe (`--sbom=true`, `scripts/sbom.py verify-oci`) Struktur, Produktionsabhaengigkeiten und Abwesenheit von Dev-Paketen fuer `linux/amd64` und laedt das Ergebnis als Artefakt hoch. Same-Repository-PRs und `main` starten nach erfolgreichen `Tests`-Laeufen zusaetzlich als `workflow_run`; der lesende Testjob baut exakt dessen Head-SHA mit dem deterministischen Commit-Zeitstempel als OCI-Builddatum. Bei Same-Repository-PRs uebergibt er die getesteten Images als kurzlebiges Artefakt; nur der getrennte Publish-Job mit `packages: write` laedt, validiert und publiziert sie, ohne PR-Code auszufuehren. Der bewegliche Dev-Tag wird nach der vertrauenswuerdigen Test-Workflow-Run-ID geordnet und ignoriert damit vom PR kontrollierte OCI-Zeitstempel. Fuer `main` aktiviert `docker-publish` `sbom: true` fuer beide Multi-Architektur-Images (`linux/amd64`, `linux/arm64`) auf temporaeren Build-Tags, prueft die veroeffentlichten SPDX-2.3-OCI-Attestierungen ueber `scripts/sbom.py verify-registry` und archiviert `container-sboms-<sha>` (90 Tage), **bevor** unveraenderliche Revisionstags (`<sha>`, `staging-<sha>`) erzeugt und `:latest` promotet werden. Die `:latest`-Promotion ist auf die exakt verifizierten Build-Digests gepinnt, bricht bei Tag-Drift vor jedem Schreibvorgang ab und prueft den aktuellen Branch-Head vor beweglichen Tags. App- und Update-Agent-BuildKit-Caches bleiben ueber getrennte Scopes isoliert.
- `release.yml`: Promotet ein geprueftes `:latest`-Image-Paar manuell auf `:prod-<sha>` und `:prod` nach `environment: production`. Vor der Promotion prueft der `sbom-gate`-Schritt uebereinstimmende Revisionen sowie die Multi-Architektur-SBOM-Attestierungen beider Images ueber `scripts/sbom.py verify-registry` und archiviert `production-sboms-<sha>` (90 Tage) noch vor den Produktions-Tags. Die Promotion uebernimmt die exakt verifizierten Digests ueber Step-Outputs (`VERIFIED_APP_DIGEST`, `VERIFIED_UPDATER_DIGEST`) und bricht bei einem `:latest`-Tag-Drift vor jedem `prod-*`- oder `:prod`-Schreibvorgang ab.
- `security.yml`: Fuehrt Trivy im Repository-Modus bei Push nach `main`, jedem Pull Request (ohne `paths-ignore`, sodass auch Secrets in Dokumentations-/Markdown-Aenderungen geprueft werden und der Job als Required Status Check faehig ist) und woechentlich aus; `CRITICAL,HIGH`, `exit-code: 1`, `ignore-unfixed: true`. Ausnahmen-Governance siehe [`docs/release-security.md`](../../docs/release-security.md).
- `dast.yml`: Trennt den unprivilegierten Pull-Request-Scan (`zap_scan_pr`) vom vertrauenswürdigen Push-/Schedule-Scan (`zap_scan_trusted`); beide Jobs laufen mit `contents: read` und `allow_issue_writing: false` (report-only; kein Job erstellt Issues). Beide Jobs bauen die Anwendung, starten sie über `scripts/dast-lifecycle.sh`, pollen `/healthz/` mit einer 60-Sekunden-Grenze und räumen den Container mit `always()` auf. ZAP-Funde bleiben report-only; Start-, Healthcheck-, Timeout- und Cleanup-Fehler schlagen als Infrastrukturfehler fehl.
- `pr-title.yml`: Prüft den aktuellen Titel per `pull_request` (nicht `pull_request_target`) mit `pull-requests: read`. Bei möglichen Daybreak-PRs wartet ein eigener Job bis zu 24 Mal je fünf Sekunden auf eine Titeländerung. Der Pflichtjob `Validate PR title` liest den Titel im selben Lauf erneut über die API, auch wenn der Wartejob entfällt oder scheitert. Ein ungültiger Titel bleibt ein Fehler.
- `daybreak-title.yml`: Startet bei `workflow_run` (`PR Title Check`, `in_progress`) aus dem Standardbranch, auch für neu eröffnete Drafts. Der einzige Job liest die erstellende GitHub-App über die Issue-API (`issues: read`) und sendet ausschließlich das Titelfeld an die PR-API (`pull-requests: write`). Beide Workflows verzichten auf Checkout und PR-Code.
- `changelog-check.yml`: Prueft bei Aenderungen unter `src/`, ob ein Changelog-Eintrag vorhanden ist.

Für [#807](https://github.com/Camptower/camptower/issues/807) müssen wie bei #803–805 der ChatGPT Codex Connector, ein eindeutiger offener PR im selben Repository, der Head-SHA und die Patch-ID in `codex-security/arp_<32 Hexzeichen>` und `<!-- codex-security-patch:arp_… -->` zusammenpassen. Nur dann erhält ein unveränderter Titel mit `[Codex Security] ` und Betreff einmalig `fix(security): `. Die App wird auch für andere Codex-PRs genutzt. Der Korrekturjob darf den Schreibaufruf nur in den ersten 90 Sekunden ab `workflow_run.run_started_at` starten. Das lässt 15 Sekunden für den API-Aufruf und weitere 15 Sekunden für das erneute Lesen. Fehlen Merkmale oder ist der Job zu spät, bleibt der Titel unverändert. In diesem Fall den Titel manuell anpassen oder die Prüfung erneut starten.

Dependabot wird ueber `.github/dependabot.yml` konfiguriert und aktualisiert pip-, npm- und GitHub-Actions-Abhaengigkeiten.
