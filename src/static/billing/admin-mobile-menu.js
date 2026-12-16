document.addEventListener("DOMContentLoaded", () => {
  const campNavigation = document.getElementById("admin-sidebar");
  const globalNavigation = document.querySelector(".admin-global-menu");
  const menuToggle = globalNavigation?.querySelector(":scope > summary");
  const sidebarItems = campNavigation?.querySelector(".camp-task-nav__groups");
  const headerItems = document.getElementById("admin-header-menu");
  if (!sidebarItems || !headerItems || !menuToggle) return;

  const desktopSidebar = window.matchMedia("(min-width: 1101px)");
  const desktopHeader = window.matchMedia("(min-width: 901px)");
  const combinedMobileMenu = () => sidebarItems && headerItems && menuToggle && !desktopHeader.matches;

  const syncNavigation = () => {
    if (campNavigation) campNavigation.open = desktopSidebar.matches;
    if (globalNavigation) globalNavigation.open = desktopHeader.matches;
    if (combinedMobileMenu()) {
      document.documentElement.dataset.adminMobileMenu = "combined";
      headerItems.prepend(sidebarItems);
      menuToggle.setAttribute("aria-controls", "admin-header-menu");
    } else {
      if (sidebarItems && sidebarItems.parentElement !== campNavigation) campNavigation.append(sidebarItems);
      delete document.documentElement.dataset.adminMobileMenu;
      menuToggle?.removeAttribute("aria-controls");
    }
  };
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.defaultPrevented || !combinedMobileMenu() || !globalNavigation.open) return;
    if (!globalNavigation.contains(event.target) && !campNavigation.contains(event.target)) return;
    globalNavigation.open = false;
    campNavigation.open = false;
    menuToggle.focus();
    event.preventDefault();
  });
  document.addEventListener("pointerdown", (event) => {
    if (combinedMobileMenu() && globalNavigation.open && !globalNavigation.contains(event.target)) {
      globalNavigation.open = false;
    }
  });
  syncNavigation();
  desktopSidebar.addEventListener("change", syncNavigation);
  desktopHeader.addEventListener("change", syncNavigation);

});
