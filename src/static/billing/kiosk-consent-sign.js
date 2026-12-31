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
  const status = form.querySelector('[role="status"]');
  const accept = form.elements.accept;
  function sync() {
    form.elements.signature.value = JSON.stringify(strokes);
    submit.disabled = !!active || !strokes.length || !accept.checked;
    let hint;
    if (active && strokes.length && accept.checked) hint = "Bitte beende den Strich.";
    else if (!strokes.length) hint = accept.checked ? "Bitte unterschreibe noch." : "Bitte unterschreibe und bestätige die Fassung.";
    else hint = accept.checked ? "Bereit zum Einreichen." : "Bitte bestätige noch die Fassung.";
    if (status.textContent !== hint) status.textContent = hint;
  }

  // The 600×180 preview uses the same pen and one composited path per stroke.
  ctx.strokeStyle = "#171717";
  ctx.lineWidth = 2;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  function draw() {
    ctx.clearRect(0, 0, pad.width, pad.height);
    for (const stroke of active ? [...strokes, active] : strokes) {
      ctx.beginPath();
      for (const [x, y] of stroke) ctx.lineTo(x * pad.width / 1000, y * pad.height / 1000);
      ctx.stroke();
    }
  }

  function point(event) {
    const rect = pad.getBoundingClientRect();
    // object-fit: cover shows the paper's full height, cropping blank margins equally.
    const paperWidth = rect.height * pad.width / pad.height;
    const x = Math.max(0, Math.min(rect.width, event.clientX - rect.left));
    const norm = n => Math.max(0, Math.min(1000, Math.round(n * 1000)));
    return [norm(.5 + (x - rect.width / 2) / paperWidth), norm((event.clientY - rect.top) / rect.height)];
  }
  pad.addEventListener("pointerdown", event => {
    if (pointer !== null || event.button !== 0 || strokes.length >= 64 || points >= 1900) return;
    pointer = event.pointerId;
    pad.setPointerCapture(pointer);
    if (!strokes.length) {
      // Keep the visible area proportional when the viewport rotates mid-signature.
      const { width, height } = pad.getBoundingClientRect();
      pad.style.aspectRatio = `${width} / ${height}`;
      pad.style.maxWidth = `${width}px`;
      pad.style.height = "auto";
    }
    active = [point(event)];
    sync();
  });
  // Keep a fast stroke from swallowing the next tap on the checkbox.
  pad.addEventListener("touchmove", event => {
    if (active && event.cancelable) event.preventDefault();
  }, { passive: false });
  pad.addEventListener("pointermove", event => {
    if (pointer !== event.pointerId || active.length >= 256 || points + active.length >= 2000) return;
    const pos = point(event);
    const last = active[active.length - 1];
    if (pos[0] === last[0] && pos[1] === last[1]) return;
    active.push(pos);
    draw();
  });
  function finish() {
    pointer = null;
    active = null;
    if (!strokes.length) {
      pad.style.aspectRatio = "";
      pad.style.maxWidth = "";
      pad.style.height = "";
    }
    draw();
    sync();
  }
  pad.addEventListener("pointerup", event => {
    if (pointer !== event.pointerId) return;
    if (active.length >= 2) { strokes.push(active); points += active.length; }
    finish();
  });
  pad.addEventListener("lostpointercapture", event => {
    if (pointer === event.pointerId) finish();
  });
  form.querySelector("[data-clear]").addEventListener("click", () => {
    strokes.length = 0;
    points = 0;
    finish();
  });
  accept.addEventListener("change", sync);
  sync();
}
