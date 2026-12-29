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

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS)));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(names.filter((name) => name.startsWith(CACHE_PREFIX) && name !== CACHE_NAME).map((name) => caches.delete(name))))
      .then(() => self.clients.claim()),
  );
});

async function navigate(request) {
  let response;
  try {
    response = await fetch(request);
    if (response.status < 500 || response.headers.has("X-CampTower-Notice")) return response;
  } catch {
    // A lost response may follow a committed POST. Never retry it.
  }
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
  event.respondWith(caches.match(url.pathname).then((cached) => cached || fetch(request)));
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
