(() => {
  const preview = document.querySelector("#branding-preview");
  const { display_name: name, logo } = preview.closest("form").elements;
  const original = preview.src;
  const showName = () => {
    preview.nextElementSibling.textContent = name.value.trim() || "CampTower";
  };
  showName();
  name.addEventListener("input", showName);
  logo.addEventListener("change", async () => {
    preview.src = original;
    const file = logo.files[0];
    if (!file || file.size > 2 * 1024 * 1024) return;
    const bytes = new Uint8Array(await file.slice(0, 4).arrayBuffer());
    const png = bytes.join() === "137,80,78,71";
    if (!png && !(bytes[0] === 255 && bytes[1] === 216 && bytes[2] === 255)) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (file === logo.files[0]) preview.src = reader.result;
    };
    reader.readAsDataURL(file.slice(0, file.size, png ? "image/png" : "image/jpeg"));
  });
})();
