// Private kiosk only. One locally prepared day and at most one unresolved claim.
(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const screen = byId("shift-plan");
  const link = byId("shift-sync-link");
  if (!screen && !link) return;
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
    if (stopped) throw new Error("login");
    const response = await fetch(`/kiosk/offline/v1/${action}/`, {
      method: body ? "POST" : "GET",
      credentials: "same-origin", cache: "no-store", redirect: "manual",
      signal: AbortSignal.any([lifetime.signal, AbortSignal.timeout(8000)]),
      headers: body ? { "Content-Type": "application/json", "X-CSRFToken": csrf } : {},
      body: body && JSON.stringify(body),
    }).catch(() => { throw new Error("network"); });
    if (response.status === 429 && action === "prepare") throw new Error("limit");
    if (response.status >= 500 || response.status === 429) throw new Error("network");
    if (response.status === 403 && response.headers.get("Content-Type") === "application/json") {
      throw new Error("denied");
    }
    if (response.type === "opaqueredirect" || response.redirected || [401, 403].includes(response.status)
        || !response.headers.get("Content-Type")?.startsWith("application/json")) throw new Error("login");
    const result = await response.json();
    if (stopped || response.status !== 200 || result.schema !== 1) throw new Error("invalid");
    return result;
  }

  async function command(context, row, action, choice = "") {
    if (context.owner !== row.owner || stopped) throw new Error("login");
    const operation = row.operation;
    const token = await api("challenge", context.csrf, { operation });
    if (token.operation !== operation || !/^[0-9a-f]{32}$/.test(token.challenge)) throw new Error("invalid");
    const challenge = token.challenge;
    const message = encoder.encode(`1:${operation}:${challenge}:${action}:${choice}`);
    const proof = hex(await crypto.subtle.sign("HMAC", row.device, message));
    if (stopped) throw new Error("login");
    const result = await api(action, context.csrf, { operation, challenge, proof, choice });
    if (result.operation !== operation) throw new Error("invalid");
    return result;
  }

  function setText(element, value) {
    // Retries with the same result must not trigger the live region again.
    if (element.textContent !== value) element.textContent = value;
  }

  function indicator(label, title = "") {
    const text = pending ? `${label} · ${pending}` : label;
    const target = screen ? byId("connection") : link.isConnected ? link : byId("offline-shift-link");
    if (!target) return;
    const ready = label === "Online" && !pending;
    target.toggleAttribute("data-ready", ready);
    if (!screen) {
      const prefix = link.isConnected ? "Dienstplan" : "Offline-Dienstplan";
      setText(target, `${prefix} · ${!pending && title ? title : text}`);
      if (link.isConnected) link.parentElement.hidden = false;
      return;
    }
    setText(target, text);
  }

  function offlineLabel() {
    if (!screen || pending) return "Offline";
    if (valid()) return "Offline · Wunsch lokal speicherbar";
    return byId("today").hidden ? "Offline · nur Notfallhilfe" : "Offline · nur gespeicherte Zeiten";
  }

  function status(title, detail, actions = [], kind = "", label = connection) {
    if (stopped) return;
    if (label === "Offline") label = offlineLabel();
    indicator(label, title);
    if (!screen) return;
    const summary = [label === title ? "" : label, pending].filter(Boolean).join(" · ");
    setText(byId("connection-announcement"), summary ? summary + ". " : "");
    setText(byId("result"), title);
    byId("result").parentElement.dataset.kind = kind;
    setText(byId("detail"), detail);
    for (const id of ["prepare", "request", "retry", "cancel", "sign-in"]) {
      byId(id).hidden = !actions.includes(id);
    }
  }

  function forget() {
    active = null;
    clearTimeout(expiryTimer);
    if (!screen) return;
    byId("request").hidden = true;
    byId("options").replaceChildren();
    byId("today").hidden = true;
  }

  function sameDay(time) {
    return Number.isFinite(time) && berlinDay.format(new Date(time)) === berlinDay.format(Date.now());
  }

  function valid() {
    if (!active || !sameDay(active.time)) return false;
    const elapsed = performance.now() - active.started;
    return elapsed >= 0 && elapsed < active.duration
      && Math.abs(Date.now() - active.wall - elapsed) < 2000;
  }

  function showDay(plan, interactive) {
    if (stopped || !screen) return;
    if (!plan || !sameDay(plan.time)) return forget();
    byId("as-of").textContent = `Stand ${stamp.format(new Date(plan.time))} Uhr · Plätze können sich ändern.`;
    byId("deadline").textContent = interactive
      ? `Anfrage bis ${stamp.format(new Date(plan.until))} Uhr. Erst der Server vergibt den Platz.`
      : "Gespeicherte Zeiten ohne Belegung · Aktualität unbekannt.";
    byId("options").setAttribute("role", interactive ? "radiogroup" : "group");
    byId("options").setAttribute("aria-labelledby", "today-title");
    byId("options").replaceChildren(...plan.slots.map(({ category, start, end }, index) => {
      const option = document.createElement(interactive ? "label" : "div");
      option.className = "shift-option";
      if (interactive) {
        const radio = document.createElement("input");
        radio.type = "radio";
        radio.name = "shift";
        radio.value = String(index);
        option.append(radio);
      }
      const time = document.createElement("span");
      time.textContent = `${start} – ${end}`;
      option.append(document.createTextNode(category), time);
      return option;
    }));
    byId("today").hidden = false;
    byId("request").disabled = true;
  }

  async function prepare(context) {
    forget();
    const cache = await caches.match("/kiosk/offline/", { cacheName: screen.dataset.cache });
    const worker = navigator.serviceWorker.controller;
    if (!worker || new URL(worker.scriptURL).pathname !== document.documentElement.dataset.pwaWorker
        || cache?.headers.get("X-CampTower-Shell") !== "shifts-v1") {
      status("Offline-Start noch nicht bereit", "Lass die App kurz geöffnet und versuche es erneut.", ["prepare"]);
      return;
    }
    const started = performance.now();
    const wall = Date.now();
    const result = await api("prepare", context.csrf, {});
    if (result.owner !== context.owner || !result.logout_tag || !Array.isArray(result.schedule)) throw new Error("invalid");
    const { owner, operation } = result;
    const plan = {
      time: Date.parse(result.server_time),
      slots: result.schedule.map(({ category, start, end }) => ({ category, start, end })),
    };
    if (!sameDay(plan.time)) {
      await storage(owner, null);
      status("Gerätedatum prüfen", "Der Tag auf deinem Gerät weicht von der CampTower-Zeit ab. Bitte prüfe Datum und Uhrzeit.", ["prepare"], "warning");
      return;
    }
    const record = { owner, plan, saved: plan.time, logoutTag: result.logout_tag };
    if (result.state === "empty") {
      await storage(owner, plan.slots.length ? record : null);
      if (plan.slots.length) showDay(plan, false);
      status("Keine passenden Dienste", "Heute stehen keine weiteren Dienste für die Offline-Anfrage bereit.", ["prepare"]);
      return;
    }
    if (!result.offers?.length || !operation) throw new Error("invalid");
    const until = Date.parse(result.expires_at);
    const device = await key(result.device_key, { name: "HMAC", hash: "SHA-256" }, "sign");
    const dataKey = await key(result.data_key, "AES-GCM", "encrypt");
    await storage(owner, { ...record, operation, device });
    const check = await storage(owner);
    if (check?.operation !== operation || check.device?.extractable !== false) throw new Error("storage");
    active = { started, wall, operation, dataKey, offers: result.offers, time: plan.time, duration: until - plan.time };
    if (!valid() || stopped) throw new Error("expired");
    expiryTimer = setTimeout(expire, active.duration - (performance.now() - started));
    navigator.storage?.persist?.().catch(() => {});
    showDay({ time: plan.time, until, slots: result.offers }, true);
    status("Tagesplan gespeichert", "Wähle einen Dienst für dich. Mit deiner Bestätigung wird die Anfrage bei Verbindung automatisch gesendet.", ["request"]);
  }

  function expire() {
    forget();
    status("Vorbereitung abgelaufen", "Bitte prüfe den aktuellen Tagesplan erneut online.", ["prepare"], "warning");
  }

  function cipher(row, iv) {
    return { name: "AES-GCM", iv, additionalData: encoder.encode(`1:${row.owner}:${row.operation}`) };
  }

  async function enqueue(row) {
    const selected = screen.querySelector("input:checked");
    if (!selected || !valid() || active.operation !== row?.operation || row.digest) throw new Error("expired");
    const choice = active.offers[selected.value].choice;
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const box = await crypto.subtle.encrypt(cipher(row, iv), active.dataKey, encoder.encode(choice));
    const digest = hex(await crypto.subtle.digest("SHA-256", encoder.encode(choice)));
    if (!valid() || stopped) throw new Error("expired");
    await storage(row.owner, { ...row, iv, box, digest });
    pending = "1 Anfrage offen";
    forget();
    status("Auf diesem Gerät gespeichert", "Platz offen. Der Abgleich startet bei Verbindung.", ["retry", "cancel"]);
  }

  async function reconcile(context, row) {
    // Ask first even after a timeout, tab crash or an explicit cancellation.
    status("CampTower prüft den Vorgang", "Erst die Antwort bestätigt den Ausgang.", [], "", "Abgleich läuft");
    let result = await command(context, row, "status");
    if (row.cancelled && ["review", "prepared"].includes(result.state)) {
      result = await command(context, row, "abort");
    } else if (result.state === "prepared" && row.box) {
      const dataKey = await key(result.data_key, "AES-GCM", "decrypt");
      const plain = await crypto.subtle.decrypt(cipher(row, row.iv), dataKey, row.box);
      if (hex(await crypto.subtle.digest("SHA-256", plain)) !== row.digest) throw new Error("invalid");
      const choice = new TextDecoder().decode(plain);
      if (!/^[0-9a-f]{32}$/.test(choice)) throw new Error("invalid");
      result = await command(context, row, "claim", choice);
    }
    if (["prepared", "review"].includes(result.state)) {
      status("Bestätigung abgelaufen", "Der Wunsch ist noch offen. Brich ihn vor einer neuen Auswahl ab.", ["cancel", "retry"], "warning");
      return;
    }
    if (!Number.isFinite(Date.parse(result.resolved_at))) throw new Error("invalid");
    if (result.state === "aborted") {
      pending = "";
      status("Anfrage abgebrochen", "Für diese Anfrage wurde kein Platz vergeben.", ["prepare"]);
    } else {
      if (!["committed", "conflict"].includes(result.state)
          || hex(await crypto.subtle.digest("SHA-256", encoder.encode(result.choice))) !== row.digest) {
        throw new Error("invalid");
      }
      pending = "";
      if (result.state === "committed") {
        status("Dienst übernommen", `Bestätigt am ${stamp.format(new Date(result.resolved_at))} Uhr. Prüfe deinen aktuellen Dienstplan.`, [], "success");
      } else {
        status("Dienst nicht mehr verfügbar", "Der Plan hat sich geändert. Für diese Anfrage wurde kein Platz vergeben.", ["prepare"], "warning");
      }
    }
    await storage(context.owner, null);
  }

  function retryLater() {
    if (stopped) return;
    clearTimeout(retryTimer);
    retryTimer = setTimeout(() => run("sync"), delay + Math.random() * 500);
    delay = Math.min(60000, delay * 2);
  }

  async function process(action) {
    if (stopped) return;
    // No private record is selected on cold start until the server identifies this account.
    let row = owner && await storage(owner);
    if (action === "request") {
      await enqueue(row);
      row = await storage(owner);
      if (!row?.box) throw new Error("storage");
    }
    if (action === "cancel" && row?.digest) {
      // Removing the ciphertext locally makes this record status/abort-only even on restart.
      row = { ...row, box: null, iv: null, cancelled: true };
      await storage(owner, row);
      pending = "1 Abbruch offen";
    }
    const records = await storage();
    if (!screen && !records.some(item => item.digest)) return;
    if (row?.digest) forget();
    if (active && !valid()) return expire();
    try {
      const context = await api("context");
      if (!/^[0-9a-f]{64}$/.test(context.owner) || !context.csrf || !Number.isFinite(Date.parse(context.server_time))) {
        throw new Error("login");
      }
      if (owner && owner !== context.owner) forget();
      owner = context.owner;
      const cutoff = Date.parse(context.server_time) - 86400000;
      let expired = false;
      for (const previous of records) {
        if (previous.saved < cutoff) {
          if (previous.owner === owner && previous.digest) expired = true;
          await storage(previous.owner, null);
        }
      }
      row = await storage(owner);
      pending = row?.digest ? (row.cancelled ? "1 Abbruch offen" : "1 Anfrage offen") : "";
      connection = "Online";
      if (expired) {
        status("Lokale Frist abgelaufen", "Bitte vor einer neuen Anfrage den Dienstplan mit der Lagerleitung prüfen.", [], "warning");
      } else if (row?.digest) {
        forget();
        await reconcile(context, row);
      } else if (!screen) {
        if (link.isConnected) link.parentElement.hidden = true;
        return;
      } else if (action === "prepare") {
        await prepare(context);
      } else if (valid()) {
        status("Tagesplan gespeichert", "Mit deiner Bestätigung wird die Anfrage automatisch gesendet.", ["request"]);
      } else {
        showDay(row?.plan, false);
        status("Für eine Netzpause vorbereiten", "Speichere die heutigen Zeiten auf deinem privaten Gerät. Du kannst einen eigenen Dienst für höchstens zehn Minuten vormerken.", ["prepare"]);
      }
      delay = 4000;
    } catch (error) {
      if (stopped) return;
      if (error.message === "denied") {
        forget();
        owner = null;
        connection = "Zugang prüfen";
        status("Zugriff gesperrt", "CampTower hat den Zugriff verweigert. Bitte mit der Lagerleitung klären. Offene Anfragen bleiben gesperrt.", ["sign-in", "retry"], "warning");
      } else if (error.message === "login") {
        forget();
        owner = null;
        connection = "Zugang prüfen";
        status("Anmeldung erforderlich", "Bitte erneut anmelden. Offene Anfragen bleiben bis zur Prüfung gesperrt.", ["sign-in", "retry"], "warning");
      } else if (error.message === "limit") {
        status("Bitte kurz warten", "Du kannst den Plan in spätestens zehn Minuten erneut vorbereiten.", ["prepare"], "warning");
      } else if (error.message === "network") {
        connection = "Offline";
        if (row?.digest) {
          showDay(row.plan, false);
          status(row.cancelled ? "Abbruch offen" : "Ergebnis offen", "Auf diesem Gerät gespeichert. Bei Verbindung prüft CampTower den Stand. Bitte nicht erneut buchen.",
            row.cancelled ? ["retry"] : ["retry", "cancel"], "warning");
        } else if (valid()) {
          status("Offline bereit", "Nach deiner Bestätigung wird die Anfrage bei Verbindung automatisch gesendet.", ["request"]);
        } else {
          // Only the unpersonalized public times may be visible after a cold start.
          const anonymous = !owner && records.length === 1 ? records[0].plan : null;
          showDay(row?.plan || anonymous, false);
          status("Keine Internetverbindung", "Für eine neue Anfrage muss der Plan online vorbereitet werden. Offene Anfragen werden bei Verbindung geprüft. Nutze bei Bedarf die Notfallkarte.", ["retry"], "warning");
        }
        retryLater();
      } else if (error.message === "expired") {
        expire();
      } else {
        forget();
        status("Ergebnis unklar", "Bitte den Stand prüfen. Bei anhaltenden Problemen die Lagerleitung informieren.",
          row?.digest ? ["retry", "cancel"] : ["retry"], "warning");
      }
    }
  }

  async function run(action) {
    if (busy || stopped || document.hidden) return;
    clearTimeout(retryTimer);
    busy = true;
    screen?.querySelectorAll("#actions button").forEach(button => { button.disabled = true; });
    screen?.querySelector("#actions").setAttribute("aria-busy", "true");
    try {
      await navigator.locks.request(name, () => process(action));
    } catch (error) {
      if (error.message === "expired") return expire();
      forget();
      status("Speicher nicht verfügbar", "Die Anfrage ist nicht bestätigt. Bitte nutze die Notfallkarte und kläre den Stand mit der Lagerleitung.", ["retry"], "warning");
    } finally {
      busy = false;
      screen?.querySelectorAll("#actions button").forEach(button => {
        button.disabled = button.id === "request" && !screen.querySelector("input:checked");
      });
      screen?.querySelector("#actions").removeAttribute("aria-busy");
      if (screen && ["request", "cancel", "prepare"].includes(action)) byId("result").parentElement.focus();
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
      // This also works when Access or the context API is already unavailable.
      const tag = link?.dataset.logoutTag;
      if (!tag) return;
      for (const row of await storage()) {
        if (row.logoutTag !== tag) continue;
        if (row.digest) await storage(row.owner, { ...row, box: null, iv: null, plan: null });
        else await storage(row.owner, null);
      }
    };
    // Never block a server logout if browser storage is unavailable.
    Promise.resolve().then(() => navigator.locks.request(name, clear))
      .catch(() => {}).finally(() => event.target.requestSubmit());
  }, true);

  for (const id of ["prepare", "request", "retry", "cancel"]) {
    byId(id)?.addEventListener("click", () => run(id));
  }
  byId("options")?.addEventListener("change", () => {
    if (!valid()) return expire();
    byId("request").disabled = false;
  });
  window.addEventListener("pagehide", () => {
    forget();
    owner = null;
    pending = "";
    connection = "Prüfung";
    clearTimeout(retryTimer);
    if (screen) status("Verbindung wird geprüft …", "Erst CampTower bestätigt den Platz.");
    if (link?.parentElement) link.parentElement.hidden = true;
  });
  window.addEventListener("pageshow", () => run("sync"));
  window.addEventListener("online", () => run("sync"));
  window.addEventListener("offline", () => {
    if (stopped) return;
    connection = "Offline";
    if (screen) indicator(offlineLabel());
    run("sync");
  });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) run("sync");
  });
})();
