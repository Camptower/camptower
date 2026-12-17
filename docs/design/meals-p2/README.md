# Meal overview visual alignment

The visual reference is Stitch project `10047472687122415544`, screen `node_5766521492612289029` (**Admin — Dienste, Essen & Kleinmenü**), rendered at 1280×1024 in `/workspace/scratch/stitch-p2-shifts.png`. It provides the three-card count summary, compact spacing, camp sidebar and quiet cobalt hierarchy. The project-level DESIGN.md copy used for this comparison is `/workspace/scratch/camptower-stitch-design.md`; its direction continues through the existing Archivo/Lato/Spline Sans Mono pairing and cool aviation palette.

The meal workflow remains its own permission-checked page at `/camps/<id>/meals/`. The new top summary carries forward only the meal-specific concepts: next-day breakfast and dinner portions plus caterer-order state. Dinner locking, breakfast and dinner booking details, menu editing, order marking, cutoff settings and the Huebers-only notification action remain in their existing sections and routes. No shift data or controls are moved into the meal page.

The app screenshots below use synthetic `E2E-Lagerzugang` data (14 breakfast portions, 16 dinner portions).

| App state | Screenshot |
| --- | --- |
| Desktop, light | ![Meal overview desktop](meal-overview-desktop.png) |
| Mobile, light | ![Meal overview mobile](meal-overview-mobile.png) |
