/*
 * What the pages share: menus, saving to the library, messages and small helpers.
 */
(() => {
    "use strict";

    // ---- a menu at a point of the window
    const phone = document.documentElement.dataset.device === "phone";
    let menu = null, shade = null;
    function closeMenu() {
        menu?.remove();
        shade?.remove();
        menu = shade = null;
    }

    // On a phone Back closes the menu, so it is a layer of satchelNav there. `then` runs once it's gone.
    let afterMenu = null;
    function leaveMenu(then) {
        if (!menu) return;
        if (phone) {
            afterMenu = then;
            satchelNav.closeLayer();
        } else {
            closeMenu();
            then?.();
        }
    }

    function openMenu(x, y, items) {
        closeMenu();
        menu = document.createElement("div");
        menu.className = "menu";
        menu.setAttribute("role", "menu");
        for (const item of items) {
            if (!item) { menu.append(document.createElement("hr")); continue; }
            const [label, run, key = ""] = item;
            const button = document.createElement("button");
            button.type = "button";
            button.setAttribute("role", "menuitem");
            const hint = document.createElement("span");
            hint.textContent = key;
            button.append(label, hint);
            button.addEventListener("click", () => leaveMenu(run));
            menu.append(button);
        }
        if (phone) {                    // on a phone the menu lies over the page, at the bottom
            shade = document.createElement("div");
            shade.className = "menu-shade";
            document.body.append(shade);
            // Held open, the menu appears under the finger: lifting it isn't a tap on the menu.
            let pressed = false;
            for (const node of [menu, shade]) {
                node.addEventListener("pointerdown", () => { pressed = true; });
                node.addEventListener("click", (e) => { if (e.detail && !pressed) e.stopImmediatePropagation(); }, true);
            }
            shade.addEventListener("click", () => leaveMenu());
            afterMenu = null;
            satchelNav.openLayer(() => {
                closeMenu();
                if (afterMenu) setTimeout(afterMenu);
            });
        }
        document.body.append(menu);
        menu.style.left = `${Math.min(x, window.innerWidth - menu.offsetWidth - 8)}px`;
        menu.style.top = `${Math.min(y, window.innerHeight - menu.offsetHeight - 8)}px`;
    }

    window.satchelMenu = Object.assign(openMenu, { close: () => leaveMenu() });

    function menuKey(e) {
        const buttons = [...menu.querySelectorAll("button")], at = buttons.indexOf(document.activeElement);
        if (e.key === "ArrowDown") buttons[(at + 1) % buttons.length].focus();
        else if (e.key === "ArrowUp") buttons[(at <= 0 ? buttons.length : at) - 1].focus();
        else if (e.key === "Escape") leaveMenu();
        else if (e.key === "Enter" && at >= 0) buttons[at].click();
        e.preventDefault();
        e.stopImmediatePropagation();
    }
    // The platforms, under their button
    const platforms = document.getElementById("plat-menu");
    platforms?.addEventListener("click", () => {
        const { left, bottom, width } = platforms.getBoundingClientRect();
        openMenu(left, bottom + 5, Object.entries(window.SITES).map(([key, site]) =>
            [site.name, () => { window.location.href = `/${key}`; }, key === window.PLATFORM ? "✓" : ""]));
        if (!phone) menu.style.minWidth = `${width}px`;
    });

    window.addEventListener("keydown", (e) => { if (menu && e.key !== "Tab") menuKey(e); }, true);
    if (!phone) {
        window.addEventListener("pointerdown", (e) => { if (!e.target.closest(".menu")) closeMenu(); }, true);
        window.addEventListener("scroll", closeMenu, { passive: true });
        window.addEventListener("blur", closeMenu);
    }

    // Holding a finger on a card. `run` is called once; the tap that ends it does nothing else.
    function hold(card, run) {
        let timer = 0, held = false, x = 0, y = 0;
        const cancel = () => clearTimeout(timer);
        card.addEventListener("pointerdown", (e) => {
            held = false;
            if (e.pointerType === "mouse" || (e.target !== card && e.target.closest("button") !== card && e.target.closest("button"))) return;
            [x, y] = [e.clientX, e.clientY];
            cancel();
            timer = setTimeout(() => {
                held = true;
                window.satchelApp.tick();
                run();
            }, 420);
        });
        card.addEventListener("pointermove", (e) => {
            if (Math.hypot(e.clientX - x, e.clientY - y) > 10) cancel();
        });
        for (const name of ["pointerup", "pointercancel", "pointerleave"]) card.addEventListener(name, cancel);
        card.addEventListener("contextmenu", (e) => {
            if (!phone) return;         // the right-click menu; its event has no pointerType in WebKit
            e.preventDefault();
            e.stopImmediatePropagation();
        });
        card.addEventListener("click", (e) => {
            if (!held) return;
            held = false;
            e.stopImmediatePropagation();
        }, true);
    }

    // ---- helpers
    let hiding = 0;
    function say(message, look = "ok") {
        const toast = document.getElementById("dl-toast");
        toast.textContent = message;
        toast.className = `dl-toast ${look}`;
        toast.hidden = false;
        clearTimeout(hiding);
        hiding = setTimeout(() => { toast.hidden = true; }, 4000);
    }
    window.satchelToast ??= say;

    function make(tag, text, className) {
        const node = document.createElement(tag);
        if (text !== undefined) node.textContent = text;
        if (className) node.className = className;
        return node;
    }

    // A second click does it, so nothing goes by accident.
    function twice(button, question, run) {
        const label = button.textContent;
        button.addEventListener("click", () => {
            if (button.dataset.sure) { run(); return; }
            button.dataset.sure = "1";
            button.textContent = question;
            setTimeout(() => { delete button.dataset.sure; button.textContent = label; }, 4000);
        });
    }

    // Asks for a name above everything else, also above an open post. Resolves with null when it's called off.
    function ask(question) {
        return new Promise((resolve) => {
            const shade = make("div", undefined, "ask"), form = make("form"), input = make("input", undefined, "sb-input");
            const row = make("div"), no = make("button", "Cancel", "btn-ghost"), yes = make("button", "Create", "btn-solid");
            no.type = "button";
            Object.assign(input, { maxLength: 80, autocomplete: "off", spellcheck: false });
            input.setAttribute("aria-label", question);
            form.setAttribute("role", "dialog");
            form.setAttribute("aria-label", question);
            row.append(no, yes);
            form.append(make("strong", question), input, row);
            shade.append(form);
            let result = null;
            const gone = () => { shade.remove(); resolve(result); };
            const end = (answer) => {
                result = answer;
                if (phone) satchelNav.closeLayer();
                else gone();
            };
            no.addEventListener("click", () => end(null));
            let down = null;
            shade.addEventListener("pointerdown", (e) => { down = e.target; });
            shade.addEventListener("click", (e) => { if (e.target === shade && down === shade) end(null); });
            form.addEventListener("submit", (e) => { e.preventDefault(); if (input.value.trim()) end(input.value); });
            shade.addEventListener("keydown", (e) => {          // the keys of the page below stay quiet
                e.stopPropagation();
                if (e.key === "Escape") end(null);
            });
            document.body.append(shade);
            if (phone) satchelNav.openLayer(gone);
            input.focus();
        });
    }

    // The list of collections, in the sidebar or above the posts.
    function showCollections(library) {
        const list = document.getElementById("library-list");
        const rows = [["All saved posts", library.posts, "/library"], ...library.collections.map((one) => [one.name, one.count, `/library/collection/${one.id}`])];
        const now = JSON.stringify(rows);
        if (list.dataset.now === now) return;       // so a list that was scrolled stays where it is
        list.dataset.now = now;
        list.replaceChildren(...rows.map(([name, count, href]) => {
            const row = make("a", undefined, "side-row");
            row.href = href;
            row.classList.toggle("current", location.pathname === href);
            row.append(make("span", name), make("span", count));
            return row;
        }));
        if (phone) list.querySelector(".current")?.scrollIntoView({ block: "nearest", inline: "center" });
    }
    document.getElementById("collection-new")?.addEventListener("click", async () => {
        const name = await ask("New collection");
        if (!name) return;
        try { location.href = `/library/collection/${(await post("/library/collections", { name })).id}`; } catch (error) { say(error.message, "err"); }
    });

    const many = (n, one, more = `${one}s`) => `${n.toLocaleString("en")} ${n === 1 ? one : more}`;
    const posts = (n) => many(n, "post");

    const post = (path, body = {}) => satchel.json(path, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });

    // What the library keeps of a post: where it is and what it says.
    const link = (p, platform = window.PLATFORM, user = "") => ({
        platform: p.platform || platform, id: String(p.id), user: p.user || user, date: p.date, type: p.type, total: p.total,
        description: p.description, location: p.location,
        sound: p.sound || [p.music?.title, p.music?.author].filter(Boolean).join(" — "),
    });

    // The menu that saves links in the library, and sorts them. `at`: a button or a mouse event.
    async function libraryMenu(at, links, changed = () => {}) {
        const box = at.getBoundingClientRect?.(), [x, y] = box ? [box.left, box.top - 8] : [at.clientX, at.clientY];
        const some = links.length === 1 ? "" : ` ${posts(links.length)}`;
        async function send(path, message, body = {}) {
            try {
                for (let i = 0; i < links.length; i += 100) await post(path, { ...body, posts: links.slice(i, i + 100) });
                say(message);
            } catch (error) { say(error.message, "err"); }
            window.satchelKit.refresh?.();
            changed();
        }
        const save = (one) => send("/library/save", `${some ? `${some.trim()} saved` : "Saved"} to ${one?.name || "your library"}`, { collection: one?.id });
        let known, collections;
        try {
            ({ posts: known, collections } = await post("/library/where", { posts: links.map(({ platform, id }) => ({ platform, id })) }));
        } catch (error) { say(error.message, "err"); return; }
        const kept = links.map((one) => known[`${one.platform}:${one.id}`]), all = kept.every(Boolean);
        openMenu(x, y, [
            all ? ["Remove from library", () => send("/library/remove", "Removed from your library")] : [`Save${some} to library`, () => save()],
            null,
            ...collections.map((one) => (kept.every((inside) => inside?.includes(one.id))
                ? [`✓ ${one.name}`, () => send(`/library/collections/${one.id}/posts`, `Taken out of ${one.name}`, { on: false }), String(one.count)]
                : [one.name, () => save(one), String(one.count)])),
            ["New collection…", async () => {
                const name = await ask("New collection");
                if (!name) return;
                try { save({ id: (await post("/library/collections", { name })).id, name: name.trim() }); } catch (error) { say(error.message, "err"); }
            }],
        ]);
    }

    window.satchelKit = {
        say, make, twice, ask, hold, link, libraryMenu, showCollections, post, posts,
        SITES: Object.fromEntries(Object.entries(window.SITES).map(([key, site]) => [key, site.name])),
        clock: (seconds) => new Date(seconds * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        // A name field that is saved when it is left; Escape brings the old name back.
        nameField(input, old, save) {
            input.addEventListener("change", () => save(input.value));
            input.addEventListener("keydown", (e) => {
                if (e.key === "Escape") input.value = old();
                if (e.key === "Escape" || e.key === "Enter") input.blur();
            });
        },
    };

    // ---- keep up with the library where its list is shown
    if (document.getElementById("library-list")) {
        let next = 0;
        const load = async () => {
            clearTimeout(next);
            let wait = 6000;
            try {
                const state = await satchel.json("/library/state");
                showCollections(state.library);
                document.dispatchEvent(new CustomEvent("satchel:state", { detail: state }));
                if (state.library.links.waiting) wait = 1500;
            } catch { /* the next look may work */ }
            clearTimeout(next);
            next = setTimeout(load, wait);
        };
        window.satchelKit.refresh = load;
        document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
        document.addEventListener("DOMContentLoaded", load);        // once the page's other scripts listen
    }
})();
