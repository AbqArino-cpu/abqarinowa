/* عامل الخدمة: بيخلي الموقع يفتح من غير نت ويعرض آخر بيانات محفوظة */

const CACHE_NAME = "abqarino-shell-v1";

const SHELL = [
    "./",
    "index.html",
    "manifest.webmanifest",
    "favicon.png",
    "icon-192.png",
    "icon-512.png",
    "icon-maskable-512.png",
    "apple-touch-icon.png",
    "og-image.jpg",
    "data/channel.json"
];

function shellUrl(path) {
    return new URL(path, self.registration.scope).href;
}

self.addEventListener("install", function (event) {
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then(function (cache) {
                return Promise.all(
                    SHELL.map(function (path) {
                        return cache
                            .add(new Request(shellUrl(path), { cache: "reload" }))
                            .catch(function () {
                                /* لو ملف واحد فشل منكملش باقي الملفات */
                            });
                    })
                );
            })
            .then(function () {
                return self.skipWaiting();
            })
    );
});

self.addEventListener("activate", function (event) {
    event.waitUntil(
        caches.keys()
            .then(function (keys) {
                return Promise.all(
                    keys
                        .filter(function (key) {
                            return key !== CACHE_NAME;
                        })
                        .map(function (key) {
                            return caches.delete(key);
                        })
                );
            })
            .then(function () {
                return self.clients.claim();
            })
    );
});

async function cacheFirst(request) {
    const cached = await caches.match(request, { ignoreSearch: true });

    if (cached) {
        return cached;
    }

    try {
        const response = await fetch(request);

        if (response && response.ok && response.type === "basic") {
            const cache = await caches.open(CACHE_NAME);
            cache.put(request, response.clone());
        }

        return response;
    } catch (error) {
        return new Response("", { status: 504, statusText: "offline" });
    }
}

async function networkFirst(request, fallbackPath, cacheKeyPath) {
    const cache = await caches.open(CACHE_NAME);

    try {
        const response = await fetch(request);

        if (response && response.ok) {
            if (cacheKeyPath) {
                cache.put(shellUrl(cacheKeyPath), response.clone());
            } else {
                cache.put(request, response.clone());
            }
        }

        return response;
    } catch (error) {
        const cached =
            (await caches.match(request, { ignoreSearch: true })) ||
            (cacheKeyPath ? await caches.match(shellUrl(cacheKeyPath)) : null) ||
            (fallbackPath ? await caches.match(shellUrl(fallbackPath)) : null);

        if (cached) {
            return cached;
        }

        if (request.mode === "navigate") {
            return new Response(
                "<!DOCTYPE html><html lang=\"ar\" dir=\"rtl\"><meta charset=\"utf-8\">" +
                "<title>أنت أوفلاين</title>" +
                "<body style=\"font-family:Tahoma,Arial,sans-serif;background:#07152f;color:#fff;text-align:center;padding:60px 20px\">" +
                "<h1>مفيش نت دلوقتي</h1><p>افتح الموقع تاني لما النت يرجع.</p></body></html>",
                { headers: { "Content-Type": "text/html; charset=utf-8" } }
            );
        }

        return new Response("", { status: 504, statusText: "offline" });
    }
}

self.addEventListener("fetch", function (event) {
    const request = event.request;

    if (request.method !== "GET") {
        return;
    }

    const url = new URL(request.url);

    /* الصور المصغرة جايه من يوتيوب: بنسيبها للمتصفح */
    if (url.origin !== self.location.origin) {
        return;
    }

    if (request.mode === "navigate") {
        event.respondWith(networkFirst(request, "index.html", "index.html"));
        return;
    }

    if (url.pathname.endsWith("/data/channel.json")) {
        event.respondWith(networkFirst(request, null, "data/channel.json"));
        return;
    }

    event.respondWith(cacheFirst(request));
});
