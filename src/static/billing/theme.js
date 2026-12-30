(() => {
  const storageKey = "fliegerlager-theme";
  const contrastStorageKey = "fliegerlager-contrast";
  const colorSchemeQuery = window.matchMedia("(prefers-color-scheme: dark)");
  const contrastQuery = window.matchMedia("(prefers-contrast: more)");

  const storedTheme = () => {
    try {
      const value = window.localStorage.getItem(storageKey);
      return value === "light" || value === "dark" ? value : null;
    } catch {
      return null;
    }
  };

  const highContrastEnabled = () => {
    try {
      const value = window.localStorage.getItem(contrastStorageKey);
      if (value === "high" || value === "normal") return value === "high";
    } catch {
      // The system preference still works when browser storage is unavailable.
    }
    return contrastQuery.matches;
  };

  const preferredTheme = () => storedTheme() || (colorSchemeQuery.matches ? "dark" : "light");

  const setSwitchState = (toggle, enabled) => {
    toggle.setAttribute("aria-checked", String(enabled));
    const state = toggle.querySelector("[data-switch-state]");
    if (state) state.textContent = enabled ? "An" : "Aus";
  };

  const applyTheme = (theme) => {
    document.documentElement.dataset.theme = theme;
    document.querySelectorAll("[data-theme-toggle]").forEach((toggle) => {
      setSwitchState(toggle, theme === "dark");
    });
  };

  const applyContrast = (enabled) => {
    if (enabled) {
      document.documentElement.dataset.contrast = "high";
    } else {
      delete document.documentElement.dataset.contrast;
    }
    document.querySelectorAll("[data-contrast-toggle]").forEach((toggle) => {
      setSwitchState(toggle, enabled);
    });
  };

  const storeTheme = (theme) => {
    try {
      window.localStorage.setItem(storageKey, theme);
      return true;
    } catch {
      return false;
    }
  };

  const storeContrast = (enabled) => {
    try {
      window.localStorage.setItem(contrastStorageKey, enabled ? "high" : "normal");
      return true;
    } catch {
      return false;
    }
  };

  const reportStorageResult = (toggle, saved) => {
    const region = toggle.closest(".appearance-controls, .appearance-popover__panel, dialog") || document.body;
    let status = region.querySelector("[data-appearance-status]");
    if (saved && !status) return;
    if (!status) {
      status = document.createElement("p");
      status.dataset.appearanceStatus = "";
      status.className = "appearance-save-status";
      status.setAttribute("role", "status");
      region.append(status);
    }
    status.textContent = saved ? "" : "Die Darstellungseinstellung konnte nicht gespeichert werden.";
    status.hidden = saved;
  };

  applyTheme(preferredTheme());
  applyContrast(highContrastEnabled());

  document.addEventListener("DOMContentLoaded", () => {
    applyTheme(preferredTheme());
    applyContrast(highContrastEnabled());
    document.querySelectorAll("[data-theme-toggle]").forEach((toggle) => {
      toggle.addEventListener("click", () => {
        const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
        const saved = storeTheme(theme);
        if (saved) applyTheme(theme);
        reportStorageResult(toggle, saved);
      });
    });
    document.querySelectorAll("[data-contrast-toggle]").forEach((toggle) => {
      toggle.addEventListener("click", () => {
        const enabled = document.documentElement.dataset.contrast !== "high";
        const saved = storeContrast(enabled);
        if (saved) applyContrast(enabled);
        reportStorageResult(toggle, saved);
      });
    });

    document.querySelectorAll(".appearance-popover").forEach((popover) => {
      popover.addEventListener("keydown", (event) => {
        if (event.key !== "Escape" || !popover.open) return;
        event.preventDefault();
        event.stopPropagation();
        popover.open = false;
        popover.querySelector("summary").focus();
      });
    });

    const campNavigation = document.querySelector(".camp-task-nav");
    if (campNavigation) {
      const desktopNavigation = window.matchMedia("(min-width: 1101px)");
      const syncNavigation = () => {
        campNavigation.open = desktopNavigation.matches;
      };
      syncNavigation();
      desktopNavigation.addEventListener("change", syncNavigation);
    }

    const globalNavigation = document.querySelector(".admin-global-menu");
    if (globalNavigation) {
      const desktopGlobalNavigation = window.matchMedia("(min-width: 901px)");
      const syncGlobalNavigation = () => {
        globalNavigation.open = desktopGlobalNavigation.matches;
      };
      syncGlobalNavigation();
      desktopGlobalNavigation.addEventListener("change", syncGlobalNavigation);
    }
  });

  contrastQuery.addEventListener("change", () => applyContrast(highContrastEnabled()));
  colorSchemeQuery.addEventListener("change", () => {
    if (!storedTheme()) {
      applyTheme(preferredTheme());
    }
  });
})();
