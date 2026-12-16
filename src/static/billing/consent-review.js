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
