(() => {
  const form = document.querySelector("[data-quick-feature-switch]");
  const toggle = document.querySelector("[data-quick-feature-toggle]");
  const state = document.querySelector("[data-quick-feature-state]");
  const status = document.querySelector("[data-quick-feature-status]");
  if (!form || !toggle || !state || !status) return;

  const setEnabled = (enabled) => {
    const value = Boolean(enabled);
    form.dataset.enabled = String(value);
    toggle.dataset.enabled = String(value);
    toggle.setAttribute("aria-checked", String(value));
    toggle.value = value ? "0" : "1";
    state.textContent = value ? "An" : "Aus";
  };

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (form.dataset.pending === "true") return;

    const previous = form.dataset.enabled === "true";
    const desired = !previous;
    form.dataset.pending = "true";
    form.setAttribute("aria-busy", "true");
    toggle.setAttribute("aria-busy", "true");
    toggle.setAttribute("aria-disabled", "true");
    status.textContent = "Wird gespeichert …";
    const payload = new FormData(form);
    payload.set("enabled", desired ? "1" : "0");

    try {
      const response = await fetch(form.action, {
        method: "POST",
        body: payload,
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      });
      const result = await response.json();
      if (!response.ok || typeof result.enabled !== "boolean" || result.enabled !== desired) {
        throw new Error("Quick feature update rejected");
      }
      setEnabled(result.enabled);
      delete status.dataset.error;
      status.textContent = `Gespeichert. Getränke buchen ${result.enabled ? "aktiviert" : "deaktiviert"}.`;
    } catch {
      setEnabled(previous);
      status.dataset.error = "true";
      status.textContent = "Änderung nicht gespeichert.";
    } finally {
      delete form.dataset.pending;
      form.removeAttribute("aria-busy");
      toggle.removeAttribute("aria-busy");
      toggle.removeAttribute("aria-disabled");
    }
  });
})();
