/*
 * The library page: every post saved as a link, or one collection of them; and adding links.
 */
(() => {
    "use strict";

    const $ = (id) => document.getElementById(id);
    const page = $("library"), collection = Number(page.dataset.collection);
    const { make, say, twice, post, posts, clock, nameField } = window.satchelKit;
    let library = null, look = "", exported = null, empty = false;

    const gallery = window.satchelGallery({
        load: async () => (await satchel.json("/library/posts")).posts,
        only: (p) => !collection || p.collections.includes(collection),
        drawn: (_shown, all) => {
            $("p-gallery").hidden = !all.length;
            empty = !all.length;
            $("l-empty").hidden = !empty || !!library?.links.waiting;
            $("l-empty").textContent = collection ? (window.DEVICE === "phone" ? "This collection is empty. Open a post and tap the bookmark." : "This collection is empty. Right-click a post anywhere and choose Save to library.")
                : (window.DEVICE === "phone" ? "Nothing here yet. Open a post and tap the bookmark, hold posts to choose several, or add links."
                    : "Nothing here yet. Right-click a post on any profile and choose Save to library, or add links.");
        },
        collection,
    });

    async function act(work) {
        try { await work(); } catch (error) { say(error.message, "err"); }
        window.satchelKit.refresh();
    }

    // ---- state, looked at every few seconds, see kit.js
    let problems = "";
    document.addEventListener("satchel:state", ({ detail }) => {
        library = detail.library;
        const { links } = library, here = library.collections.find((one) => one.id === collection);
        if (collection && !here) { location.replace("/library"); return; }
        if (here && document.activeElement !== $("l-name")) $("l-name").value = here.name;
        document.title = `${here?.name || "Library"} — ${window.APP_NAME}`;

        $("l-empty").hidden = !empty || !!links.waiting;
        $("l-progress").hidden = !links.waiting;
        const running = !!detail.run;
        $("l-state").textContent = running ? "Reading" : "Links";
        $("l-count").textContent = `${posts(links.waiting)} still to read`;
        $("l-note").textContent = links.rest ? `${links.rest.reason.replace(/\.$/, "")}. It goes on after ${clock(links.rest.until)}.`
            : running ? "This goes on while you do something else." : "Waiting for its turn.";
        $("l-failed").hidden = !links.failed;
        $("l-failed-count").textContent = `${posts(links.failed)} couldn't be read`;
        const now = JSON.stringify(links.problems);
        if (now !== problems) {
            $("l-problems").replaceChildren(...links.problems.map((one) => {
                const row = make("li"), link = make("a", one.url.replace("https://www.", ""));
                Object.assign(link, { href: one.url, target: "_blank", rel: "noopener" });
                row.append(link, make("span", one.reason));
                return row;
            }));
        }
        problems = now;
        const names = library.collections.map((one) => one.name);
        if ($("l-collections").children.length !== names.length) $("l-collections").replaceChildren(...names.map((name) => new Option(name, name)));

        const seen = `${library.posts}:${library.gone}:${library.look}:${here?.count}`;
        if (seen !== look) {
            look = seen;
            gallery.refresh().catch(() => { look = ""; });
        }
    });
    document.addEventListener("visibilitychange", () => { if (!document.hidden) look = ""; });

    // ---- a collection
    if (collection) {
        nameField($("l-name"), () => library.collections.find((one) => one.id === collection)?.name || "",
            (name) => act(() => post(`/library/collections/${collection}`, { name })));
        twice($("l-remove"), "Delete? The posts stay", async () => {
            await act(() => post(`/library/collections/${collection}/remove`));
            location.href = "/library";
        });
    }

    // ---- adding links
    function open(on) {
        $("l-import").hidden = !on;
        $("l-import-btn").setAttribute("aria-expanded", String(on));
        if (on) $("l-text").focus();
    }
    $("l-import-btn").addEventListener("click", () => {
        open($("l-import").hidden);
        const here = library?.collections.find((one) => one.id === collection);
        if (here && !$("l-collection").value) $("l-collection").value = here.name;
    });
    $("l-file").addEventListener("click", async () => {
        const label = $("l-file").textContent;
        $("l-file").disabled = true;
        $("l-file").textContent = "Reading…";
        try {
            const found = JSON.parse(await window.satchelApp.call("readExport"));
            if (found.error) throw new Error(found.error);
            exported = found;
            $("l-lists").replaceChildren(...exported.lists.map((one, number) => {
                const row = make("label", undefined, "dl-check"), box = make("input");
                Object.assign(box, { type: "checkbox", checked: one.on, value: number });
                row.append(box, make("span", `${one.collection ? `Collection “${one.collection}”` : one.name}, ${posts(one.count)}`));
                return row;
            }));
        } catch (error) { say(error.message, "err"); }
        $("l-file").disabled = false;
        $("l-file").textContent = label;
    });
    $("l-import").addEventListener("submit", async (e) => {
        e.preventDefault();
        const lists = [...$("l-lists").querySelectorAll("input:checked")].map((box) => Number(box.value));
        $("l-start").disabled = true;
        try {
            const done = await post("/library/links", { text: $("l-text").value, token: exported?.token, lists, collection: $("l-collection").value.trim() });
            say([done.added ? `Adding ${posts(done.added)}` : "", done.known ? `${done.known.toLocaleString("en")} already here` : "",
                done.others ? `${done.others} other links left out` : ""].filter(Boolean).join(" · "));
            exported = null;
            $("l-lists").replaceChildren();
            $("l-text").value = $("l-collection").value = "";
            open(false);
        } catch (error) { say(error.message, "err"); }
        $("l-start").disabled = false;
        window.satchelKit.refresh();
    });
    twice($("l-stop"), "Stop? What was read stays", () => act(() => post("/library/links/stop")));
    $("l-retry").addEventListener("click", () => act(() => post("/library/links/retry")));
    $("l-forget").addEventListener("click", () => act(() => post("/library/links/forget")));
})();
