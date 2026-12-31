const form = document.querySelector(".search-row");
const input = document.getElementById("url");
const status = document.getElementById("output-status");
const submitButton = form?.querySelector(".view");
let activeSearch = 0;
let profileController = null;
let postsController = null;

const directPanel = document.getElementById("direct-panel");
const directBadge = document.getElementById("direct-badge");
const directId = document.getElementById("direct-id");
const directUrlEl = document.getElementById("direct-url");
const directDlBtn = document.getElementById("direct-dl-btn");
const directPreviewBtn = document.getElementById("direct-preview-btn");
const directProfileBtn = document.getElementById("direct-profile-btn");
let activeDirect = null;

// Messages about signing in get a button that goes there.
function linkAccounts(node) {
    if (!node.textContent.includes("Open Accounts")) return;
    const link = document.createElement("a");
    link.className = "btn-outline status-action";
    link.href = "/accounts";
    link.textContent = "Open Accounts";
    node.append(link);
}

// Status handling
function setStatus(message, type = "") {
    if (!status) return;
    status.textContent = message;
    linkAccounts(status);
    status.classList.remove("loading", "err", "show");
    if (type) status.classList.add(type);
    if (message) status.classList.add("show");
}

function clearStatus() {
    if (!status) return;
    status.textContent = "";
    status.classList.remove("loading", "err", "show");
}

function setSearchValue(value) {
    if (input) input.value = value;
}

function hideDirectPanel() {
    activeDirect = null;
    if (directPanel) directPanel.hidden = true;
    document.getElementById("home-content")?.classList.remove("has-direct");
}

function showDirectPanel(direct) {
    satchelNav.home();
    activeDirect = direct;
    if (!directPanel) return;
    directBadge.textContent = `${direct.platform.toUpperCase()} · ${direct.kind === "stories" ? "STORY" : direct.kind === "highlights" ? "HIGHLIGHT" : direct.type.toUpperCase()}`;
    directId.textContent = direct.has_profile ? `@${direct.user}` : `ID ${direct.id}`;
    directUrlEl.textContent = direct.url;
    directDlBtn.disabled = false;
    directDlBtn.textContent = "↓ Save whole post";
    directProfileBtn.hidden = !direct.has_profile;
    if (direct.has_profile) {
        directProfileBtn.textContent = `Open @${direct.user}`;
    }
    directPanel.hidden = false;
    clearStatus();
    // Ensure empty stage is visible when showing a direct link
    const home = document.getElementById("home-content");
    const viewer = document.getElementById("viewer");
    if (home) {
        home.hidden = false;
        home.classList.add("has-direct");
    }
    viewer?.classList.remove("on");
    document.getElementById("sb-controls")?.setAttribute("hidden", "");
    directPreviewBtn.click();               // a pasted or shared post opens straight away; Back shows this card
}

directDlBtn?.addEventListener("click", async () => {
    if (!activeDirect || directDlBtn.disabled) return;
    const d = activeDirect;
    directDlBtn.disabled = true;
    directDlBtn.textContent = "Preparing…";
    try {
        await satchel.savePost({ id: d.id, type: d.type, direct_url: d.url },
            { platform: d.platform, user: d.user, kind: d.kind });
        directDlBtn.textContent = "↓ Save again";
    } catch (e) {
        setStatus(e.message, "err");
        directDlBtn.textContent = "↓ Try again";
    } finally {
        directDlBtn.disabled = false;
    }
});

directPreviewBtn?.addEventListener("click", () => {
    if (!activeDirect || !window.openPost) return;
    const d = activeDirect;
    const item = {
        id: d.id,
        type: d.type,
        url: d.url,
        description: "",
        stats: {},
        media: [],
        direct_url: d.url,
        platform: d.platform,
        openProfile: d.has_profile ? () => directProfileBtn.click() : null,
    };
    if (d.kind === "posts") window.openPost([item], 0, d.user, d.kind);
    else {
        window.openStories({ groups: [{ title: d.has_profile ? `@${d.user}` : "Highlight", kind: d.kind, posts: [item] }],
            user: d.user, openProfile: item.openProfile });
    }
});

directProfileBtn?.addEventListener("click", () => {
    if (!activeDirect || !activeDirect.has_profile) return;
    const d = activeDirect;
    if (d.platform !== window.PLATFORM) {
        window.location.href = `/${d.platform}/${encodeURIComponent(d.user)}`;
        return;
    }
    setSearchValue(`@${d.user}`);
    hideDirectPanel();
    form.requestSubmit ? form.requestSubmit() : form.dispatchEvent(new Event("submit", { cancelable: true, bubbles: true }));
});

window.setStatus = setStatus;
window.clearStatus = clearStatus;
window.linkAccounts = linkAccounts;

// POST a form body; failures come back as { ok: false, data: { error } }
async function post(endpoint, body, signal) {
    try {
        return { ok: true, data: await satchel.json(endpoint, { method: "POST", body, signal }) };
    } catch (error) {
        if (error.name === "AbortError") throw error;
        return { ok: false, data: { error: error.message } };
    }
}

// Popular or latest: the site's own lists of a hashtag. The choice is remembered.
const tagOrder = () => satchel.store.get("tagOrder", "popular");
const tagOrders = document.querySelectorAll("#tag-order .filter-pill");
function showTagOrder() {
    tagOrders.forEach((pill) => pill.classList.toggle("active", pill.dataset.order === tagOrder()));
}
tagOrders.forEach((pill) => pill.addEventListener("click", () => {
    if (pill.dataset.order === tagOrder()) return;
    satchel.store.set("tagOrder", pill.dataset.order);
    openTag({ tag: satchelNav.userInUrl(), platform: window.PLATFORM });
}));

// The posts with a hashtag, from anyone, in place of a profile.
async function openTag({ tag, platform }) {
    const site = window.SITES[platform];
    if (!site.tags) {
        setStatus(`${site.name} doesn't show Satchel the posts of a hashtag. `, "err");
        const link = document.createElement("a");
        link.className = "btn-outline status-action";
        link.href = site.home + site.tag + encodeURIComponent(tag.slice(1).split(" ")[0]);
        link.target = "_blank";
        link.rel = "noopener";
        link.textContent = `Open on ${site.name}`;
        status.append(link);
        document.getElementById("home-content").hidden = document.getElementById("viewer").classList.contains("on");
        return;
    }
    if (platform !== window.PLATFORM) {
        window.location.href = `/${platform}/${encodeURIComponent(tag)}`;
        return;
    }
    if (!window.showProfile) {      // opened at its address, while the other scripts still load
        await new Promise((ready) => { document.addEventListener("DOMContentLoaded", ready, { once: true }); });
    }
    input.blur();
    satchelNav.dropLayers();
    hideDirectPanel();
    clearStatus();
    window.abortPendingSearch();
    const searchId = activeSearch;
    showTagOrder();
    const profile = { username: tag, nickname: tag, tag: true };
    const search = showProfile({ profile });
    satchelNav.profile(tag);
    window.satchelHistory?.add(tag);
    setSearchValue("");
    let posts = null, errorMsg = "";
    try {
        posts = await satchel.json(`/tag/${platform}?tag=${encodeURIComponent(tag)}&order=${tagOrder()}`);
    } catch (error) {
        errorMsg = error.message || "Couldn't load posts.";
    }
    if (searchId === activeSearch) showPosts(search, profile, posts, errorMsg);
}

// Form submission.
// The profile and the first page of posts are requested at the same time. The profile
// card is drawn as soon as ITS answer arrives; the posts are added when theirs does.
async function handleSearchSubmit(event) {
    event.preventDefault();

    const url = input.value.trim();
    setSearchValue(url);

    if (!url) {
        setStatus("Enter a username or paste a link.", "err");
        return;
    }

    const about = satchelLinks.hashtag(url);
    if (about) {
        openTag(about);
        return;
    }

    if (submitButton) submitButton.disabled = true;
    input.blur();                           // puts the phone's keyboard away
    satchelNav.dropLayers();
    hideDirectPanel();
    const isDirect = satchelLinks.isPost(url);
    setStatus(isDirect ? "Detecting link..." : "Looking up profile...", "loading");
    const searchId = ++activeSearch;
    profileController?.abort();
    postsController?.abort();
    profileController = new AbortController();
    postsController = new AbortController();

    const body = new URLSearchParams({ url });
    const platform = window.PLATFORM;

    // Avoid firing a wasted /posts/ request when the user pasted a direct post/reel URL.
    const profileReq = post(`/profile/${platform}`, body, profileController.signal);
    let postsReq = isDirect ? null : post(`/posts/${platform}`, body, postsController.signal);
    if (postsReq) postsReq.catch(() => {});     // handled below; avoids an unhandled rejection on early return

    try {
        const prof = await profileReq;
        if (searchId !== activeSearch) return;

        if (!prof.ok) {
            setStatus(prof.data.error || prof.data.message || "Not found.", "err");
            return;
        }

        if (prof.data.mode === "direct" && prof.data.direct) {
            postsController.abort();
            showDirectPanel(prof.data.direct);
            if (submitButton) submitButton.disabled = false;
            return;
        }

        if (prof.data.mode === "switch" && prof.data.platform && prof.data.user) {
            postsController.abort();
            window.location.href = `/${prof.data.platform}/${encodeURIComponent(prof.data.user)}`;
            return;
        }

        const profile = prof.data.profile;
        const search = showProfile(prof.data);
        satchelNav.profile(profile.username);
        window.satchelHistory?.add(profile.username || url);
        setSearchValue("");
        clearStatus();
        if (window.matchMedia("(min-width: 768px)").matches) {
            document.getElementById("viewer").scrollIntoView({ behavior: "smooth" });
        }
        if (submitButton) submitButton.disabled = false; // allow another search while posts load

        if (prof.data.private) {
            postsController.abort();
            return;
        }
        // A short link that turned out to be a profile
        postsReq ||= post(`/posts/${platform}`, new URLSearchParams({ url: profile.username }), postsController.signal);

        let posts = null, errorMsg = "";
        try {
            const res = await postsReq;
            if (res.ok) posts = res.data;
            else errorMsg = res.data.error || "Couldn't load posts.";
        } catch (e) {
            errorMsg = e.message || "Couldn't load posts.";
        }
        if (searchId === activeSearch) showPosts(search, profile, posts, errorMsg);

    } catch (error) {
        if (searchId !== activeSearch) return;
        console.error("Request failed:", error);
        setStatus(error.message || "Something went wrong.", "err");

    } finally {
        if (searchId === activeSearch) {
            if (submitButton) submitButton.disabled = false;
            // A lookup from the address bar starts with an empty page; a failed one shows the start screen.
            if (!document.getElementById("viewer").classList.contains("on")) {
                document.getElementById("home-content").hidden = false;
            }
        }
    }
}

form?.addEventListener("submit", handleSearchSubmit);

document.querySelectorAll("[data-focus-search]").forEach((button) => {
    button.addEventListener("click", () => {
        if (!input) return;
        input.focus();
        if (window.matchMedia("(max-width: 767px)").matches) {
            input.scrollIntoView({ behavior: "smooth", block: "center" });
        }
    });
});

window.abortPendingSearch = () => {
    activeSearch++;
    profileController?.abort();
    postsController?.abort();
    if (submitButton) submitButton.disabled = false;
};

// Opened at a profile's address, or with something to look up (?q=)
(() => {
    const query = new URLSearchParams(window.location.search).get("q");
    if (query) window.history.replaceState(null, "", window.location.pathname);
    const start = query || satchelNav.userInUrl();
    if (start) {
        setSearchValue(start);
        form.requestSubmit();
    }
})();
