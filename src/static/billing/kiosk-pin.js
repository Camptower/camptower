(() => {
  const form = document.querySelector("[data-kiosk-pin-form]");
  const pin = form?.querySelector('input[name="pin"]');
  const pad = form?.querySelector("[data-kiosk-pin-pad]");
  if (!pin || !pad) return;

  pad.addEventListener("click", (event) => {
    const key = event.target.closest("[data-pin-key]")?.dataset.pinKey;
    if (key === "clear") pin.value = "";
    if (key === "delete") pin.value = pin.value.slice(0, -1);
    if (key && /^[0-9]$/.test(key) && pin.value.length < 12) pin.value += key;
  });
  pad.hidden = false;

  const invalidPinError = form.querySelector("[data-invalid-kiosk-pin]");
  if (invalidPinError) {
    const descriptions = pin.getAttribute("aria-describedby");
    pin.setAttribute("aria-describedby", descriptions ? `${descriptions} ${invalidPinError.id}` : invalidPinError.id);
    pin.setAttribute("aria-invalid", "true");
    pin.focus();
  }
})();
