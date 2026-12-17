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
    update();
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
      const trigger = [...document.querySelectorAll("[data-edit-dialog]")].find(link => link.pathname === state.trigger);
      const fallback = trigger?.closest("section")?.querySelector("input[type=search]") || document.querySelector("main");
      (trigger?.getClientRects().length ? trigger : fallback)?.focus({ preventScroll: true });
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
  let trigger, endpoint, request, beforeEdit, submitting = false;

  const scopeFieldIds = (root) => {
    const ids = new Map();
    for (const field of root.querySelectorAll("[id]")) {
      ids.set(field.id, `contextual-${field.id}`);
      field.id = ids.get(field.id);
    }
    for (const attribute of ["for", "aria-describedby", "aria-labelledby"]) {
      for (const field of root.querySelectorAll(`[${attribute}]`)) {
        const references = field.getAttribute(attribute).split(/\s+/);
        field.setAttribute(attribute, references.map(id => ids.get(id) ?? id).join(" "));
      }
    }
  };

  const announce = (message) => {
    status.textContent = message;
    status.hidden = !message;
  };
  dialog.addEventListener("cancel", event => { if (submitting) event.preventDefault(); });
  closeButtons.forEach(button => button.addEventListener("click", () => dialog.close()));
  dialog.addEventListener("close", () => {
    request?.abort();
    fields.replaceChildren();
    save.disabled = true;
    const target = dialog.hasAttribute("data-passkey-mode")
      ? trigger?.closest("details")?.querySelector("summary")
      : trigger;
    target?.focus({ preventScroll: true });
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
        save.disabled = false;
      }
      fields.replaceChildren(content);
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
    dialog.showModal();
    if (link.hasAttribute("data-passkey-dialog")) link.closest("details").open = false;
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
        method: "POST", body: new FormData(form), headers: { Accept: "application/json" },
      });
      if (response.redirected || ![200, 422].includes(response.status)) throw new Error("Save unavailable");
      const data = await response.json();
      if (response.ok && data.saved === true) {
        useStorage(storage => storage.setItem(pageKey, JSON.stringify({ ...beforeEdit, trigger: trigger.pathname })));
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
      const csrf = form.elements.namedItem("csrfmiddlewaretoken");
      form.replaceChildren(csrf, ...updated.childNodes);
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
