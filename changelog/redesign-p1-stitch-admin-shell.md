# Admin shell visual foundation

- Reshaped the authenticated administration frame into a fixed, grouped desktop navigation rail while keeping camp links and account actions in the existing permission-aware navigation.
- At mobile widths, the existing menu continues to gather camp navigation into the header disclosure; its Escape and focus-return behavior remains in the existing script.
- Stitch references: project `10047472687122415544`, profile settings desktop and mobile renders (`/workspace/scratch/stitch-profile-desktop.png`, `/workspace/scratch/stitch-profile-mobile.png`). These provide the shared shell proportions and compact mobile navigation reference; the page interior is out of scope.
- Verification: `git diff --check` passed. Focused Chromium Playwright launch was attempted with the shared browser installation but the worker was SIGKILLed before the test began; app screenshots remain unavailable.
- Follow-up: inspect the combined shell after integration with the profile header and mobile bar work; the current change does not implement the reference's four-item bottom bar.
