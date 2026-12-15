## Guardian portal access

- Add one-use link and email-code redemption into a short-lived, session-only grant scoped to one verified contact, camp identity, and published guardian definition.
- Keep link GET non-consuming; move the opaque token into a server-side pending session and redirect to a token-free confirmation URL. Fail closed if sessions are configured as signed cookies.
- Keep credential forms CSRF-protected. Their `strict-origin` referrer policy preserves same-origin browser POST checks while excluding the URL path; the final portal uses `no-referrer`.
- Successful POST rotates the session and redirects to a token-free URL.
- The portal rechecks ticket, contact, feature, and current definition on every request and only displays the authorized version.
- Synthetic browser captures: `docs/design/consent/guardian-portal-confirm-desktop.png`, `guardian-portal-code-desktop.png`, `guardian-portal-code-mobile.png`, and `guardian-portal-code-mobile-dark.png`.
- Browser verification used synthetic tickets and an isolated SQLite database; delivery and guardian submissions are not included.
