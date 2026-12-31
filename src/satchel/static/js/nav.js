/*
 * Addresses and the Back button.
 *
 * Each profile has its own address (/instagram/natgeo), so it survives a refresh and can be bookmarked.
 * An open popup adds one history entry, so Back closes the popup before it leaves the profile.
 */
(() => {
    "use strict";

    const HOME = `/${window.PLATFORM}`;
    const homeTitle = document.title;
    const layers = [];              // close functions of the open popups, sheets and selection mode
    let current = "";               // username on screen
    let leaving = false;            // a close is already on its way through history

    const same = (a, b) => a.toLowerCase() === b.toLowerCase();
    const userInUrl = () => decodeURIComponent(location.pathname.split("/")[2] || "");

    if (window.PLATFORM) document.cookie = `platform=${window.PLATFORM}; Path=/; Max-Age=31536000; SameSite=Lax`;    // opens here next time
    history.scrollRestoration = "manual";
    if (history.state?.layer) history.replaceState(null, "");       // refreshed with a popup open

    function go(path) {
        // A popup's entry is reused, so Back doesn't stop at a popup that is gone.
        const replace = history.state?.layer || same(location.pathname, path);
        history[replace ? "replaceState" : "pushState"](null, "", path);
    }

    function profile(user) {
        current = user;
        document.title = `${user.startsWith("#") ? user : `@${user}`} · ${window.APP_NAME}`;
        go(`${HOME}/${encodeURIComponent(user)}`);
    }

    function home() {
        dropLayers();
        current = "";
        document.title = homeTitle;
        go(HOME);
    }

    function openLayer(close) {
        layers.push(close);
        // An entry left behind by a dropped popup is reused, so one Back always closes one popup.
        const reuse = (history.state?.layer || 0) >= layers.length;
        history[reuse ? "replaceState" : "pushState"]({ layer: layers.length }, "");
    }

    // The person closed the popup: go back one entry, and popstate does the closing.
    function closeLayer() {
        if (!layers.length || leaving) return;
        leaving = true;
        history.back();
    }

    // Close popups at once because something else is about to be shown.
    function dropLayers() {
        while (layers.length) layers.pop()();
    }

    window.addEventListener("popstate", () => {
        leaving = false;
        const depth = history.state?.layer || 0;
        while (layers.length > depth) layers.pop()();
        if (!window.PLATFORM) return;           // the library's pages only have popups
        const user = userInUrl();
        if (same(user, current)) return;
        if (user) window.satchelLookup(user);
        else window.satchelShowHome();
    });

    window.satchelNav = { profile, home, openLayer, closeLayer, dropLayers, userInUrl };
})();
