(() => {
  // The calendar includes buffer nights on both sides. Keep them reachable
  // but start at the first night of a stay, even on a narrow phone.
  const matrix = document.querySelector(".attendance-matrix-scroll");
  if (matrix) {
    const rows = matrix.querySelectorAll("tbody tr");
    let firstNight;
    for (const row of rows) {
      const night = row.querySelector('td[data-status]:not([data-status="disabled"])');
      if (night && (!firstNight || night.cellIndex < firstNight.cellIndex)) firstNight = night;
    }
    if (firstNight && !matrix.scrollLeft) {
      const firstDate = matrix.querySelector("thead th:nth-child(2)");
      matrix.scrollLeft = firstNight.getBoundingClientRect().left - firstDate.getBoundingClientRect().left;
    }
    return;
  }

  const search = document.querySelector(".attendance-search");
  if (!search) return;
  const input = search.querySelector("input");
  const result = search.querySelector('[role="status"]');
  const cards = Array.from(document.querySelectorAll(".attendance-person-card"), (card) => ({
    card,
    text: Array.from(card.querySelectorAll("h2, .attendance-night, .attendance-notes li"),
      (node) => node.textContent.trim()).join(" ").toLocaleLowerCase("de"),
  }));
  function filter() {
    const query = input.value.trim().toLocaleLowerCase("de");
    let matches = 0;
    for (const { card, text } of cards) {
      card.hidden = !text.includes(query);
      if (!card.hidden) matches++;
    }
    const unit = cards.length === 1 ? "Person" : "Personen";
    result.textContent = !query ? "" : matches ? `${matches} von ${cards.length} ${unit}` : "Keine passende Person gefunden.";
  }
  search.hidden = false;
  input.addEventListener("input", filter);
  filter();
})();
