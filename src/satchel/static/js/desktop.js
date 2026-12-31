/*
 * What a mouse, a keyboard and a large window add. Only loaded in the desktop app, after the others.
 */
(() => {
    "use strict";

    const $ = (id) => document.getElementById(id);
    const viewer = $("viewer"), sidebar = $("sidebar"), search = $("url"), root = document.documentElement;
    const shown = (selector) => [...document.querySelectorAll(selector)].find((node) => node.offsetParent !== null);
    const popup = () => document.querySelector(".pv-overlay:not([hidden])");
    const typing = (node) => !!node.closest?.("input:not([type=checkbox]), textarea, select");

    // ---- layout: filters above the grid, the ZIP panel as a dialog, recent profiles in the sidebar
    $("ws-filter").append($("type-filter-group"), $("sort-select"), $("post-search"));
    document.body.append($("archive-workbench"));
    sidebar.insertBefore($("home-recent"), sidebar.querySelector(".sb-footer"));

    function markCurrent() {
        const user = satchelNav.userInUrl().toLowerCase();
        for (const row of document.querySelectorAll("#home-recent .history-item")) {
            row.classList.toggle("current", !!user && row.querySelector(".history-name").textContent.toLowerCase() === user);
        }
    }
    document.addEventListener("satchel:recent", markCurrent);
    new MutationObserver(markCurrent).observe(document.querySelector("title"), { childList: true });
    markCurrent();

    // ---- picture size
    const SIZES = [130, 165, 205, 260, 340];
    function setSize(index) {
        const size = Math.max(0, Math.min(SIZES.length - 1, index));
        const top = [...document.querySelectorAll("#vgrid .vcard")].find((c) => c.getBoundingClientRect().bottom > 60);
        root.style.setProperty("--card", `${SIZES[size]}px`);
        root.toggleAttribute("data-small", size === 0);
        $("size-down").disabled = size === 0;
        $("size-up").disabled = size === SIZES.length - 1;
        satchel.store.set("size", size);
        if (top && window.scrollY > 200) top.scrollIntoView({ block: "center" });      // keep the place
    }
    const resize = (step) => setSize(satchel.store.get("size", 2) + step);
    setSize(satchel.store.get("size", 2));
    $("size-down").addEventListener("click", () => resize(-1));
    $("size-up").addEventListener("click", () => resize(1));
    let turned = 0;
    window.addEventListener("wheel", (e) => {
        if (!e.ctrlKey) return;
        e.preventDefault();
        turned += e.deltaY;
        if (Math.abs(turned) < 60 || popup()) return;
        resize(turned < 0 ? 1 : -1);
        turned = 0;
    }, { passive: false });

    // ---- shortcuts dialog
    const keys = document.createElement("section");
    keys.className = "keys";
    keys.id = "keys";
    keys.setAttribute("role", "dialog");
    keys.setAttribute("aria-label", "Shortcuts");
    keys.innerHTML = `<div class="keys-head"><h2>Shortcuts</h2><button class="pv-close" type="button" aria-label="Close">✕</button></div><dl>
        <h3>Anywhere</h3>
        <dt>Open the copied link or name</dt><dd><kbd>Ctrl</kbd> <kbd>V</kbd></dd>
        <dt>Search</dt><dd><kbd>/</kbd></dd>
        <dt>Back</dt><dd><kbd>Alt</kbd> <kbd>←</kbd></dd>
        <h3>Posts</h3>
        <dt>Move, open</dt><dd><kbd>← ↑ ↓ →</kbd> <kbd>Enter</kbd></dd>
        <dt>Save</dt><dd><kbd>D</kbd></dd>
        <dt>Select, up to here</dt><dd><kbd>Space</kbd> <kbd>Shift</kbd> + click</dd>
        <dt>Select all</dt><dd><kbd>Ctrl</kbd> <kbd>A</kbd></dd>
        <dt>Search captions</dt><dd><kbd>Ctrl</kbd> <kbd>F</kbd></dd>
        <dt>Picture size</dt><dd><kbd>Ctrl</kbd> <kbd>+</kbd> <kbd>−</kbd></dd>
        <h3>An open post</h3>
        <dt>Previous, next post</dt><dd><kbd>←</kbd> <kbd>→</kbd></dd>
        <dt>Previous, next slide</dt><dd><kbd>↑</kbd> <kbd>↓</kbd></dd>
        <dt>Play or pause, mute</dt><dd><kbd>Space</kbd> <kbd>M</kbd></dd>
        <dt>Back or forward 5 seconds</dt><dd><kbd>J</kbd> <kbd>L</kbd></dd>
        <dt>Full screen</dt><dd><kbd>F</kbd></dd>
        <dt>Screenshot of a video</dt><dd><kbd>S</kbd></dd>
        <dt>Zoom a photo</dt><dd>wheel <kbd>+</kbd> <kbd>−</kbd> <kbd>0</kbd></dd>
        <dt>Save, close</dt><dd><kbd>D</kbd> <kbd>Esc</kbd></dd>
        <h3>Stories and highlights</h3>
        <dt>Previous, next</dt><dd><kbd>←</kbd> <kbd>→</kbd></dd>
        <dt>Previous, next highlight</dt><dd><kbd>↑</kbd> <kbd>↓</kbd></dd>
        <dt>Pause, mute</dt><dd><kbd>Space</kbd> <kbd>M</kbd></dd></dl>`;
    document.body.append(keys);
    keys.querySelector(".pv-close").addEventListener("click", satchelNav.closeLayer);
    $("keys-btn").addEventListener("click", () => window.satchelSheet.show(keys, $("keys-btn")));

    // ---- the grid by keyboard
    let last = null;                // the card used last; the arrows go on from it
    const cards = () => [...document.querySelectorAll("#viewer .vcard[data-selkey], #viewer .hcard")].filter((c) => c.offsetParent);

    function focusCard(card) {
        if (!card) return;
        last = card;
        card.tabIndex = -1;
        card.focus({ preventScroll: true });
        const { top, bottom } = card.getBoundingClientRect();
        if (top < 70 || bottom > window.innerHeight - 12) card.scrollIntoView({ block: "center" });
        else if (card.classList.contains("hcard")) card.scrollIntoView({ block: "nearest", inline: "nearest" });
    }

    function move(key) {
        const all = cards(), from = all.indexOf(last);
        const posts = all.filter((c) => c.classList.contains("vcard"));
        if (from < 0) return focusCard(posts.find((c) => c.getBoundingClientRect().top > 0) || posts[0] || all[0]);
        if (key === "ArrowLeft" || key === "ArrowRight") return focusCard(all[from + (key === "ArrowLeft" ? -1 : 1)]);
        // The next row holds highlights or posts, so it is found by its place: the nearest card in it.
        const here = last.getBoundingClientRect(), down = key === "ArrowDown";
        const rows = all.map((c) => [c, c.getBoundingClientRect()]).filter(([, r]) => (down ? r.top >= here.bottom - 2 : r.bottom <= here.top + 2));
        const edge = down ? Math.min(...rows.map(([, r]) => r.top)) : Math.max(...rows.map(([, r]) => r.top));
        const middle = (r) => Math.abs(r.left + r.width / 2 - here.left - here.width / 2);
        focusCard(rows.filter(([, r]) => Math.abs(r.top - edge) < 4).sort((a, b) => middle(a[1]) - middle(b[1]))[0]?.[0]);
    }

    viewer.addEventListener("click", (e) => { last = e.target.closest(".vcard, .hcard") || last; }, true);
    const reveal = window.satchelReveal;
    window.satchelReveal = (kind, id) => {
        reveal(kind, id);
        last = cards().find((c) => c.dataset.selkey === `${kind}:${id}`) || last;
    };

    const check = (card) => card.querySelector(".vcard-check-btn, .hcard-check");

    function gridKey(e) {
        const card = document.activeElement?.closest?.(".vcard, .hcard");
        if (e.key.startsWith("Arrow")) move(e.key);
        else if (!card || e.target.closest("button")) return false;
        else if (e.key === "Enter") card.click();
        else if (e.key === " ") check(card)?.click();
        else if (e.key.toLowerCase() === "d") card.querySelector(".vcard-dl-btn")?.click();
        else return false;
        return true;
    }

    function ctrlKey(e) {
        const key = e.key.toLowerCase(), browsing = viewer.classList.contains("on") && !popup();
        if (key === "v" && !popup()) paste();
        else if (key === "l") search.select();
        else if (key === "f" && browsing) shown("#post-search")?.select();
        else if (key === "a" && browsing) shown("#select-mode-btn") && $("select-all-btn").click();
        else if (key === "+" || key === "=") resize(1);
        else if (key === "-") resize(-1);
        else if (key === "0") setSize(2);
        else return false;
        return true;
    }

    // First in line, so a focused video doesn't also act on the key.
    window.addEventListener("keydown", (e) => {
        const sheet = window.satchelSheet.isOpen();
        let used = false;
        if (e.altKey || e.metaKey) return;
        if (e.key === "Escape") {
            if (popup()) return;                                    // closes itself
            if (sheet) satchelNav.closeLayer();
            else if (typing(e.target)) { e.target.blur(); return; }
            else if (viewer.querySelector(".select-mode")) satchelNav.closeLayer();
            used = true;
        } else if (typing(e.target)) {
            if (e.ctrlKey && "lf".includes(e.key.toLowerCase())) used = ctrlKey(e);
        } else if (sheet) return;
        else if (e.ctrlKey) used = ctrlKey(e);
        else if (popup()) used = !!popup().querySelector(".pv-stage") && window.satchelPostKey(e);
        else if (e.key === "?") { $("keys-btn").click(); used = true; }
        else if (viewer.classList.contains("on")) used = gridKey(e);
        if (!used) return;
        e.preventDefault();
        e.stopImmediatePropagation();
    }, true);

    // ---- links from elsewhere: paste anywhere, or drop on the window
    function openText(text) {
        const target = window.satchelHistory.fetchable(text.trim());
        if (target) window.satchelHistory.open(target);
        else window.satchelToast(`That isn't a link to ${Object.values(window.SITES).map((site) => site.name).join(", ").replace(/, ([^,]+)$/, " or $1")}.`, "err");
    }
    async function paste() {
        const text = await window.satchelApp.readClipboard();
        if (text.trim()) openText(text);
    }

    // A link pasted into the empty search box opens at once, too.
    search.addEventListener("paste", (e) => {
        const text = e.clipboardData.getData("text/plain").trim();
        if (search.value || !/^https?:/i.test(text) || !window.satchelHistory.fetchable(text)) return;
        e.preventDefault();
        openText(text);
    });

    const drop = document.createElement("div");
    drop.className = "drop";
    drop.hidden = true;
    drop.textContent = "Drop the link to open it";
    document.body.append(drop);
    let leaving = 0;
    window.addEventListener("dragover", (e) => {
        e.preventDefault();
        clearTimeout(leaving);
        drop.hidden = false;
        leaving = setTimeout(() => { drop.hidden = true; }, 200);   // these events stop when it leaves
    });
    window.addEventListener("drop", (e) => {
        e.preventDefault();
        drop.hidden = true;
        openText(e.dataTransfer.getData("text/uri-list") || e.dataTransfer.getData("text/plain") || "");
    });
    window.addEventListener("dragstart", (e) => { if (!typing(e.target)) e.preventDefault(); });

    // ---- right-click menu
    const openMenu = window.satchelMenu, closeMenu = window.satchelMenu.close;
    const copy = (text) => satchelLinks.copy(text, "Link copied");
    const site = window.SITE.name;
    const links = (url) => (url ? [null, ["Copy link", () => copy(url)], [`Open on ${site}`, () => window.open(url, "_blank", "noopener")]] : []);

    window.addEventListener("contextmenu", (e) => {
        const card = e.target.closest(".vcard[data-selkey], .hcard"), overlay = popup();
        if (typing(e.target) || String(window.getSelection())) return closeMenu();
        e.preventDefault();
        const link = e.target.closest("a.fetchable");
        if (link) {
            openMenu(e.clientX, e.clientY, [["Open in Satchel", () => link.click()], null, ["Copy link", () => copy(link.href)],
                ["Open in the browser", () => window.open(link.href, "_blank", "noopener")]]);
        } else if (card) {
            last = card;
            const save = card.querySelector(".vcard-dl-btn");
            openMenu(e.clientX, e.clientY, [["Open", () => { if (viewer.querySelector(".select-mode")) satchelNav.closeLayer(); setTimeout(() => card.click(), 80); }, "Enter"],
                ...(save ? [["Save", () => save.click(), "D"]] : []), [card.classList.contains("selected") ? "Deselect" : "Select", () => check(card).click(), "Space"],
                ...(card.kind === "posts" ? [["Save to library…", () => window.satchelKit.libraryMenu(e, [window.satchelKit.link(card.post, window.PLATFORM, satchelNav.userInUrl())])]] : []),
                ...links(card.dataset.url)]);
        } else if (overlay && e.target.closest(".pv-media")) {
            const one = overlay.querySelector(".pv-one:not([hidden])"), all = overlay.querySelector(".pv-all:not([hidden])"), shot = e.target.closest(".vp")?.querySelector(".vp-shot");
            openMenu(e.clientX, e.clientY, [...(one ? [[all ? "Save this slide" : "Save", () => one.click()]] : []), ...(all ? [["Save the whole post", () => all.click()]] : []),
                ...(shot ? [["Save a screenshot", () => shot.click(), "S"]] : []),
                ...links(overlay.querySelector(".pv-open:not([hidden])")?.href)]);
        } else closeMenu();
    });

    // ---- after saving, the message leads to the file
    window.satchelAfterSave = (toast) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "toast-action";
        button.textContent = "Show file";
        button.addEventListener("click", () => window.satchelApp.call("showSaved"));
        toast.append(button);
    };

    if (!viewer.classList.contains("on") && !satchelNav.userInUrl()) search.focus();
})();
