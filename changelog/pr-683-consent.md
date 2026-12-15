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
- This is not a parent portal: no public endpoint, mail delivery, session exchange, or general Django login is wired. The caller must supply an operator-configured short expiry. Parent access still requires integration and review.
