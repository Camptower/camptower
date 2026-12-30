{% if local_live_ui %}
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", event => event.waitUntil(self.clients.claim()));
self.addEventListener("fetch", event => {
  const request = event.request;
  if (request.method !== "GET" || new URL(request.url).origin !== self.location.origin) return;
  if (["document", "style", "script", "image", "font", "manifest"].includes(request.destination)) {
    event.respondWith(fetch(request, { cache: "no-store" }));
  }
});
{% else %}
const CACHE_NAME = "{{ cache_name|escapejs }}";
const CACHE_PREFIX = "{{ cache_prefix|escapejs }}";
const OFFLINE_URL = "{{ offline_url|escapejs }}";
const STATIC_ASSETS = [{% for asset in static_assets %}"{{ asset|escapejs }}"{% if not forloop.last %}, {% endif %}{% endfor %}];

async function installAssets() {
  // Access and captive portals can answer a static request with HTTP 200.
  const types = {
    css: ["text/css"], js: ["application/javascript", "text/javascript"],
    svg: ["image/svg+xml"], png: ["image/png"], woff2: ["font/woff2"],
  };
  const shells = new Map([[OFFLINE_URL, "card-v1"]]);
  {% if offline_shifts %}shells.set("/kiosk/offline/", "private-v2");{% endif %}
  const paths = new Set([...STATIC_ASSETS, ...shells.keys()]);
  const files = await Promise.all([...paths].map(async path => {
    const response = await fetch(path, { mode: "same-origin", redirect: "error", cache: "no-store" });
    const type = response.headers.get("Content-Type")?.split(";")[0].toLowerCase();
    const expected = shells.has(path)
      ? type === "text/html" && response.headers.get("X-CampTower-Shell") === shells.get(path)
      : types[path.split(".").pop()]?.includes(type);
    if (response.status !== 200 || !expected) throw new Error("Offline-Datei nicht verfügbar.");
    return [path, response];
  }));
  const cache = await caches.open(CACHE_NAME);
  await Promise.all(files.map(([path, response]) => cache.put(path, response)));
  await self.skipWaiting();
}

self.addEventListener("install", event => event.waitUntil(installAssets()));

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(names.filter((name) => name.startsWith(CACHE_PREFIX) && name !== CACHE_NAME).map((name) => caches.delete(name))))
      .then(() => self.clients.claim()),
  );
});

async function navigate(request) {
  let response;
  {% if offline_shifts %}
  const url = new URL(request.url);
  const participant = request.method === "GET" && !url.search && ["/kiosk/", "/kiosk/offline/"].includes(url.pathname);
  {% endif %}
  try {
    {% if offline_shifts %}
    response = participant ? await fetch(request, { signal: AbortSignal.timeout(8000) }) : await fetch(request);
    {% else %}
    response = await fetch(request);
    {% endif %}
    if (response.status < 500 || response.headers.has("X-CampTower-Notice")) return response;
  } catch {
    // A lost response may follow a committed POST. Never retry it.
  }
  {% if offline_shifts %}
  if (participant) {
    const shell = await caches.match("/kiosk/offline/", { cacheName: CACHE_NAME });
    if (shell?.headers.get("X-CampTower-Shell") === "private-v2") return shell;
  }
  {% endif %}
  const card = await caches.match(OFFLINE_URL, { cacheName: CACHE_NAME });
  if (!card) return response || Response.error();
  const headers = new Headers(card.headers);
  headers.set("Cache-Control", "no-store");
  return new Response(card.body, { status: response?.status || 503, headers });
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.mode === "navigate" && ["GET", "POST"].includes(request.method)) {
    event.respondWith(navigate(request));
    return;
  }

  if (request.method !== "GET") return;
  if (!STATIC_ASSETS.includes(url.pathname)) return;
  event.respondWith(caches.match(url.pathname, { cacheName: CACHE_NAME }).then((cached) => cached || fetch(request)));
});

self.addEventListener("push", (event) => {
  const data = event.data ? event.data.json() : {};
  event.waitUntil(self.registration.showNotification(data.title || "Fliegerlager", {
    body: data.body || "Es gibt eine neue Nachricht.",
    lang: "de-DE",
    icon: "{{ notification_icon_url|escapejs }}",
    badge: "{{ notification_icon_url|escapejs }}",
    data: {url: data.url || "/"},
    tag: data.tag || undefined,
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL(event.notification.data?.url || "/", self.location.origin);
  if (target.origin !== self.location.origin) return;
  event.waitUntil(clients.openWindow(target.pathname + target.search + target.hash));
});
{% endif %}
