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
  const directorySettings = document.querySelector("[data-admin-directory-heading]") ? campNavigation : null;
  const settingsContainer = directorySettings?.parentElement;
  const account = headerItems?.querySelector("[data-admin-account]");
  const accountSlot = document.querySelector("[data-admin-account-slot]");
  const campMail = campNavigation?.querySelector("[data-admin-camp-mail]");
  const mailGroup = campMail?.parentElement;
  const header = globalNavigation?.parentElement;
  if (!globalNavigation || !headerItems || !menuToggle) return;

  const desktopSidebar = window.matchMedia("(min-width: 1101px)");
  const desktopHeader = window.matchMedia("(min-width: 901px)");
  const mobileMenu = () => !desktopHeader.matches;
  const collapsibleMenu = () => mobileMenu() || globalNavigation.hasAttribute("data-admin-desktop-compact");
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
    if (directorySettings && settingsContainer) {
      if (desktopSidebar.matches) headerItems.prepend(directorySettings);
      else if (directorySettings.parentElement !== settingsContainer) settingsContainer.prepend(directorySettings);
    }
    if (campNavigation) campNavigation.open = desktopSidebar.matches && !directorySettings;
    if (campContext && headerContext && campContextContainer) {
      if (desktopSidebar.matches) headerContext.append(campContext);
      else if (campContext.parentElement !== campContextContainer) campContextContainer.prepend(campContext);
    }
    if (account && accountSlot) {
      if (desktopSidebar.matches && !directorySettings) accountSlot.append(account);
      else if (account.parentElement !== headerItems) headerItems.append(account);
    }
    const compactHeader = desktopSidebar.matches && Boolean(accountSlot) && !directorySettings;
    globalNavigation.toggleAttribute("data-admin-desktop-compact", compactHeader);
    globalNavigation.open = desktopHeader.matches && !compactHeader;
    if (campMail && mailGroup && header) {
      if (compactHeader) header.insertBefore(campMail, globalNavigation);
      else if (campMail.parentElement !== mailGroup) mailGroup.append(campMail);
      mailGroup.hidden = compactHeader;
    }
    if (mobileMenu()) {
      document.documentElement.dataset.adminMobileMenu = "combined";
      if (sidebarItems) headerItems.prepend(sidebarItems);
      menuToggle.setAttribute("aria-controls", "admin-header-menu");
      // Firefox otherwise puts the scrolling panel before its links in the tab order.
      headerItems.setAttribute("tabindex", "-1");
    } else {
      if (sidebarItems && sidebarItems.parentElement !== campNavigation) {
        campNavigation.querySelector(":scope > summary")?.after(sidebarItems);
      }
      delete document.documentElement.dataset.adminMobileMenu;
      menuToggle.removeAttribute("aria-controls");
      headerItems.removeAttribute("tabindex");
    }
  };
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || event.defaultPrevented || !collapsibleMenu() || !globalNavigation.open) return;
    if (!globalNavigation.contains(event.target)) return;
    globalNavigation.open = false;
    focusReturn.focus();
    event.preventDefault();
  });
  document.addEventListener("pointerdown", (event) => {
    if (collapsibleMenu() && globalNavigation.open && !globalNavigation.contains(event.target) && !bottomMenu?.contains(event.target)) {
      globalNavigation.open = false;
    }
  });
  syncNavigation();
  desktopSidebar.addEventListener("change", syncNavigation);
  desktopHeader.addEventListener("change", syncNavigation);

});
