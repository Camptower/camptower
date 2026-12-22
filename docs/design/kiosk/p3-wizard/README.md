# Kiosk self-registration wizard

The visual source is the existing **Minimalist Fliegerlager Design System** Stitch project `10047472687122415544`:

- `node_12925142815783956664` — **Kiosk — Selbstregistrierung**, mobile light screen (`screens/kiosk-register/KioskRegistrierung.html`).
- `node_9187697359748313423` — **Kiosk — Selbstregistrierung (Dark Mode)** (`screens/kiosk-register-dark/KioskRegistrierungDark.html`).
- `DESIGN.md` — cobalt primary action, cool neutral surfaces, clear hierarchy, and dark aviation-slate surfaces.

The reference is a single registration form. The live enrollment flow has four steps and includes identity/contact details, arrival and departure dates, price/status eligibility, and kiosk PIN confirmation. Those existing fields and review boundaries remain intact. The Stitch screen's restrained typography, pale surface, bordered form card, cobalt actions, paired fields, and dark mode carry across the steps; the progress indicator and per-step navigation remain because they support the existing longer flow. Camp access is still required for the private kiosk, and enrollment still waits for leadership approval.

The screenshots below were captured from the running app at 1440×1024 and 390×844. Their only participant values are synthetic (`Clara Schulz`, `clara.schulz@example.test`); the access PIN comes from the existing synthetic E2E fixture.

| App state | Screenshot |
| --- | --- |
| Desktop, light | ![Kiosk registration wizard on desktop](kiosk-wizard-desktop.png) |
| Mobile, light | ![Kiosk registration wizard on mobile](kiosk-wizard-mobile.png) |
| Mobile, dark | ![Kiosk registration wizard on mobile in dark mode](kiosk-wizard-mobile-dark.png) |

The `stitch-mobile-*.png` and `stitch-source-*.html` files are local reference captures from the two Stitch nodes for comparison; they are not served by the application.
