(() => {
  const panel = document.querySelector("[data-demo-logins]");
  if (!panel) return;
  const status = panel.querySelector('[role="status"]');
  panel.addEventListener("click", event => {
    const button = event.target.closest("button");
    if (!button) return;
    if (button.matches("[data-demo-login]")) {
      const screen = panel.dataset.demoScreen;
      const form = screen === "admin"
        ? document.querySelector("form.login-card__form")
        : screen === "access"
          ? document.querySelector("form.kiosk-recovery-page__form[data-kiosk-pin-form]")
          : screen === "person"
            ? document.querySelector("form.kiosk-pin-form[data-kiosk-pin-form]")
            : null;
      if (!form) return;
      const credential = button.closest(".local-demo-logins__account")?.querySelector("[data-demo-credential]")?.textContent?.trim();
      if (!credential) return;
      if (screen === "admin") {
        const username = button.closest(".local-demo-logins__account")?.querySelector("[data-demo-username]")?.textContent?.trim();
        const usernameField = form.elements.namedItem("username");
        const passwordField = form.elements.namedItem("password");
        if (!username || !usernameField || !passwordField) return;
        usernameField.value = username;
        passwordField.value = credential;
      } else if (screen === "access") {
        const pinField = form.elements.namedItem("pin");
        if (!pinField) return;
        pinField.value = credential;
      } else {
        const target = button.dataset.demoTarget;
        const participantField = form.elements.namedItem("participant");
        const pinField = form.elements.namedItem("pin");
        if (!target || !participantField || !pinField) return;
        participantField.value = target;
        if (participantField.value !== target) {
          status.textContent = "Diese Person ist nicht mehr verfügbar. Bitte lade die Seite neu.";
          return;
        }
        participantField.dispatchEvent(new Event("change", { bubbles: true }));
        pinField.value = credential;
      }
      form.requestSubmit();
      return;
    }
    const value = button.querySelector("code");
    if (!value) return;
    button.closest(".local-demo-logins__account").append(status);
    status.textContent = "";
    (async () => { try {
      await navigator.clipboard.writeText(value.textContent);
      status.textContent = "Kopiert";
    } catch {
      const selection = window.getSelection();
      selection?.selectAllChildren(value);
      status.textContent = "Bitte den markierten Wert von Hand kopieren.";
    } })();
  });
})();
