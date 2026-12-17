(() => {
  const form = document.querySelector("[data-profile-save]");
  const fields = form.querySelector("[data-profile-fields]");
  const save = form.querySelector('button[type="submit"]');
  const pendingLabel = save.querySelector("[data-profile-save-pending]");
  const status = document.querySelector("[data-profile-save-status]");
  const error = document.querySelector("[data-profile-save-error]");

  function clearPending() {
    fields.querySelectorAll("input").forEach((input) => { input.readOnly = false; });
    save.removeAttribute("aria-disabled");
    status.textContent = "";
  }

  window.addEventListener("pageshow", (event) => {
    if (event.persisted) clearPending();
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (save.getAttribute("aria-disabled") === "true") return;

    const body = new FormData(form);
    const inputs = fields.querySelectorAll("input");
    inputs.forEach((input) => { input.readOnly = true; });
    save.setAttribute("aria-disabled", "true");
    status.textContent = pendingLabel.textContent;
    error.className = "sr-only";
    error.textContent = "";
    let navigating = false;

    try {
      const response = await fetch(form.action, {
        method: form.method,
        headers: { Accept: "application/json" },
        body,
        redirect: "error",
      });
      if (response.status === 422) {
        const result = await response.json();
        // Use Django's bound form markup so errors and their labels stay associated.
        const renderedFields = new DOMParser().parseFromString(result.fields, "text/html");
        fields.replaceChildren(...renderedFields.body.childNodes);
        fields.querySelector('[aria-invalid="true"]')?.focus();
      } else {
        if (!response.ok) throw new Error("Profile save failed");
        const result = await response.json();
        window.location.assign(result.location);
        navigating = true;
      }
    } catch {
      error.className = "form-errors";
      error.textContent = "Die Profileinstellungen konnten nicht gespeichert werden. Bitte versuche es erneut.";
    } finally {
      if (!navigating) clearPending();
    }
  });
})();
