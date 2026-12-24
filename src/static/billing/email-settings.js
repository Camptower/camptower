(() => {
  const selector = document.querySelector("#id_provider");
  if (!selector) return;

  function showProvider() {
    for (const group of document.querySelectorAll("[data-mail-provider]")) {
      const inactive = group.dataset.mailProvider !== selector.value;
      group.hidden = inactive;
      group.disabled = inactive;
      // Server-side validation may have disabled individual inactive inputs.
      for (const input of group.querySelectorAll("input, select")) {
        input.disabled = inactive;
      }
    }
  }

  selector.addEventListener("change", showProvider);
  window.addEventListener("pageshow", showProvider);
  showProvider();
})();
