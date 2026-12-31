/*
 * Media Inspector (clean post preview + download whole post / current slide).
 */
(function () {
    "use strict";

    const STATS = [
        ["plays", "Plays"],
        ["likes", "Likes"],
        ["comments", "Comments"],
        ["shares", "Shares"],
        ["saved", "Saved"],
        ["slides", "Slides"],
        ["tagged", "Tagged"],
        ["tags", "Tags"],
    ];

    const DEFAULT_VOLUME = 0.2;
    const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });
    const fmt = (n) => (n == null ? "—" : compact.format(Number(n)).toLowerCase());
    const dl = (src) => src + (src.includes("?") ? "&" : "?") + "dl=1";
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

    const el = (tag, cls, text) => {
        const node = document.createElement(tag);
        if (cls) node.className = cls;
        if (text != null) node.textContent = text;
        return node;
    };

    // Every video and sound starts at the volume last chosen.
    function rememberVolume(media) {
        const { volume, muted } = satchel.store.get("volume", { volume: DEFAULT_VOLUME, muted: false });
        media.volume = volume;
        media.muted = muted;
        media.addEventListener("volumechange", () => satchel.store.set("volume", { volume: media.volume, muted: media.muted }));
    }

    window.satchelRememberVolume = rememberVolume;

    // A post's sound starts by itself, waits while one of its video slides plays, and then goes on.
    function playSound() {
        ui._resume = false;
        ui._audio.autoplay = true;          // also starts again if the sound falls back to another address
        ui._audio.play().catch(() => {});
    }

    const copyCaption = () => satchelLinks.copy(state.list[state.i].description, "Caption copied");

    let root = null;
    let ui = {};
    let prevOverflow = "";
    const state = { list: [], i: 0, j: 0, opened: 0, user: "", kind: "posts" };

    function build() {
        root = el("div", "pv-overlay");
        root.hidden = true;

        root.innerHTML = `
            <div class="pv-panel" role="dialog" aria-modal="true" aria-label="Post">
                <div class="pv-head">
                    <span class="pv-title"></span>
                    <button class="pv-link-btn pv-user" type="button" hidden></button>
                    <button class="pv-close" type="button" aria-label="Close">✕</button>
                </div>

                <div class="pv-body">
                    <div class="pv-media">
                        <div class="pv-stage"></div>
                        <button class="pv-arrow pv-arrow-prev" type="button" aria-label="Previous post" title="Previous post">←</button>
                        <button class="pv-arrow pv-arrow-next" type="button" aria-label="Next post" title="Next post">→</button>
                    </div>

                    <div class="pv-side">
                        <div class="pv-pager">
                            <button class="pv-btn pv-prev" type="button">Prev slide</button>
                            <span class="pv-count"></span>
                            <button class="pv-btn pv-next" type="button">Next slide</button>
                        </div>

                        <div class="pv-meta" hidden></div>
                        <div class="pv-stats"></div>
                        <div class="pv-music" hidden></div>
                        <div class="pv-tagged" hidden></div>
                        <div class="pv-caption"></div>
                        <button class="pv-link-btn pv-copy" type="button">Copy caption</button>

                        <div class="pv-actions">
                            <a class="pv-download pv-one" title="Shortcut: D" hidden></a>
                            <button class="pv-download pv-all" type="button" title="Shortcut: D" hidden></button>
                            <button class="pv-download pv-collect" type="button" aria-haspopup="menu" hidden>Save to library</button>
                            <a class="pv-download pv-open" target="_blank" rel="noopener" hidden>Open original</a>
                        </div>

                        <div class="pv-comments">
                            <button class="pv-btn pv-comments-btn" type="button">Load comments</button>
                            <div class="pv-comments-list" hidden></div>
                            <button class="pv-btn pv-comments-more" type="button" hidden>Load more comments</button>
                        </div>
                    </div>
                </div>
            </div>`;

        document.body.appendChild(root);

        const q = (s) => root.querySelector(s);
        ui = {
            title: q(".pv-title"),
            user: q(".pv-user"),
            stage: q(".pv-stage"),
            media: q(".pv-media"),
            aPrev: q(".pv-arrow-prev"),
            aNext: q(".pv-arrow-next"),
            pager: q(".pv-pager"),
            prev: q(".pv-prev"),
            next: q(".pv-next"),
            count: q(".pv-count"),
            stats: q(".pv-stats"),
            meta: q(".pv-meta"),
            music: q(".pv-music"),
            tagged: q(".pv-tagged"),
            caption: q(".pv-caption"),
            copy: q(".pv-copy"),
            collect: q(".pv-collect"),
            one: q(".pv-one"),
            all: q(".pv-all"),
            open: q(".pv-open"),
            comments: q(".pv-comments"),
            commentsBtn: q(".pv-comments-btn"),
            commentsList: q(".pv-comments-list"),
            commentsMore: q(".pv-comments-more"),
        };

        ui.slides = window.satchelSlides(ui.stage, (index) => {
            if (index === state.j) return;
            state.j = index;
            prepare(state.list[state.i], state.kind, userOf(state.list[state.i]));
            render();
        });
        root.addEventListener("click", (e) => { if (e.target === root) satchelNav.closeLayer(); });
        q(".pv-close").addEventListener("click", satchelNav.closeLayer);
        ui.aPrev.addEventListener("click", () => stepPost(-1));
        ui.aNext.addEventListener("click", () => stepPost(1));
        ui.prev.addEventListener("click", () => stepFile(-1));
        ui.next.addEventListener("click", () => stepFile(1));
        ui.all.addEventListener("click", downloadWholePost);
        ui.copy.addEventListener("click", copyCaption);
        ui.collect.addEventListener("click", () => {
            const p = state.list[state.i];
            window.satchelKit.libraryMenu(ui.collect, [window.satchelKit.link(p, window.PLATFORM, state.user)]);
        });
        ui.commentsBtn.addEventListener("click", () => loadComments(false));
        ui.commentsMore.addEventListener("click", () => loadComments(true));
        ui.user.addEventListener("click", () => {
            const { openProfile } = state.list[state.i];
            satchelNav.dropLayers();
            openProfile();
        });
        window.addEventListener("resize", () => sizeStage());
        document.addEventListener("satchel:more", () => { if (!root.hidden) render(); });

        // The slides scroll by themselves. A swipe past the first or last one goes to the neighbouring post.
        let start = null;
        ui.media.addEventListener("touchstart", (e) => {
            start = e.touches.length === 1 && !ui.zoom?.isZoomed() && !e.target.closest(".vp-bar")
                ? [e.touches[0].clientX, e.touches[0].clientY, state.j] : null;
        }, { passive: true });
        ui.media.addEventListener("touchend", (e) => {
            if (!start) return;
            const dx = e.changedTouches[0].clientX - start[0], dy = e.changedTouches[0].clientY - start[1], from = start[2];
            start = null;
            if (Math.abs(dx) < 50 || Math.abs(dx) < Math.abs(dy) * 1.5) return;
            if (dx < 0 ? from === expectedTotal(state.list[state.i]) - 1 || ui.slides.track.children.length < 2 : from === 0) stepPost(dx < 0 ? 1 : -1);
        }, { passive: true });
    }

    // On a computer the stage fills its half of the popup. On a phone it is as high as the first slide needs,
    // and stays so, or the page would jump with every slide.
    function sizeStage(ratio = Number(ui.stage?.dataset.ratio)) {
        if (DEVICE !== "phone" || !ratio) return;
        ui.stage.dataset.ratio = String(ratio);
        ui.stage.style.height = `${Math.round(Math.min(window.innerHeight * 0.62, Math.max(200, ui.media.clientWidth / ratio)))}px`;
    }

    function ext(name) {
        const m = /\.(\w+)$/.exec(name);
        return m ? m[1] : "bin";
    }

    function note(slide, p, text, link) {
        const box = el("div", "pv-fallback");
        box.append(el("p", "", text));
        if (link && p.url) {
            const a = el("a", "", "Open original post");
            a.href = p.url;
            a.target = "_blank";
            a.rel = "noopener";
            box.append(a);
        }
        slide.replaceChildren(box);
        return box;
    }

    function makeVideo(p, m, slide, index) {
        const v = document.createElement("video");
        v.playsInline = true;
        v.preload = "metadata";
        v.autoplay = index === state.j;
        rememberVolume(v);
        v.addEventListener("play", () => {
            if (!ui._audio || ui._audio.paused) return;
            ui._resume = true;
            ui._audio.pause();
        });
        v.addEventListener("loadedmetadata", () => {
            if (index === 0) sizeStage(v.videoWidth / v.videoHeight);
        }, { once: true });
        slide.replaceChildren(window.satchelPlayer(v, `${userOf(p)}_${p.id}`));
        satchel.load(v, m.src, { kind: "video", onfail: () => note(slide, p, "This file couldn't be loaded.", true) });
    }

    function makePhoto(p, m, slide, index) {
        const img = new Image();
        img.alt = "";
        img.draggable = false;
        img.decoding = "async";
        img.classList.add("loading");
        img.addEventListener("load", () => {
            img.classList.remove("loading");
            if (index === 0) sizeStage(img.naturalWidth / img.naturalHeight);
        });
        const frame = el("div", "pv-photo");
        frame.append(img);
        slide.replaceChildren(frame);
        slide.zoom = window.satchelZoom(frame, img, (on) => ui.stage.classList.toggle("zoomed", on));
        satchel.load(img, m.src, { onfail: () => note(slide, p, "This file couldn't be loaded.", true) });
    }

    // The slide on screen and its neighbours are loaded; the rest wait.
    function renderSlides(p) {
        const media = p.media || [], key = `${p.platform || ""}:${p.id}`, isNew = ui.stage.dataset.key !== key;
        if (isNew) {
            ui.stage.dataset.key = key;
            ui.stage.classList.remove("zoomed");
            delete ui.stage.dataset.ratio;
            ui.stage.style.removeProperty("height");
            ui.slides.setCount(0);
            if (p.width && p.height) sizeStage(p.width / p.height);
        }
        ui.slides.setCount(Math.max(1, expectedTotal(p)));
        if (isNew) ui.slides.go(state.j, false);

        for (const [i, slide] of [...ui.slides.track.children].entries()) {
            const m = media[i], near = Math.abs(i - state.j) <= 1;
            const want = m ? (near || (slide.dataset.want === m.src && m.kind !== "video") ? m.src : "") : `none:${p._state}:${p.complete}`;
            if (slide.dataset.want === want) continue;
            slide.dataset.want = want;
            slide.zoom = null;
            for (const old of slide.querySelectorAll("video")) { old.pause(); old.removeAttribute("src"); old.load(); }
            if (!want) slide.replaceChildren();
            else if (m) (m.kind === "video" ? makeVideo : makePhoto)(p, m, slide, i);
            else {
                const loading = p._state === "loading" || p.complete === false;
                const box = note(slide, p, loading ? (i > 0 ? `Loading slide ${i + 1}...` : "Loading media...") : "Couldn't load this post.", !loading);
                if (loading && p.thumb) {
                    const ph = new Image();
                    ph.alt = "";
                    ph.src = p.thumb;
                    box.prepend(ph);
                }
            }
        }

        // Only the slide on screen plays, and the one left behind isn't zoomed any more.
        const active = ui.slides.slide(state.j);
        ui.zoom = active.zoom;
        if (ui._active === active) return;
        if (ui._active?.isConnected) {
            ui._active.zoom?.reset();
            ui._active.querySelector("video")?.pause();
        }
        ui._active = active;
        active.querySelector("video")?.play().catch(() => {});
    }

    function expectedTotal(p) {
        const media = p.media || [];
        return Math.max(p.total || 0, media.length + (!p.total && p.complete === false ? 1 : 0));
    }

    function render() {
        const p = state.list[state.i];
        const media = p.media || [];
        const m = media[state.j];

        renderSlides(p);

        ui.title.textContent = { photo: "Photos", video: "Video", mixed: "Photos & Video" }[p.type] || "Post";
        if (state.list.length > 1) ui.title.textContent += ` · ${state.i + 1}/${state.list.length}`;
        ui.user.hidden = !p.openProfile;
        ui.user.textContent = `@${p.author || userOf(p)}`;
        ui.aPrev.disabled = state.i === 0;
        ui.aNext.disabled = state.i === state.list.length - 1;

        const total = expectedTotal(p);
        const multi = total > 1;
        ui.pager.hidden = !multi;
        if (multi) {
            ui.count.textContent = `Slide ${state.j + 1} of ${total}${p.complete === false && !p.total ? "+" : ""}`;
            ui.prev.disabled = state.j === 0;
            ui.next.disabled = state.j >= total - 1;
        }

        const metaParts = [];
        const date = m?.date || p.date;             // each story of a highlight has its own
        if (date) {
            const d = new Date(date);
            if (!isNaN(d)) {
                metaParts.push(d.toLocaleString("en-US", {
                    month: "short", day: "numeric", year: "numeric",
                    hour: "2-digit", minute: "2-digit",
                }));
            }
        }
        if (p.width && p.height) metaParts.push(`${p.width}×${p.height}`);
        if (p.location) metaParts.push(`📍 ${p.location}`);
        if (p.gone) metaParts.push(`Deleted online, noticed ${new Date(p.gone * 1000).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })}`);
        ui.meta.textContent = metaParts.join(" · ");
        ui.meta.hidden = metaParts.length === 0;

        ui.stats.replaceChildren(
            ...STATS.filter(([key]) => p.stats && p.stats[key] != null).map(([key, label]) => {
                const box = el("div", "pv-stat");
                box.append(el("strong", "", fmt(p.stats[key])), el("span", "", label));
                return box;
            })
        );
        ui.stats.hidden = !ui.stats.childElementCount;

        if (p.type !== "video" && ((p.music && p.music.title) || p.audio)) {
            const label = p.music && p.music.title
                ? (p.music.author && !p.music.title.includes(p.music.author)
                    ? `♪ ${p.music.title} — ${p.music.author}`
                    : `♪ ${p.music.title}`)
                : "♪ Original sound";
            const musicKey = `${p.id}:${p.audio || ""}`;
            if (ui.music.dataset.key !== musicKey) {
                ui.music.dataset.key = musicKey;
                stopAudio();
                ui.music.replaceChildren();

                const row = el("div", "pv-music-row");
                const title = el("span", "pv-music-title", label);
                title.title = label;
                row.append(title);

                if (p.audio) {
                    const playBtn = el("button", "pv-music-btn", "▶");
                    playBtn.type = "button";
                    playBtn.title = "Play sound";
                    playBtn.setAttribute("aria-label", "Play sound");

                    const audioEl = document.createElement("audio");
                    audioEl.className = "pv-audio";
                    audioEl.preload = "none";
                    audioEl.loop = true;
                    rememberVolume(audioEl);
                    audioEl.hidden = true;

                    const syncBtn = () => {
                        const playing = !audioEl.paused && !audioEl.ended;
                        playBtn.textContent = playing ? "❚❚" : "▶";
                        playBtn.setAttribute("aria-label", playing ? "Pause sound" : "Play sound");
                    };
                    playBtn.addEventListener("click", () => {
                        if (audioEl.paused) {
                            const vid = ui._active?.querySelector("video");
                            if (vid && !vid.paused) vid.pause();
                            audioEl.play().catch(() => {});
                        } else {
                            audioEl.pause();
                        }
                    });
                    audioEl.addEventListener("play", () => {
                        const vid = ui._active?.querySelector("video");
                        if (vid && !vid.paused) vid.pause();
                        syncBtn();
                    });
                    audioEl.addEventListener("pause", syncBtn);
                    audioEl.addEventListener("ended", syncBtn);
                    satchel.load(audioEl, p.audio, { kind: "audio" });

                    const dlLink = el("a", "pv-music-btn pv-music-dl", "↓");
                    dlLink.href = dl(p.audio);
                    dlLink.download = "";
                    dlLink.title = "Download sound";
                    dlLink.setAttribute("aria-label", "Download sound");

                    row.append(playBtn, window.satchelVolume(audioEl), dlLink);
                    ui.music.append(row, audioEl);
                    ui._audio = audioEl;
                    ui._resume = true;
                } else {
                    ui.music.append(row);
                }
            }
            ui.music.hidden = false;
            if (ui._audio && ui._resume && m?.kind !== "video") playSound();
        } else {
            stopAudio();
            delete ui.music.dataset.key;
            ui.music.replaceChildren();
            ui.music.hidden = true;
        }

        const tagged = Array.isArray(p.tagged_users) ? p.tagged_users : [];
        if (tagged.length) {
            ui.tagged.replaceChildren(
                ...tagged.map((uname) => {
                    const chip = el("button", "pv-tagged-chip", "@" + uname);
                    chip.type = "button";
                    chip.title = `Fetch @${uname}`;
                    chip.addEventListener("click", () => satchelFetchUser(uname, p.platform));
                    return chip;
                })
            );
            ui.tagged.hidden = false;
        } else {
            ui.tagged.replaceChildren();
            ui.tagged.hidden = true;
        }

        ui.copy.hidden = !p.description;
        ui.collect.hidden = !window.satchelKit || (p.kind || state.kind) !== "posts";      // stories are gone after a day
        if (p.description) {
            satchelLinks.fill(ui.caption, p.description, p.platform || window.PLATFORM);
            ui.caption.hidden = false;
        } else {
            ui.caption.replaceChildren();
            ui.caption.hidden = true;
        }

        if (m) {
            const name = `${userOf(p)}_${p.id}_${state.j + 1}.${ext(m.name)}`;
            ui.one.href = dl(m.src);
            ui.one.onclick = (event) => {
                event.preventDefault();
                if (m._saving) return;
                const key = `${state.kind}:${p.id}`;
                m._saving = true;
                render();
                satchel.saveFile(m.src, name, m.date || p.date).then(() => {
                    m._saved = true;
                    satchel.savedItems.add([key], p.platform || window.PLATFORM);
                    window.satchelToast?.(satchel.savedText, "ok");
                }).catch((error) => window.satchelToast?.(error.message, "err")).finally(() => {
                    m._saving = false;
                    if (!root.hidden && state.list[state.i] === p) render();
                });
            };
            const what = multi ? `slide ${state.j + 1}` : m.kind === "video" ? "video" : "photo";
            ui.one.textContent = m._saving ? "Saving…" : m._saved ? `✓ Saved ${what}` : `↓ Save ${what}`;
            ui.one.hidden = false;
        } else {
            ui.one.hidden = true;
        }

        ui.all.hidden = !multi;
        ui.all.disabled = !!p._saving;
        if (multi) {
            ui.all.textContent = p._saving ? "Saving…" : p._saved ? `✓ Saved all ${total}` : `↓ Save all ${total}`;
        }

        ui.open.href = p.url || "#";
        ui.open.hidden = !p.url;
        ui.open.textContent = "Open original";
        ui.comments.hidden = !window.SITES[p.platform || window.PLATFORM].comments;

        if (ui.commentsList.dataset.postId !== p.id) {
            ui.commentsList.dataset.postId = p.id;
            ui.commentsList.dataset.cursor = "";
            ui.commentsList.replaceChildren();
            ui.commentsList.hidden = true;
            ui.commentsBtn.hidden = false;
            ui.commentsBtn.disabled = false;
            ui.commentsBtn.textContent = p.stats?.comments != null ? `Load comments (${fmt(p.stats.comments)})` : "Load comments";
            ui.commentsMore.hidden = true;
        }
    }

    async function loadComments(append) {
        const p = state.list[state.i];
        if (!p) return;
        const plat = p.platform || window.PLATFORM;
        const postId = p.id;
        const cursor = append ? (ui.commentsList.dataset.cursor || "") : "";
        const btn = append ? ui.commentsMore : ui.commentsBtn;
        btn.disabled = true;
        btn.textContent = "Loading...";
        try {
            const qs = new URLSearchParams({ count: "20" });
            if (cursor) qs.set("cursor", cursor);
            const r = await satchel.request(`/comments/${plat}/${encodeURIComponent(userOf(p))}/${state.kind}/${encodeURIComponent(postId)}?${qs}`);
            const d = await r.json();
            if (ui.commentsList.dataset.postId !== postId) return;
            if (!r.ok || !d.success) throw new Error(d.error || "Couldn't load comments.");
            const items = d.comments || [];
            if (!append) ui.commentsList.replaceChildren();
            if (!items.length && !append) {
                ui.commentsList.append(el("div", "pv-comment-empty", "No comments found."));
            } else {
                for (const c of items) {
                    const row = el("div", "pv-comment");
                    const head = el("div", "pv-comment-head");
                    const userBtn = el("button", "pv-comment-user", "@" + c.user);
                    userBtn.type = "button";
                    userBtn.title = `Fetch @${c.user}`;
                    userBtn.addEventListener("click", () => satchelFetchUser(c.user, plat));
                    head.append(userBtn);
                    const meta = [];
                    if (c.likes != null) meta.push(`♥ ${fmt(c.likes)}`);
                    if (c.replies) meta.push(`${fmt(c.replies)} replies`);
                    if (meta.length) head.append(el("span", "pv-comment-meta", meta.join(" · ")));
                    const body = el("div", "pv-comment-text");
                    satchelLinks.fill(body, c.text, plat);
                    row.append(head, body);
                    ui.commentsList.append(row);
                }
            }
            ui.commentsList.hidden = false;
            ui.commentsBtn.hidden = true;
            ui.commentsList.dataset.cursor = d.cursor || "";
            ui.commentsMore.hidden = !d.has_more;
            ui.commentsMore.disabled = false;
            ui.commentsMore.textContent = "Load more comments";
        } catch (err) {
            if (ui.commentsList.dataset.postId !== postId) return;
            btn.disabled = false;
            btn.textContent = append ? "Retry more comments" : "Retry comments";
            window.satchelToast?.(err.message || "Couldn't load comments", "err");
        }
    }

    function stepPost(d) {
        const n = state.i + d;
        if (n < 0 || n >= state.list.length) return;
        state.i = n;
        state.j = 0;
        if (state.kind === "posts" && n >= state.list.length - 3) document.dispatchEvent(new Event("satchel:near-end"));
        maybePrepare();
        render();
    }

    function stepFile(d) {
        const p = state.list[state.i];
        prepare(p, state.kind, userOf(p));
        ui.slides.next(d);                  // the counter follows the slide
    }

    const userOf = (p) => p.user || state.user;
    const target = () => ({ platform: state.list[state.i].platform || window.PLATFORM, user: userOf(state.list[state.i]), kind: state.kind });

    async function downloadWholePost() {
        const p = state.list[state.i];
        if (p._saving) return;
        p._saving = true;
        render();
        try {
            await satchel.savePost(p, target());
            p._saved = true;
            window.satchelToast?.(satchel.savedText, "ok");
        } catch (error) {
            window.satchelToast?.(error.message, "err");
        } finally {
            p._saving = false;
            if (state.list[state.i] === p) render();
        }
    }

    function prepare(p, kind, user, bg = false) {
        const needs = !(p.media && p.media.length) || p.complete === false;
        if (!needs || p._state === "failed") return Promise.resolve();
        if (p._promise) return p._promise;
        const plat = p.platform || window.PLATFORM;
        p._state = "loading";
        p._promise = (async () => {
            try {
                for (;;) {
                    const have = (p.media || []).length;
                    const qs = new URLSearchParams({
                        t: p.type === "photo" ? "photo" : "video",
                        have: String(have), codec: satchel.codec,
                    });
                    if (bg) qs.set("bg", "1");
                    if (p.direct_url) qs.set("url", p.direct_url);
                    const url = `/prepare/${plat}/${encodeURIComponent(user)}/${kind}/${encodeURIComponent(p.id)}?${qs}`;
                    const r = await satchel.request(url, { method: "POST" });
                    const d = await r.json();
                    if (!r.ok || !d.success) throw new Error("failed");

                    if (d.media.length > have) {
                        p.media = d.media;
                        p.type = d.type || p.type;
                    }
                    if (d.audio && (d.type || p.type) !== "video") p.audio = d.audio;
                    else if ((d.type || p.type) === "video") p.audio = null;
                    if (d.music && (d.type || p.type) !== "video") p.music = d.music;
                    if (d.about) {              // a post opened from a link knows nothing about itself
                        p.description ||= d.about.description;
                        p.date ||= d.about.date;
                        if (p.direct_url && !p.openProfile && d.about.user) {
                            p.author = d.about.user;
                            p.openProfile = () => window.satchelLookup(p.author, plat);
                        }
                    }
                    p.complete = !!d.complete;
                    if (p.media.length) p._state = "ready";
                    if (root && !root.hidden && state.list[state.i] === p) render();
                    if (d.complete) break;
                    if (d.media.length <= have) await sleep(300);
                }
            } catch {
                p._state = (p.media && p.media.length) ? "ready" : "failed";
                p.complete = true;
            } finally {
                p._promise = null;
            }
        })();
        return p._promise;
    }

    async function fetchCarouselAudio(p, kind, user) {
        const plat = p.platform || window.PLATFORM;
        if (plat !== "instagram" || kind !== "posts" || p.type === "video" || p.audio || p._audioChecked) return;
        // Only for the post someone stays on: each lookup takes seconds, and a few of them hold up everything else.
        await sleep(700);
        if (root.hidden || state.list[state.i] !== p || p._audioChecked) return;
        p._audioChecked = true;
        try {
            const r = await satchel.request(`/audio-info/${plat}/${encodeURIComponent(user)}/${kind}/${encodeURIComponent(p.id)}`);
            if (!r.ok) return;
            const d = await r.json();
            if (!d.success || !d.audio) return;
            p.audio = d.audio;
            if (d.music) p.music = d.music;
            if (root && !root.hidden && state.list[state.i] === p) render();
        } catch {
            // Leave the carousel without a sound bar if unavailable.
        }
    }

    // For stories.js: looks up the files of a post that has none yet.
    window.satchelPrepare = (p, kind, user, bg) => {
        return prepare(p, kind, user, bg);
    };

    async function maybePrepare() {
        const p = state.list[state.i];
        fetchCarouselAudio(p, state.kind, userOf(p));
        await prepare(p, state.kind, userOf(p));
        if (!root || root.hidden || state.list[state.i] !== p) return;
        render();
        // Look the next post up already, so stepping to it is instant.
        const next = state.list[state.i + 1];
        if (!next) return;
        await prepare(next, state.kind, userOf(next), true);
        if (next._state === "failed" && state.list[state.i] !== next) next._state = null;
    }

    function onKey(e) {
        if (e.key.toLowerCase() === "d" && !e.repeat && !e.ctrlKey && !e.metaKey && !e.altKey) {
            [ui.all, ui.one].find((button) => !button.hidden)?.click();
            return;
        }
        const typing = e.target.matches?.("input");         // the volume and position sliders use the arrows themselves
        if (e.key === "Escape") {
            if (document.fullscreenElement) document.exitFullscreen();
            else if (ui.zoom?.isZoomed()) ui.zoom.reset();
            else satchelNav.closeLayer();
        } else if (typing) return;
        else if (document.fullscreenElement && e.key.startsWith("Arrow")) {
            const step = { ArrowLeft: -5, ArrowRight: 5 }[e.key];
            if (step) player()?.skip(step);
        } else if (e.key === "ArrowLeft") { if (e.shiftKey) stepFile(-1); else stepPost(-1); }
        else if (e.key === "ArrowRight") { if (e.shiftKey) stepFile(1); else stepPost(1); }
    }

    const player = () => ui._active?.querySelector(".vp")?.player;

    function stopAudio() {
        const audioEl = ui._audio;
        if (!audioEl) return;
        audioEl.pause();
        audioEl.removeAttribute("src");
        audioEl.load();
        ui._audio = null;
    }

    function close() {
        if (!root || root.hidden) return;
        stopAudio();
        delete ui.music.dataset.key;
        ui.music.replaceChildren();
        root.hidden = true;
        for (const video of ui.stage.querySelectorAll("video")) { video.pause(); video.removeAttribute("src"); video.load(); }
        ui.slides.setCount(0);
        ui._active = ui.zoom = null;
        delete ui.stage.dataset.key;
        document.body.style.overflow = prevOverflow;
        document.removeEventListener("keydown", onKey);
        if (state.i !== state.opened) window.satchelReveal?.(state.kind, state.list[state.i].id);
    }

    // For the desktop pages: slides, playing and sound by keyboard. Says whether the key was used.
    window.satchelPostKey = (e) => {
        if (e.target.matches?.("input") || (document.fullscreenElement && e.key.startsWith("Arrow"))) return false;
        const slide = { ArrowUp: ui.prev, ArrowDown: ui.next }[e.key];
        if (slide) { if (!ui.pager.hidden) slide.click(); }
        else if (e.key === " " && !e.target.closest("button, a")) {
            if (player()) player().toggle();
            else if (ui._audio?.paused) ui._audio.play().catch(() => {});
            else ui._audio?.pause();
        } else if (e.key.toLowerCase() === "f" && player()) player().fullscreen();
        else if (e.key.toLowerCase() === "s" && !e.repeat && player()) player().shoot();
        else if ("jl".includes(e.key.toLowerCase()) && player()) player().skip(e.key.toLowerCase() === "j" ? -5 : 5);
        else if ("+=-0".includes(e.key) && ui.zoom) {
            if (e.key === "0") ui.zoom.reset();
            else ui.zoom.by(e.key === "-" ? 1 / 1.5 : 1.5);
        } else if (e.key.toLowerCase() === "m") {
            for (const media of root.querySelectorAll("video, audio")) media.muted = !media.muted;
        } else return false;
        return true;
    };

    // A TikTok post the pointer rests on is looked up already, one at a time. Instagram's come with their files.
    let resting = 0, looking = false;
    window.satchelRest = (card, find) => {
        if (document.documentElement.dataset.device !== "computer") return;
        card.addEventListener("pointerenter", () => {
            clearTimeout(resting);
            resting = setTimeout(async () => {
                const { p, kind, user } = find();
                if (looking || !card.matches(":hover") || p.media?.length || p.gone || (p.platform || window.PLATFORM) !== "tiktok") return;
                looking = true;
                await prepare(p, kind, user, true);
                if (p._state === "failed") p._state = null;         // opening it tries again
                looking = false;
            }, 180);
        });
    };

    window.openPost = function (list, index, username, kind) {
        if (!list || !list[index]) return;
        if (!root) build();

        state.list = list;
        state.i = state.opened = index;
        state.j = 0;
        state.user = username || "";
        state.kind = kind || "posts";

        prevOverflow = document.body.style.overflow;
        document.body.style.overflow = "hidden";
        document.addEventListener("keydown", onKey);

        root.hidden = false;
        satchelNav.openLayer(close);
        maybePrepare();
        render();
    };
})();
