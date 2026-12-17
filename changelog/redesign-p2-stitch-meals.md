# Meal overview visual alignment

- Added a compact three-card summary for next-day breakfast portions, dinner portions and caterer-order state above the existing meal controls.
- Reframed the heading and reminder context to match the Stitch hierarchy while retaining separate dinner and breakfast management, date controls, order actions, settings and Huebers-specific notification access.
- Reference: Stitch project `10047472687122415544`, node `5766521492612289029`; comparison and synthetic app screenshots are in `docs/design/meals-p2/README.md`.
- Verification: `tests/test_meal_overview.py` passed (20 tests). Direct Chromium checks on port 3592 verified 14 breakfast and 16 dinner counts, visible existing controls and no mobile horizontal overflow. PWA cache regression updated for the shared admin stylesheet.
