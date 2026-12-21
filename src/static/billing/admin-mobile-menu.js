// Choose the mobile layout before the first paint. With JavaScript off,
// the native sidebar stays open and all navigation remains available.
if (window.matchMedia("(max-width: 900px)").matches) {
  document.documentElement.dataset.adminMobileMenu = "combined";
}

document.addEventListener("DOMContentLoaded", () => {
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

  const navUser = sidebarItems?.dataset.campNavUser;
  if (navUser) {
    const keyFor = (group) => `camptower:camp-navigation:${navUser}:${group.dataset.campNavGroup}`;
    const savedStates = new WeakMap();
    for (const group of sidebarItems.querySelectorAll("[data-camp-nav-group]")) {
      try {
        const saved = localStorage.getItem(keyFor(group));
        if (saved !== null) group.open = saved === "open";
      } catch (_) {
        // Navigation remains available when local storage is disabled.
      }
      savedStates.set(group, group.open);
      group.addEventListener("toggle", () => {
        if (savedStates.get(group) === group.open) return;
        savedStates.set(group, group.open);
        try {
          localStorage.setItem(keyFor(group), group.open ? "open" : "closed");
        } catch (_) {
          // The current page still reflects the user's selection.
        }
      });
    }
  }

  const desktopSidebar = window.matchMedia("(min-width: 1101px)");
  const desktopHeader = window.matchMedia("(min-width: 901px)");
  const mobileMenu = () => !desktopHeader.matches;
  let focusReturn = menuToggle;

  menuToggle.addEventListener("click", () => { focusReturn = menuToggle; });
  bottomMenu?.addEventListener("click", () => {
    focusReturn = bottomMenu;
    globalNavigation.open = !globalNavigation.open;
    if (globalNavigation.open) headerItems.querySelector("a")?.focus();
  });
  globalNavigation.addEventListener("toggle", () => {
    bottomMenu?.setAttribute("aria-expanded", String(globalNavigation.open && mobileMenu()));
    if (globalNavigation.open) profileMenu.open = false;
  });
  profileMenu.addEventListener("toggle", () => {
    if (profileMenu.open) globalNavigation.open = false;
  });

  const syncNavigation = () => {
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
    }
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
  document.addEventListener("pointerdown", (event) => {
    if (globalNavigation.open && !globalNavigation.contains(event.target) && !bottomMenu?.contains(event.target)) {
      globalNavigation.open = false;
    }
    if (profileMenu.open && !profileMenu.contains(event.target)) profileMenu.open = false;
  });
  const personNav = sidebarItems?.querySelector("[data-person-navigation]");
  if (personNav) {
    const links = [...personNav.querySelectorAll("a")];
    const highlight = () => {
      const current = links.find(link => link.hash === location.hash) || links[0];
      for (const link of links) link.removeAttribute("aria-current");
      current.setAttribute("aria-current", "location");
    };
    highlight();
    window.addEventListener("hashchange", highlight);
    personNav.addEventListener("click", event => {
      const link = event.target.closest("a");
      if (!link || !mobileMenu()) return;
      globalNavigation.open = false;
      const target = document.getElementById(link.hash.slice(1));
      if (target) {
        target.tabIndex = -1;
        target.focus({ preventScroll: true });
      }
    });
  }
  syncNavigation();
  desktopSidebar.addEventListener("change", syncNavigation);
  desktopHeader.addEventListener("change", syncNavigation);

});
