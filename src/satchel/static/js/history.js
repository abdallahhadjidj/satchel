/*
 * Search history panel + paste button.
 *
 * - History is kept in localStorage, separately for each platform (TikTok / Instagram).
 * - The panel opens when the search box is focused or typed in, and filters as you type.
 * - On a phone the start screen shows the list itself, in place of the dropdown.
 * - Pinned profiles stay on top and survive "Clear all".
 * - Click a row to search it again, x removes it, "Clear all" empties the list.
 * - Esc closes, Up/Down move through the rows, Enter picks the highlighted one.
 * - script.js calls satchelHistory.add(username) after every successful search.
 */
(() => {
    const form = document.querySelector(".search-row");
    const input = document.getElementById("url");
    const panel = document.getElementById("history-panel");
    const pasteBtn = document.getElementById("paste");
    if (!form || !input || !panel) return;

    const head = panel.querySelector(".history-head");
    const list = panel.querySelector(".history-list");
    const KEY = `satchel:history:${window.PLATFORM || "default"}`;
    let active = -1;

    // ---------------------------------------------------------- storage

    const clean = (name) => String(name || "").trim().replace(/^@/, "");

    function load() {
        try {
            const v = JSON.parse(localStorage.getItem(KEY));
            return Array.isArray(v) ? v.filter((x) => typeof x === "string") : [];
        } catch {
            return [];
        }
    }

    function save(items) {
        try {
            localStorage.setItem(KEY, JSON.stringify(items));
        } catch { /* storage full or blocked: history just won't persist */ }
    }

    function add(name) {
        const n = clean(name);
        if (!n) return;
        save([n, ...load().filter((x) => x.toLowerCase() !== n.toLowerCase())].slice(0, 50));
        renderHome();
    }

    function remove(name) {
        save(load().filter((x) => x !== name));
        savePins(pins().filter((x) => x !== name));
    }

    const PIN_KEY = `pins:${window.PLATFORM}`;
    const pins = () => satchel.store.get(PIN_KEY, []);
    const savePins = (names) => satchel.store.set(PIN_KEY, names);

    function togglePin(name) {
        const names = pins();
        savePins(names.includes(name) ? names.filter((x) => x !== name) : [...names, name]);
        if (!load().includes(name)) add(name);
    }

    // ----------------------------------------------------------- panel

    const CLOCK = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/>
        <path d="M12 7v5l3 2"/></svg>`;

    const PIN = `<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor"
        d="M14 12.41V5h1V4H8v1h1v7.41l-2 2V15h9v-.59zM17 14v2h-5v4.5l-.5 1.5l-.5-1.5V16H6v-2l2-2V6H7V3h9v3h-1v6z"/></svg>`;

    function isOpen() {
        return !panel.classList.contains("close");
    }

    function close() {
        panel.classList.add("close");
        active = -1;
    }

    function setActive(i) {
        const rows = [...list.children];
        rows.forEach((r, k) => r.classList.toggle("active", k === i));
        active = i;
        rows[i]?.scrollIntoView({ block: "nearest" });
    }

    function pick(name) {
        input.value = name;
        close();
        if (form.requestSubmit) form.requestSubmit();
        else form.dispatchEvent(new Event("submit", { cancelable: true, bubbles: true }));
    }

    function matches(typed = input.value) {
        const query = clean(typed).toLowerCase();
        const pinned = pins();
        return [...pinned, ...load().filter((x) => !pinned.includes(x))]
            .filter((x) => !query || x.toLowerCase().includes(query));
    }

    function makeHead() {
        const label = document.createElement("span");
        label.textContent = "Recent searches";
        const clear = document.createElement("button");
        clear.type = "button";
        clear.className = "history-clear";
        clear.textContent = "Clear all";
        clear.addEventListener("click", () => {
            save([]);
            render();
        });
        return [label, clear];
    }

    // names are set with textContent, never as HTML
    function makeRow(name) {
        const row = document.createElement("div");
        row.className = "history-item";
        row.setAttribute("role", "option");

        const icon = document.createElement("span");
        icon.className = "history-icon";
        icon.innerHTML = CLOCK;

        const isPinned = pins().includes(name);
        const pin = document.createElement("button");
        pin.type = "button";
        pin.className = "history-pin";
        pin.innerHTML = PIN;
        pin.title = isPinned ? "Unpin" : "Pin to top";
        pin.setAttribute("aria-label", `${pin.title}: ${name}`);
        pin.setAttribute("aria-pressed", String(isPinned));
        pin.addEventListener("click", (e) => {
            e.stopPropagation();
            togglePin(name);
            render();
        });

        const text = document.createElement("span");
        text.className = "history-name";
        text.textContent = name;

        const x = document.createElement("button");
        x.type = "button";
        x.className = "history-remove";
        x.setAttribute("aria-label", `Remove ${name}`);
        x.textContent = "✕";
        x.addEventListener("click", (e) => {
            e.stopPropagation();
            remove(name);
            render();
        });

        row.append(icon, text, pin, x);
        row.addEventListener("click", () => pick(name));
        return row;
    }

    // On a phone's start screen, and in the sidebar on a computer, the list is always on the page.
    const phone = window.matchMedia("(max-width: 767px)");
    const homeContent = document.getElementById("home-content");
    const homeList = document.getElementById("home-recent");

    function renderHome() {
        const any = pins().length + load().length > 0;
        homeList.hidden = !any;
        homeContent.classList.toggle("has-recent", any);
        homeList.querySelector(".history-head").replaceChildren(...makeHead());
        homeList.querySelector(".history-list").replaceChildren(...(DEVICE === "phone" ? matches() : matches("")).map(makeRow));
        document.dispatchEvent(new Event("satchel:recent"));
    }

    function render() {
        renderHome();
        const items = matches();
        const listed = DEVICE === "phone" ? phone.matches && !homeContent.hidden : !input.value;
        if (!items.length || listed) {
            close();
            return;
        }
        head.replaceChildren(...makeHead());
        head.hidden = !head.childElementCount;
        list.replaceChildren(...items.map(makeRow));
        active = -1;
        panel.classList.remove("close");
    }

    // ----------------------------------------------------------- events

    input.addEventListener("focus", render);
    input.addEventListener("input", render);

    input.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
            close();
        } else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && isOpen()) {
            e.preventDefault();
            const n = list.children.length;
            setActive(e.key === "ArrowDown" ? (active + 1) % n : (active - 1 + n) % n);
        } else if (e.key === "Enter" && isOpen() && active >= 0) {
            e.preventDefault();
            list.children[active].click();
        }
    });

    // "/" jumps to the search box from anywhere except a text field or an open popup
    document.addEventListener("keydown", (e) => {
        if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey) return;
        if (e.target.closest("input, textarea, select, [role=dialog]") || document.querySelector(".pv-overlay:not([hidden])")) return;
        e.preventDefault();
        input.focus();
        input.select();
    });

    // keep the input focused while clicking inside the panel
    panel.addEventListener("mousedown", (e) => e.preventDefault());

    document.addEventListener("mousedown", (e) => {
        if (!panel.parentElement.contains(e.target)) close();
    });

    form.addEventListener("submit", close);

    // ----------------------------------------------------- paste button

    // What a paste can be fetched as: a link anywhere in the text, or a single username.
    function fetchable(text) {
        return satchelLinks.find(text) || satchelLinks.hashtag(text)?.tag || (/^@?[\w][\w.-]{1,99}$/.test(text) ? text : "");
    }

    pasteBtn?.addEventListener("click", async () => {
        if (!phone.matches) input.focus();
        try {
            const text = (await window.satchelApp.readClipboard()).trim();
            const target = fetchable(text);
            if (target) pick(target);
            else if (text) {
                input.focus();
                input.value = text;
                input.dispatchEvent(new Event("input", { bubbles: true }));
            }
        } catch {
            window.setStatus?.("Satchel couldn't read the clipboard. Paste into the box instead.", "err");
            setTimeout(() => window.clearStatus?.(), 3500);
        }
    });

    renderHome();
    window.satchelHistory = { add, remove, load, renderHome, fetchable, open: pick };
})();
