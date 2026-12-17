document.addEventListener("DOMContentLoaded", () => {
  const campNavigation = document.getElementById("admin-sidebar");
  const globalNavigation = document.querySelector(".admin-global-menu[data-admin-mobile-trigger]");
  const menuToggle = globalNavigation?.querySelector(":scope > summary");
  const sidebarItems = campNavigation?.querySelector(".camp-task-nav__groups");
  const headerItems = document.getElementById("admin-header-menu");
  const bottomMenu = document.querySelector("[data-admin-bottom-more]");
  if (!globalNavigation || !headerItems || !menuToggle) return;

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
  });

  const syncNavigation = () => {
    if (campNavigation) campNavigation.open = desktopSidebar.matches;
    if (globalNavigation) globalNavigation.open = desktopHeader.matches;
    if (mobileMenu()) {
      document.documentElement.dataset.adminMobileMenu = "combined";
      if (sidebarItems) headerItems.prepend(sidebarItems);
      menuToggle.setAttribute("aria-controls", "admin-header-menu");
      // Firefox otherwise puts the scrolling panel before its links in the tab order.
      headerItems.setAttribute("tabindex", "-1");
    } else {
      if (sidebarItems && sidebarItems.parentElement !== campNavigation) campNavigation.append(sidebarItems);
      delete document.documentElement.dataset.adminMobileMenu;
      menuToggle.removeAttribute("aria-controls");
      headerItems.removeAttribute("tabindex");
    }
  };
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.defaultPrevented || !mobileMenu() || !globalNavigation.open) return;
    if (!globalNavigation.contains(event.target)) return;
    globalNavigation.open = false;
    focusReturn.focus();
    event.preventDefault();
  });
  document.addEventListener("pointerdown", (event) => {
    if (mobileMenu() && globalNavigation.open && !globalNavigation.contains(event.target) && !bottomMenu?.contains(event.target)) {
      globalNavigation.open = false;
    }
  });
  syncNavigation();
  desktopSidebar.addEventListener("change", syncNavigation);
  desktopHeader.addEventListener("change", syncNavigation);

});
