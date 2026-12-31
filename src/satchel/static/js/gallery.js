/*
 * The grid of posts in the library.
 */
(() => {
    "use strict";

    const $ = (id) => document.getElementById(id);
    const BATCH = 90;
    const { make, say, posts: count, SITES } = window.satchelKit;
    const day = (date) => new Date(date).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
    // "É" is found by "e", and Arabic with or without its small marks.
    const plain = (text) => text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
    const owner = (p) => `${p.platform}:${p.user}`;
    const keyOf = (p) => `${owner(p)}:${p.id}:${p.total}:${p.gone ? 1 : 0}:${p.thumb ? 1 : 0}`;

    /*
     * `load` returns the posts; `only` says which of them belong here; `drawn(shown, all)` hears about every change.
     * `collection` is the number of the one that is shown, if any.
     */
    window.satchelGallery = ({ load, only = () => true, drawn = () => {}, collection = 0 }) => {
        let all = [], cards = new Map(), shown = BATCH, type = "all", account = "", words = [], loading = null;
        const picked = new Map();
        let picking = false;

        async function refresh() {
            loading ??= load().finally(() => { loading = null; });
            all = (await loading).filter(only);
            for (const p of all) {
                Object.assign(p, { stats: {}, music: p.sound ? { title: p.sound } : null, openProfile: () => { location.href = `/${p.platform}/${p.user}`; } },
                    { media: [], complete: false, direct_url: p.url });
                p._text = plain([p.description, p.sound, p.location, `@${p.user}`, p.date && `${day(p.date)} ${p.date.slice(0, 10)}`]
                    .filter(Boolean).join("\n"));
            }
            const owners = [...new Map(all.map((p) => [owner(p), p])).entries()].sort(([, a], [, b]) => a.user.localeCompare(b.user));
            if (!owners.some(([key]) => key === account)) account = "";
            $("p-account").hidden = owners.length < 2;
            $("p-account").replaceChildren(new Option("All accounts", ""), ...owners.map(([key, p]) => new Option(`@${p.user} · ${SITES[p.platform]}`, key)));
            $("p-account").value = account;
            $("p-gone").hidden = !all.some((p) => p.gone) || all.every((p) => p.gone);
            if ($("p-gone").hidden && type === "gone") type = "all";
            draw();
            return all;
        }

        const isType = (p) => type === "all" || (type === "gone" ? !!p.gone : p.type === "mixed" || p.type === type);
        const visible = () => all.filter((p) => (!account || owner(p) === account) && isType(p) && words.every((word) => (typeof word === "string" ? p._text.includes(word) : word.test(p._text))));

        function draw() {
            const list = visible();
            $("p-count").textContent = count(list.length);
            for (const pill of document.querySelectorAll("#p-types button")) pill.classList.toggle("active", pill.dataset.type === type);
            // Cards are kept, so pictures don't load again when something is added.
            const now = list.slice(0, shown).map((p) => {
                const key = keyOf(p);
                if (!cards.has(key)) cards.set(key, card(p));
                const node = cards.get(key);
                node.post = p;
                node.classList.toggle("selected", picked.has(key));
                return node;
            });
            const grid = $("p-grid");
            if (now.length !== grid.children.length || now.some((node, i) => node !== grid.children[i])) grid.replaceChildren(...now);
            $("p-end").textContent = list.length ? "" : words.length ? "No saved post says that." : "Nothing of this kind here.";
            $("p-more").hidden = list.length <= shown;
            drawn(list, all);
        }

        function card(p) {
            const node = make("button", undefined, "vcard"), open = () => { const list = visible(); window.openPost(list, list.indexOf(node.post), node.post.user, "posts"); };
            node.type = "button";
            node.setAttribute("aria-label", `${p.type === "video" ? "Video" : "Post"} by @${p.user}${p.date ? `, ${day(p.date)}` : ""}${p.description ? `: ${p.description.slice(0, 80)}` : ""}`);
            const img = new Image();
            img.loading = "lazy";
            img.decoding = "async";
            img.alt = "";
            img.addEventListener("error", () => img.remove());
            window.satchelRest(node, () => ({ p: node.post, kind: "posts", user: node.post.user }));
            if (p.thumb) img.src = p.thumb;
            else img.hidden = true;
            const top = make("div", undefined, "vcard-top-left"), bottom = make("div", undefined, "vcard-bottom");
            const meta = make("div", undefined, "vcard-bottom-meta");
            if (p.date) top.append(make("div", day(p.date), "vcard-date"));
            if (p.gone) top.append(make("div", "DELETED ONLINE", "vcard-badge gone"));
            meta.append(make("div", { photo: "PHOTO", video: "VIDEO", mixed: "MIXED" }[p.type], "vcard-badge"));
            if (p.total > 1) meta.append(make("div", `${p.total} slides`, "vcard-plays"));
            bottom.append(meta);
            node.append(img, make("div", undefined, "vcard-overlay"), make("div", "▶", "vcard-play"), top, bottom);
            window.satchelKit.hold(node, () => {
                if (!picking) choose(true);
                pick(node.post);
            });
            node.addEventListener("click", () => {
                if (picking) { pick(node.post); return; }
                open();
            });
            node.addEventListener("contextmenu", (e) => {
                e.preventDefault();
                e.stopPropagation();
                const one = node.post, chosen = picked.has(keyOf(one)) ? [...picked.values()] : [one];
                window.satchelMenu(e.clientX, e.clientY, [
                    ["Open", open],
                    ["↓ Save files", () => download(chosen)],
                    [picked.has(keyOf(one)) ? "Deselect" : "Select", () => { choose(true); pick(one); }],
                    null,
                    ["Collections…", () => menu(e, chosen)],
                    ...(one.url ? [null, [`Open on ${SITES[one.platform]}`, () => window.open(one.url, "_blank", "noopener")]] : []),
                ]);
            });
            return node;
        }

        // ---- choosing several
        function choose(on) {
            if (on === picking) return;
            if (on) satchelNav.openLayer(() => chosen(false));        // so Back ends it, too
            if (on) chosen(true);
            else satchelNav.closeLayer();
        }
        function chosen(on) {
            picking = on;
            if (!on) picked.clear();
            $("p-select").textContent = on ? "Done" : "Select";
            $("p-select").setAttribute("aria-pressed", String(on));
            showPicked();
            draw();
        }
        function pick(p) {
            const key = keyOf(p);
            if (!picked.delete(key)) picked.set(key, p);
            showPicked();
            draw();
        }
        function showPicked() {
            $("p-dock").hidden = !picking;
            $("p-selected").textContent = `${picked.size} selected`;
            $("p-collect").disabled = $("p-download").disabled = !picked.size;
        }

        // ---- the library, and files
        const menu = (at, chosen) => window.satchelKit.libraryMenu(at, chosen.map((p) => window.satchelKit.link(p)), () => {
            choose(false);
            refresh();
        });

        let busy = false;
        async function download(chosen) {
            if (busy) return;
            busy = true;
            let done = 0, problem = "";
            for (const p of chosen) {
                say(chosen.length > 1 ? `Saving ${done + 1} of ${chosen.length}` : "Saving…");
                try {
                    await satchel.savePost(p, { platform: p.platform, user: p.user, kind: "posts" });
                    done += 1;
                } catch (error) { problem = error.message; }
            }
            busy = false;
            say(problem ? `${done} of ${chosen.length} saved. ${problem}` : `${count(done)} saved to your files`, problem ? "err" : "ok");
            choose(false);
        }

        // ---- controls
        $("p-types").addEventListener("click", (e) => {
            if (!e.target.dataset.type) return;
            [type, shown] = [e.target.dataset.type, BATCH];
            draw();
        });
        $("p-account").addEventListener("change", (e) => { [account, shown] = [e.target.value, BATCH]; draw(); });
        let typing = 0;
        $("p-search").addEventListener("input", (e) => {
            clearTimeout(typing);
            typing = setTimeout(() => {
                // Parts of words are found, too, but a number is a whole one: "nov 5" isn't November 15.
                words = plain(e.target.value).split(/\s+/).filter(Boolean).map((word) => (/^\d+$/.test(word) ? new RegExp(`(?<!\\d)${word}(?!\\d)`) : word));
                shown = BATCH;
                draw();
            }, 80);
        });
        $("p-select").addEventListener("click", () => choose(!picking));
        $("p-collect").addEventListener("click", (e) => menu(e.currentTarget, [...picked.values()]));
        $("p-download").addEventListener("click", () => download([...picked.values()]));
        const end = new IntersectionObserver(([sight]) => {
            if (!sight.isIntersecting) return;
            shown += BATCH;
            draw();
            end.unobserve($("p-more"));         // so it looks again if there is still room
            end.observe($("p-more"));
        }, { rootMargin: "1200px" });
        end.observe($("p-more"));
        document.documentElement.style.setProperty("--card", `${[130, 165, 205, 260, 340][satchel.store.get("size", 2)]}px`);
        window.addEventListener("keydown", (e) => {
            if (document.querySelector(".pv-overlay:not([hidden])")) {
                if (e.ctrlKey || e.altKey || !window.satchelPostKey(e)) return;
            } else if (e.key === "Escape" && picking) choose(false);
            else if ((e.key === "/" && !e.target.matches("input, textarea, select")) || (e.ctrlKey && e.key.toLowerCase() === "f")) $("p-search").select();
            else return;
            e.preventDefault();
            e.stopImmediatePropagation();
        }, true);

        return { refresh };
    };
})();
