# Profil-Ausklappmenü im Verwaltungskopf

Die bisherigen Stitch-Profilreferenzen zeigten die Zielseite. Für den geöffneten Zustand wurden im bestehenden Projekt zwei passende Varianten aus dem Verwaltungskopf ergänzt. Sie zeigen einen Rahmen um die gesamte Menüfläche, flache Zeilen mit jeweils einem Symbol und eine rechts verankerte Überlagerung. Die HTML-Exporte wurden abgerufen und gerendert.

Die App setzte für Abmelden gleichzeitig ein Inline-SVG und das gemeinsame Symbol aus `data-nav-icon="exit"` ein. Außerdem erbten die Einträge die Rahmen der einzelnen Sekundärbuttons. Die Korrektur verwendet je Zeile genau ein Symbol, einen zusammenhängenden Menürand und einen sichtbaren Fokus. Einstellungen und Profil bleiben getrennte Ausklappmenüs. Profileinstellungen, Passkeys und Abmelden behalten ihre vorhandenen Abläufe.

| Stitch-ID | HTML-Export | SHA-256 |
| --- | --- | --- |
| `node_5754137107950886506` | `screens/admin-header-profile-menu-mob/AdminKopfProfilMenueMobil.html` | `17bfef1d29a79a5265698ffdeecdb6814987c60bda6dda3f5c8d55933e584dbb` |
| `node_10252896011417066024` | `screens/admin-header-profile-menu/AdminKopfProfilMenueDesktop.html` | `a5a1d6d824c11b406549dedc8569d98a65d0ced4128bca35cd46c9c0704d2af9` |

| Ansicht | Stitch | App |
| --- | --- | --- |
| Desktop | [Geöffnetes Profilmenü](admin-profile-menu-1812/desktop-stitch.png) | [Verwaltung bei 1280 px](admin-profile-menu-1812/desktop-after.png) |
| Mobil | [Geöffnetes Profilmenü](admin-profile-menu-1812/mobile-stitch.png) | [Verwaltung bei 390 px](admin-profile-menu-1812/mobile-after.png), [bei 320 px](admin-profile-menu-1812/narrow-after.png) |

Browserprüfung über die Verwaltung mit einem synthetischen Admin-Konto und aktiviertem Passkey-Einstieg. Alle drei Einträge blieben ohne Überlauf sichtbar, die Trefferflächen maßen mindestens 44 × 44 CSS-px und die Abmeldung hatte genau ein Symbol. Profil und Einstellungen öffneten über dem Inhalt, ohne die Kopfhöhe zu ändern. Escape schloss das jeweilige Menü und stellte den Fokus wieder her. Zusätzlich bestanden beide gezielten Chromium-E2E-Tests für die getrennten Ausklappmenüs und den bestehenden Profileinstellungsdialog. Die drei Scope-Tests für den aktualisierten Service-Worker-Cache bestanden.
