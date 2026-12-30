// Installed personal PWA only. Never intercept, store or replay an arbitrary form.
(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const screen = byId("shift-plan");
  const link = byId("shift-sync-link");
  // An Android app can open an ordinary tab. Its referrer is no installation signal.
  const installed = matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  const history = new Map();
  const labels = new Map();
  let selected, current, available;
  let initialized = false;
  let authenticated = false;
  let rerun = false;
  let leaving = false;
  const encoder = new TextEncoder();
  const lifetime = new AbortController();
  const name = "camptower-private-shifts-v1";
  const stamp = new Intl.DateTimeFormat("de-DE", {
    timeZone: "Europe/Berlin", day: "2-digit", month: "2-digit", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
  const berlinDay = new Intl.DateTimeFormat("de-DE", { timeZone: "Europe/Berlin" });
  let active, owner, retryTimer, expiryTimer;
  let delay = 4000;
  let busy = false;
  let stopped = false;
  let connection = "Prüfung";
  let pending = "";

  function hex(bytes) {
    return Array.from(new Uint8Array(bytes), x => x.toString(16).padStart(2, "0")).join("");
  }

  function key(raw, algorithm, usage) {
    if (!/^[0-9a-f]{64}$/.test(raw)) throw new Error("key");
    const bytes = Uint8Array.from(raw.match(/../g), x => parseInt(x, 16));
    return crypto.subtle.importKey("raw", bytes, algorithm, false, [usage]);
  }

  // Resolve only after the transaction completes, including structured cloning of CryptoKey.
  function storage(ownerKey, value) {
    return new Promise((resolve, reject) => {
      const open = indexedDB.open(name, 1);
      open.onupgradeneeded = () => open.result.createObjectStore("day");
      open.onerror = open.onblocked = () => reject(new Error("storage"));
      open.onsuccess = () => {
        const db = open.result;
        try {
          const tx = db.transaction("day", value === undefined ? "readonly" : "readwrite");
          const store = tx.objectStore("day");
          const request = value === undefined
            ? (ownerKey ? store.get(ownerKey) : store.getAll())
            : (value ? store.put(value, ownerKey) : store.delete(ownerKey));
          tx.oncomplete = () => resolve(request.result);
          tx.onabort = () => reject(new Error("storage"));
        } catch (error) {
          reject(error);
        } finally {
          db.close();
        }
      };
    });
  }

  async function api(action, csrf, body) {
    if (stopped || leaving) throw new Error("login");
    const response = await fetch(`/kiosk/offline/v1/${action}/`, {
      method: body ? "POST" : "GET",
      credentials: "same-origin", cache: "no-store", redirect: "manual",
      signal: AbortSignal.any([lifetime.signal, AbortSignal.timeout(8000)]),
      headers: body ? { "Content-Type": "application/json", "X-CSRFToken": csrf } : {},
      body: body && JSON.stringify(body),
    }).catch(() => { throw new Error("network"); });
    if (response.headers.has("X-CampTower-Notice")) throw new Error("denied");
    if (response.status === 429 && action === "catalog") throw new Error("limit");
    if (response.status >= 500 || response.status === 429) throw new Error("network");
    if (response.status === 403 && response.headers.get("Content-Type") === "application/json") {
      throw new Error("denied");
    }
    if (response.type === "opaqueredirect" || response.redirected || [401, 403].includes(response.status)
        || !response.headers.get("Content-Type")?.startsWith("application/json")) throw new Error("login");
    const result = await response.json();
    if (stopped || leaving || response.status !== 200 || result.schema !== 1) throw new Error("invalid");
    return result;
  }

  async function command(context, row, action, choice = "") {
    if (context.owner !== row.owner || stopped || leaving) throw new Error("login");
    const operation = row.operation;
    const token = await api("challenge", context.csrf, { operation });
    if (token.operation !== operation || !/^[0-9a-f]{32}$/.test(token.challenge)) throw new Error("invalid");
    const challenge = token.challenge;
    const message = encoder.encode(`1:${operation}:${challenge}:${action}:${choice}`);
    const proof = hex(await crypto.subtle.sign("HMAC", row.device, message));
    if (stopped || leaving) throw new Error("login");
    const result = await api(action, context.csrf, { operation, challenge, proof, choice });
    if (result.operation !== operation) throw new Error("invalid");
    return result;
  }

  function setText(element, value) {
    // Retries with the same result must not trigger the live region again.
    if (element.textContent !== value) element.textContent = value;
  }

  function indicator(label, title) {
    const text = pending ? `${label} · ${pending}` : label;
    const target = screen ? byId("connection") : link?.isConnected ? link : byId("offline-shift-link");
    if (!target) return;
    target.toggleAttribute("data-ready", label === "Online" && !pending);
    setText(target, screen ? text : `Buchungen · ${pending || label !== "Online" ? text : title}`);
    if (!screen && link?.isConnected) link.parentElement.hidden = false;
  }

  function offlineLabel() {
    if (pending) return "Offline";
    if (valid()) return "Offline · Anfragen lokal speicherbar";
    return active ? "Offline · nur gespeicherte Daten" : "Offline · nur Notfallhilfe";
  }

  function status(title, detail, actions = [], kind = "", label = connection) {
    if (stopped || leaving) return;
    if (label === "Offline") label = offlineLabel();
    indicator(label, title);
    if (!screen) return;
    const summary = [label === title ? "" : label, pending].filter(Boolean).join(" · ");
    setText(byId("connection-announcement"), summary ? summary + ". " : "");
    setText(byId("result"), title);
    byId("result").parentElement.dataset.kind = kind;
    setText(byId("detail"), detail);
    for (const id of ["retry", "cancel", "sign-in"]) byId(id).hidden = !actions.includes(id);
    byId("request").hidden = !valid();
  }

  function forget() {
    active = null;
    available = null;
    selected = null;
    clearTimeout(expiryTimer);
    if (!screen) return;
    byId("request").hidden = true;
    byId("options").replaceChildren();
    byId("today").hidden = true;
    byId("pending").hidden = true;
    byId("history").hidden = true;
    byId("receipts").replaceChildren();
    byId("outbox").replaceChildren();
  }

  function sameDay(time) {
    return Number.isFinite(time) && berlinDay.format(new Date(time)) === berlinDay.format(Date.now());
  }

  function valid() {
    if (!active || !active.remaining || available?.length === 0 || !sameDay(active.time)) return false;
    const elapsed = performance.now() - active.started;
    return elapsed >= 0 && elapsed < active.duration && Math.abs(Date.now() - active.wall - elapsed) < 2000;
  }

  function read(record) {
    if (!record || record.queue) return record;
    // Keep an outstanding encrypted request from the previous test build status-capable.
    const { owner, saved, logoutTag, operation, device, iv, box, digest, cancelled } = record;
    const queue = digest ? [{ owner, operation, device, iv, box, digest, cancelled, legacy: true }] : [];
    return { owner, saved, logoutTag, plan: null, tickets: [], queue, receipts: [] };
  }

  function blank(context) {
    return { owner: context.owner, saved: Date.parse(context.server_time), logoutTag: context.logout_tag,
      plan: null, tickets: [], queue: [], receipts: [] };
  }

  function updateCount(row) {
    const count = row?.queue.length || 0;
    pending = count > 1 ? `${count} Anfragen offen`
      : count === 1 ? (row.queue[0].cancelled ? "1 Abbruch offen" : "1 Anfrage offen") : "";
  }

  function price(item) {
    return item[4] ? `${item[4].replace(".", ",")}\u00a0€` : "";
  }

  function description(item) {
    const [, label, detail, day] = item;
    if (item[0] === "drink") return `${detail} ${label}`;
    const when = item[0] === "meal" ? ` · ${day.slice(8)}.${day.slice(5, 7)}.` : "";
    return `${label} · ${detail}${when}`;
  }

  async function reference(catalog, item) {
    const content = encoder.encode(JSON.stringify([catalog, ...item]));
    return hex(await crypto.subtle.digest("SHA-256", content)).slice(0, 32);
  }

  function resetChoice() {
    selected = null;
    if (!screen) return;
    const checked = byId("options").querySelector("input:checked");
    if (checked) checked.checked = false;
    byId("request").disabled = true;
    setText(byId("request"), "Angebot auswählen");
  }

  function showDay(row, force = false) {
    const plan = row?.plan;
    if (!plan || !sameDay(plan.time)) return forget();
    // Device time limits local use only. A receipt can never be backdated by this clock.
    const elapsed = Date.now() - plan.wall;
    if (elapsed < -2000 || elapsed >= plan.until - plan.time) return forget();
    if (active?.catalog === plan.catalog && !force) {
      active.remaining = row.tickets.length;
      return;
    }
    clearTimeout(expiryTimer);
    active = { ...plan, started: performance.now(), wall: Date.now(),
      duration: plan.until - plan.time - Math.max(elapsed, 0), remaining: row.tickets.length };
    expiryTimer = setTimeout(expire, active.duration);
    if (!screen) return;
    resetChoice();
    setText(byId("as-of"), `Stand ${stamp.format(plan.time)} Uhr · Preise und Plätze können sich ändern.`);
    const group = byId("options");
    group.replaceChildren();
    const groups = { drink: "Getränke", meal: "Essen", shift: "Dienste" };
    let last;
    plan.items.forEach((item, index) => {
      const kind = item[0];
      if (kind !== last) {
        const heading = document.createElement("h3");
        heading.textContent = groups[kind];
        group.append(heading);
        last = kind;
      }
      const selectable = row.tickets.length && (!available || available.includes(index));
      const option = document.createElement(selectable ? "label" : "div");
      option.className = "shift-option";
      if (selectable) {
        const radio = document.createElement("input");
        radio.type = "radio";
        radio.name = "booking";
        radio.value = String(index);
        option.append(radio);
      }
      const label = document.createElement("strong");
      label.textContent = description(item);
      const amount = document.createElement("span");
      amount.textContent = price(item);
      option.append(label, amount);
      group.append(option);
    });
    byId("today").hidden = !plan.items.length;
    setText(byId("deadline"), active.remaining
      ? `Abgleich bis ${stamp.format(plan.until)} Uhr. Frühere Sperren und Dienstbeginn gelten. Nur der Server bestätigt.`
      : "Alle Anfragen für diesen Stand sind ausgeschöpft. Bitte bei Verbindung abgleichen.");
  }

  function expire() {
    forget();
    updateCount(current);
    status("Offline-Stand abgelaufen", "Bitte verbinde dich erneut. Offene Anfragen werden zuerst geprüft.", ["retry"], "warning");
  }

  async function refresh(context, row) {
    const cache = await caches.match("/kiosk/offline/", { cacheName: (screen || link).dataset.cache });
    const worker = navigator.serviceWorker.controller;
    if (!worker || new URL(worker.scriptURL).pathname !== document.documentElement.dataset.pwaWorker
        || cache?.headers.get("X-CampTower-Shell") !== "private-v2") {
      throw new Error("worker");
    }
    const wall = Date.now();
    const known = row.plan && row.tickets.length ? row.plan.catalog : null;
    const result = await api("catalog", context.csrf, known ? { known } : {});
    if (result.owner !== context.owner || result.logout_tag !== context.logout_tag
        || !/^[0-9a-f]{32}$/.test(result.catalog) || !Array.isArray(result.items)
        || !Array.isArray(result.available) || !Array.isArray(result.tickets)
        || result.tickets.length > 12 || result.items.length > 64) throw new Error("invalid");
    const time = Date.parse(result.server_time);
    const until = Date.parse(result.expires_at);
    if (!sameDay(time) || !Number.isFinite(until) || until <= time || until - time > 25 * 3600000) {
      throw new Error("clock");
    }
    const { catalog, items } = result;
    if (items.some(item => !Array.isArray(item) || item.length !== 5 || item.some(x => typeof x !== "string")
        || !["drink", "meal", "shift"].includes(item[0]) || !/^\d{4}-\d{2}-\d{2}$/.test(item[3])
        || (item[0] === "shift" ? item[4] !== "" : !/^\d{1,8}\.\d{2}$/.test(item[4])))) throw new Error("invalid");
    const refs = await Promise.all(items.map(item => reference(catalog, item)));
    const indexes = result.available.map(ref => refs.indexOf(ref));
    if (indexes.includes(-1)) throw new Error("invalid");
    if (result.unchanged && (catalog !== known || result.tickets.length)) throw new Error("invalid");
    const tickets = result.unchanged ? row.tickets : await Promise.all(result.tickets.map(async token => {
      if (!/^[0-9a-f]{32}$/.test(token.operation)) throw new Error("invalid");
      const device = await key(token.device_key, { name: "HMAC", hash: "SHA-256" }, "sign");
      const seal = await key(token.data_key, "AES-GCM", "encrypt");
      return { operation: token.operation, device, seal };
    }));
    if (new Set(tickets.map(t => t.operation)).size !== tickets.length || stopped || leaving) throw new Error("invalid");
    const updated = { ...row, plan: { time, until, wall, items, catalog }, saved: time, tickets, logoutTag: result.logout_tag };
    await storage(context.owner, updated);
    const check = await storage(context.owner);
    if (check?.plan?.catalog !== catalog || check.tickets.some(t => t.device?.extractable !== false
        || t.seal?.extractable !== false || t.seal.usages.join() !== "encrypt")) throw new Error("storage");
    available = indexes; // Availability can hint at an assignment. Keep it in memory only.
    showDay(check, true);
    return check;
  }

  function cipher(ticket, iv) {
    return { name: "AES-GCM", iv, additionalData: encoder.encode(`1:${ticket.owner}:${ticket.operation}`) };
  }

  async function binding(ticket, choice) {
    if (ticket.legacy) return hex(await crypto.subtle.digest("SHA-256", encoder.encode(choice)));
    return hex(await crypto.subtle.sign("HMAC", ticket.device, encoder.encode(`receipt:${ticket.operation}:${choice}`)));
  }

  async function enqueue(row) {
    const intent = selected;
    if (!intent || !valid() || !row?.plan || row.plan.catalog !== intent.catalog
        || row.tickets[0]?.operation !== intent.operation || row.owner !== owner
        || JSON.stringify(row.plan.items[intent.index]) !== JSON.stringify(intent.item)) throw new Error("expired");
    const choice = await reference(intent.catalog, intent.item);
    const { device, operation, seal } = row.tickets[0];
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const ticket = { owner, operation, device, catalog: intent.catalog };
    const box = await crypto.subtle.encrypt(cipher(ticket, iv), seal, encoder.encode(choice));
    const digest = await binding(ticket, choice);
    if (!valid() || stopped || leaving) throw new Error("expired");
    const queued = { ...ticket, iv, box, digest };
    // Removing the slot and inserting its ciphertext is one IDB transaction.
    await storage(owner, { ...row, tickets: row.tickets.slice(1), queue: [...row.queue, queued] });
    const check = await storage(owner);
    if (!check?.queue.some(t => t.operation === operation && t.box instanceof ArrayBuffer)) throw new Error("storage");
    labels.set(operation, intent.item);
    resetChoice();
    showDay(check, !check.tickets.length);
    updateCount(check);
    showLists(check);
    status("Auf diesem Gerät gespeichert", "Noch nicht gebucht. Der Abgleich startet bei Verbindung.", ["retry"]);
    return check;
  }

  function receiptText(result) {
    if (result.state === "aborted") return "Anfrage abgebrochen";
    if (result.state === "conflict") {
      return {
        shift_changed: "Dienst nicht mehr verfügbar", meal_closed: "Essen gesperrt",
        existing_meal: "Essen bereits bearbeitet", offer_changed: "Angebot geändert",
      }[result.reason] || "Konflikt";
    }
    return { meal: "Essen gebucht", drink: "Getränk gebucht", shift: "Dienst übernommen" }[result.kind];
  }

  function showLists(row) {
    if (!screen || stopped || leaving) return;
    byId("outbox").replaceChildren(...row.queue.map(ticket => {
      const li = document.createElement("li");
      const item = labels.get(ticket.operation);
      const short = ticket.operation.slice(-6);
      li.textContent = `${item ? description(item) : "Anfrage"} · ${short} · ${ticket.cancelled ? "Abbruch offen" : "offen"}`;
      if (row.queue.length > 1 && !ticket.cancelled && (authenticated || labels.has(ticket.operation))) {
        const cancel = document.createElement("button");
        cancel.type = "button";
        cancel.className = "button button-secondary";
        cancel.textContent = "Abbrechen";
        cancel.setAttribute("aria-label", `Anfrage ${short} abbrechen`);
        cancel.addEventListener("click", () => run("cancel", ticket.operation));
        li.append(cancel);
      }
      return li;
    }));
    byId("pending").hidden = !row.queue.length;
    const verified = row.receipts.map(ticket => history.get(ticket.operation)).filter(Boolean);
    byId("receipts").replaceChildren(...verified.map(result => {
      const li = document.createElement("li");
      const title = document.createElement("strong");
      title.textContent = receiptText(result);
      const subtitle = document.createElement("span");
      subtitle.textContent = [result.item && description(result.item), result.item && price(result.item),
        stamp.format(Date.parse(result.resolved_at)) + " Uhr", result.operation.slice(-6)].filter(Boolean).join(" · ");
      li.dataset.state = result.state;
      li.append(title, subtitle);
      return li;
    }));
    byId("history").hidden = !verified.length;
  }

  async function reconcile(context, ticket) {
    // Ask first even after lost responses, a browser restart, or a requested cancellation.
    let result = await command(context, ticket, "status");
    if (ticket.cancelled && ["review", "prepared"].includes(result.state)) {
      result = await command(context, ticket, "abort");
    } else if (result.state === "prepared" && ticket.box) {
      const dataKey = await key(result.data_key, "AES-GCM", "decrypt");
      const plain = await crypto.subtle.decrypt(cipher(ticket, ticket.iv), dataKey, ticket.box);
      const choice = new TextDecoder().decode(plain);
      if (!/^[0-9a-f]{32}$/.test(choice) || await binding(ticket, choice) !== ticket.digest) throw new Error("invalid");
      result = await command(context, ticket, "claim", choice);
    }
    if (["prepared", "review"].includes(result.state)) return null;
    if (!Number.isFinite(Date.parse(result.resolved_at))) throw new Error("invalid");
    if (result.state === "aborted") {
      if (result.choice !== "") throw new Error("invalid");
    } else if (!["committed", "conflict"].includes(result.state) || !/^[0-9a-f]{32}$/.test(result.choice)
        || await binding(ticket, result.choice) !== ticket.digest
        || (!ticket.legacy && (result.item?.[0] !== result.kind
          || await reference(ticket.catalog, result.item) !== result.choice))) {
      throw new Error("invalid");
    }
    history.set(ticket.operation, result);
    labels.delete(ticket.operation);
    return result;
  }

  function retryLater(online = false) {
    if (stopped || leaving) return;
    clearTimeout(retryTimer);
    retryTimer = setTimeout(() => run("sync"), online ? 30000 : delay + Math.random() * 500);
    delay = online ? 4000 : Math.min(60000, delay * 2);
  }

  async function suspend(row, logout = false) {
    if (!row) return;
    const queue = logout ? row.queue.map(ticket => ({ ...ticket, box: null, iv: null })) : row.queue;
    const receipts = logout ? [] : row.receipts;
    const sealed = { ...row, plan: null, tickets: [], queue, receipts };
    await storage(row.owner, queue.length || receipts.length ? sealed : null);
  }

  function cancelActions(row) {
    return row.queue.length === 1 && !row.queue[0].cancelled
      && (authenticated || labels.has(row.queue[0].operation)) ? ["retry", "cancel"] : ["retry"];
  }

  function report(row) {
    showLists(row);
    if (row.queue.length) {
      status("Bestätigung abgelaufen", "Noch offen. Prüfe den Stand online oder brich die Anfrage ab. Es wird nichts nachträglich gebucht.",
        cancelActions(row), "warning");
      return;
    }
    const results = row.receipts.map(ticket => history.get(ticket.operation)).filter(Boolean);
    const conflicts = results.filter(r => r.state === "conflict").length;
    const confirmed = results.filter(r => r.state === "committed").length;
    if (results.length) {
      const title = results.length === 1 ? receiptText(results[0]) : conflicts
        ? `${confirmed} bestätigt · ${conflicts} im Konflikt`
        : confirmed === results.length ? `${confirmed} Anfragen bestätigt` : "Anfragen abgeglichen";
      const detail = conflicts
        ? "Bei Konflikten wurde nichts gebucht. Prüfe das aktuelle Angebot oder wende dich an die Lagerleitung."
        : confirmed ? "Der Server hat die Buchung bestätigt. Prüfe bei späteren Änderungen den aktuellen Stand."
          : "Für abgebrochene Anfragen wurde nichts gebucht.";
      status(title, detail, ["retry"], conflicts ? "warning" : "success");
    } else if (row.receipts.length) {
      status("Ergebnisse ansehen", "Beim Öffnen werden die Belege geprüft.", ["retry"]);
    } else if (!row.plan?.items.length || !valid()) {
      status("Keine passenden Angebote", "Zurzeit steht keine weitere Anfrage zur Verfügung.", ["retry"]);
    } else {
      status("Offline bereit", "Wähle ein Angebot für dich. Erst nach deiner Bestätigung sendet die App die Anfrage automatisch.", ["retry"]);
    }
  }

  async function syncQueue(context, row) {
    if (row.queue.length) {
      status("CampTower prüft den Vorgang", "Erst die Antwort bestätigt den Ausgang.", [], "", "Abgleich läuft");
    }
    for (const ticket of row.queue.slice()) {
      const result = await reconcile(context, ticket);
      if (!result) continue;
      const receipt = { owner: row.owner, operation: ticket.operation, device: ticket.device, legacy: ticket.legacy,
        catalog: ticket.catalog, digest: ticket.digest, resolved: Date.parse(result.resolved_at) };
      row.queue = row.queue.filter(t => t.operation !== ticket.operation);
      row.receipts = [...row.receipts, receipt];
      // Only a matching server receipt retires the corresponding ciphertext.
      await storage(row.owner, row);
      updateCount(row);
      showLists(row);
    }
    if (!screen) return;
    for (const receipt of row.receipts) {
      if (!history.has(receipt.operation) && !await reconcile(context, receipt)) throw new Error("invalid");
    }
  }

  function offline(row) {
    connection = "Offline";
    if (row?.plan && !active) showDay(row);
    if (row) showLists(row);
    if (row?.queue.length) {
      const cancelling = row.queue.every(ticket => ticket.cancelled);
      status(cancelling ? "Abbruch offen" : "Ergebnis offen",
        "Auf diesem Gerät gespeichert. Bei Verbindung prüft CampTower den Stand. Bitte nicht erneut buchen.",
        cancelActions(row), "warning");
    } else if (valid()) {
      status("Offline bereit", "Deine Anfrage bleibt auf diesem Gerät und wird bei Verbindung automatisch gesendet.", ["retry"]);
    } else {
      status("Keine Internetverbindung", "Es liegen keine nutzbaren Angebote vor. Bitte nutze bei Bedarf die Notfallkarte.", ["retry"], "warning");
    }
    // If only the API is down, preserve the reachable home page and its logout.
    // The persistent link opens the local view, never an old POST.
    retryLater();
  }

  async function process(action, operation) {
    if (stopped || leaving) return;
    const rows = (await storage()).map(read);
    // The only cold, offline projection is the single active neutral catalog.
    // Previously used accounts retain no plan and never supply a default destination.
    const candidates = rows.filter(r => r.plan && (!link || r.logoutTag === link.dataset.logoutTag));
    current = owner ? rows.find(r => r.owner === owner) : candidates.length === 1 ? candidates[0] : null;
    if (current) owner = current.owner;
    if (active && (active.catalog !== current?.plan?.catalog || active.remaining !== current.tickets.length)) {
      // Another window refreshed the offers or consumed a ticket. Never overwrite
      // its newer row or transfer a confirmation to another price / operation.
      forget();
      initialized = false;
      if (action === "request") {
        updateCount(current);
        showDay(current);
        if (current) showLists(current);
        status("Stand geändert", "Deine Auswahl wurde nicht gespeichert. Bitte prüfe das aktuelle Angebot.",
          ["retry"], "warning");
        retryLater();
        return;
      }
    }
    if (active && !valid() && active.remaining && available?.length !== 0) {
      expire();
      if (current) await suspend(current);
      retryLater();
      return;
    }
    updateCount(current);
    if (action === "request") current = await enqueue(current);
    if (action === "cancel") {
      const ticket = current?.queue.find(t => t.operation === operation);
      if (!ticket) throw new Error("expired");
      ticket.cancelled = true;
      ticket.box = null;
      ticket.iv = null;
      await storage(owner, current);
      labels.delete(operation);
      updateCount(current);
    }
    if (action === "dismiss" && current && authenticated) {
      current.receipts = current.receipts.filter(t => !history.has(t.operation));
      await storage(owner, current);
      history.clear();
      showLists(current);
    }
    // Local confirmation must not wait for another network timeout. The open
    // page continues probing the origin even if the OS stays connected to Wi-Fi.
    if (connection === "Offline" && (action === "request" || action === "cancel")) {
      offline(current);
      return;
    }

    try {
      const context = await api("context");
      if (!/^[0-9a-f]{64}$/.test(context.owner) || !/^[0-9a-f]{64}$/.test(context.logout_tag)
          || !context.csrf || !Number.isFinite(Date.parse(context.server_time))
          || link && context.logout_tag !== link.dataset.logoutTag) throw new Error("login");
      if (owner && owner !== context.owner) {
        forget();
        history.clear();
        labels.clear();
      }
      for (const row of rows) {
        if (row.owner !== context.owner && row.plan) await suspend(row);
      }
      owner = context.owner;
      current = read(await storage(owner)) || blank(context);
      current.logoutTag = context.logout_tag;
      authenticated = true;
      connection = "Online";
      const serverNow = Date.parse(context.server_time);
      current.receipts = current.receipts.filter(t => t.resolved > serverNow - 86400000);
      updateCount(current);
      const before = current.queue.length;
      await syncQueue(context, current);
      if (!sameDay(serverNow)) throw new Error("clock");
      if (!initialized || before > current.queue.length || !current.plan || !current.tickets.length || serverNow - current.saved >= 180000
          || current.plan.until <= serverNow || action === "retry") {
        current = await refresh(context, current);
      } else {
        showDay(current);
      }
      initialized = true;
      report(current);
      retryLater(true);
    } catch (error) {
      if (stopped || leaving) return;
      if (error.message === "network") {
        offline(current);
      } else if (["login", "denied"].includes(error.message)) {
        await suspend(current);
        forget();
        history.clear();
        labels.clear();
        authenticated = false;
        current = null;
        initialized = false;
        connection = "Zugang prüfen";
        if (error.message === "denied") {
          status("Zugriff gesperrt", "CampTower hat den Zugriff verweigert. Offene Anfragen bleiben gesperrt. Bitte mit der Lagerleitung klären.", ["sign-in", "retry"], "warning");
        } else {
          status("Anmeldung erforderlich", "Bitte erneut anmelden. Offene Anfragen bleiben bis zur Prüfung gesperrt.", ["sign-in", "retry"], "warning");
        }
        retryLater();
      } else if (error.message === "clock") {
        await suspend(current);
        forget();
        status("Gerätedatum prüfen", "Der Tag auf deinem Gerät weicht von der CampTower-Zeit ab.", ["retry"], "warning");
      } else if (error.message === "limit" && current?.plan) {
        showDay(current);
        report(current);
        retryLater(true);
      } else if (error.message === "worker" || error.message === "limit") {
        status("Offline-Start noch nicht bereit", "Die App versucht es automatisch erneut. Lass sie kurz geöffnet.", ["retry"], "warning");
        retryLater();
      } else {
        forget();
        status("Ergebnis unklar", "Bitte den Stand prüfen. Bei anhaltenden Problemen die Lagerleitung informieren.",
          current ? cancelActions(current) : ["retry"], "warning");
      }
    }
  }

  async function run(action, operation) {
    if (stopped || leaving || document.hidden) return;
    if (busy) {
      if (action === "sync") rerun = true;
      return;
    }
    clearTimeout(retryTimer);
    if (action !== "sync") delay = 4000;
    busy = true;
    screen?.querySelectorAll("button").forEach(button => { button.disabled = true; });
    screen?.querySelector("#actions").setAttribute("aria-busy", "true");
    try {
      await navigator.locks.request(name, () => process(action, operation));
    } catch (error) {
      if (error.message === "expired") return expire();
      forget();
      status("Speicher nicht verfügbar", "Die Anfrage ist nicht bestätigt. Bitte nutze die Notfallkarte und kläre den Stand mit der Lagerleitung.", ["retry"], "warning");
    } finally {
      busy = false;
      screen?.querySelectorAll("button").forEach(button => {
        button.disabled = button.id === "request" && (!selected || !valid());
      });
      screen?.querySelector("#actions").removeAttribute("aria-busy");
      if (screen && ["request", "cancel"].includes(action)) byId("result").parentElement.focus();
      if (rerun) {
        rerun = false;
        run("sync");
      }
    }
  }

  const channel = typeof BroadcastChannel === "function" ? new BroadcastChannel(name) : null;
  function lock() {
    clearTimeout(retryTimer);
    forget();
    pending = "";
    connection = "Gesperrt";
    if (screen) status("Gesperrt", "Bitte melde dich erneut an.", ["sign-in"], "warning");
    if (link?.parentElement) link.parentElement.hidden = true;
    stopped = true;
    owner = null;
    current = null;
    labels.clear();
    history.clear();
    lifetime.abort();
  }
  if (channel) channel.onmessage = lock;
  window.addEventListener("submit", event => {
    if (event.target.id !== "kiosk-logout-form" || stopped) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    lock();
    channel?.postMessage("lock");
    const clear = async () => {
      const tag = link?.dataset.logoutTag;
      if (!tag) return;
      for (const row of await storage()) {
        if (row.logoutTag === tag) await suspend(read(row), true);
      }
    };
    // Never block a server logout if browser storage is unavailable.
    Promise.resolve().then(() => navigator.locks.request(name, clear))
      .catch(() => {}).finally(() => event.target.requestSubmit());
  }, true);

  if (!installed) {
    if (screen) status("Nur in der installierten App verfügbar", "Öffne CampTower über dein persönliches App-Symbol.", [], "", "Keine lokale Eingabe");
    return;
  }
  if (!screen && !link) {
    // A login/locked page or an ineligible account must leave no active catalog.
    Promise.resolve().then(() => navigator.locks.request(name, async () => {
      for (const row of await storage()) {
        if (row.plan) await suspend(read(row));
      }
    })).catch(() => {});
    return;
  }
  const entry = byId("private-offline-entry");
  // Reserve the status row before showing any clickable entry. Otherwise the
  // first network reply can move the intended target between pointerdown and up.
  if (link) indicator("Prüfung");
  if (entry) entry.hidden = false;
  for (const id of ["request", "retry", "cancel", "dismiss"]) {
    byId(id)?.addEventListener("click", () => run(id, current?.queue[0]?.operation));
  }
  byId("options")?.addEventListener("change", event => {
    if (!valid()) return expire();
    const index = Number(event.target.value);
    const item = active.items[index];
    selected = { catalog: active.catalog, item, index, operation: current.tickets[0].operation };
    const request = byId("request");
    setText(request, item[0] === "shift" ? "Bei Verbindung verbindlich anfragen" :
      `${description(item)} für ${price(item)} bei Verbindung kostenpflichtig buchen`);
    request.disabled = busy;
  });
  window.addEventListener("pagehide", () => {
    forget();
    owner = null;
    current = null;
    pending = "";
    connection = "Prüfung";
    clearTimeout(retryTimer);
    if (screen) status("Verbindung wird geprüft …", "Erst CampTower bestätigt die Buchung.");
    if (link?.parentElement) link.parentElement.hidden = true;
    leaving = true;
    authenticated = false;
    initialized = false;
    history.clear();
    labels.clear();
  });
  window.addEventListener("pageshow", () => {
    leaving = false;
    run("sync");
  });
  navigator.serviceWorker?.addEventListener("controllerchange", () => run("sync"));
  window.addEventListener("online", () => run("sync"));
  window.addEventListener("offline", () => {
    if (stopped || leaving) return;
    connection = "Offline";
    if (screen) indicator(offlineLabel());
    if (link && active) {
      window.location.replace(link.href);
      return;
    }
    run("sync");
  });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) run("sync");
  });
})();
