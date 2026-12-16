## Camp-specific consent requirements and drafts

- Add camp-scoped definition settings for target group, declarant role, required status, submission mode, and a bounded structured field schema. Defaults preserve existing self-confirmation behavior.
- Validate these settings on publication and preserve immutability for published versions through an additive migration.
- Add a requirement service and participant-facing status cards for current versions. Guardian requirements remain visibly pending until a separate verified submission flow exists; the legacy self-confirmation route cannot satisfy them.
- Add a camp editor for configuration, draft editing, and copying published versions. Copies preserve the PDF and configuration.
- Link each saved version to a read-only preview. Draft form fields can be moved up or down and the saved order is shown in that preview.
- Verify the preview and reorder flow with focused tests and synthetic desktop/mobile screenshots in light and dark mode.
- Self-service attachment submission is available for self declarations configured as `upload` or `either`. Guardian invitations and verification, participant gating, and a comprehensive administrative overview remain future work.

## Structured online answers

- Participants can complete the published structured fields for their own current self-declaration through the private or central kiosk. The version-specific form requires its explicit read confirmation.
- Text, long text, ISO date, and checkbox values are validated against the immutable published schema, size-bounded, saved as JSON on the submission revision, and displayed escaped to the authorized camp reviewers. Rejected resubmissions create a separate revision and retain prior answers.
- Guardian declarations remain pending and cannot be submitted with a participant's answers or attachments. Upload-only declarations remain unavailable through the online-answer path. External parent access is not implemented in this increment.
- Stitch references verified for this form: participant views node_2609972016635947890, node_12433599128606373920, node_3897917649478894206, and node_11514993700084923612.

## Private self-service uploads

- Participants can attach one PDF, JPEG, or PNG to their own current declaration when its mode is `upload` or `either`. The shared receipt validator checks the actual byte limit (10 MiB), media type and signature, then decodes PDFs/images within structural limits.
- Attachment bytes and the canonical media type are stored on the matching submission revision in the database; no public media URL or original filename is stored. Replacements after a return create a new revision and keep prior bytes immutable.
- Downloads require the active participant identity for the same camp and enabled consent feature, or an admin scoped to that camp. Responses use a generated version/revision filename, private no-store caching, and `nosniff`.
- This path does not accept guardian declarations. A parent upload/portal and verified representation flow are still unavailable.
- Browser verification used synthetic files and covered upload rejection, successful upload, participant/admin downloads, reasoned return, and a new revision. Screenshots: [upload form, desktop light](../docs/design/consent/uploads/upload-form-light-desktop.png), [validation error, mobile dark](../docs/design/consent/uploads/upload-error-dark-mobile.png), [admin review, desktop light](../docs/design/consent/uploads/upload-review-light-desktop.png), and [resubmission, desktop light](../docs/design/consent/uploads/upload-resubmitted-light-desktop.png).

## Guardian access ticket lifecycle (backend only)

- Add a camp/contact/definition-scoped invite record with only purpose-bound HMAC digests for a random link token and an eight-digit email code. Both credentials consume the same ticket once.
- The service accepts only explicitly verified contacts and the current published guardian declaration for that contact's camp. Minor-only declarations also require a known under-18 age at the camp start, rechecked when a ticket is consumed.
- Reissue revokes earlier unused tickets for the same contact and declaration key. Expiry, explicit revocation, a new published version, and five failed attempts prevent consumption; ticket consumption and failure updates run transactionally under row locks.
- Camp administrators can explicitly send, renew, or revoke an invitation from a verified contact's current applicable guardian declaration. The page shows the exact published version, active/expired/revoked/consumed ticket state, and visible rate-limit or delivery errors; consuming an access ticket is not represented as a completed declaration.
- Browser verification of the administrator actions used synthetic data on an isolated database and a local discard-only SMTP sink: [final revoked ticket state](../docs/design/consent/guardian-actions-admin.png).
- Invitation messages use the configured trusted public origin and the existing portal routes. Link and code are delivered from an `on_commit` callback and are not written to the persistent general-purpose email outbox. Failed delivery revokes the newly created ticket. Sending requires a usable operator-configured email service; test coverage and browser verification used only synthetic `example.test` recipients and a local discard-only SMTP sink.
- PostgreSQL guardian write queries now lock only the contact or invitation row when they also join nullable profile ownership relations; focused cases run in the PostgreSQL CI job.
- This does not implement a general Django login or automatically verify legal representation. Guardian declaration submission and its review are implemented as a separate contact-scoped flow.

## Guardian attachment privacy

- Participant kiosk pages no longer render or serve attachments submitted by guardian contacts. Participant-owned attachment downloads and camp-admin review downloads remain available.
- Regression coverage exercises both private and central kiosk download routes, the rendered participant page, and the camp-admin download.

## Guardian access revocation

- Contact revocation now changes the status and permanently invalidates all associated unused and consumed access tickets in one Camp → contact → ticket transaction. Reverification cannot restore prior portal grants.
- Camp admins can invalidate a consumed ticket's active portal session; a separately issued ticket remains a new access grant and does not change submission history.

## Consent request body boundary

- Consent kiosk, guardian submission, and camp-definition POST routes reject oversized request bodies before CSRF parses form data. Multipart posts without a declared content length receive `411`; unrelated upload routes retain their existing limits.

## Consent upload memory bounds

- Consent upload validation now returns and stores the same bounded bytes it validated, avoiding a second full-file read. Raster decoding is limited to 20 megapixels per image (previously 40); upload limits remain 10 MiB for consent, 5 MiB for receipts, and HEIC receipt handling remains unchanged.

## Consent upload transaction boundaries

- Kiosk and guardian uploads are structurally validated before camp/ticket locks. The short submission transactions recheck the active identity or ticket, camp feature, current published version, and previous revision before writing; stale-version payloads are discarded.

## Guardian kiosk status privacy

- Participant kiosk cards show the guardian submission status only. Guardian answers, review reasons, submission identifiers/timestamps, attachment types, and prefilled values are withheld, and guardian declarations never expose a participant submission form.

## Consent signature integrity

- Submitted signature strokes are immutable through ordinary model saves, alongside answers and attached files. Review status and reviewer metadata remain changeable.

## Rule configuration defaults

- Rule versions enforce the shared `all / self / required / online / no-schema` contract in both model validation and the admin form. Legacy rule POSTs that omit declaration-only fields keep the rule defaults; declarations retain their own required-checkbox behavior.

## Rule PDF structure

- Rule PDF uploads now pass the shared strict structural parser after the existing filename, MIME, byte-cap, and PDF-marker checks. This rejects files that only imitate PDF header/footer markers while preserving the original stream reset behavior.

## Shared consent payload validation

- Participant and guardian submission paths now use one side-effect-free validator for the `online`, `upload`, and `either` answer/file contract. Authentication, session and camp checks, write locks, stale-version checks, persistence, and each path's existing error presentation remain in their respective views.

## Consent attachment read reduction

- Review status changes and status-only requirement/list lookups omit stored attachment bytes from database row loads. Ordinary model saves still enforce immutability for answers, signatures, and attachments; authorized download views continue to read the bytes.

## Bounded consent review history

- The camp review queue now uses stable pages of 50 latest submissions. Previous revisions are fetched only when requested and shown 20 at a time; camp scope and status filters are preserved, and all revisions remain reachable.

## Batched guardian contact status

- The contact administration view resolves each camp's current requirements and latest submission metadata in batches, then fetches the latest invite state for exact contact/version pairs in one scoped query. Status meanings and invitation actions are shared with the single-subject requirement service.

## Cumulative camp attachment budget

- Private consent attachments now share a configurable 512 MiB default budget per camp across self and guardian submissions and every immutable revision. The check uses database-side stored byte counts while holding the camp transaction lock; SQLite acquires its write lock before metadata reads.
- Existing attachments are backfilled to their byte lengths and remain readable. The application never deletes them; camps already above the configured limit can continue to read existing files but need an operator-approved higher limit before adding more. Retention and deletion remain separate operator policies.

## Camp requirements overview

- Leadership can filter current declaration requirements for active participants and travelling family members, including missing and unresolved roles, before paging.
- Design reference: Stitch project 10047472687122415544, screen node_7295479631302113642.

## Leadership paper proof intake

- Leadership can record an actually received signed scan against the current published declaration for a participant or family member. The record uses private validated PDF/JPEG/PNG storage, the existing camp quota, immutable submission revisions, and review history. A scan is required because a record without evidence would not establish paper receipt; no legal wording or signature status is inferred. The authenticated receiving leader, receipt time, and explicit declarant role are retained separately from the scan. Guardian submissions require an already verified contact scoped to the same identity. This follows the signed-upload, current-version, private-storage, and reviewed-revision requirements in `docs/planning/188-consent.md`.
- The leadership entry point is linked from the requirements overview and follows the Stitch references `Admin — Lagerregeln & Unterlagen (Leitung)` (`node_10419971919089171800`) and `CampTower · Unterlagen & Vertretung (#683) — Desktop` (`node_7295479631302113642`) in project `10047472687122415544`. Request size is bounded before CSRF parsing; metadata lookups avoid reading stored PDF/attachment blobs.

## Neutral return notification

- After a leadership rejection commits, send one neutral notice only to the exact guardian contact recorded on that submission, if that contact remains verified and its address matches the purpose-bound keyed digest captured at submission time. The migration intentionally leaves existing rows unbound; they are not backfilled or emailed. Guardian paper intake captures the same binding only for its already verified selected contact. Self-submissions are not emailed because participant email fields have no verified-address provenance. The subject and body contain no camp, participant, declaration, document, or rejection details. Delivery is after-commit and best effort; failures do not undo the decision and logs contain no recipient or exception details. The general persistent email outbox is not used. The current contact and submission are rechecked under short row locks, which are released before SMTP; an address change in the small check-to-send interval remains possible, and delivery is not retried.

## Neutral publication notice

- Publishing a required guardian declaration version that supersedes the current published version creates one metadata-only job in the same transaction. First publications, optional/self definitions, and versions already superseded by a higher published version create no job. The job stores only camp and definition references, progress/status fields, and a lease; recipient rows store contact/submission references, the existing keyed normalized-address digest, and delivery status, never an address or message body. A unique job/digest constraint deduplicates one normalized guardian address across multiple camp identities.
- The dedicated `run_consent_publication_notice_worker` command resolves current requirements through the shared batched resolver, scans at most 200 submissions and sends at most 25 messages per bounded pass by default. It rechecks current version, camp, role, required status, audience, contact verification and digest before sending. Old submissions without a digest, changed addresses, other camps, existing valid new-version submissions, out-of-audience subjects, and non-guardian/optional versions are skipped. If the first contact selected for an address later becomes invalid, the stored deduplicated item is skipped conservatively even if another profile has that same address.
- SMTP runs outside database transactions and the existing `run_email_worker` contract remains unchanged. The dedicated command defaults to at most five jobs and 25 messages per pass; recipient eligibility is refreshed immediately before each send, and a claim token is extended before that message. Jobs use a five-minute lease. A recipient is marked `sending` before SMTP; abandoned `sending` rows become failed after lease expiry and are not retried. This chooses at-most-once delivery: a crash after the status claim but before remote acceptance can lose a notice, while it avoids duplicates from retrying a message whose acceptance was uncertain. Other SMTP failures are recorded without recipient details and are not retried automatically. Production scheduling of the dedicated command is a separate operational step and is not changed here. Messages contain no camp/person/declaration names or content, status reason, document, attachment, or link. Tests use synthetic `example.test` recipients and the local in-memory mail backend only.

## Operator-triggered guardian reminders

- Add a manual `send_consent_reminders --camp-id <id>` command. It considers at most 500 active verified guardian invitations per explicit camp, only for the current required declaration while the shared requirements service reports it missing.
- Newly issued guardian invitations store a keyed digest of the address and a delivered timestamp after the existing invitation email succeeds. Legacy invitations without these fields and contacts whose address changed are skipped.
- Durable unique attempts per camp, definition version, and subject and per verified address prevent reminders repeating after ticket renewal, duplicate profiles, or concurrent runs. Deleting a camp, definition, or profile nulls ledger references rather than blocking deletion. The message is neutral, includes no identity, document detail, access URL, or credential. Failed/interrupted attempts are intentionally not retried automatically; there is no scheduler or invented cadence.

## Explicit consent evidence deletion

- Participant deletion explicitly removes that participant's and its cascading family members' consent submissions, signature/answer payloads, private attachment bytes, guardian contacts, notice-recipient references, and profile-linked reminder digests before cascades run. This resolves existing `PROTECT` references while leaving published camp definitions and unrelated camp records intact. Historical submission evidence is deliberately removed with the subject; this does not purge accounting, unrelated security or audit records, or another participant's data.
- `delete_consent_evidence --camp-id <id> --participant-id <id>` provides a camp-scoped, read-only preview by default. `--apply` is required to remove evidence while retaining the participant. No retention period or automatic deletion is configured. The existing authorized participant rejection/deletion route uses the same service.

## Offline guardian paper evidence

- A guardian contact may have no email address when the leadership records and verifies an offline basis. Paper scans remain tied to that verified contact, while one-time access issuance still requires an email and fails closed for blank addresses. No placeholder address or fabricated recipient digest is stored.

## Publication notice worker

- The publication notice command supports a bounded loop. The Compose profile `consent-notices` enables the dedicated worker on demand. The worker retries processing after transient infrastructure errors without logging database or SMTP details. Existing manual email and account recovery workers keep their queues.

## Consent access gates

- Private and central kiosks enforce the camp's current declaration requirements once consent is enabled. Required missing, unapproved, or unresolved declarations block normal access. Consent, profile, PIN, help, legal pages, and login/logout remain available.
- Booking and other kiosk mutations recheck the requirements under the same camp lock used for publication. The existing participant status and bookings stay intact.
- Activation and publication show warnings and link to the current requirements overview. The overview reflects published versions. Design reference: Stitch project `10047472687122415544`, screen `node_17330114436683286324`. Desktop and mobile screenshots use synthetic data.

## Guardian-signed upload through the participant kiosk

- Participants can upload a signed document for an applicable guardian-role declaration in the private or central kiosk. A uniquely matching, previously verified guardian contact is required. The signed document remains pending until leadership approves it.
- The upload records the participant as uploader and the named verified contact as signer. It does not bind that contact as an email recipient. Approval rechecks the signer's authority and the current version. The attachment uses the existing private storage, size limits and revision history.
- Stitch project `10047472687122415544`, participant screens `node_2609972016635947890` and `node_3897917649478894206`. Screenshots use synthetic data.

## Required camp rules

- Current required camp rules participate in the same gate and leadership overview as required declarations. The kiosk opens after approval of the current rule. A newer published version requires a fresh approval, including for active family members.

## Camp feature checkboxes

- Camp feature checkboxes use the 20 × 20 px, 6 px radius control from Stitch screens `node_17330114436683286324` and `node_5616989819254477397`. The label remains at least 44 px high and supports keyboard focus and activation. The dark outline uses the higher-contrast token from the project-wide design system `node_7408607041820979299`.
- Updated the PWA cache version for the changed stylesheet. Added browser assertions and synthetic desktop and mobile screenshots.

## Draft publication impact preview

- The saved definition preview counts the current camp audience affected by a draft and indicates unresolved age, optional declarations and outdated drafts. It covers required rules and declarations without saving or publishing any changes. Current approval counts are derived from the shared requirements resolver. Attachment contents remain deferred.
- The [design acceptance record](../docs/design/consent/acceptance.md) lists the design system and Stitch references, observed behavior and synthetic desktop and mobile evidence.

## Integrationskorrekturen

- Billing-Migration 0103 führt den Finanz- und den Consent-Zweig ohne Schemaoperationen zusammen und erhält die bisherigen Migrationsnamen.
- Die Tests zu Veröffentlichungshinweisen verwenden einen einheitlichen Modulimport.

## Wechsel einer Sorgeberechtigten-Zuordnung

- Eine widerrufene Vertretung blockiert keine neue Einreichung derselben Fassung durch eine bestätigte andere Vertretung. Frühere Versuche und Prüfentscheidungen bleiben im Verlauf erhalten; ältere Genehmigungen werden nicht wieder aktiv.
- Lagerregeln und Unterlagen bleiben im privaten und zentralen Kiosk über die Kopfzeile erreichbar, auch wenn Buchungen wegen offener Pflichtunterlagen gesperrt sind.

- Sorgeberechtigte können die veröffentlichte PDF-Fassung im Elternportal ansehen und herunterladen, auch ohne Teilnehmerkonto. Der Zugang gilt jeweils nur für die aktuelle Fassung der Einladung.
