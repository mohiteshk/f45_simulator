const CACHE_NAME = "f45-tv-app-v1";

const CORE_ASSETS = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  "./master_index.json",
  "./templates.json",
  "./game_systems_schema.json",
  "./exercise_gif_map.json",
  "./workout_db_bundle.js",
  "./gif_audit.html",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./icons/icon-maskable-512.png",
  "./icons/apple-touch-icon.png",
  "./workouts/w1_d1_athletica_cardio.json",
  "./workouts/w1_d2_romans_resistance.json",
  "./workouts/w1_d3_docklands_cardio.json",
  "./workouts/w1_d4_tokyo_disco_resistance.json",
  "./workouts/w1_d5_pipeline_hybrid.json",
  "./workouts/w2_d1_docklands_cardio.json",
  "./workouts/w2_d2_panthers_resistance.json",
  "./workouts/w2_d3_redline_cardio.json",
  "./workouts/w2_d4_wingman_resistance.json",
  "./workouts/w2_d5_quarterbacks_hybrid.json",
  "./workouts/w3_d1_varsity_cardio.json",
  "./workouts/w3_d2_red_diamond_resistance.json",
  "./workouts/w3_d3_athletica_45_15_cardio.json",
  "./workouts/w3_d4_tokyo_disco_overload.json",
  "./workouts/w3_d5_hollywood_60min_hybrid.json",
  "./workouts/w4_d1_abacus_cardio.json",
  "./workouts/w4_d2_romans_peak_resistance.json",
  "./workouts/w4_d3_redline_peak_cardio.json",
  "./workouts/w4_d4_wingman_peak_resistance.json",
  "./workouts/w4_d5_playoffs_benchmark.json"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(CORE_ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Cache-first for static GIFs, icons, and workout JSONs
  if (
    url.pathname.includes("/gifs/") ||
    url.pathname.includes("/icons/") ||
    url.pathname.includes("/workouts/")
  ) {
    event.respondWith(
      caches.match(req).then((cached) => {
        if (cached) return cached;
        return fetch(req).then((res) => {
          if (res && res.ok) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
          }
          return res;
        });
      })
    );
    return;
  }

  // Network-first with cache fallback for HTML, manifest, and index JSONs
  event.respondWith(
    fetch(req)
      .then((res) => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
        }
        return res;
      })
      .catch(() => caches.match(req).then((cached) => cached || caches.match("./index.html")))
  );
});

// Allow the app to pre-cache all 117 local GIFs into PWA Cache Storage on demand
self.addEventListener("message", (event) => {
  if (!event.data || event.data.type !== "CACHE_ALL_GIFS") return;
  const clientId = event.source && event.source.id;

  event.waitUntil((async () => {
    const cache = await caches.open(CACHE_NAME);
    const mapRes = await cache.match("./exercise_gif_map.json") || await fetch("./exercise_gif_map.json");
    const gifMap = await mapRes.json();
    const files = Array.from(new Set(
      Object.values(gifMap).map((v) => v && v.localFile).filter(Boolean).map((p) => `./${p.replace(/^\.\//, "")}`)
    ));

    let done = 0;
    const total = files.length;
    const batchSize = 6;

    for (let i = 0; i < files.length; i += batchSize) {
      const batch = files.slice(i, i + batchSize);
      await Promise.all(batch.map(async (fileUrl) => {
        try {
          const existing = await cache.match(fileUrl);
          if (!existing) {
            const res = await fetch(fileUrl);
            if (res && res.ok) await cache.put(fileUrl, res);
          }
        } catch (e) {}
        done++;
      }));
      if (clientId) {
        const client = await self.clients.get(clientId);
        if (client) client.postMessage({ type: "CACHE_GIFS_PROGRESS", done, total });
      }
    }

    if (clientId) {
      const client = await self.clients.get(clientId);
      if (client) client.postMessage({ type: "CACHE_GIFS_DONE", done, total });
    }
  })());
});
