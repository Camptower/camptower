## Bounded public passkey challenges

- Reserve persistent per-client and global issuance budgets before writing an authentication challenge to a session.
- Expire anonymous passkey challenge sessions after five minutes without shortening authenticated sessions.
- Cover cookie-less repetition, rotating clients, and both session-expiry paths with focused regression assertions.
- Restore the previous session expiry after successful password fallback or passkey login, including repeated challenges.
