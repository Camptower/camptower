# Short Kiosk states

The short viewport-specific Stitch file was not present in `/workspace/scratch`; a read-only check of Stitch project `10047472687122415544` listed 196 nodes and found no short-viewport maintenance screen. The nearest maintenance reference is **Kiosk — Funktion deaktiviert (Hinweis)** (`node_17051829235404915629`, 390×884) and its dark screen (`node_16192281910667765936`). It provides the same restrained card, clear heading, and Kiosk framing. Its return-to-Kiosk action is intentionally not copied: the maintenance state remains a public notice, and only leadership manually releases the kiosk.

The existing PDF design references are **Popup — PDF-Vorschau** (`node_2394405213725881337`) and its dark screen (`node_4915787434970913159`), both 1280×1024. There is no short viewport variant in the current project. The real app keeps the same closeable dialog, actual same-origin PDF viewer, and direct-open fallback; the modal now stays inside the usable viewport and reserves the device safe areas in short portrait and landscape layouts.

The screens below are direct captures from the local app using synthetic data. Safe-area insets were simulated in the browser because headless Chromium reports zero physical device insets. The maintenance message is a synthetic long notice. Maintenance screenshots are full-page captures taken at the listed viewport sizes so the whole scrollable message and footer are visible. The PDF preview uses the synthetic participant `Ada Lovelace`; its direct-open fallback remains visible when embedded preview is unavailable.

| App state | Screenshot |
| --- | --- |
| Maintenance · desktop (1280×900) | ![Long public maintenance notice on desktop](maintenance-1280x900.png) |
| Maintenance · short portrait viewport (390×560) | ![Long public maintenance notice on a short portrait viewport](maintenance-390x560.png) |
| Maintenance · short landscape viewport (844×390) | ![Long public maintenance notice on a short landscape viewport](maintenance-844x390.png) |
| PDF fallback · desktop (1280×900) | ![PDF dialog and direct-open fallback on desktop](pdf-1280x900.png) |
| PDF fallback · short portrait (390×560) | ![PDF dialog and direct-open fallback on a short portrait viewport](pdf-390x560.png) |
| PDF fallback · short landscape (844×390) | ![PDF dialog and direct-open fallback on a short landscape viewport](pdf-844x390.png) |
