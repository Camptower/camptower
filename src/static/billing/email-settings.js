(() => {
  const selector = document.querySelector("#id_provider");
  if (!selector) return;

  const addresses = selector.form.querySelectorAll("#id_from_email, #id_reply_to, #id_test_recipient");

  function showProvider() {
    // WebKit rejects Unicode domains in type=email before Django can validate
    // them. Keep the email keyboard and restore native validation for SMTP.
    for (const address of addresses) {
      address.type = selector.value === "cloudflare" ? "text" : "email";
      address.inputMode = "email";
    }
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
