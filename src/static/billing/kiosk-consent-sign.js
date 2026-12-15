// Store only the visible normalized path for this form's declaration.
for (const form of document.querySelectorAll("[data-consent-sign]")) {
  const pad = form.querySelector("canvas");
  const ctx = pad.getContext("2d");
  if (!ctx || !window.PointerEvent) continue;
  form.hidden = false;
  const strokes = [];
  let active = null;
  let points = 0;
  let pointer = null;
  const submit = form.querySelector('[type="submit"]');
  function sync() {
    form.elements.signature.value = JSON.stringify(strokes);
    submit.disabled = !strokes.length || !form.elements.accept.checked;
  }
  function point(event) {
    const rect = pad.getBoundingClientRect();
    const norm = n => Math.max(0, Math.min(1000, Math.round(n * 1000)));
    return [norm((event.clientX - rect.left) / rect.width), norm((event.clientY - rect.top) / rect.height)];
  }
  pad.addEventListener("pointerdown", event => {
    if (pointer !== null || strokes.length >= 64 || points >= 1900) return;
    pointer = event.pointerId;
    pad.setPointerCapture(pointer);
    active = [point(event)];
    ctx.beginPath();
    ctx.moveTo(active[0][0] * pad.width / 1000, active[0][1] * pad.height / 1000);
  });
  pad.addEventListener("pointermove", event => {
    if (pointer !== event.pointerId || active.length >= 256 || points + active.length >= 2000) return;
    const pos = point(event);
    active.push(pos);
    ctx.lineTo(pos[0] * pad.width / 1000, pos[1] * pad.height / 1000);
    ctx.stroke();
  });
  pad.addEventListener("lostpointercapture", () => {
    if (active && active.length >= 2) { strokes.push(active); points += active.length; }
    pointer = null;
    active = null;
    sync();
  });
  form.querySelector("[data-clear]").addEventListener("click", () => {
    ctx.clearRect(0, 0, pad.width, pad.height);
    strokes.length = 0;
    points = 0;
    sync();
  });
  form.elements.accept.addEventListener("change", sync);
}
