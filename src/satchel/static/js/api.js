/*
 * Shared helpers, loaded before every other script:
 * requests to Satchel's server, playback fallbacks, and saving files.
 */
(() => {
    "use strict";

    const root = document.documentElement.dataset;
    window.PLATFORM = root.platform;
    window.APP_NAME = root.app;
    window.DEVICE = root.device;
    window.SITES = JSON.parse(root.sites);              // what differs between the platforms; see for_pages() in config.py
    window.SITE = window.SITES[window.PLATFORM];
    const TOKEN = root.csrf;

    const withParam = (url, param) => url + (url.includes("?") ? "&" : "?") + param;

    // Same-origin request. Adds the CSRF token and explains when this window no longer belongs to the running app.
    async function request(url, options = {}) {
        const headers = new Headers(options.headers);
        if (options.method && options.method !== "GET") headers.set("X-CSRF-Token", TOKEN);
        const response = await fetch(url, { ...options, headers });
        if (response.status === 401) {
            throw new Error("Close Satchel and open it again to continue.");
        }
        return response;
    }

    async function json(url, options) {
        let response;
        try {
            response = await request(url, options);
        } catch (error) {
            if (error.name === "AbortError") throw error;
            throw new Error(error instanceof TypeError ? "Can't reach the server. Check your connection." : error.message);
        }
        const data = await response.json().catch(() => null);
        if (!response.ok || !data?.success) throw new Error(data?.error || `The server answered with an error (${response.status}).`);
        return data;
    }

    // ---- playback: platform CDN first, this server only when the browser can't load it
    const canPlayHevc = !!document.createElement("video").canPlayType('video/mp4; codecs="hvc1.1.6.L93.B0"');
    const blocked = {
        has(kind) { try { return sessionStorage.getItem(`satchel:proxy:${kind}`) === "1"; } catch { return false; } },
        set(kind) { try { sessionStorage.setItem(`satchel:proxy:${kind}`, "1"); } catch { /* not remembered */ } },
    };

    function load(element, src, { kind = "image", onfail } = {}) {
        const attempts = [];
        const isTikTokVideo = kind === "video" && src.startsWith("/stream/tiktok/");
        if (isTikTokVideo) {
            // Always streamed by the server; H.265 is half the size where it plays.
            if (canPlayHevc) attempts.push(src);
            attempts.push(withParam(src, "codec=h264"));
        } else {
            if (!blocked.has(kind)) attempts.push(src);
            attempts.push(withParam(src, "proxy=1"));
        }
        let index = 0;
        element.addEventListener("error", () => {
            if (element.error?.code === 1) return;          // aborted by switching items
            index += 1;
            if (index < attempts.length) element.src = attempts[index];
            else onfail?.();
        });
        element.addEventListener(kind === "image" ? "load" : "loadedmetadata", () => {
            if (index > 0 && !isTikTokVideo) blocked.set(kind);
        });
        element.src = attempts[0];
    }

    // ---- saving is done by the app around this page
    const app = window.satchelApp;

    async function saveFile(src, name, date) {
        await app.call("save", [{ path: withParam(src, "dl=1"), name, date }]);
    }

    // Save every file of a post.
    async function savePost(post, { platform, user: whose, kind }) {
        const user = post.user || whose;            // the posts of a hashtag have one each
        const query = new URLSearchParams({ t: post.type === "photo" ? "photo" : "video" });
        if (post.direct_url) query.set("url", post.direct_url);
        const found = await json(
            `/prepare/${platform}/${encodeURIComponent(user)}/${kind}/${encodeURIComponent(post.id)}?${query}`, { method: "POST" });
        const base = `${platform}_${user}_${post.id}`;
        await app.call("save", found.media.map((item, i) => ({
            path: withParam(item.src, "dl=1"),
            date: item.date || post.date,
            name: `${base}${found.media.length > 1 ? `_${String(i + 1).padStart(2, "0")}` : ""}.${item.name.split(".").pop()}`,
        })));
        savedItems.add([`${kind}:${post.id}`], platform);
    }

    // ---- small things remembered in this browser
    const store = {
        get(key, fallback) {
            try { return JSON.parse(localStorage.getItem(`satchel:${key}`)) ?? fallback; } catch { return fallback; }
        },
        set(key, value) {
            try { localStorage.setItem(`satchel:${key}`, JSON.stringify(value)); } catch { /* not remembered */ }
        },
    };

    // Items already downloaded, as "kind:id"; the newest 5000 for each platform.
    const savedItems = {
        all: () => new Set(store.get(`saved:${window.PLATFORM}`, [])),
        add(keys, platform = window.PLATFORM) {
            const all = new Set([...store.get(`saved:${platform}`, []), ...keys]);
            store.set(`saved:${platform}`, [...all].slice(-5000));
            document.dispatchEvent(new Event("satchel:saved"));
        },
    };

    const savedText = `Saved to your ${DEVICE}`;

    window.satchel = { codec: canPlayHevc ? "h265" : "h264", request, json, load, saveFile, savePost, savedText, store, savedItems };
})();
