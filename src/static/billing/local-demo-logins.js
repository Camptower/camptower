(() => {
  const panel = document.querySelector("[data-demo-logins]");
  if (!panel) return;
  const status = panel.querySelector('[role="status"]');
  panel.addEventListener("click", async event => {
    const button = event.target.closest("button");
    if (!button) return;
    const value = button.querySelector("code");
    button.after(status);
    status.textContent = "";
    try {
      await navigator.clipboard.writeText(value.textContent);
      status.textContent = "Kopiert";
    } catch {
      const selection = window.getSelection();
      selection?.selectAllChildren(value);
      status.textContent = "Bitte den markierten Wert von Hand kopieren.";
    }
  });
})();
