(() => {
  // The server-rendered select remains the only submitted value, even with JavaScript.
  const picker = document.querySelector("[data-subject-picker]");
  if (!picker) return;
  const select = picker.querySelector("select");
  const combo = picker.querySelector(".guardian-combo");
  const input = combo.querySelector("input");
  const toggle = combo.querySelector("button");
  const list = combo.querySelector('[role="listbox"]');
  const status = combo.querySelector('[role="status"]');
  const choices = [...select.options].filter(option => option.value);
  let active = -1;

  function highlight(index) {
    const options = list.children;
    if (active >= 0) options[active].setAttribute("aria-selected", "false");
    active = index;
    if (index < 0) {
      input.removeAttribute("aria-activedescendant");
      return;
    }
    const option = options[index];
    option.setAttribute("aria-selected", "true");
    input.setAttribute("aria-activedescendant", option.id);
    option.scrollIntoView({ block: "nearest", behavior: "instant" });
  }

  function close() {
    highlight(-1);
    list.hidden = true;
    input.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-label", "Namensliste öffnen");
    const selected = select.value ? select.selectedOptions[0].text : "";
    if (status.textContent !== selected) status.textContent = selected;
  }

  function show(query = "") {
    highlight(-1);
    const words = query.trim().toLocaleLowerCase("de").split(/\s+/);
    const matches = choices.filter(choice => {
      const label = choice.text.toLocaleLowerCase("de");
      return words.every(word => label.includes(word));
    });
    list.replaceChildren(...matches.map(choice => {
      const option = document.createElement("div");
      option.id = "subject-option-" + choice.index;
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", "false");
      option.dataset.value = choice.value;
      option.textContent = choice.text;
      return option;
    }));
    list.hidden = !matches.length;
    list.scrollTop = 0;
    input.setAttribute("aria-expanded", String(!list.hidden));
    toggle.setAttribute("aria-label", list.hidden ? "Namensliste öffnen" : "Namensliste schließen");
    status.textContent = matches.length ? matches.length + " Treffer" : "Keine Treffer. Bitte den Namen prüfen.";
    if (!list.hidden) list.scrollIntoView({ block: "nearest", behavior: "instant" });
  }

  function choose(option) {
    select.value = option.dataset.value;
    input.value = option.textContent;
    input.setCustomValidity("");
    input.focus({ preventScroll: true });
    input.setSelectionRange(0, 0);
    close();
  }

  input.addEventListener("input", () => {
    select.value = "";
    input.setCustomValidity("Bitte ein Kind aus der Liste auswählen.");
    show(input.value);
  });
  input.addEventListener("click", () => {
    if (list.hidden) show(select.value ? "" : input.value);
  });
  input.addEventListener("keydown", event => {
    if (event.isComposing) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (list.hidden) show(select.value ? "" : input.value);
      const count = list.childElementCount;
      if (!count) return;
      const next = event.key === "ArrowDown" ? active + 1 : (active < 0 ? count - 1 : active - 1);
      highlight((next + count) % count);
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (!list.hidden && active >= 0) choose(list.children[active]);
    } else if (event.key === "Escape") {
      event.preventDefault();
      close();
    } else if (event.key === "Tab") {
      close();
    }
  });
  toggle.addEventListener("click", () => {
    input.focus({ preventScroll: true });
    if (list.hidden) show();
    else close();
  });
  list.addEventListener("mousedown", event => event.preventDefault());
  list.addEventListener("click", event => {
    const option = event.target.closest('[role="option"]');
    if (option) choose(option);
  });
  // Close after activation so collapsing the inline list cannot move the intended pointer target.
  document.addEventListener("click", event => {
    if (!picker.contains(event.target)) close();
  });

  input.value = select.value ? select.selectedOptions[0].text : "";
  input.required = select.required;
  select.required = false;
  select.hidden = true;
  picker.querySelector("label").htmlFor = input.id;
  for (const attr of ["aria-invalid", "aria-describedby"]) {
    if (select.hasAttribute(attr)) input.setAttribute(attr, select.getAttribute(attr));
  }
  combo.hidden = false;
  close();
  if (select.autofocus) input.focus();
})();
