# High contrast

The existing Stitch palette provides light and dark themes but no separate high contrast screen. This mode keeps that design language and adds a persistent contrast preference layered independently over either theme. It uses the existing LSF cobalt (`#004480` light, `#B9D8FF` dark) and strengthens neutral text and outlines; it does not replace the operating system's forced-colors palette.

| Token | Light high contrast | Dark high contrast |
| --- | --- | --- |
| Background / surface | `#FFFFFF` | `#000000` / `#080808` |
| Text / secondary text | `#000000` / `#262626` | `#FFFFFF` / `#F0F0F0` |
| Outline / strong outline | `#595959` / `#000000` | `#A6A6A6` / `#FFFFFF` |
| Accent | `#004480` | `#B9D8FF` |
| Focus | `#000000` | `#FFFFFF` |

The text and outline choices exceed WCAG 2.2 AA contrast for normal text and component boundaries against their corresponding surfaces. Semantic colors remain separate and are strengthened with dark text or light containers as appropriate. Browser `forced-colors: active` remains controlled by the user agent, including system focus colors.

The persistent “Hoher Kontrast” switch stores `high` separately from `fliegerlager-theme`, so changing contrast does not change light or dark mode. The palette applies to the shared admin and kiosk token system.

## Synthetic application captures

![Desktop administration in high contrast light mode](high-contrast/desktop-light.png)

![Mobile administration in high contrast dark mode](high-contrast/mobile-dark.png)
