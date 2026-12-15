## Camp-specific consent requirements and drafts

- Add camp-scoped definition settings for target group, declarant role, required status, submission mode, and a bounded structured field schema. Defaults preserve existing self-confirmation behavior.
- Validate these settings on publication and preserve immutability for published versions through an additive migration.
- Add a requirement service and participant-facing status cards for current versions. Guardian requirements remain visibly pending until a separate verified submission flow exists; the legacy self-confirmation route cannot satisfy them.
- Add a camp editor for configuration, draft editing, and copying published versions. Copies preserve the PDF and configuration.
- Link each saved version to a read-only preview. Draft form fields can be moved up or down and the saved order is shown in that preview.
- Verify the preview and reorder flow with focused tests and synthetic desktop/mobile screenshots in light and dark mode.
- Upload workflows, guardian invitations and verification, participant gating, and comprehensive administrative review remain future work.
