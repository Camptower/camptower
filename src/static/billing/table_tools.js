(function initTableTools() {
  const SORT_ASCENDING = "ascending";
  const SORT_DESCENDING = "descending";
  const EMPTY_DISPLAY_VALUES = new Set(["", "-", "–", "Nicht angegeben"]);

  function isStaticRow(row) {
    const firstCell = row.children[0];
    return !firstCell || firstCell.hasAttribute("colspan");
  }

  function dataRows(tbody) {
    return Array.from(tbody.rows).filter((row) => !isStaticRow(row));
  }

  function parseGermanNumber(raw) {
    const cleaned = raw.replace(/[^0-9,.-]/g, "").replace(/\.(?=\d{3}(\D|$))/g, "").replace(",", ".");
    const value = Number.parseFloat(cleaned);
    return Number.isNaN(value) ? null : value;
  }

  function parseGermanDate(raw) {
    if (/^\d+$/.test(raw)) {
      // data-sort-value keys such as {{ value|date:"YmdHis" }}
      return Number.parseInt(raw, 10);
    }
    const match = raw.match(/(\d{1,2})\.(\d{1,2})\.(\d{4})(?:\D+?(\d{1,2}):(\d{2}))?/);
    if (!match) return null;
    const [, day, month, year, hour, minute] = match;
    return (
      Number(year) * 100000000 +
      Number(month) * 1000000 +
      Number(day) * 10000 +
      Number(hour || 0) * 100 +
      Number(minute || 0)
    );
  }

  function cellSortKey(row, columnIndex, sortType) {
    const cell = row.children[columnIndex];
    if (!cell) return null;
    const raw = (cell.dataset.sortValue ?? contentWithoutResponsiveLabels(cell)).trim();
    if (EMPTY_DISPLAY_VALUES.has(raw)) return null;
    if (sortType === "number") return parseGermanNumber(raw);
    if (sortType === "date") return parseGermanDate(raw);
    return raw;
  }

  function compareKeys(a, b, direction) {
    // Empty or unparseable cells sort last in both directions.
    if (a === null && b === null) return 0;
    if (a === null) return 1;
    if (b === null) return -1;
    let result;
    if (typeof a === "number" && typeof b === "number") {
      result = a - b;
    } else {
      result = String(a).localeCompare(String(b), "de", { sensitivity: "base", numeric: true });
    }
    return direction === SORT_DESCENDING ? -result : result;
  }

  function headerCells(table) {
    const headRow = table.tHead?.rows[0];
    return headRow ? Array.from(headRow.cells) : [];
  }

  function contentWithoutResponsiveLabels(element) {
    const clone = element.cloneNode(true);
    clone.querySelectorAll(".responsive-record-table__label").forEach((label) => label.remove());
    return clone.textContent;
  }

  function refreshResponsiveTableState() {
    const mobileLayout = window.matchMedia("(max-width: 900px)").matches;
    document.querySelectorAll("table.responsive-record-table").forEach((table) => {
      table.querySelectorAll("thead .table-sort-button").forEach((button) => {
        if (mobileLayout) button.tabIndex = -1;
        else button.removeAttribute("tabindex");
      });
    });

    document.querySelectorAll(".admin-table-scroll[role='region'], .table-responsive[role='region']").forEach((viewport) => {
      const table = viewport.querySelector("table");
      if (!table) return;
      const comparison = table.hasAttribute("data-row-identity");
      if (comparison) viewport.style.setProperty("--comparison-width", `${viewport.clientWidth}px`);
      const hasOverflow = table.scrollWidth > viewport.clientWidth + 1;
      viewport.tabIndex = hasOverflow ? 0 : -1;
      if (comparison) {
        viewport.dataset.hasHorizontalOverflow = String(hasOverflow);
      }
    });

    document.querySelectorAll("[data-scroll-viewport]").forEach((viewport) => {
      const table = viewport.querySelector("table");
      if (!table) return;
      const hasOverflow = table.scrollWidth > viewport.clientWidth + 1;
      viewport.dataset.hasHorizontalOverflow = String(hasOverflow);
      const hint = document.getElementById(viewport.dataset.scrollHintId);
      if (hint) {
        hint.hidden = !hasOverflow;
        if (hasOverflow) viewport.setAttribute("aria-describedby", hint.id);
        else viewport.removeAttribute("aria-describedby");
      }
    });
  }

  let refreshScheduled = false;
  function scheduleResponsiveTableState() {
    if (refreshScheduled) return;
    refreshScheduled = true;
    window.requestAnimationFrame(() => {
      refreshScheduled = false;
      refreshResponsiveTableState();
    });
  }

  function isSortableHeader(th) {
    if (th.dataset.sort === "none") return false;
    if (!th.textContent.trim()) return false;
    return !th.querySelector("input, button, a, select");
  }

  function setupTable(table) {
    const state = {
      table,
      originalRows: Array.from(table.tBodies).map((tbody) => ({ tbody, rows: dataRows(tbody) })),
      sortSelect: null,
      filterInput: null,
      countEl: null,
      totalRows: Array.from(table.tBodies).reduce((sum, tbody) => sum + dataRows(tbody).length, 0),
    };

    const sortable = table.hasAttribute("data-sortable");
    const filterable = table.hasAttribute("data-filterable");
    const responsive = table.classList.contains("responsive-record-table");
    const sortableHeaders = sortable ? headerCells(table).filter(isSortableHeader) : [];

    if (state.totalRows === 0 && table.closest(".camp-list-panel--empty")) {
      return;
    }

    if (sortable) {
      sortableHeaders.forEach((th) => enhanceHeader(state, th));
    }
    if (filterable || (sortable && responsive && sortableHeaders.length)) {
      buildToolbar(state, {
        withFilter: filterable,
        withSortSelect: sortable && responsive,
        sortableHeaders,
      });
    }
  }

  function enhanceHeader(state, th) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "table-sort-button";
    while (th.firstChild) {
      button.appendChild(th.firstChild);
    }
    th.appendChild(button);
    button.addEventListener("click", () => {
      const nextDirection = th.getAttribute("aria-sort") === SORT_ASCENDING ? SORT_DESCENDING : SORT_ASCENDING;
      applySort(state, th.cellIndex, nextDirection);
    });
  }

  function applySort(state, columnIndex, direction) {
    const table = state.table;
    const sortType = headerCells(table)[columnIndex]?.dataset.sortType || "text";

    Array.from(table.tBodies).forEach((tbody) => {
      const rows = dataRows(tbody);
      const staticRows = Array.from(tbody.rows).filter(isStaticRow);
      const keyed = rows.map((row) => ({ row, key: cellSortKey(row, columnIndex, sortType) }));
      keyed.sort((a, b) => compareKeys(a.key, b.key, direction));
      const fragment = document.createDocumentFragment();
      keyed.forEach((entry) => fragment.appendChild(entry.row));
      staticRows.forEach((row) => fragment.appendChild(row));
      tbody.appendChild(fragment);
    });

    headerCells(table).forEach((headerCell) => {
      if (headerCell.cellIndex === columnIndex) {
        headerCell.setAttribute("aria-sort", direction);
      } else {
        headerCell.removeAttribute("aria-sort");
      }
    });

    if (state.sortSelect) {
      const value = `${columnIndex}:${direction}`;
      if (state.sortSelect.value !== value) {
        state.sortSelect.value = value;
      }
    }
    scheduleResponsiveTableState();
  }

  function restoreOriginalOrder(state) {
    state.originalRows.forEach(({ tbody, rows }) => {
      const staticRows = Array.from(tbody.rows).filter(isStaticRow);
      const fragment = document.createDocumentFragment();
      rows.forEach((row) => fragment.appendChild(row));
      staticRows.forEach((row) => fragment.appendChild(row));
      tbody.appendChild(fragment);
    });
    headerCells(state.table).forEach((headerCell) => headerCell.removeAttribute("aria-sort"));
    scheduleResponsiveTableState();
  }

  function applyFilter(state) {
    const query = state.filterInput.value.trim().toLocaleLowerCase("de");
    let visible = 0;
    Array.from(state.table.tBodies).forEach((tbody) => {
      dataRows(tbody).forEach((row) => {
        const matches = !query || contentWithoutResponsiveLabels(row).toLocaleLowerCase("de").includes(query);
        row.hidden = !matches;
        if (matches) visible += 1;
      });
    });
    if (state.countEl) {
      state.countEl.hidden = !query;
      state.countEl.textContent = query ? `${visible} von ${state.totalRows} Zeilen` : "";
    }
    const emptyFilterEl = state.table.closest(".panel")?.querySelector("[data-table-empty-filter]");
    if (emptyFilterEl) {
      emptyFilterEl.hidden = !(query && visible === 0);
    }
    scheduleResponsiveTableState();
  }

  function buildToolbar(state, { withFilter, withSortSelect, sortableHeaders }) {
    const table = state.table;
    const toolbar = document.createElement("div");
    toolbar.className = "table-tools";
    const heading = table.closest(".finance-table-section")?.querySelector(":scope > .finance-table-heading");

    if (withFilter) {
      const label = document.createElement("label");
      label.className = "table-tools__filter";
      const labelText = document.createElement("span");
      labelText.textContent = table.dataset.filterLabel || "Filtern";
      if (heading && table.dataset.filterLabel) labelText.className = "sr-only";
      label.appendChild(labelText);
      const input = document.createElement("input");
      input.type = "search";
      input.placeholder = table.dataset.filterPlaceholder || table.dataset.filterLabel || "Zeilen filtern …";
      label.appendChild(input);
      toolbar.appendChild(label);
      state.filterInput = input;
      input.addEventListener("input", () => applyFilter(state));

      const count = document.createElement("p");
      count.className = "table-tools__count";
      count.setAttribute("aria-live", "polite");
      count.hidden = true;
      state.countEl = count;
      toolbar.appendChild(count);
    }

    if (withSortSelect) {
      const label = document.createElement("label");
      label.className = "table-tools__sort";
      label.append("Sortieren ");
      const select = document.createElement("select");
      const defaultOption = document.createElement("option");
      defaultOption.value = "";
      defaultOption.textContent = "Standard";
      select.appendChild(defaultOption);
      sortableHeaders.forEach((th) => {
        const name = th.textContent.trim();
        [
          [SORT_ASCENDING, "aufsteigend"],
          [SORT_DESCENDING, "absteigend"],
        ].forEach(([direction, wording]) => {
          const option = document.createElement("option");
          option.value = `${th.cellIndex}:${direction}`;
          option.textContent = `${name} (${wording})`;
          select.appendChild(option);
        });
      });
      label.appendChild(select);
      toolbar.appendChild(label);
      state.sortSelect = select;
      select.addEventListener("change", () => {
        if (!select.value) {
          restoreOriginalOrder(state);
          return;
        }
        const [columnIndex, direction] = select.value.split(":");
        applySort(state, Number(columnIndex), direction);
      });
    }

    if (heading) {
      heading.appendChild(toolbar);
    } else {
      const anchor = table.closest(".admin-table-scroll, .table-responsive, .kiosk-table__wrapper") ?? table;
      anchor.before(toolbar);
    }
  }

  // Native focus scrolling can leave a control behind the sticky first cell.
  // Measure the actual column after the browser has moved the viewport.
  function revealComparisonControl(event) {
    const target = event.target;
    const cell = target.closest("th, td");
    if (!cell) return;
    const table = event.currentTarget;
    const viewport = table.parentElement;
    requestAnimationFrame(() => {
      if (document.activeElement !== target || !viewport.offsetWidth) return;
      const bounds = viewport.getBoundingClientRect();
      const box = target.getBoundingClientRect();
      // Rects include CSS zoom, scrollLeft and the focus ring use layout pixels.
      const scale = bounds.width / viewport.offsetWidth;
      const gap = 5; // 3px outline plus its 2px offset
      // Native scrolling can leave stacked rows and multiline meal plans
      // partly behind the fixed mobile bar, especially at high zoom.
      const mealPlan = target.matches(".meal-plan-cell textarea");
      if ((table.dataset.money === "record" || mealPlan) && target.matches(":focus-visible")) {
        const bar = document.querySelector(".admin-bottom-nav")?.getBoundingClientRect();
        if (bar?.height && box.bottom + gap * scale > bar.top) {
          window.scrollBy({ top: Math.ceil(box.bottom + gap * scale - bar.top), behavior: "instant" });
        }
      }
      if (!cell.cellIndex) return;
      const first = cell.parentElement.cells[0].getBoundingClientRect();
      const start = (box.left - first.right) / scale;
      const end = (bounds.right - box.right) / scale - viewport.clientLeft;
      if (start < gap) viewport.scrollLeft += start - gap;
      else if (end < gap) viewport.scrollLeft += gap - end;
    });
  }

  document.querySelectorAll("table[data-sortable], table[data-filterable]").forEach(setupTable);
  window.addEventListener("resize", scheduleResponsiveTableState, { passive: true });
  const comparisonTables = document.querySelectorAll(".admin-table-scroll > table[data-row-identity]");
  if (comparisonTables.length) {
    comparisonTables.forEach(table => table.addEventListener("focusin", revealComparisonControl));
    // Table content and its container may resize independently of the window
    // (for example after loading a webfont or when a panel changes size).
    if (typeof ResizeObserver === "function") {
      const observer = new ResizeObserver(scheduleResponsiveTableState);
      comparisonTables.forEach(table => {
        observer.observe(table);
        observer.observe(table.parentElement);
      });
    }
    document.fonts?.ready.then(scheduleResponsiveTableState);
  }
  scheduleResponsiveTableState();
})();
