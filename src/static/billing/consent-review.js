// The final card position depends on the responsive menu, fonts and preceding rows.
const resume = document.querySelector("[data-consent-review-resume]");
if (resume) {
  resume.focus({ preventScroll: true });
  const showDecision = () => {
    if (document.activeElement === resume) resume.scrollIntoView({ block: "start" });
  };
  showDecision();
  window.addEventListener("load", () => document.fonts.ready.then(showDecision), { once: true });
}

/* Read-only display of normalized signature strokes, never inserted as HTML. */
(() => {
  document.querySelectorAll("canvas[data-signature-source]").forEach((canvas) => {
    const data = document.getElementById(canvas.dataset.signatureSource);
    if (!data) return;
    const strokes = JSON.parse(data.textContent);
    const context = canvas.getContext("2d");
    if (!context || !Array.isArray(strokes)) return;
    context.strokeStyle = "#171717";
    context.lineWidth = 2;
    context.lineCap = "round";
    context.lineJoin = "round";
    strokes.forEach((stroke) => {
      context.beginPath();
      stroke.forEach(([x, y], index) => {
        const point = [x * canvas.width / 1000, y * canvas.height / 1000];
        if (index === 0) context.moveTo(...point);
        else context.lineTo(...point);
      });
      context.stroke();
    });
  });
})();

document.querySelectorAll("[data-consent-online-fields]").forEach((builder) => {
  const count = builder.querySelector('[name="field_count"]');
  const container = builder.querySelector("[data-consent-field-rows]");
  const template = builder.querySelector("[data-consent-field-template]");
  const rows = [...container.children];

  const syncRows = () => {
    const value = count.value === "" && !count.validity.badInput ? 0 : count.valueAsNumber;
    if (!Number.isInteger(value) || value < Number(count.min) || value > Number(count.max)) return;
    while (rows.length < value) {
      const index = rows.length;
      const row = template.content.firstElementChild.cloneNode(true);
      row.querySelector("legend").textContent = `Online-Feld ${index + 1}`;
      row.querySelectorAll("label, input, select").forEach((element) => {
        for (const attr of ["for", "id", "name"]) {
          if (element.hasAttribute(attr)) {
            element.setAttribute(attr, element.getAttribute(attr).replace("__INDEX__", String(index)));
          }
        }
        if (element.matches("label")) element.textContent = element.textContent.replace("__NUMBER__", String(index + 1));
      });
      rows.push(row);
      container.append(row);
    }
    rows.forEach((row, index) => {
      row.hidden = index >= value;
      row.disabled = row.hidden;
    });
  };

  count.addEventListener("input", syncRows);
  count.addEventListener("change", syncRows);
});
