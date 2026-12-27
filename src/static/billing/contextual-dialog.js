(() => {
  const viewport = window.visualViewport;
  if (viewport) {
    const update = () => {
      const style = document.documentElement.style;
      style.setProperty("--modal-center-x", `${viewport.offsetLeft + viewport.width / 2}px`);
      style.setProperty("--modal-center-y", `${viewport.offsetTop + viewport.height / 2}px`);
      style.setProperty("--modal-visible-height", `${viewport.height}px`);
    };
    viewport.addEventListener("resize", update);
    viewport.addEventListener("scroll", update);
    window.addEventListener("resize", update);
    update();
  }

  const requestClose = (modal) => {
    if (modal.requestClose) {
      modal.requestClose();
    } else if (modal.dispatchEvent(new Event("cancel", { cancelable: true }))) {
      modal.close();
    }
  };

  for (const modal of document.querySelectorAll(".contextual-dialog, .document-preview, #kiosk-menu-dialog, [data-kiosk-edit-dialog]")) {
    let press;
    let backdropClick = false;
    const outside = (event) => {
      const box = modal.getBoundingClientRect();
      return event.clientX < box.left || event.clientX >= box.right
        || event.clientY < box.top || event.clientY >= box.bottom;
    };
    modal.addEventListener("pointerdown", event => {
      backdropClick = false;
      press = event.isPrimary && event.button === 0 && event.target === modal && outside(event)
        ? { id: event.pointerId, x: event.clientX, y: event.clientY }
        : null;
    });
    modal.addEventListener("pointermove", event => {
      if (press?.id === event.pointerId && Math.hypot(event.clientX - press.x, event.clientY - press.y) > 8) press = null;
    });
    const cancelPress = () => {
      press = null;
      backdropClick = false;
    };
    modal.addEventListener("pointercancel", cancelPress);
    modal.addEventListener("wheel", cancelPress, { passive: true });
    modal.addEventListener("scroll", cancelPress, { capture: true, passive: true });
    modal.addEventListener("pointerup", event => {
      backdropClick = press?.id === event.pointerId && event.target === modal && outside(event)
        && Math.hypot(event.clientX - press.x, event.clientY - press.y) <= 8;
      press = null;
    });
    modal.addEventListener("click", event => {
      if (event.target !== modal || !outside(event)) return;
      event.preventDefault();
      // The legacy kiosk listener must not reinterpret a drag as a backdrop click.
      event.stopPropagation();
      if (backdropClick) requestClose(modal);
      backdropClick = false;
    });
  }

  for (const trigger of document.querySelectorAll("[data-open-modal]")) {
    const modal = document.getElementById(trigger.dataset.openModal);
    if (!modal?.showModal) continue;
    trigger.addEventListener("click", event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      modal.dispatchEvent(new Event("dialog:opening"));
      modal.showModal();
      modal.addEventListener("close", () => trigger.focus({ preventScroll: true }), { once: true });
    });
  }
  for (const button of document.querySelectorAll("[data-dismiss-modal]")) {
    button.addEventListener("click", () => requestClose(button.closest("dialog")));
  }

  for (const modal of document.querySelectorAll("[data-kiosk-edit-dialog], [data-review-dialog]")) {
    let initial = [];
    const read = field => field.matches("input[type=checkbox], input[type=radio]") ? field.checked : field.value;
    const remember = () => {
      initial = [...modal.querySelectorAll("input:not([type=hidden]), select, textarea")]
        .map(field => [field, read(field)]);
    };
    const preserveDraftOnReturn = modal.hasAttribute("data-preserve-draft-on-return");
    if (modal.open) remember();
    modal.addEventListener("kiosk:dialog-opening", event => {
      if (!(preserveDraftOnReturn && event.detail?.returning && initial.length)) remember();
    });
    modal.addEventListener("dialog:opening", remember);
    modal.addEventListener("close", () => {
      if (!preserveDraftOnReturn) initial = [];
    });
    modal.addEventListener("cancel", event => {
      const changed = initial.filter(([field, value]) => read(field) !== value);
      if (!changed.length) return;
      if (!window.confirm("Ungespeicherte Änderungen verwerfen?")) {
        event.preventDefault();
        return;
      }
      for (const [field, value] of changed) {
        if (typeof value === "boolean") field.checked = value;
        else field.value = value;
        field.dispatchEvent(new Event("change", { bubbles: true }));
      }
    });
    for (const button of modal.querySelectorAll("[data-dismiss-kiosk-dialog]")) {
      button.addEventListener("click", () => requestClose(modal));
    }
  }

  const controls = () => [...document.querySelectorAll(".table-tools input[type=search], .table-tools__sort select, main input[type=search]")];
  const scrollRegions = () => [...document.querySelectorAll(".admin-table-scroll, .table-responsive")];
  const capture = () => ({
    ...(window.dialogScrollLock?.position() ?? { x: window.scrollX, y: window.scrollY }),
    filters: controls().map(input => input.value),
    regions: scrollRegions().map(region => region.scrollLeft),
  });
  const restore = (state) => {
    controls().forEach((input, index) => {
      if (state.filters[index] === undefined) return;
      input.value = state.filters[index];
      input.dispatchEvent(new Event(input.matches("select") ? "change" : "input"));
    });
    scrollRegions().forEach((region, index) => { region.scrollLeft = state.regions[index] ?? 0; });
    window.scrollTo(state.x, state.y);
  };
  const useStorage = (callback) => {
    try { return callback(sessionStorage); } catch (_) { return null; }
  };
  const pageKey = `camptower:contextual:${location.pathname}${location.search}`;
  const kioskKey = "camptower:kiosk-overview";
  const returnLink = document.querySelector("[data-kiosk-overview-return]");
  const kioskState = useStorage(storage => JSON.parse(storage.getItem(kioskKey)));
  if (returnLink && kioskState?.detail === location.pathname) {
    document.querySelectorAll("[data-kiosk-overview-return]").forEach(link => {
      const source = new URL(kioskState.source, location.origin);
      if (source.origin !== location.origin || source.pathname !== link.pathname) return;
      link.href = source.href;
    });
  }
  window.addEventListener("pageshow", () => {
    const state = useStorage(storage => {
      const raw = storage.getItem(pageKey);
      if (raw) storage.removeItem(pageKey);
      return JSON.parse(raw);
    });
    if (state) {
      restore(state);
      const candidates = [...document.querySelectorAll("[data-edit-dialog]")].filter(link =>
        `${link.pathname}${link.search}` === state.trigger || link.pathname === state.trigger
      );
      const trigger = candidates.find(link => link.getClientRects().length > 0) || candidates[0];
      // A successful save reloads the page with nested action menus closed.
      let focusTarget = trigger;
      for (let group = trigger?.closest("details"); group && !focusTarget.getClientRects().length;
        group = group.parentElement?.closest("details")) {
        focusTarget = group.querySelector(":scope > summary") || focusTarget;
      }
      const fallback = trigger?.closest("section")?.querySelector("input[type=search]") || document.querySelector("main");
      (focusTarget?.getClientRects().length ? focusTarget : fallback)?.focus({ preventScroll: true });
      requestAnimationFrame(() => window.scrollTo(state.x, state.y));
    }
    if (kioskState?.source === location.pathname + location.search) {
      restore(kioskState.view);
      useStorage(storage => storage.removeItem(kioskKey));
    }
  });
  document.addEventListener("click", event => {
    const link = event.target.closest("a[data-kiosk-overview-profile]");
    if (!link || event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    useStorage(storage => storage.setItem(kioskKey, JSON.stringify({
      detail: link.pathname, source: location.pathname + location.search, view: capture(),
    })));
  });

  const dialog = document.getElementById("contextual-dialog");
  if (!dialog || !dialog.showModal) return;
  const title = dialog.querySelector("h2");
  const fields = dialog.querySelector("[data-contextual-fields]");
  const status = dialog.querySelector("[data-contextual-status]");
  const save = dialog.querySelector("[data-save-contextual]");
  const closeButtons = dialog.querySelectorAll("[data-close-contextual]");
  let trigger, endpoint, request, beforeEdit, initialFields, submitting = false;
  const fieldState = () => {
    const form = fields.querySelector("[data-contextual-form], [data-passkey-register]");
    if (!form) return null;
    return JSON.stringify([...new FormData(form)].map(([key, value]) => [
      key, typeof value === "string" ? value : [value.name, value.size, value.type, value.name ? value.lastModified : 0],
    ]));
  };

  const scopeFieldIds = (root) => {
    const ids = new Map();
    for (const field of root.querySelectorAll("[id]")) {
      ids.set(field.id, `contextual-${field.id}`);
      field.id = ids.get(field.id);
    }
    for (const attribute of ["for", "aria-describedby", "aria-labelledby"]) {
      const labelled = [...root.querySelectorAll(`[${attribute}]`)];
      if (root.hasAttribute(attribute)) labelled.push(root);
      for (const field of labelled) {
        const references = field.getAttribute(attribute).split(/\s+/);
        field.setAttribute(attribute, references.map(id => ids.get(id) ?? id).join(" "));
      }
    }
  };

  const announce = (message) => {
    status.textContent = message;
    status.hidden = !message;
  };
  const guardUnsavedChanges = event => {
    if (submitting || (fieldState() !== initialFields
      && !window.confirm("Ungespeicherte Änderungen verwerfen?"))) event.preventDefault();
  };
  dialog.addEventListener("cancel", guardUnsavedChanges);
  closeButtons.forEach(button => button.addEventListener("click", () => requestClose(dialog)));
  dialog.addEventListener("close", () => {
    request?.abort();
    fields.replaceChildren();
    save.disabled = true;
    const opener = trigger;
    requestAnimationFrame(() => {
      if (dialog.open) return;
      const target = opener?.getClientRects().length ? opener : opener?.closest("details")?.querySelector("summary");
      target?.focus({ preventScroll: true });
    });
  });

  const loadContent = async () => {
    const passkeyMode = dialog.hasAttribute("data-passkey-mode");
    const controller = new AbortController();
    request?.abort();
    request = controller;
    announce("Wird geladen …");
    try {
      const response = await fetch(endpoint, { signal: controller.signal });
      if (!response.ok || response.redirected) throw new Error("Content unavailable");
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      const content = page.querySelector(passkeyMode ? "[data-contextual-passkeys]" : "[data-contextual-form]");
      if (!content || controller.signal.aborted) throw new Error("Content missing");
      scopeFieldIds(content);
      if (passkeyMode) {
        content.querySelector("header")?.remove();
      } else {
        content.id = "contextual-dialog-form";
        content.querySelector(".form-actions")?.remove();
        content.removeAttribute("data-profile-save");
        save.disabled = false;
      }
      const person = page.querySelector(".form-context-person");
      const install = !passkeyMode && page.querySelector("[data-contextual-profile-install]");
      if (install) {
        const email = page.querySelector("[data-contextual-profile-email]");
        scopeFieldIds(install);
        fields.replaceChildren(content);
        if (email) {
          scopeFieldIds(email);
          // Keep the cancellation POST separate from the contact form and its save handler.
          email.addEventListener("submit", guardUnsavedChanges);
          email.addEventListener("click", event => {
            if (event.target.closest("a") && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
              guardUnsavedChanges(event);
            }
          });
          fields.append(email);
        }
        fields.append(install);
        install.dispatchEvent(new Event("pwa:controls-added", { bubbles: true }));
      } else if (person) {
        fields.replaceChildren(person, content);
      } else {
        fields.replaceChildren(content);
      }
      initialFields = fieldState();
      announce("");
      content.querySelector("input:not([type=hidden]),select,textarea")?.focus();
    } catch (_) {
      if (!controller.signal.aborted) {
        announce("Der Inhalt konnte nicht geladen werden.");
        const fallback = document.createElement("a");
        fallback.href = endpoint;
        fallback.textContent = "Als Seite öffnen";
        fields.replaceChildren(fallback);
        fallback.focus();
      }
    }
  };
  dialog.addEventListener("passkey:changed", loadContent);

  document.addEventListener("click", (event) => {
    const link = event.target.closest("a[data-edit-dialog]");
    if (!link || event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    if (link.origin !== location.origin || dialog.open) return;
    event.preventDefault();
    trigger = link;
    endpoint = link.href;
    title.textContent = link.dataset.editDialog;
    dialog.toggleAttribute("data-passkey-mode", link.hasAttribute("data-passkey-dialog"));
    beforeEdit = capture();
    initialFields = null;
    dialog.showModal();
    if (link.closest(".admin-profile-menu")) link.closest(".admin-profile-menu").open = false;
    loadContent();
  });

  dialog.addEventListener("submit", async (event) => {
    const form = event.target;
    if (!form.matches("[data-contextual-form]")) return;
    event.preventDefault();
    if (submitting) return;
    submitting = true;
    save.disabled = true;
    closeButtons.forEach(button => { button.disabled = true; });
    announce("Wird gespeichert …");
    let canRetry = false;
    try {
      const response = await fetch(endpoint, {
        method: "POST", body: new FormData(form),
        headers: { Accept: "application/json", "X-CampTower-Dialog": "1" },
      });
      if (response.redirected || ![200, 422].includes(response.status)) throw new Error("Save unavailable");
      const data = await response.json();
      if (response.ok && data.saved === true) {
        useStorage(storage => storage.setItem(pageKey, JSON.stringify({ ...beforeEdit, trigger: `${trigger.pathname}${trigger.search}` })));
        location.reload();
        return;
      }
      if (response.status !== 422 || typeof data.fields !== "string") throw new Error("Invalid result");
      const parsed = new DOMParser().parseFromString(data.fields, "text/html");
      const updated = document.importNode(parsed.body, true);
      scopeFieldIds(updated);
      const file = form.querySelector("input[type=file]");
      const replacement = updated.querySelector("input[type=file]");
      if (file && replacement) {
        for (const attr of ["aria-invalid", "aria-describedby"]) {
          if (replacement.hasAttribute(attr)) file.setAttribute(attr, replacement.getAttribute(attr));
          else file.removeAttribute(attr);
        }
        replacement.replaceWith(file);
      }
      const fieldContainer = form.querySelector("[data-profile-fields]");
      if (fieldContainer) {
        fieldContainer.replaceChildren(...updated.childNodes);
      } else {
        const csrf = form.elements.namedItem("csrfmiddlewaretoken");
        form.replaceChildren(csrf, ...updated.childNodes);
      }
      canRetry = true;
      announce("Bitte prüfe die markierten Felder.");
      form.querySelector("[aria-invalid=true]")?.focus();
    } catch (_) {
      announce("Das Speichern konnte nicht bestätigt werden. Prüfe die Ansicht, bevor du es erneut versuchst.");
    } finally {
      submitting = false;
      save.disabled = !canRetry;
      closeButtons.forEach(button => { button.disabled = false; });
    }
  });
})();
