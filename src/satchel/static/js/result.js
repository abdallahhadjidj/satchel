(() => {
    const homeContent = document.getElementById("home-content");
    const viewer = document.getElementById("viewer");
    const status = document.getElementById("output-status");
    const backButton = document.getElementById("viewer-back");

    const $ = (id) => document.getElementById(id);
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

    const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });
    const fmt = (n) => (n == null ? "—" : compact.format(Number(n)).toLowerCase());

    function fmtDuration(sec) {
        const total = Number(sec);
        if (!Number.isFinite(total) || total <= 0) return "";
        const s = Math.round(total);
        const m = Math.floor(s / 60);
        const r = s % 60;
        const h = Math.floor(m / 60);
        if (h > 0) return `${h}:${String(m % 60).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
        return `${m}:${String(r).padStart(2, "0")}`;
    }

    function fmtDate(s) {
        const d = new Date(s);
        if (isNaN(d)) return "";

        const diff = Date.now() - d.getTime();
        const mins = Math.floor(diff / 60000);
        const hours = Math.floor(diff / 3600000);
        const days = Math.floor(diff / 86400000);

        if (diff >= 0 && days < 7) {
            if (mins < 1) return "just now";
            if (mins < 60) return `${mins}m ago`;
            if (hours < 24) return `${hours}h ago`;
            return `${days}d ago`;
        }

        return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });
    }

    // Toast helper
    let toastTimer = null;
    function toast(msg, type = "") {
        const el = $("dl-toast");
        if (!el) return;
        el.textContent = msg;
        if (type === "ok" && /saved/i.test(msg)) window.satchelAfterSave?.(el);
        el.className = "dl-toast" + (type ? ` ${type}` : "");
        el.hidden = false;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => { el.hidden = true; }, 3500);
    }
    window.satchelToast = toast;

    // Sidebar session download queue
    const queue = [];
    function renderQueue() {
        const block = $("queue-block");
        const list = $("queue-list");
        if (!block || !list) return;
        block.hidden = queue.length === 0;
        list.replaceChildren(
            ...queue.slice().reverse().map((q) => {
                const row = document.createElement("div");
                row.className = "queue-item";
                const info = document.createElement("div");
                info.className = "queue-item-info";
                const nm = document.createElement("div");
                nm.className = "queue-item-name";
                nm.textContent = q.label;
                const mt = document.createElement("div");
                mt.className = "queue-item-meta";
                mt.textContent = q.status;
                info.append(nm, mt);
                row.appendChild(info);
                return row;
            })
        );
    }
    function queueTrack(id, label, statusText) {
        const found = queue.find((x) => x.id === id);
        if (found) {
            found.status = statusText;
        } else {
            queue.push({ id, label, status: statusText });
            if (queue.length > 15) queue.shift();
        }
        renderQueue();
    }
    $("queue-clear-btn")?.addEventListener("click", () => {
        queue.length = 0;
        renderQueue();
    });

    const state = {
        user: "",
        posts: [],
        cards: new Map(),         // post id -> its card
        stories: [],
        highlights: [],
        offset: 0,
        loading: false,
        loadingHighlights: false,
        token: 0,
        search: 0,
        private: false,
        highlightsHasMore: false,
        selectMode: false,
        selected: new Map(),      // "kind:id" -> item payload
        openList: [],             // the posts the popup steps through
        lastSelectedKey: null,    // anchor for Shift+click range select
        filter: "all",            // "all" | "video" | "photo"
        sort: "default",          // "default" | "newest" | "popular"
    };
    let archiveBusy = false;      // a ZIP is being built, or the selection is being saved
    let saving = null;            // { stop } while the selection is being saved one by one

    const loadRow = $("load-more-row");
    const loadBtn = $("load-more-btn");

    const BADGES = { photo: "PHOTOS", video: "VIDEO", mixed: "MIXED" };
    const selKey = (kind, id) => `${kind}:${id}`;

    function itemPayload(kind, p) {
        return {
            id: p.id,
            kind,
            url: p.url,
            type: p.type,
            user: p.user,
            date: p.date,
            views: p.views,
            description: p.description || "",
            stats: p.stats || {},
            total: p.total,
            pinned: !!p.pinned,
        };
    }

    function getVisiblePosts() {
        let list = state.posts.slice();
        if (state.filter === "video") {
            list = list.filter((p) => p.type === "video" || p.type === "mixed");
        } else if (state.filter === "photo") {
            list = list.filter((p) => p.type === "photo" || p.type === "mixed");
        }
        const q = (state.query || "").trim().toLowerCase();
        if (q) {
            list = list.filter((p) => {
                const hay = [
                    p.description || "",
                    p.music?.title || "",
                    p.music?.author || "",
                    p.location || "",
                    ...(p.hashtags || []),
                ].join(" ").toLowerCase();
                return hay.includes(q);
            });
        }
        if (state.sort === "newest") {
            const time = (post) => Date.parse(post.date || "") || 0;
            list.sort((a, b) => time(b) - time(a));
        } else if (state.sort === "popular") {
            const count = (post) => (window.SITE.count === "likes" ? post.stats?.likes : post.views ?? post.stats?.plays) ?? -1;
            list.sort((a, b) => count(b) - count(a));
        }
        return list;
    }

    function updateSelectionUI() {
        const count = state.selected.size;
        const visiblePosts = getVisiblePosts().length;
        const selectVisible = $("select-all-btn");
        const invertVisible = $("invert-select-btn");
        if (selectVisible) {
            selectVisible.textContent = `All (${visiblePosts})`;
            selectVisible.title = "Add every currently visible, loaded post to the selection";
        }
        if (invertVisible) {
            invertVisible.title = "Select visible posts and deselect visible posts that are already selected";
        }
        $("viewer-body")?.classList.toggle("select-mode", state.selectMode);
        for (const id of ["zip-open-btn", "filter-open-btn", "select-mode-btn"]) $(id).hidden = !state.posts.length;

        const mode = $("select-mode-btn");
        mode.disabled = archiveBusy;
        mode.classList.toggle("active", state.selectMode);
        mode.textContent = state.selectMode ? "Done" : "Select";
        ["select-all-btn", "invert-select-btn"]
            .forEach((id) => { const btn = $(id); if (btn) btn.disabled = archiveBusy; });
        updateSelectionArchiveCard();
    }

    // Selection mode is a layer, so Back leaves it. It starts with the first selected item and ends
    // with the last one removed. While a job is using the selection, the selection stays.
    function enterSelect() {
        if (state.selectMode || archiveBusy) return;
        state.selectMode = true;
        satchelNav.openLayer(() => {
            state.selectMode = false;
            if (!archiveBusy) state.selected.clear();
            syncSelectedClasses();
            updateSelectionUI();
        });
    }

    function syncSelectedClasses() {
        document.querySelectorAll(".vcard[data-selkey], .hcard[data-selkey]").forEach((el) => {
            el.classList.toggle("selected", state.selected.has(el.dataset.selkey));
        });
    }

    function syncSavedMarks() {
        const saved = satchel.savedItems.all();
        const cards = [...state.cards.values(), ...document.querySelectorAll("#hgrid .hcard")];
        for (const card of cards) card.classList.toggle("saved", saved.has(card.dataset.selkey));
    }
    document.addEventListener("satchel:saved", syncSavedMarks);

    function toggleSelect(kind, p, cardEl, shiftKey = false) {
        if (archiveBusy) return;
        const k = selKey(kind, p.id);
        if (shiftKey && state.lastSelectedKey && state.lastSelectedKey.startsWith(`${kind}:`)) {
            const list = kind === "posts" ? getVisiblePosts() : state.highlights;
            const anchorId = state.lastSelectedKey.slice(kind.length + 1);
            const aIdx = list.findIndex((x) => x.id === anchorId);
            const bIdx = list.findIndex((x) => x.id === p.id);
            if (aIdx >= 0 && bIdx >= 0) {
                const [lo, hi] = aIdx < bIdx ? [aIdx, bIdx] : [bIdx, aIdx];
                for (let idx = lo; idx <= hi; idx++) {
                    const it = list[idx];
                    state.selected.set(selKey(kind, it.id), itemPayload(kind, it));
                }
                syncSelectedClasses();
                updateSelectionUI();
                state.lastSelectedKey = k;
                return;
            }
        }
        const removing = state.selected.has(k);
        enterSelect();
        if (removing) {
            state.selected.delete(k);
            cardEl?.classList.remove("selected");
        } else {
            state.selected.set(k, itemPayload(kind, p));
            cardEl?.classList.add("selected");
        }
        state.lastSelectedKey = k;
        updateSelectionUI();
        if (removing && !state.selected.size) satchelNav.closeLayer();
    }

    function clearSelection() {
        if (archiveBusy) return;
        if (state.selectMode) return satchelNav.closeLayer();
        state.selected.clear();
        syncSelectedClasses();
        updateSelectionUI();
    }

    function toggleSelectMode() {
        if (archiveBusy) return;
        if (state.selectMode) return satchelNav.closeLayer();
        enterSelect();
        updateSelectionUI();
    }

    function selectVisiblePosts() {
        if (archiveBusy) return;
        const vis = getVisiblePosts();
        enterSelect();
        for (const p of vis) {
            state.selected.set(selKey("posts", p.id), itemPayload("posts", p));
        }
        syncSelectedClasses();
        updateSelectionUI();
    }

    function invertVisiblePosts() {
        if (archiveBusy) return;
        const vis = getVisiblePosts();
        enterSelect();
        for (const p of vis) {
            const k = selKey("posts", p.id);
            if (state.selected.has(k)) state.selected.delete(k);
            else state.selected.set(k, itemPayload("posts", p));
        }
        syncSelectedClasses();
        updateSelectionUI();
    }

    async function quickDownload(p, kind, btn) {
        if (!state.user || btn.classList.contains("busy")) return;
        btn.classList.add("busy");
        toast("Preparing download…");
        try {
            await satchel.savePost(p, { platform: window.PLATFORM, user: state.user, kind });
            toast(satchel.savedText, "ok");
        } catch (e) {
            toast(e.message || "Couldn't download this item", "err");
        } finally {
            btn.classList.remove("busy");
        }
    }

    function showHome() {
        state.token++;
        state.search++;
        state.loading = false;
        window.abortPendingSearch?.();
        homeContent.hidden = false;
        viewer.classList.remove("on");
        if ($("sb-profile")) $("sb-profile").hidden = true;
        if ($("sb-controls")) $("sb-controls").hidden = true;
        status.textContent = "";
        status.className = "";
        setSearchValue("");
        window.clearStatus?.();
        window.satchelHistory?.renderHome();
        clearSelection();
        window.scrollTo({ top: 0, behavior: "smooth" });
    }

    function makeCard(p, kind, onOpen) {
        const card = document.createElement("div");
        card.className = "vcard";
        card.dataset.selkey = selKey(kind, p.id);
        card.dataset.url = p.url || "";
        if (state.selected.has(card.dataset.selkey)) card.classList.add("selected");

        if (p.thumb) {
            const img = document.createElement("img");
            img.loading = "lazy";
            img.decoding = "async";
            img.alt = "";
            satchel.load(img, p.thumb, { onfail: () => { img.style.display = "none"; } });
            card.appendChild(img);
        }

        const overlay = document.createElement("div");
        overlay.className = "vcard-overlay";
        card.appendChild(overlay);

        const play = document.createElement("div");
        play.className = "vcard-play";
        play.textContent = "▶";
        card.appendChild(play);

        // Top-left: date + pin
        const topLeft = document.createElement("div");
        topLeft.className = "vcard-top-left";
        if (p.pinned) {
            const pin = document.createElement("div");
            pin.className = "vcard-pin";
            pin.title = "Pinned";
            const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
            svg.setAttribute("viewBox", "0 0 24 24");
            const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
            path.setAttribute("fill", "currentColor");
            path.setAttribute("d", "M14 12.41V5h1V4H8v1h1v7.41l-2 2V15h9v-.59zM17 14v2h-5v4.5l-.5 1.5l-.5-1.5V16H6v-2l2-2V6H7V3h9v3h-1v6z");
            svg.appendChild(path);
            pin.appendChild(svg);
            topLeft.appendChild(pin);
        }
        if (p.date) {
            const dt = document.createElement("div");
            dt.className = "vcard-date";
            dt.textContent = fmtDate(p.date);
            topLeft.appendChild(dt);
        }
        card.appendChild(topLeft);

        // Top-right: always-accessible checkbox
        const chkBtn = document.createElement("button");
        chkBtn.type = "button";
        chkBtn.className = "vcard-check-btn";
        chkBtn.title = "Select";
        chkBtn.setAttribute("aria-label", "Select item");
        chkBtn.textContent = "✓";
        chkBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            toggleSelect(kind, p, card, e.shiftKey);
        });
        card.appendChild(chkBtn);

        // Bottom: badges + one-click download
        const bottom = document.createElement("div");
        bottom.className = "vcard-bottom";

        const meta = document.createElement("div");
        meta.className = "vcard-bottom-meta";
        const savedMark = document.createElement("div");
        savedMark.className = "vcard-badge saved-mark";
        savedMark.textContent = "SAVED";
        meta.appendChild(savedMark);
        if (p.user) {                   // on the page of a hashtag
            const who = document.createElement("div");
            who.className = "vcard-plays vcard-user";
            who.textContent = `@${p.user}`;
            meta.appendChild(who);
        }
        if (p.type && BADGES[p.type]) {
            const badge = document.createElement("div");
            badge.className = `vcard-badge ${p.type}`;
            badge.textContent = BADGES[p.type];
            meta.appendChild(badge);
        }
        if (p.total != null && Number(p.total) > 1) {
            const slides = document.createElement("div");
            slides.className = "vcard-plays";
            slides.textContent = `${p.total} slides`;
            meta.appendChild(slides);
        }
        const dur = fmtDuration(p.duration);
        if (dur) {
            const dEl = document.createElement("div");
            dEl.className = "vcard-plays";
            dEl.textContent = dur;
            meta.appendChild(dEl);
        }
        if (p.views != null) {
            const plays = document.createElement("div");
            plays.className = "vcard-plays";
            plays.textContent = "▶ " + fmt(p.views);
            meta.appendChild(plays);
        } else if (p.stats?.likes != null) {
            const likes = document.createElement("div");
            likes.className = "vcard-plays";
            likes.textContent = "♥ " + fmt(p.stats.likes);
            meta.appendChild(likes);
        }

        const dlBtn = document.createElement("button");
        dlBtn.type = "button";
        dlBtn.className = "vcard-dl-btn";
        dlBtn.title = "Save";
        dlBtn.setAttribute("aria-label", "Download now");
        dlBtn.textContent = "↓";
        dlBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            quickDownload(p, kind, dlBtn);
        });

        bottom.append(meta, dlBtn);
        card.appendChild(bottom);

        window.satchelKit.hold(card, () => toggleSelect(kind, p, card));
        window.satchelRest(card, () => ({ p, kind, user: p.user || state.user }));
        Object.assign(card, { post: p, kind });
        card.addEventListener("click", (e) => {
            if (state.selectMode || e.shiftKey || e.ctrlKey) toggleSelect(kind, p, card, e.shiftKey);
            else onOpen(p);
        });
        return card;
    }

    // The title over the grid: how many of the profile's posts are here, or how many of those match.
    function showCount(shown) {
        const base = window.SITE.word, loaded = state.posts.length;
        const label = { video: "Videos", photo: "Photos" }[state.filter] || base;
        let count = "";
        if (loaded && (state.filter !== "all" || state.query)) count = ` (${shown} of ${loaded})`;
        else if (loaded) count = !loadRow.hidden && state.total > loaded ? ` (${loaded} of ${fmt(state.total)})` : ` (${loaded})`;
        $("posts-summary").textContent = label + count;
    }

    function renderPostsGrid(emptyMsg) {
        const grid = $("vgrid");
        const visible = getVisiblePosts();
        // Cards are reused, so images don't reload or flicker as more posts arrive.
        grid.replaceChildren(...visible.map((p) => {
            if (!state.cards.has(p.id)) {
                state.cards.set(p.id, makeCard(p, "posts", () => {
                    const list = state.openList = getVisiblePosts();
                    openPost(list, list.indexOf(p), state.user, "posts");
                }));
            }
            return state.cards.get(p.id);
        }));
        syncSelectedClasses();
        syncSavedMarks();

        showCount(visible.length);

        const end = $("grid-end");
        if (!state.posts.length) {
            end.textContent = emptyMsg || "No posts found.";
        } else if (!visible.length) {
            end.textContent = state.query
                ? `No loaded items match "${state.query}".`
                : `No ${state.filter}s in loaded items. Load more or switch filter.`;
        } else {
            end.textContent = `Showing ${visible.length} of ${state.posts.length} loaded`;
        }
        end.style.display = "block";
        $("filter-open-btn").classList.toggle("active", state.filter !== "all" || !!state.query || state.sort !== "default");
        $("filter-done").textContent = `Show ${visible.length} post${visible.length === 1 ? "" : "s"}`;
        updateSelectionUI();
    }

    function addCards(newPosts) {
        const seen = new Set(state.posts.map((p) => p.id));
        let added = 0;
        for (const p of newPosts) {
            if (seen.has(p.id)) continue;
            if (p.user) p.openProfile = () => window.satchelLookup(p.user);
            state.posts.push(p);
            added++;
        }
        if (added > 0) renderPostsGrid();
        return added;
    }

    function showProfile(data) {
        const profile = data.profile;
        const search = ++state.search;

        const avatar = $("v-avatar");
        const avatarLink = $("v-avatar-link");
        avatar.style.visibility = "visible";
        delete avatar.dataset.proxied;
        avatar.referrerPolicy = "no-referrer";
        avatar.onerror = () => {
            if (!avatar.dataset.proxied && profile.avatar) {
                avatar.dataset.proxied = "1";
                avatar.src = profile.avatar + (profile.avatar.includes("?") ? "&" : "?") + "proxy=1";
            } else {
                avatar.style.visibility = "hidden";
            }
        };
        if (profile.avatar) {
            avatar.src = profile.avatar + (profile.avatar.includes("?") ? "&" : "?") + "size=thumb";
        } else {
            avatar.src = "";
        }
        if (avatarLink) {
            avatarLink.disabled = !profile.avatar;
            state.avatar = profile.avatar;
        }
        $("v-name").textContent = profile.nickname || profile.username;
        if ($("v-verified")) $("v-verified").hidden = !profile.verified;
        $("v-handle").textContent = profile.tag ? "" : "@" + profile.username;
        document.body.classList.toggle("tag-page", !!profile.tag);
        state.tag = !!profile.tag;
        if ($("v-private-badge")) $("v-private-badge").hidden = !profile.private;
        const noBio = !!profile.bio_hidden;
        satchelLinks.fill($("v-bio"), noBio ? "Sign in to TikTok to see if this private account has a bio." : profile.bio);
        $("v-bio").classList.toggle("none", noBio);
        $("v-links").replaceChildren(...(profile.bio_links || []).filter((link) => /^https?:\/\//i.test(link)).map((link) => {
            const a = satchelLinks.point(document.createElement("a"), link);
            a.classList.add("profile-link");
            a.textContent = link.replace(/^https?:\/\/(?:www\.)?|[?#].*$/gi, "").replace(/\/$/, "");
            return a;
        }));
        $("v-followers").textContent = fmt(profile.followers);
        $("v-following").textContent = fmt(profile.following);
        const hasLikes = profile.likes != null;
        if ($("stat-likes")) $("stat-likes").hidden = !hasLikes;
        if (hasLikes && $("v-likes")) $("v-likes").textContent = fmt(profile.likes);
        $("v-videos").textContent = fmt(profile.videos);

        const archivePanel = $("archive-workbench");
        if (archivePanel) archivePanel.hidden = !!data.private;
        $("v-bio").classList.remove("open");
        if (!archiveBusy && $("archive-job-progress")) $("archive-job-progress").hidden = true;
        if ($("sb-profile")) $("sb-profile").hidden = false;
        if ($("sb-controls")) $("sb-controls").hidden = false;
        state.user = profile.username;
        state.posts = [];
        state.cards.clear();
        state.autoLoad = true;
        state.stories = [];
        state.highlights = [];
        state.offset = 0;
        state.loading = false;
        state.loadingHighlights = false;
        state.highlightsHasMore = false;
        state.moreHighlights = 0;
        state.selectMode = false;
        state.selected.clear();
        state.filter = "all";
        state.sort = "default";
        state.query = "";
        state.total = Number(profile.videos) || 0;
        showCount(0);
        if ($("post-search")) $("post-search").value = "";
        document.querySelectorAll("#type-filter-group .filter-pill").forEach((b) => {
            b.classList.toggle("active", b.dataset.filter === "all");
        });
        if ($("sort-select")) $("sort-select").value = "default";
        updateSelectionUI();

        $("vgrid").replaceChildren();
        if (!data.private) {
            const rawCount = Number(profile.videos);
            const skeletonCount = Number.isFinite(rawCount) && profile.videos != null
                ? Math.min(Math.max(0, Math.floor(rawCount)), 18)
                : 6;
            $("vgrid").replaceChildren(...Array.from({ length: skeletonCount }, () => {
                const skeleton = document.createElement("div");
                skeleton.className = "vcard skeleton-card";
                skeleton.setAttribute("aria-hidden", "true");
                return skeleton;
            }));
        }
        const end = $("grid-end");
        end.textContent = data.private ? "This account is private." : "Loading posts...";
        end.style.display = "block";
        loadRow.hidden = true;
        loadBtn.disabled = false;
        loadBtn.textContent = "Load more items";

        state.private = !!data.private;
        showRing();
        $("hgrid")?.replaceChildren();
        if ($("highlights")) $("highlights").hidden = true;

        status.textContent = "";
        status.className = "";
        homeContent.hidden = true;
        viewer.classList.add("on");
        window.scrollTo({ top: 0, behavior: "smooth" });
        return search;
    }

    function showPosts(search, profile, data, errorMsg) {
        if (search !== state.search) return;
        loadExtras(search);
        if (!data) {
            $("vgrid").replaceChildren();
            $("grid-end").textContent = errorMsg || "Couldn't load posts.";
            window.linkAccounts?.($("grid-end"));
            loadRow.hidden = false;
            loadBtn.textContent = "Retry loading posts";
            return;
        }
        const posts = data.posts || [];
        state.offset = posts.length;
        addCards(posts);
        loadRow.hidden = !data.has_more;
        renderPostsGrid(Number(profile.videos) > 0 ? "No posts returned. Try again in a moment." : "No posts found.");
        watchForMore();
    }

    function makeHighlightCard(p, onOpen) {
        const card = document.createElement("div");
        card.className = "hcard";
        card.dataset.selkey = selKey("highlights", p.id);
        card.dataset.url = p.url || "";
        if (state.selected.has(card.dataset.selkey)) card.classList.add("selected");

        const ring = document.createElement("div");
        ring.className = "hcard-ring";
        if (p.thumb) {
            const img = document.createElement("img");
            img.loading = "lazy";
            img.alt = "";
            satchel.load(img, p.thumb, { onfail: () => { img.style.visibility = "hidden"; } });
            ring.appendChild(img);
        }

        const chk = document.createElement("button");
        chk.type = "button";
        chk.className = "hcard-check";
        chk.setAttribute("aria-label", "Select highlight");
        chk.textContent = "✓";
        chk.addEventListener("click", (e) => {
            e.stopPropagation();
            toggleSelect("highlights", p, card);
        });

        const title = document.createElement("div");
        title.className = "hcard-title";
        title.textContent = p.description || "Highlight";
        title.title = p.description || "";

        card.append(ring, chk, title);
        window.satchelKit.hold(card, () => toggleSelect("highlights", p, card));
        card.addEventListener("click", (e) => {
            if (state.selectMode || e.ctrlKey) toggleSelect("highlights", p, card);
            else onOpen(p);
        });
        return card;
    }

    // ---- stories: a ring around the profile picture, white until they were all seen
    const seenKey = `seen:${window.PLATFORM}`;
    function showRing() {
        const link = $("v-avatar-link"), any = !!state.stories.length, label = any ? "Play stories" : "View profile picture";
        const seen = new Set(any ? satchel.store.get(seenKey, []) : []);
        link.classList.toggle("has-stories", any);
        link.classList.toggle("seen", any && state.stories.every((p) => seen.has(p.id)));
        link.title = label;
        link.setAttribute("aria-label", label);
        link.disabled = !any && !state.avatar;
    }
    function sawStory(p) {
        const seen = satchel.store.get(seenKey, []);
        if (seen.includes(p.id)) return;
        satchel.store.set(seenKey, [...seen, p.id].slice(-2000));
        showRing();
    }
    function firstUnseen() {            // it goes on where it was left, and starts over once all were seen
        const seen = new Set(satchel.store.get(seenKey, []));
        return Math.max(0, state.stories.findIndex((p) => !seen.has(p.id)));
    }
    function playStories() {
        // Each story counts as one file until it is looked up, so the place is counted in files.
        const start = state.stories.slice(0, firstUnseen()).reduce((sum, p) => sum + (p.media?.length || p.total || 1), 0);
        window.openStories({ groups: [{ title: `@${state.user}`, kind: "stories", posts: state.stories }], start, user: state.user, onseen: sawStory });
    }
    const viewPicture = () => window.openAvatar(state.avatar, state.user);
    const pictureMenu = (x, y) => window.satchelMenu(x, y, [["Play stories", playStories], ...(state.avatar ? [["View picture", viewPicture]] : [])]);
    window.satchelKit.hold($("v-avatar-link"), () => {
        if (!state.stories.length) return viewPicture();
        const { left, bottom } = $("v-avatar-link").getBoundingClientRect();
        pictureMenu(left, bottom);
    });
    $("v-avatar-link").addEventListener("click", () => (state.stories.length ? playStories() : viewPicture()));
    $("v-avatar-link").addEventListener("contextmenu", (e) => {
        if (!state.stories.length) return;
        e.preventDefault();
        e.stopPropagation();
        pictureMenu(e.clientX, e.clientY);
    });

    const section = (kind, query = "") => satchel.json(`/section/${window.PLATFORM}/${encodeURIComponent(state.user)}/${kind}${query}`);

    // Once the posts are there: whether there are stories, then the highlights. Not for a profile that is left at once.
    async function loadExtras(search) {
        await sleep(400);
        if (search !== state.search || state.private || state.tag || !state.user) return;
        if (window.SITE.sections.includes("stories")) try {
            const { items } = await section("stories");
            if (search !== state.search) return;
            state.stories = items;
            showRing();
            if (items.length) {
                window.satchelPrepare(items[firstUnseen()], "stories", state.user, true);        // so it starts sooner
            }
        } catch { /* without a ring, the picture just opens */ }
        if (search === state.search && window.SITE.sections.includes("highlights")) loadHighlights();
    }

    // ---- highlights: a row under the profile that reads on as it is scrolled
    const row = $("hgrid");
    async function loadHighlights() {
        if (state.loadingHighlights || (state.highlights.length && !state.highlightsHasMore)) return;
        const { search } = state;
        state.loadingHighlights = true;
        row.querySelector(".hl-more")?.remove();
        try {
            const { items, has_more: more } = await section("highlights", `?offset=${state.moreHighlights}&limit=12`);
            if (search !== state.search) return;
            state.moreHighlights += items.length;
            const known = new Set(state.highlights.map((p) => p.id)), fresh = items.filter((p) => !known.has(p.id));
            state.highlights.push(...fresh);
            state.highlightsHasMore = !!more && fresh.length > 0;
            row.append(...fresh.map((p) => makeHighlightCard(p, () => playHighlight(p))));
            $("highlights").hidden = !state.highlights.length;
            syncSavedMarks();
        } catch {
            if (search !== state.search) return;
            state.highlightsHasMore = true;
            const again = document.createElement("button");
            again.type = "button";
            again.className = "btn-outline hl-more";
            again.textContent = state.highlights.length ? "Load more" : "Load highlights again";
            again.addEventListener("click", loadHighlights);
            row.append(again);
            $("highlights").hidden = false;
            return showSides();
        } finally {
            if (search === state.search) state.loadingHighlights = false;
        }
        showSides();
        nearEnd();
    }
    function playHighlight(p) {
        const group = (one) => ({ title: one.description || "Highlight", kind: "highlights", posts: [one] });
        const groups = state.highlights.map(group), { search } = state;
        window.openStories({ groups, index: state.highlights.indexOf(p), user: state.user, more: async () => {
            if (!state.highlightsHasMore || row.querySelector(".hl-more")) return;
            await loadHighlights();
            if (search === state.search) groups.push(...state.highlights.slice(groups.length).map(group));
        } });
    }
    const nearEnd = () => {
        if (row.scrollLeft + row.clientWidth * 1.2 > row.scrollWidth && row.clientWidth && state.highlightsHasMore && !row.querySelector(".hl-more")) loadHighlights();
    };
    function showSides() {
        const [back, on] = $("highlights").querySelectorAll(".hl-side");
        back.hidden = row.scrollLeft < 8;
        on.hidden = row.scrollLeft + row.clientWidth > row.scrollWidth - 8;
    }
    if (row) {
        row.addEventListener("scroll", () => { showSides(); nearEnd(); }, { passive: true });
        window.addEventListener("resize", showSides);
        for (const [i, button] of $("highlights").querySelectorAll(".hl-side").entries()) {
            button.addEventListener("click", () => row.scrollBy({ left: (i ? 0.8 : -0.8) * row.clientWidth, behavior: "smooth" }));
        }
    }

    // Posts in a row on a phone; wider screens choose by their width.
    function setColumns(count) {
        satchel.store.set("columns", count);
        $("vgrid").dataset.cols = count;
        document.querySelectorAll("#grid-size-group .filter-pill").forEach((b) => {
            b.classList.toggle("active", b.dataset.cols === String(count));
        });
    }
    setColumns(satchel.store.get("columns", 2));
    document.querySelectorAll("#grid-size-group .filter-pill").forEach((b) => {
        b.addEventListener("click", () => setColumns(Number(b.dataset.cols)));
    });

    // ---- load more posts
    async function loadMore() {
        if (state.loading) return;
        const search = state.search;
        const user = state.user;
        const offset = state.offset;
        state.loading = true;
        loadBtn.disabled = true;
        loadBtn.textContent = "Loading...";
        try {
            const r = await satchel.request(state.tag ? `/tag/${window.PLATFORM}?tag=${encodeURIComponent(user)}&order=${satchel.store.get("tagOrder", "popular")}&offset=${offset}`
                : `/more/${window.PLATFORM}?user=${encodeURIComponent(user)}&offset=${offset}`);
            const data = await r.json();
            if (!r.ok || !data.success) throw new Error(data.error || "failed");
            if (search !== state.search || user !== state.user) return;
            state.offset += data.posts.length;
            const added = addCards(data.posts);
            loadRow.hidden = !data.has_more;
            renderPostsGrid("No posts found.");
            if (plainOrder()) {             // an open popup can go on into the new page
                const have = new Set(state.openList.map((p) => p.id));
                state.openList.push(...state.posts.filter((p) => !have.has(p.id)));
                document.dispatchEvent(new Event("satchel:more"));
            }
            state.autoLoad = added > 0;
            if (data.has_more && !added) $("grid-end").textContent = "Nothing new yet. Try again in a minute.";
        } catch {
            if (search === state.search) {
                state.autoLoad = false;
                $("grid-end").textContent = "Couldn't load more. Try again.";
            }
        } finally {
            if (search === state.search) {
                state.loading = false;
                loadBtn.disabled = false;
                loadBtn.textContent = "Load more items";
                watchForMore();
            }
        }
    }
    loadBtn.addEventListener("click", loadMore);

    const plainOrder = () => state.filter === "all" && !state.query && state.sort === "default";
    document.addEventListener("satchel:near-end", () => {
        if (viewer.classList.contains("on") && !loadRow.hidden && state.autoLoad && plainOrder()) loadMore();
    });

    // The popup was closed on another post than it was opened on: show that one in the grid.
    window.satchelReveal = (kind, id) => {
        const card = [...document.querySelectorAll("[data-selkey]")].find((c) => c.dataset.selkey === selKey(kind, id));
        if (!card) return;
        const { top, bottom } = card.getBoundingClientRect();
        if (top < 60 || bottom > window.innerHeight) card.scrollIntoView({ block: "center" });
    };

    // Load the next page before the end of the grid is reached. This pauses after a failed or empty
    // page, and while filtering, where it could run through a whole profile looking for matches.
    const moreObserver = new IntersectionObserver((entries) => {
        if (entries.some((e) => e.isIntersecting) && state.autoLoad && state.posts.length
            && state.filter === "all" && !state.query) loadMore();
    }, { rootMargin: "500px" });
    function watchForMore() {       // observing again reports the current position
        moreObserver.unobserve(loadRow);
        moreObserver.observe(loadRow);
    }

    // One archive job flow serves two explicit archive actions.
    async function pollArchiveJob(jobId, onProgress) {
        // The app follows the job by itself, so it finishes even when Satchel isn't on screen.
        const saved = window.satchelApp.call("saveZip", jobId);
        saved.catch(() => {});
        for (;;) {
            await sleep(1000);
            const response = await satchel.request(`/download/status/${jobId}`);
            if (!response.ok) throw new Error("Lost track of archive job");
            const job = await response.json();
            if (job.state === "cancelled") {
                onProgress?.(job.done || 0, job.total || 0, "cancelled", job.section);
                toast("Archive cancelled");
                return;
            }
            if (job.state === "error") throw new Error(job.error || "Archive failed");
            if (job.state === "done") {
                await saved;
                onProgress?.(job.total || 1, job.total || 1, "done", job.section);
                toast("ZIP saved to Downloads", "ok");
                return;
            }
            onProgress?.(job.done || 0, job.total || 0, job.phase || "downloading", job.section);
        }
    }

    async function requestArchiveCancel(jobId) {
        if (!jobId) return;
        try {
            await satchel.request(`/download/cancel/${jobId}`, { method: "POST" });
            toast("Cancelling archive…");
        } catch { /* status polling reports a lost job if cancellation cannot reach the server */ }
    }

    const archiveProfileStart = $("archive-profile-start");
    const archiveSelectionStart = $("archive-selection-start");
    const archiveSelectionCount = $("archive-selection-count");
    const archiveSelectionDetail = $("archive-selection-detail");
    const archiveSelectionBreakdown = $("archive-selection-breakdown");
    const archiveProgress = $("archive-job-progress");
    const archiveProgressBar = $("archive-job-bar");
    const archiveProgressPercent = $("archive-job-percent");
    const archiveProgressPhase = $("archive-job-phase");
    const archiveProgressMessage = $("archive-job-message");
    const archiveCancelButton = $("archive-job-cancel");
    const archiveSectionControls = ["archive-posts", "archive-stories", "archive-highlights", "archive-limit", "archive-structure"]
        .map($).filter(Boolean);
    let activeArchiveJobId = null;

    function updateSelectionArchiveCard() {
        const count = state.selected.size;
        const parts = [];
        let videos = 0, photos = 0, stories = 0, highlights = 0;
        for (const item of state.selected.values()) {
            if (item.kind === "stories") stories++;
            else if (item.kind === "highlights") highlights++;
            else if (item.type === "photo") photos++;
            else videos++;
        }
        if (videos) parts.push(`${videos} video${videos === 1 ? "" : "s"}`);
        if (photos) parts.push(`${photos} photo${photos === 1 ? "" : "s"}`);
        if (stories) parts.push(`${stories} stor${stories === 1 ? "y" : "ies"}`);
        if (highlights) parts.push(`${highlights} highlight${highlights === 1 ? "" : "s"}`);
        if (archiveSelectionCount) archiveSelectionCount.textContent = `${count} selected`;
        if (archiveSelectionDetail) archiveSelectionDetail.textContent = count
            ? "Bundle only the items you picked from the profile."
            : "Select items in the grid to build a focused ZIP.";
        if (archiveSelectionBreakdown) archiveSelectionBreakdown.textContent = parts.join(" · ")
            || "Your selected posts, stories, and highlights will appear here.";
        if (archiveSelectionStart) archiveSelectionStart.disabled = !count || archiveBusy;
        const clearButton = $("selection-clear-btn");
        if (clearButton) clearButton.disabled = !count || archiveBusy;

        $("dock").hidden = !archiveBusy && (!count || !viewer.classList.contains("on"));
        $("dock-clear").hidden = $("dock-zip").hidden = archiveBusy;
        $("dock-save").hidden = archiveBusy;
        if ($("dock-library")) $("dock-library").hidden = archiveBusy;
        $("dock-cancel").hidden = !activeArchiveJobId && !saving;
        document.body.classList.toggle("has-dock", !$("dock").hidden);
        if (!archiveBusy) {
            $("dock-title").textContent = `${count} selected`;
            $("dock-detail").textContent = parts.join(" · ");
        }
    }

    function showArchiveProgress(title, percent, detail) {
        archiveProgressBar.style.width = `${percent}%`;
        archiveProgressPercent.textContent = `${percent}%`;
        archiveProgressPhase.textContent = title;
        archiveProgressMessage.textContent = detail;
        $("dock-title").textContent = `ZIP · ${percent}%`;
        $("dock-detail").textContent = title;
    }

    function profileArchiveRequest() {
        const sections = [];
        if ($("archive-posts")?.checked) sections.push("posts");
        if ($("archive-stories")?.checked) sections.push("stories");
        if ($("archive-highlights")?.checked) sections.push("highlights");
        if (!sections.length) {
            toast("Choose at least one profile section.", "err");
            return null;
        }
        return {
            scope: "profile",
            label: `@${state.user} profile archive`,
            structure: $("archive-structure")?.value || "organized",
            sections,
            limit: Number($("archive-limit")?.value || 200),
        };
    }

    function selectedArchiveRequest() {
        if (!state.selected.size) return null;
        return {
            scope: "selection",
            label: `@${state.user} selection`,
            structure: $("archive-structure")?.value || "organized",
            items: [...state.selected.values()],
        };
    }

    // What a ZIP will contain, as far as it is loaded on this page.
    function archivedKeys({ scope, items, sections, limit }) {
        if (scope === "selection") return items.map((item) => selKey(item.kind, item.id));
        return sections.flatMap((kind) => (kind === "posts" ? state.posts.slice(0, limit) : state[kind])
            .map((p) => selKey(kind, p.id)));
    }

    async function startArchive(payload) {
        if (archiveBusy || !payload) return;
        const { scope, label } = payload;
        const savedKeys = archivedKeys(payload);
        archiveBusy = true;
        if (window.satchelSheet.isOpen() || state.selectMode) satchelNav.closeLayer();     // keep browsing meanwhile
        archiveSectionControls.forEach((control) => { control.disabled = true; });
        if (archiveProfileStart) archiveProfileStart.disabled = true;
        updateSelectionUI();
        if (archiveProgress) archiveProgress.hidden = false;
        showArchiveProgress("Starting archive…", 2, "Preparing the requested items.");

        try {
            const response = await satchel.request(`/start-archive/${window.PLATFORM}/${encodeURIComponent(state.user)}`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });
            const data = await response.json();
            if (!response.ok || !data.success) throw new Error(data.error || "Couldn’t start the archive.");
            activeArchiveJobId = data.job;
            queueTrack(activeArchiveJobId, label, "Starting…");
            if (archiveCancelButton) archiveCancelButton.hidden = false;
            $("dock-cancel").hidden = false;

            await pollArchiveJob(activeArchiveJobId, (done, total, phase, section) => {
                const percent = phase === "done" ? 100
                    : phase === "listing" ? 3
                    : phase === "packing" ? 96
                    : total > 0 ? Math.min(94, 8 + Math.round(done / total * 86)) : 8;
                let message;
                if (phase === "listing") message = "Finding profile items…";
                else if (phase === "downloading") {
                    const kind = section || "media items";
                    message = total ? `${done} of ${total} items · ${kind}` : `Preparing ${kind}…`;
                } else if (phase === "packing") message = "Writing media and metadata into the ZIP…";
                else if (phase === "cancelled") message = "Archive cancelled.";
                else message = phase === "cancelling" ? "Cancelling…" : "Preparing archive…";
                showArchiveProgress(phase === "done" ? "Archive ready" : message, percent, phase === "done"
                    ? `It's in your ${DEVICE}'s Downloads, in the Satchel folder.`
                    : phase === "cancelled" ? "No ZIP was created. You can adjust the options and try again."
                    : "You can cancel while the archive is being prepared.");
                if (phase === "done") {
                    queueTrack(activeArchiveJobId, label, "Completed");
                    satchel.savedItems.add(savedKeys);
                    if (scope === "selection") savedKeys.forEach((key) => state.selected.delete(key));
                }
                else if (phase === "cancelled") queueTrack(activeArchiveJobId, label, "Cancelled");
                else queueTrack(activeArchiveJobId, label, message);
            });
        } catch (error) {
            if (activeArchiveJobId) queueTrack(activeArchiveJobId, label, "Failed");
            if (archiveProgressPhase) archiveProgressPhase.textContent = "Archive couldn’t be created";
            if (archiveProgressMessage) archiveProgressMessage.textContent = error.message || "Download failed.";
            toast(error.message || "Download failed", "err");
        } finally {
            activeArchiveJobId = null;
            archiveBusy = false;
            archiveSectionControls.forEach((control) => { control.disabled = false; });
            if (archiveCancelButton) {
                archiveCancelButton.hidden = true;
                archiveCancelButton.disabled = false;
            }
            $("dock-cancel").disabled = false;
            syncSelectedClasses();
            updateSelectionUI();
            if (archiveProfileStart) archiveProfileStart.disabled = false;
        }
    }

    // Save each selected item to the phone's gallery. What fails, or is left when stopped, stays selected.
    async function saveSelected() {
        if (archiveBusy || !state.selected.size) return;
        const items = [...state.selected], user = state.user, job = saving = { stop: false };
        archiveBusy = true;
        if (state.selectMode) satchelNav.closeLayer();
        updateSelectionUI();
        let saved = 0, problem = "";
        for (const [i, [key, item]] of items.entries()) {
            if (job.stop) break;
            $("dock-title").textContent = `Saving ${i + 1} of ${items.length}`;
            $("dock-detail").textContent = DEVICE === "phone" ? "To your phone's gallery" : "To Downloads/Satchel";
            try {
                await satchel.savePost(item, { platform: window.PLATFORM, user, kind: item.kind });
                state.selected.delete(key);
                saved++;
            } catch (error) {
                problem = error.message;
            }
        }
        saving = null;
        archiveBusy = false;
        $("dock-cancel").disabled = false;
        syncSelectedClasses();
        updateSelectionUI();
        if (problem) toast(`${saved} of ${items.length} saved. ${problem}`, "err");
        else toast(`${saved} ${satchel.savedText.replace(/^S/, "s")}`, "ok");
    }
    $("dock-save").addEventListener("click", saveSelected);
    // Only links are kept there, so it is quick, and stories, which are gone after a day, are left out.
    $("dock-library")?.addEventListener("click", (e) => {
        const chosen = state.posts.filter((p) => state.selected.has(selKey("posts", p.id)));
        if (!chosen.length) toast("Stories and highlights can't be saved to the library.", "err");
        else window.satchelKit.libraryMenu(e.currentTarget, chosen.map((p) => window.satchelKit.link(p, window.PLATFORM, state.user)));
    });

    archiveProfileStart?.addEventListener("click", () => startArchive(profileArchiveRequest()));
    archiveSelectionStart?.addEventListener("click", () => startArchive(selectedArchiveRequest()));
    $("selection-clear-btn")?.addEventListener("click", clearSelection);
    archiveCancelButton?.addEventListener("click", async () => {
        if (!activeArchiveJobId) return;
        archiveCancelButton.disabled = $("dock-cancel").disabled = true;
        if (archiveProgressMessage) archiveProgressMessage.textContent = "Cancellation requested…";
        await requestArchiveCancel(activeArchiveJobId);
    });
    $("dock-clear").addEventListener("click", clearSelection);
    $("dock-zip").addEventListener("click", () => archiveSelectionStart.click());
    $("dock-cancel").addEventListener("click", () => {
        if (!saving) return archiveCancelButton.click();
        saving.stop = $("dock-cancel").disabled = true;
    });
    updateSelectionArchiveCard();

    // ---- filter & sort listeners
    document.querySelectorAll("#type-filter-group .filter-pill").forEach((pill) => {
        pill.addEventListener("click", () => {
            state.filter = pill.dataset.filter || "all";
            document.querySelectorAll("#type-filter-group .filter-pill").forEach((b) => {
                b.classList.toggle("active", b === pill);
            });
            renderPostsGrid();
        });
    });

    $("sort-select")?.addEventListener("change", (e) => {
        state.sort = e.target.value || "default";
        renderPostsGrid();
    });

    $("post-search")?.addEventListener("input", (e) => {
        state.query = e.target.value || "";
        renderPostsGrid();
    });

    // ---- selection & navigation listeners
    $("select-mode-btn")?.addEventListener("click", toggleSelectMode);
    $("select-all-btn")?.addEventListener("click", selectVisiblePosts);
    $("invert-select-btn")?.addEventListener("click", invertVisiblePosts);
    $("v-handle").addEventListener("click", () => satchelLinks.copy($("v-handle").textContent.slice(1), "Username copied"));
    $("v-bio").addEventListener("click", () => $("v-bio").classList.toggle("open"));
    $("to-top-btn").addEventListener("click", () => window.scrollTo({ top: 0, behavior: "smooth" }));
    window.addEventListener("scroll", () => { $("to-top-btn").hidden = window.scrollY < 900; }, { passive: true });
    backButton.addEventListener("click", () => window.satchelShowHome());
    window.satchelShowHome = () => { satchelNav.home(); showHome(); };

    function showStatus(message) { status.textContent = message; }

    window.showProfile = showProfile;
    window.showPosts = showPosts;
    window.showStatus = showStatus;
})();
