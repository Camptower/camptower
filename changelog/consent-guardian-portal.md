## Guardian portal access

- Add one-use link and email-code redemption into a short-lived, session-only grant scoped to one verified contact, camp identity, and published guardian definition.
- Keep link GET non-consuming; move the opaque token into a server-side pending session and redirect to a token-free confirmation URL. Fail closed if sessions are configured as signed cookies.
- Keep credential forms CSRF-protected. Their `strict-origin` referrer policy preserves same-origin browser POST checks while excluding the URL path; the final portal uses `no-referrer`.
- Successful POST rotates the session and redirects to a token-free URL.
- The portal rechecks ticket, contact, feature, and current definition on every request and only displays the authorized version.
- Add a nullable, protected `ConsentSubmission.guardian_contact` reference so existing participant submissions keep their original meaning and parent submissions retain their reviewed provenance. Submission profile, definition, revision, answers, attachment, submitter, and timestamp remain fixed after creation; the `PROTECT` relation prevents deleting a contact while its review history references it.
- The portal now accepts validated online answers or the shared private PDF/JPEG/PNG upload path for that exact current guardian definition. New submissions use the next revision, remain `submitted` for leadership review, and do not approve themselves. Rejected revisions stay in history.
- Requirement status recognizes only a submission tied to an explicitly verified guardian contact for the same profile and definition; historical self submissions cannot satisfy a guardian requirement. Camp review displays the guardian contact that submitted each revision.
- The portal's CSRF-protected submission form uses `strict-origin`; it sends the origin required by browser CSRF checks without including the token-free path in referrers.
- Synthetic browser captures: `docs/design/consent/guardian-portal-confirm-desktop.png`, `guardian-portal-code-desktop.png`, `guardian-portal-code-mobile.png`, and `guardian-portal-code-mobile-dark.png`.
- Browser verification used synthetic tickets and an isolated SQLite database for online submission, validated document upload, rejection, resubmission, review, and mobile layout. Captures: `docs/design/consent/guardian-submission-form-desktop.png`, `guardian-submission-form-mobile.png`, `guardian-submission-invalid-upload-mobile.png`, `guardian-submission-review-desktop.png`, and `guardian-submission-history-desktop.png`.
