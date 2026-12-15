## Camp-specific consent requirements and drafts

- Add camp-scoped definition settings for target group, declarant role, required status, submission mode, and a bounded structured field schema. Defaults preserve existing self-confirmation behavior.
- Validate these settings on publication and preserve immutability for published versions through an additive migration.
- Add a requirement service and participant-facing status cards for current versions. Guardian requirements remain visibly pending until a separate verified submission flow exists; the legacy self-confirmation route cannot satisfy them.
- Add a camp editor for configuration, draft editing, and copying published versions. Copies preserve the PDF and configuration.
- Link each saved version to a read-only preview. Draft form fields can be moved up or down and the saved order is shown in that preview.
- Verify the preview and reorder flow with focused tests and synthetic desktop/mobile screenshots in light and dark mode.
- Upload workflows, guardian invitations and verification, participant gating, and comprehensive administrative review remain future work.

## Structured online answers

- Participants can complete the published structured fields for their own current self-declaration through the private or central kiosk. The version-specific form requires its explicit read confirmation.
- Text, long text, ISO date, and checkbox values are validated against the immutable published schema, size-bounded, saved as JSON on the submission revision, and displayed escaped to the authorized camp reviewers. Rejected resubmissions create a separate revision and retain prior answers.
- Guardian declarations remain pending and cannot be submitted with a participant's answers. Upload-only declarations remain unavailable through the online form. Personal document uploads and external parent access are not implemented in this increment.
- Stitch references verified for this form: participant views node_2609972016635947890, node_12433599128606373920, node_3897917649478894206, and node_11514993700084923612.
