(() => {
  const page = document.querySelector(".camp-settings");
  if (!page) return;

  const switches = [...page.querySelectorAll("[data-camp-switch-toggle]")];
  const status = page.querySelector("[data-camp-switch-status]");
  const dialog = page.querySelector("#camp-switch-confirm-dialog");
  const confirmationCopy = dialog?.querySelector("[data-switch-confirmation-copy]");
  const acceptButton = dialog?.querySelector("[data-switch-confirm-accept]");
  const cancelButtons = dialog?.querySelectorAll("[data-switch-confirm-cancel]") ?? [];
  const activeStatus = page.querySelector("[data-camp-active-status]");
  if (!switches.length || !status) return;

  let requestPending = false;
  let pendingConfirmation = null;
  let returnFocusTo = null;

  const setSwitch = (control, enabled) => {
    const value = Boolean(enabled);
    control.dataset.enabled = String(value);
    control.setAttribute("aria-checked", String(value));
    control.value = value ? "0" : "1";
    const state = control.querySelector("[data-camp-switch-state]");
    if (state) state.textContent = value ? "An" : "Aus";
    if (control.dataset.campSwitchKey === "kjfp") {
      const link = document.querySelector("[data-kjfp-navigation]");
      if (link) link.hidden = !value;
    }
    if (control.dataset.campSwitchKey === "is_active" && activeStatus) {
      activeStatus.textContent = value ? "Aktiv" : "Inaktiv";
    }
  };

  const setStatus = (message, state) => {
    status.dataset.state = state;
    status.textContent = message;
  };

  const setPending = (control, pending) => {
    for (const item of switches) {
      if (pending) item.setAttribute("aria-disabled", "true");
      else item.removeAttribute("aria-disabled");
    }
    const form = control.form;
    if (pending) {
      form?.setAttribute("aria-busy", "true");
      control.setAttribute("aria-busy", "true");
    } else {
      form?.removeAttribute("aria-busy");
      control.removeAttribute("aria-busy");
    }
  };

  const refreshConsentNavigation = async () => {
    const response = await fetch(window.location.href, {
      cache: "no-store",
      credentials: "same-origin",
      headers: { Accept: "text/html" },
    });
    if (!response.ok) throw new Error("navigation-refresh-failed");
    const parsed = new DOMParser().parseFromString(await response.text(), "text/html");
    const currentSidebar = document.getElementById("admin-sidebar-items");
    const updatedSidebar = parsed.getElementById("admin-sidebar-items");
    if (!currentSidebar || !updatedSidebar) throw new Error("navigation-refresh-missing-sidebar");

    const currentConsent = currentSidebar.querySelector("[data-camp-nav-consent]");
    const updatedConsent = updatedSidebar.querySelector("[data-camp-nav-consent]");
    const currentBottomLink = document.querySelector("[data-admin-bottom-third-link]");
    const updatedBottomLink = parsed.querySelector("[data-admin-bottom-third-link]");
    if (!currentConsent || !updatedConsent || !currentBottomLink || !updatedBottomLink) {
      throw new Error("navigation-refresh-missing-consent-links");
    }
    if (currentConsent instanceof HTMLDetailsElement && updatedConsent instanceof HTMLDetailsElement) {
      updatedConsent.open = currentConsent.open;
    }
    currentConsent.replaceWith(updatedConsent);
    currentBottomLink.replaceWith(updatedBottomLink);
    document.dispatchEvent(new CustomEvent("camptower:camp-nav-updated"));
  };

  const saveSwitch = async (control, desired, confirmed) => {
    if (requestPending) return;
    const form = control.form;
    if (!form) return;

    requestPending = true;
    setPending(control, true);
    setStatus("Wird gespeichert …", "pending");

    const payload = new FormData(form);
    payload.set("enabled", desired ? "1" : "0");
    if (confirmed) payload.set("confirmed", "1");
    else payload.delete("confirmed");

    let failureMessage = "";
    try {
      const response = await fetch(form.action, {
        method: "POST",
        body: payload,
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      });
      const result = await response.json();
      if (!response.redirected && [400, 409].includes(response.status) && typeof result.error === "string") {
        setStatus(result.error, "error");
        return;
      }
      if (response.redirected || !response.ok || result.enabled !== desired || typeof result.changed !== "boolean") {
        if (typeof result.error === "string") failureMessage = result.error;
        throw new Error("unconfirmed-response");
      }

      if (control.dataset.campSwitchKey === "consent") {
        try {
          await refreshConsentNavigation();
        } catch {
          setSwitch(control, result.enabled);
          setStatus("Gespeichert. Bitte lade die Seite neu, um das Menü zu aktualisieren.", "error");
          return;
        }
      }
      setSwitch(control, result.enabled);
      if (result.changed === false) setStatus("Einstellung bereits " + (result.enabled ? "aktiv." : "deaktiviert."), "neutral");
      else setStatus(`Gespeichert. ${control.dataset.switchLabel} ${result.enabled ? "aktiviert" : "deaktiviert"}.`, "success");
    } catch {
      // The POST may have committed. The switches still show the last confirmed state.
      for (const item of switches) item.disabled = true;
      setStatus([failureMessage, "Änderung nicht bestätigt. Anzeige eventuell veraltet."].filter(Boolean).join(" "), "error");
      const check = document.createElement("a");
      check.href = window.location.pathname + window.location.search;
      check.textContent = "Stand prüfen";
      status.append(" ", check);
      check.focus();
    } finally {
      setPending(control, false);
      requestPending = false;
    }
  };

  switches.forEach((control) => {
    control.dataset.switchLabel = control.getAttribute("aria-label") || "Einstellung";
    control.addEventListener("click", (event) => {
      event.preventDefault();
      if (requestPending || control.getAttribute("aria-disabled") === "true") return;

      const current = control.dataset.enabled === "true";
      const desired = !current;
      const confirmation = desired ? control.dataset.confirmOn : control.dataset.confirmOff;
      delete status.dataset.state;
      status.textContent = "";
      if (confirmation) {
        if (!dialog || !confirmationCopy || dialog.open) return;
        pendingConfirmation = { control, desired };
        returnFocusTo = control;
        confirmationCopy.textContent = confirmation;
        for (const impact of dialog.querySelectorAll("[data-consent-impact]")) {
          impact.hidden = control.dataset.campSwitchKey !== "consent" || !desired;
        }
        dialog.returnValue = "";
        dialog.showModal();
        return;
      }
      void saveSwitch(control, desired, false);
    });
  });

  cancelButtons.forEach((button) => {
    button.addEventListener("click", () => {
      pendingConfirmation = null;
      if (dialog?.open) dialog.close("cancel");
    });
  });
  dialog?.addEventListener("cancel", () => {
    pendingConfirmation = null;
  });
  dialog?.addEventListener("close", () => {
    const target = returnFocusTo;
    returnFocusTo = null;
    if (dialog.returnValue !== "confirm" && !requestPending && target?.isConnected) {
      target.focus({ preventScroll: true });
    }
  });
  acceptButton?.addEventListener("click", () => {
    const pending = pendingConfirmation;
    pendingConfirmation = null;
    if (!pending) return;
    returnFocusTo = null;
    dialog.close("confirm");
    pending.control.focus({ preventScroll: true });
    void saveSwitch(pending.control, pending.desired, true);
  });
})();
