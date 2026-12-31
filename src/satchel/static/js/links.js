/*
 * Links and @names inside bios, captions and comments.
 * Links to a profile, post, story or highlight on one of the platforms open in Satchel;
 * a middle click or Ctrl+click still opens the browser. Other links are left alone.
 */
(() => {
    const sites = Object.values(window.SITES);
    const hosts = sites.flatMap((site) => site.sites).map((host) => host.replaceAll(".", "\\.")).join("|");
    const TEXT_RE = new RegExp(
        `(?<![\\w@.-])(?:https?:\\/\\/)?(?:[\\w-]+\\.)?(?:${hosts})\\/[^\\s"'<>]+` +       // a link
        "|(?<![\\w./])@[A-Za-z0-9_](?:[\\w.-]{0,98}\\w)?" +                      // or a name
        "|(?<![\\p{L}\\p{N}_&/#])#[\\p{L}\\p{N}_]*[\\p{L}_][\\p{L}\\p{N}_]*", "giu");  // or a hashtag

    // The clean address of something Satchel can look up, or "". With `part` "posts", only of a single post.
    function target(link, part = "paths") {
        let url;
        try {
            url = new URL(/^https?:\/\//i.test(link) ? link : `https://${link}`);
        } catch {
            return "";
        }
        const host = url.hostname.replace(/^(?:www|m|mobile)\./, ""), path = url.pathname.replace(/\/+$/, "");
        if (/^v[mt]\.tiktok\.com$/.test(host)) return /^\/[\w-]+$/.test(path) ? `https://${host}${path}/` : "";
        const site = sites.find((one) => one.sites.includes(host));
        return site && new RegExp(`^(?:${site[part]})$`, "i").test(path) ? site.home + path : "";
    }

    // The first link in a text that goes to one of the platforms.
    const find = (text) => (text.match(/https?:\/\/[^\s"'<>]+/gi) || []).find((link) =>
        new RegExp(`^https?:\\/\\/(?:[\\w-]+\\.)*(?:${hosts})\\/.`, "i").test(link)) || "";

    // The hashtags that a text or a link is about: { tag: "#space #mars", platform }, or null.
    function hashtag(text) {
        if (/^(?:#[\p{L}\p{N}_]{1,100}[\s,]*){1,5}$/u.test(text.trim())) {
            return { tag: [...new Set(text.match(/#[\p{L}\p{N}_]+/gu))].join(" "), platform: window.PLATFORM };
        }
        let url;
        try {
            url = new URL(find(text));
        } catch {
            return null;
        }
        const host = url.hostname.replace(/^(?:www|m|mobile)\./, "");
        const [platform, site] = Object.entries(window.SITES).find(([, one]) => one.sites.includes(host)) || [];
        if (!site || !url.pathname.startsWith(site.tag)) return null;
        try {
            const tag = decodeURIComponent(url.pathname.slice(site.tag.length)).replace(/\/$/, "");
            return /^[\p{L}\p{N}_]{1,100}$/u.test(tag) ? { tag: `#${tag}`, platform } : null;
        } catch {
            return null;
        }
    }

    // Look up a name, a hashtag or a link. Pages without the search box go to the one that has it.
    function look(what, platform) {
        const text = String(what || "").replace(/^@+/, "").trim();
        if (!text) return;
        const form = document.querySelector("form.search-row"), input = document.getElementById("url");
        const other = platform && platform !== window.PLATFORM && !/^https?:/i.test(text);
        if (!form || !input || other) {
            window.location.href = `/${platform || window.PLATFORM || "tiktok"}?q=${encodeURIComponent(text)}`;
            return;
        }
        satchelNav.dropLayers();
        input.value = text;
        form.requestSubmit();
    }

    // Make `a` a link; one that Satchel can look up opens here.
    function point(a, href) {
        const found = target(href);
        a.href = found || href;
        a.target = "_blank";
        a.rel = "noopener nofollow";
        a.classList.toggle("fetchable", !!found);
        a.title = found ? "Open in Satchel" : "";
        a.onclick = (e) => {
            e.stopPropagation();
            if (!found || e.ctrlKey || e.metaKey || e.shiftKey) return;
            e.preventDefault();
            look(found);
        };
        return a;
    }

    function fill(node, text, platform) {
        const str = String(text || "");
        let last = 0;
        node.replaceChildren();
        for (const m of str.matchAll(TEXT_RE)) {
            let word = m[0], link;
            if (word[0] === "#" && !window.SITES[platform || window.PLATFORM]?.tags) continue;
            if (word[0] === "@" || word[0] === "#") {
                link = document.createElement("button");
                link.type = "button";
                link.title = word[0] === "#" ? `Posts with ${word}` : `Fetch ${word}`;
                link.addEventListener("click", (e) => {
                    e.stopPropagation();
                    look(m[0], platform);
                });
            } else {
                word = word.replace(/[.,;:!?)\]}…]+$/, "");
                if (!target(word)) continue;
                link = point(document.createElement("a"), word);
            }
            link.classList.add("mention-link");
            link.textContent = word;
            node.append(str.slice(last, m.index), link);
            last = m.index + word.length;
        }
        node.append(str.slice(last));
    }

    async function copy(text, done) {
        let copied = false;
        try {
            await navigator.clipboard.writeText(text);
            copied = true;
        } catch {                                   // refused; the old way still works in some windows
            const box = document.createElement("textarea"), back = document.activeElement;
            box.value = text;
            (document.querySelector(".pv-overlay:not([hidden])") || document.body).append(box);
            box.select();
            copied = document.execCommand("copy");
            box.remove();
            back?.focus({ preventScroll: true });
        }
        window.satchelToast?.(copied ? done : "Copying didn't work. Select the text instead.", copied ? "ok" : "err");
    }

    window.satchelLinks = { point, fill, copy, find, hashtag, isPost: (text) => !!target(find(text), "posts") };
    window.satchelFetchUser = window.satchelLookup = look;
})();
