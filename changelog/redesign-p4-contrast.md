# Persistent high contrast preference

- Added an explicit, persistent “Hoher Kontrast” switch independent from the stored light/dark theme, with a stronger light and dark token set for the shared admin and kiosk UI.
- Preserved `forced-colors: active`; the browser continues to supply system colors and the existing system-colored focus outline.
- Stitch basis: the existing Minimalist Fliegerlager light/dark palette and LSF cobalt; no separate high-contrast Stitch screen exists. See `docs/design/foundations/high-contrast.md` for the translated accessible tokens.
- Verification: focused Chromium checks passed for preference persistence, independent light/dark selection, and forced-colors focus. Synthetic desktop and mobile captures are in `docs/design/foundations/high-contrast/`. `git diff --check` passed.
- Updated static theme script cache-busting and PWA cache version to deliver the new preference code.
