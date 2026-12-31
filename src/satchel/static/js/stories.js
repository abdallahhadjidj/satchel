/*
 * The player for stories and highlights: fills the screen and goes on by itself.
 *
 * openStories({ groups, index, ... }) plays groups one after another. A group is
 *   { title, kind, posts }   someone's stories (one post each), or one highlight (one post with many files).
 */
(() => {
    "use strict";

    const PHOTO = 5000;             // ms a photo stays
    const HOLD = 300;               // ms after which a press means "wait" instead of "go on"
    const make = (tag, className, text) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    };
    const icon = (path) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
    const PLAY = icon("M8 5v14l11-7z"), PAUSE = icon("M7 5h4v14H7zM13 5h4v14h-4z");
    const SHOT = icon("M9 4 7.200 6H4a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-3.200L15 4zM12 8.500a4.500 4.500 0 1 1 0 9 4.500 4.500 0 0 1 0-9zm0 2a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5z");

    let root = null, ui = {}, show = null;      // show: what is playing now, null when closed
    let overflow = "", frame = 0;

    // ---- where we are: a group, and one of its files
    const group = () => show.groups[show.g];
    // Files that aren't looked up yet count as one, or as many as the platform announced.
    const files = (one) => one.posts.flatMap((p) => Array.from({ length: p.media?.length || p.total || 1 }, (_, j) => ({ p, j })));
    const now = () => files(group())[show.n];
    const target = (p) => ({ platform: p.platform || window.PLATFORM, user: p.user || show.user, kind: group().kind });

    function when(text) {
        const date = new Date(text || "");
        if (isNaN(date)) return "";
        const minutes = Math.floor((Date.now() - date) / 60000);
        if (minutes >= 0 && minutes < 1440) return minutes < 1 ? "just now" : minutes < 60 ? `${minutes}m ago` : `${Math.floor(minutes / 60)}h ago`;
        return date.toLocaleString("en-US", { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" });
    }

    function build() {
        root = make("div", "pv-overlay st");
        root.hidden = true;
        root.tabIndex = -1;
        root.setAttribute("role", "dialog");
        root.setAttribute("aria-modal", "true");
        root.setAttribute("aria-label", "Stories");
        root.innerHTML = `
            <button class="st-side st-prev computer-only" type="button" aria-label="Previous">←</button>
            <div class="st-box">
                <div class="st-stage"></div>
                <div class="st-spin"></div>
                <div class="st-top">
                    <div class="st-bars"></div>
                    <div class="st-head">
                        <button class="st-who" type="button"><strong></strong><span></span></button>
                        <button class="vp-btn st-play" type="button"></button>
                        <span class="st-volume"></span>
                        <button class="vp-btn st-close" type="button" aria-label="Close">✕</button>
                    </div>
                </div>
                <div class="st-foot">
                    <button class="btn-solid st-save" type="button"></button>
                    <button class="btn-outline st-all" type="button"></button>
                    <button class="btn-outline st-shot" type="button" aria-label="Save a screenshot" title="Save a screenshot (S)">${SHOT}</button>
                    <a class="btn-outline st-open" target="_blank" rel="noopener" aria-label="Open original" title="Open original">↗</a>
                </div>
            </div>
            <button class="st-side st-next computer-only" type="button" aria-label="Next">→</button>`;
        document.body.append(root);
        const find = (name) => root.querySelector(`.st-${name}`);
        for (const name of ["prev", "next", "box", "stage", "bars", "who", "play", "volume", "close", "save", "all", "shot", "open", "foot"]) ui[name] = find(name);
        ui.prev.addEventListener("click", () => step(-1));
        ui.next.addEventListener("click", () => step(1));
        ui.close.addEventListener("click", satchelNav.closeLayer);
        ui.play.addEventListener("click", () => pause(!show.paused));
        ui.save.addEventListener("click", saveOne);
        ui.all.addEventListener("click", saveAll);
        ui.shot.addEventListener("click", shoot);
        ui.who.addEventListener("click", () => {
            const { openProfile } = show;
            if (!openProfile) return;
            satchelNav.dropLayers();
            openProfile();
        });
        root.addEventListener("click", (e) => { if (e.target === root) satchelNav.closeLayer(); });
        root.addEventListener("contextmenu", (e) => { if (!e.target.closest("a")) e.preventDefault(); });
        document.addEventListener("visibilitychange", () => { if (show && document.hidden) pause(true); });
        press();
    }

    // ---- a press on the picture: sides to step, hold to wait, down to close, across to the next group
    function press() {
        let from = null, timer = 0, held = false;
        ui.stage.addEventListener("pointerdown", (e) => {
            if (e.button || !e.isPrimary) return;
            from = [e.clientX, e.clientY, e.timeStamp];
            held = false;
            ui.stage.setPointerCapture(e.pointerId);
            const was = show.paused;
            timer = setTimeout(() => {
                held = !was;
                if (held) { pause(true); root.classList.add("held"); }
            }, HOLD);
        });
        ui.stage.addEventListener("pointermove", (e) => {
            if (!from) return;
            const dy = e.clientY - from[1], dx = e.clientX - from[0];
            if (dy > 12 && dy > Math.abs(dx)) ui.box.style.transform = `translateY(${dy}px) scale(${Math.max(0.85, 1 - dy / 2400)})`;
        });
        const end = (e, cancelled) => {
            if (!from) return;
            const dx = e.clientX - from[0], dy = e.clientY - from[1], long = e.timeStamp - from[2] > HOLD;
            from = null;
            clearTimeout(timer);
            ui.box.style.transform = "";
            root.classList.remove("held");
            if (held) pause(false);
            if (cancelled || !show) return;
            if (dy > 110 && dy > Math.abs(dx)) satchelNav.closeLayer();
            else if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy)) {
                if (show.groups.length > 1) toGroup(show.g + (dx < 0 ? 1 : -1));
                else step(dx < 0 ? 1 : -1);
            } else if (!long && Math.hypot(dx, dy) < 12) {
                const { left, width } = ui.stage.getBoundingClientRect();
                step(e.clientX - left < width * 0.32 ? -1 : 1);
            }
        };
        ui.stage.addEventListener("pointerup", (e) => end(e, false));
        ui.stage.addEventListener("pointercancel", (e) => end(e, true));
    }

    // ---- moving
    function step(by) {
        const to = show.n + by, count = files(group()).length;
        if (to >= 0 && to < count) { show.n = to; open(); }
        else if (by > 0) toGroup(show.g + 1);
        else if (show.g) toGroup(show.g - 1, true);
        else open();                                    // the very first one starts over
    }
    function toGroup(to, last = false) {
        if (to < 0) { show.n = 0; open(); return; }
        if (to >= show.groups.length) { satchelNav.closeLayer(); return; }
        show.g = to;
        show.n = last ? files(group()).length - 1 : 0;
        if (to >= show.groups.length - 2) show.more?.();
        open();
    }

    // ---- the file on screen
    function clear() {
        cancelAnimationFrame(frame);
        for (const media of ui.stage.querySelectorAll("video")) drop(media);
        ui.stage.replaceChildren();
        ui.volume.replaceChildren();
        show?.sound?.pause();
    }

    async function open() {
        const playing = show, at = now(), { p, j } = at, ticket = ++show.ticket;
        const current = () => show === playing && show.ticket === ticket;
        clear();
        Object.assign(show, { video: null, at: 0, length: 0, ready: false, failed: false });
        draw();
        if (p.thumb && !j) {            // its cover, until the file is there
            const cover = new Image();
            cover.alt = "";
            cover.className = "st-cover";
            cover.src = p.thumb;
            ui.stage.replaceChildren(cover);
        }
        if (p._state === "failed") p._state = null;
        await window.satchelPrepare(p, target(p).kind, target(p).user);
        if (!current()) return;
        const m = p.media?.[j];
        if (!m) {
            if (p.media?.length) { show.n = files(group()).length - 1; open(); return; }        // fewer files than announced
            fail("This story couldn't be loaded. It may be gone.");
            return;
        }
        if (m.kind === "video") video(m, p, current);
        else photo(m, p, current);
        draw();
        frame = requestAnimationFrame(tick);
    }

    function fail(text) {
        show.failed = true;
        ui.stage.replaceChildren(make("p", "st-problem", text));
        draw();
    }

    function photo(m, p, current) {
        const img = new Image();
        img.alt = "";
        img.draggable = false;
        img.addEventListener("load", () => {
            if (!current()) return;
            show.ready = true;
            show.length = PHOTO;
            show.onseen?.(p);
            ahead();
            draw();
        });
        ui.stage.replaceChildren(img);
        satchel.load(img, m.src, { onfail: () => { if (current()) fail("This photo couldn't be loaded."); } });
        sound(p);
    }

    // A video that starts loading at once; `v.failed` hears if it can't.
    function load(m) {
        const v = document.createElement("video");
        v.playsInline = true;
        v.preload = "auto";
        satchel.load(v, m.src, { kind: "video", onfail: () => { v.broken = true; v.failed?.(); } });
        return v;
    }
    function drop(v) {
        v.pause();
        v.removeAttribute("src");
        v.load();
    }

    function video(m, p, current) {
        const { next } = show, v = next?.m === m && !next.v.broken ? next.v : load(m);
        if (next && next.v !== v) drop(next.v);
        show.next = null;
        window.satchelRememberVolume(v);
        show.video = v;
        const ready = (on) => { if (current()) { show.ready = on; draw(); } };
        const start = () => {
            if (!current()) return;
            ui.stage.querySelector(".st-cover")?.remove();
            ready(true);
            show.onseen?.(p);
            ahead();
            if (!show.paused) v.play().catch(() => { if (current()) pause(true); });
        };
        v.failed = () => { if (current()) fail("This video couldn't be loaded."); };
        v.addEventListener("playing", () => ready(true));
        v.addEventListener("waiting", () => ready(false));
        v.addEventListener("ended", () => { if (current()) step(1); });
        const cover = ui.stage.querySelector(".st-cover");
        ui.stage.replaceChildren(...(cover && v.readyState < 3 ? [cover, v] : [v]));
        ui.volume.replaceChildren(window.satchelVolume(v));
        if (v.readyState >= 3) start();
        else v.addEventListener("canplay", start, { once: true });
    }

    // Some photos come with a sound. It goes on over all photos of one story.
    function sound(p) {
        if (!p.audio) return;
        if (show.soundOf !== p) {
            show.sound = new Audio();
            show.sound.loop = true;
            show.soundOf = p;
            window.satchelRememberVolume(show.sound);
            satchel.load(show.sound, p.audio, { kind: "audio" });
        }
        ui.volume.replaceChildren(window.satchelVolume(show.sound));
        if (!show.paused) show.sound.play().catch(() => {});
    }

    // The next one is looked up and loaded while this one plays.
    async function ahead() {
        const playing = show, at = now(), all = files(group()), next = all[show.n + 1] || (show.groups[show.g + 1] && files(show.groups[show.g + 1])[0]);
        if (!next) return;
        const kind = (all[show.n + 1] ? group() : show.groups[show.g + 1]).kind;
        if (!next.p.media?.[next.j]) {
            await window.satchelPrepare(next.p, kind, next.p.user || show.user, true);
            if (next.p._state === "failed") next.p._state = null;       // reaching it tries again
        }
        const m = next.p.media?.[next.j];
        if (show !== playing || !m || now().p !== at.p || now().j !== at.j) return;
        if (m.kind === "image") satchel.load(new Image(), m.src);
        else if (show.next?.m !== m) {
            if (show.next) drop(show.next.v);
            show.next = { m, v: load(m) };
        }
    }

    // ---- time
    let last = 0;
    function tick(time) {
        if (!show) return;
        const passed = Math.min(100, time - (last || time));
        last = time;
        const { video: v } = show;
        if (v) {
            show.at = v.currentTime;
            show.length = v.duration || 0;
        } else if (show.ready && !show.paused) {
            show.at += passed;
            if (show.at >= show.length) { step(1); return; }
        }
        ui.bars.children[show.n]?.style.setProperty("--at", `${show.length ? Math.min(100, (show.at / show.length) * 100) : 0}%`);
        frame = requestAnimationFrame(tick);
    }

    function pause(on) {
        if (!show || show.paused === on) return;
        show.paused = on;
        if (on) { show.video?.pause(); show.sound?.pause(); }
        else {
            show.video?.play().catch(() => {});
            if (show.soundOf === now().p && !show.video) show.sound.play().catch(() => {});
        }
        draw();
    }

    // ---- everything around the picture
    function draw() {
        const one = group(), all = files(one), { p, j } = all[show.n], m = p.media?.[j];
        if (ui.bars.children.length !== all.length) ui.bars.replaceChildren(...all.map(() => make("i")));
        [...ui.bars.children].forEach((bar, i) => { if (i !== show.n) bar.style.setProperty("--at", i < show.n ? "100%" : "0%"); });
        root.classList.toggle("many", all.length > 40);
        root.classList.toggle("waiting", !show.ready && !show.failed);
        root.classList.toggle("paused", show.paused);
        ui.who.firstChild.textContent = one.title;
        ui.who.lastChild.textContent = when(m?.date || p.date);
        ui.who.disabled = !show.openProfile;
        ui.play.innerHTML = show.paused ? PLAY : PAUSE;
        ui.play.setAttribute("aria-label", show.paused ? "Play" : "Pause");
        ui.save.disabled = !m || !!m._saving;
        ui.save.textContent = m?._saving ? "Saving…" : m?._saved ? "✓ Saved" : "↓ Save";
        ui.all.hidden = all.length < 2;
        ui.all.disabled = !!one._saving;
        ui.all.textContent = one._saving || (one._saved ? `✓ Saved all ${all.length}` : `Save all ${all.length}`);
        ui.shot.hidden = m?.kind !== "video";
        ui.open.hidden = !p.url;
        if (p.url) ui.open.href = p.url;
        ui.prev.disabled = !show.g && !show.n;
    }

    // ---- saving
    const say = (text, look) => window.satchelToast?.(text, look);
    const again = () => { if (show) draw(); };

    async function saveOne() {
        const { p, j } = now(), m = p.media[j], { platform, user, kind } = target(p);
        m._saving = true;
        draw();
        try {
            await satchel.saveFile(m.src, `${user}_${p.id}_${j + 1}.${m.name.split(".").pop()}`, m.date || p.date);
            m._saved = true;
            satchel.savedItems.add([`${kind}:${p.id}`], platform);
            say(satchel.savedText, "ok");
        } catch (error) { say(error.message, "err"); }
        m._saving = false;
        again();
    }

    async function saveAll() {
        const one = group(), { posts } = one, targets = posts.map(target);
        let done = 0, problem = "";
        for (const [i, p] of posts.entries()) {
            one._saving = posts.length > 1 ? `Saving ${i + 1} of ${posts.length}…` : "Saving…";
            again();
            try {
                await satchel.savePost(p, targets[i]);
                for (const m of p.media || []) m._saved = true;
                done += 1;
            } catch (error) { problem = error.message; }
        }
        one._saving = "";
        one._saved = !problem;
        say(problem ? (posts.length > 1 ? `${done} of ${posts.length} saved. ${problem}` : problem) : satchel.savedText, problem ? "err" : "ok");
        again();
    }

    async function shoot() {
        const { video: v } = show, { p, j } = now();
        if (!v?.videoWidth || ui.shot.disabled) return;
        ui.shot.disabled = true;
        try { say(`Screenshot saved · ${await window.satchelScreenshot(v, `${target(p).user}_${p.id}_${j + 1}`)}`, "ok"); } catch (error) { say(error.message, "err"); }
        ui.shot.disabled = false;
    }

    // ---- keyboard, opening and closing
    function key(e) {
        if (e.ctrlKey || e.altKey || e.metaKey) return;
        const name = e.key.toLowerCase(), slider = e.target.matches?.("input");
        if (e.key === "Escape") satchelNav.closeLayer();
        else if (slider && name.startsWith("arrow")) return;
        else if (name === "arrowright") step(1);
        else if (name === "arrowleft") step(-1);
        else if (name === "arrowdown") toGroup(show.g + 1);
        else if (name === "arrowup") toGroup(show.g - 1);
        else if (e.key === " ") { if (e.target.closest?.("button, a")) return; pause(!show.paused); }
        else if (name === "d" && !e.repeat) { if (!ui.save.disabled) ui.save.click(); }
        else if (name === "s" && !e.repeat) shoot();
        else if (name === "m") { for (const media of [show.video, show.sound]) if (media) media.muted = !media.muted; }
        else return;
        e.preventDefault();
        e.stopImmediatePropagation();
    }

    function close() {
        const { opener, sound: music } = show;
        clear();
        if (show.next) drop(show.next.v);
        music?.removeAttribute("src");
        show = null;
        root.hidden = true;
        ui.box.style.transform = "";
        document.body.style.overflow = overflow;
        window.removeEventListener("keydown", key, true);
        opener?.focus?.({ preventScroll: true });
    }

    window.openStories = ({ groups, index = 0, start = 0, user = "", openProfile = null, onseen = null, more = null }) => {
        if (!groups[index]?.posts.length || show) return;
        if (!root) build();
        show = { groups, g: index, n: start, user, openProfile, onseen, more, ticket: 0, paused: false, opener: document.activeElement };
        overflow = document.body.style.overflow;
        document.body.style.overflow = "hidden";
        window.addEventListener("keydown", key, true);
        root.hidden = false;
        satchelNav.openLayer(close);
        root.focus({ preventScroll: true });
        last = 0;
        if (index >= groups.length - 2) more?.();
        open();
    };
})();
