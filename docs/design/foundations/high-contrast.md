# High contrast

The shared administration and kiosk controls use the existing Stitch light and dark themes. “Hoher Kontrast” strengthens text, outlines and focus while keeping the existing cobalt accent. On the login card, open “Darstellung”. In the administration menu, open “Einstellungen”.

Without a saved choice, the page follows `prefers-contrast: more`, including changes while the page is open. A successful switch action stores `high` or `normal` in `fliegerlager-contrast`, independently of `fliegerlager-theme`. If storage fails, the switch keeps its last confirmed state and announces the error. In `forced-colors: active`, the browser's system colors take precedence.

| Token | Light high contrast | Dark high contrast |
| --- | --- | --- |
| Background / surface | `#FFFFFF` | `#000000` / `#080808` |
| Text / secondary text | `#000000` / `#262626` | `#FFFFFF` / `#F0F0F0` |
| Outline / strong outline | `#595959` / `#000000` | `#A6A6A6` / `#FFFFFF` |
| Accent | `#004480` | `#B9D8FF` |
| Focus | `#000000` | `#FFFFFF` |

The [browser checks](../../../tests/e2e/contrast_mode.spec.js) compare rendered switch labels and “An” / “Aus” text to the button fill (at least 4.5:1). They also check the thumb against its track, the button border against its fill, the appearance icon and the kiosk input focus ring against their surfaces (at least 3:1). These checks cover the sampled controls and palettes.

## Motion and progress

With `prefers-reduced-motion: reduce`, CSS transitions and animations stop, including switch thumbs. The kiosk guide keeps written instructions visible and hides animated examples. The [registration wizard](../../../tests/e2e/accessibility_navigation_focus.spec.js) underlines the current step and marks completed steps with a check. Keyboard focus, `aria-current="step"` and the live step announcement remain available without movement.

## Original synthetic captures of the light and dark palettes

![Desktop administration in high contrast light mode](high-contrast/desktop-light.png)

![Mobile administration in high contrast dark mode](high-contrast/mobile-dark.png)
