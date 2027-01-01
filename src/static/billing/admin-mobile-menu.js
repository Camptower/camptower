// Choose the mobile layout before the first paint. With JavaScript off,
// the native sidebar stays open and all navigation remains available.
const desktopSidebar = window.matchMedia("(min-width: 1101px)");
if (!desktopSidebar.matches) {
  document.documentElement.dataset.adminMobileMenu = "combined";
}

document.addEventListener("DOMContentLoaded", () => {
  const actions = document.querySelector(".participant-more-actions");
  actions?.addEventListener("toggle", () => {
    if (actions.open) actions.querySelector(".participant-more-actions__menu").scrollIntoView({ block: "nearest" });
  });

  const campNavigation = document.getElementById("admin-sidebar");
  const globalNavigation = document.querySelector(".admin-global-menu[data-admin-mobile-trigger]");
  const menuToggle = globalNavigation?.querySelector(":scope > summary");
  const sidebarItems = campNavigation?.querySelector(".camp-task-nav__groups");
  const headerItems = document.getElementById("admin-header-menu");
  const bottomMenu = document.querySelector("[data-admin-bottom-more]");
  const campContext = document.querySelector(".admin-shell > .camp-context-nav");
  const campContextContainer = campContext?.parentElement;
  const headerContext = document.querySelector("[data-admin-header-context]");
  const profileMenu = document.querySelector(".admin-profile-menu");
  if (!globalNavigation || !headerItems || !menuToggle || !profileMenu) {
    delete document.documentElement.dataset.adminMobileMenu;
    return;
  }

  const navUser = sidebarItems && globalNavigation.dataset.campNavUser;
  const initializedNavGroups = new WeakSet();
  const initializeNavGroups = () => {
    if (!navUser || !sidebarItems) return;
    for (const group of sidebarItems.querySelectorAll("[data-camp-nav-group]")) {
      if (initializedNavGroups.has(group)) continue;
      const keyFor = `camptower:camp-navigation:${navUser}:${group.dataset.campNavGroup}`;
      try {
        const saved = localStorage.getItem(keyFor);
        if (saved !== null) group.open = saved === "open";
      } catch (_) {
        // Navigation remains available when local storage is disabled.
      }
      let savedState = group.open;
      group.addEventListener("toggle", () => {
        if (savedState === group.open) return;
        savedState = group.open;
        try {
          localStorage.setItem(keyFor, group.open ? "open" : "closed");
        } catch (_) {
          // The current page still reflects the user's selection.
        }
      });
      initializedNavGroups.add(group);
    }
  };
  if (navUser) {
    initializeNavGroups();
    document.addEventListener("camptower:camp-nav-updated", initializeNavGroups);
  }

  const mobileMenu = () => !desktopSidebar.matches;
  // Desktop and the combined menu scroll independently. Keep the last visible
  // position in memory and only write it to this tab's storage on navigation.
  const trackScroll = (panel, isVisible) => {
    if (!navUser) return () => {};
    const scope = sidebarItems.dataset.navCamp || "global";
    const key = `camptower:nav-scroll:${navUser}:${scope}:${panel.id}`;
    let position = 0;
    try {
      position = Number(sessionStorage.getItem(key)) || 0;
    } catch (_) {
      // The menu still remembers its position until the page changes.
    }
    const remember = () => {
      if (isVisible()) position = panel.scrollTop;
    };
    panel.addEventListener("scroll", remember);
    window.addEventListener("pagehide", () => {
      remember();
      try {
        if (position > 0) sessionStorage.setItem(key, String(position));
        else sessionStorage.removeItem(key);
      } catch (_) {
        // Storage is optional.
      }
    });
    return () => {
      if (!isVisible()) return;
      const requested = position;
      panel.scrollTop = requested;
      const applied = panel.scrollTop;
      // WebKit can clamp the scroll offset before open groups and fonts settle.
      // Retry only if the user hasn't moved the panel in the meantime.
      if (applied < requested) {
        requestAnimationFrame(() => {
          document.fonts.ready.then(() => {
            if (isVisible() && panel.scrollTop === applied) panel.scrollTop = requested;
          });
        });
      }
    };
  };
  const restoreSidebar = trackScroll(campNavigation, () => desktopSidebar.matches);
  const restoreMenu = trackScroll(headerItems, () => mobileMenu() && globalNavigation.open);
  let focusReturn = menuToggle;

  menuToggle.addEventListener("click", () => { focusReturn = menuToggle; });
  bottomMenu?.addEventListener("click", () => {
    focusReturn = bottomMenu;
    globalNavigation.open = !globalNavigation.open;
    if (globalNavigation.open) {
      restoreMenu();
      const target = headerItems.scrollTop ? headerItems : headerItems.querySelector("a");
      target?.focus({ preventScroll: true });
    }
  });
  globalNavigation.addEventListener("toggle", () => {
    bottomMenu?.setAttribute("aria-expanded", String(globalNavigation.open && mobileMenu()));
    if (globalNavigation.open) {
      profileMenu.open = false;
      restoreMenu();
    }
  });
  profileMenu.addEventListener("toggle", () => {
    if (profileMenu.open) globalNavigation.open = false;
  });

  const syncNavigation = () => {
    const focused = document.activeElement;
    const inTasks = sidebarItems?.contains(focused);
    const inHeader = headerItems.contains(focused) || bottomMenu === focused;
    const inProfile = profileMenu.contains(focused);
    if (campNavigation) campNavigation.open = !mobileMenu();
    if (campContext && headerContext && campContextContainer) {
      if (desktopSidebar.matches) headerContext.append(campContext);
      else if (campContext.parentElement !== campContextContainer) campContextContainer.prepend(campContext);
    }
    globalNavigation.open = false;
    profileMenu.open = false;
    if (sidebarItems) {
      if (mobileMenu()) headerItems.prepend(sidebarItems);
      else if (sidebarItems.parentElement !== campNavigation) {
        campNavigation.querySelector(":scope > summary")?.after(sidebarItems);
      }
    }
    if (mobileMenu()) {
      document.documentElement.dataset.adminMobileMenu = "combined";
      menuToggle.setAttribute("aria-controls", "admin-header-menu");
      // Firefox otherwise puts the scrolling panel before its links in the tab order.
      headerItems.setAttribute("tabindex", "-1");
    } else {
      delete document.documentElement.dataset.adminMobileMenu;
      menuToggle.removeAttribute("aria-controls");
      headerItems.removeAttribute("tabindex");
      restoreSidebar();
    }
    // Moving the same links between containers preserves group choices, but drops focus.
    if (campContext?.contains(focused) || (inTasks && !mobileMenu())) focused.focus();
    else if (inTasks || inHeader) menuToggle.focus();
    else if (inProfile) profileMenu.querySelector("summary").focus();
  };
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.defaultPrevented) return;
    if (profileMenu.open && profileMenu.contains(event.target)) {
      profileMenu.open = false;
      profileMenu.querySelector("summary").focus();
      event.preventDefault();
    } else if (globalNavigation.open && globalNavigation.contains(event.target)) {
      globalNavigation.open = false;
      focusReturn.focus();
      event.preventDefault();
    }
  });
  const closeOutside = (event) => {
    // A modal opened from the sidebar returns focus to its visible trigger.
    if (event.target.closest("dialog[open]")) return;
    if (globalNavigation.open && !globalNavigation.contains(event.target) && !bottomMenu?.contains(event.target)) {
      globalNavigation.open = false;
    }
    if (profileMenu.open && !profileMenu.contains(event.target)) profileMenu.open = false;
  };
  document.addEventListener("pointerdown", closeOutside);
  document.addEventListener("focusin", closeOutside);
  syncNavigation();
  desktopSidebar.addEventListener("change", syncNavigation);
});
