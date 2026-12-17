document.addEventListener("DOMContentLoaded", () => {
  const campNavigation = document.getElementById("admin-sidebar");
  const globalNavigation = document.querySelector(".admin-global-menu[data-admin-mobile-trigger]");
  const menuToggle = globalNavigation?.querySelector(":scope > summary");
  const sidebarItems = campNavigation?.querySelector(".camp-task-nav__groups");
  const headerItems = document.getElementById("admin-header-menu");
  if (!globalNavigation || !headerItems || !menuToggle) return;

  const desktopSidebar = window.matchMedia("(min-width: 1101px)");
  const desktopHeader = window.matchMedia("(min-width: 901px)");
  const mobileMenu = () => !desktopHeader.matches;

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
      delete document.documentElement.dataset.adminMobileMenu;
      menuToggle.removeAttribute("aria-controls");
      headerItems.removeAttribute("tabindex");
    }
    if (!mobileMenu() && sidebarItems && sidebarItems.parentElement !== headerItems) {
      headerItems.prepend(sidebarItems);
    }
    document.documentElement.dataset.adminShellMounted = "true";
  };
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.defaultPrevented || !mobileMenu() || !globalNavigation.open) return;
    if (!globalNavigation.contains(event.target)) return;
    globalNavigation.open = false;
    menuToggle.focus();
    event.preventDefault();
  });
  document.addEventListener("pointerdown", (event) => {
    if (mobileMenu() && globalNavigation.open && !globalNavigation.contains(event.target)) {
      globalNavigation.open = false;
    }
  });
  syncNavigation();
  desktopSidebar.addEventListener("change", syncNavigation);
  desktopHeader.addEventListener("change", syncNavigation);

});
