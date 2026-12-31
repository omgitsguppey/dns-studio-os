// No private API responses, thumbnails or documents in Cache Storage.
self.addEventListener("install", (e) => e.waitUntil(self.skipWaiting()));
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", (e) => {
  if (e.request.mode === "navigate")
    e.respondWith(
      fetch(e.request).catch(
        () =>
          new Response(
            "Studio OS is offline. Reconnect to your private host to see jobs.",
            { headers: { "Content-Type": "text/plain" } },
          ),
      ),
    );
});
