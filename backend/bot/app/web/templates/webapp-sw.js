// Activate the current worker promptly when a cabinet tab is already open.
// The browser handles navigation, authentication, and document links directly.
self.addEventListener("install", (event) => {
  event.waitUntil(self.skipWaiting());
});
