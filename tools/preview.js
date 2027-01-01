/*
 * Stands in for the app when the pages are open in a normal browser.
 *
 * An app provides window.SatchelNative with:
 *   call(id, method, arg)   do something, then run window.satchelApp.done(id, ok, message)
 *     save              arg: JSON list of {path, name}; fetch each path from Satchel and store it
 *     saveZip           arg: job id; wait for /download/status/<id>, then store /download/file/<id>
 *     signIn, signOut   arg: "tiktok" or "instagram"
 *     importCookies     let the person pick a cookies.txt file
 *     readExport        let the person pick a data export; run satchel.exports.stage(paths) and answer with its JSON
 *     updateDownloader  run satchel.host.update_downloader(); apps the system doesn't update: checkUpdates, check_updates()
 *     installUpdate     for a newer app that checkUpdates found: satchel.host.fetch_newer_app(folder), then start it
 *   readClipboard()         return the clipboard's text, or a promise of it
 *   tick()                  a short buzz (optional)
 */
(() => {
    "use strict";

    function download(path, name) {
        const link = document.createElement("a");
        link.href = path;
        link.download = name || "";
        document.body.append(link);
        link.click();
        link.remove();
    }

    const methods = {
        async save(arg) {
            for (const { path, name } of JSON.parse(arg)) {
                download(path, name);
                await new Promise((done) => setTimeout(done, 300));
            }
            return "Saved";
        },
        async saveZip(job) {
            for (;;) {
                const { state, error } = await (await fetch(`/download/status/${job}`)).json();
                if (state === "done") break;
                if (state === "cancelled") return "Cancelled";
                if (state === "error") throw new Error(error);
                await new Promise((done) => setTimeout(done, 1000));
            }
            download(`/download/file/${job}`);
            return "Saved";
        },
    };

    window.SatchelNative = {
        async call(id, method, arg) {
            try {
                if (!methods[method]) throw new Error("This only works in the app.");
                window.satchelApp.done(id, true, await methods[method](arg));
            } catch (error) {
                window.satchelApp.done(id, false, error.message);
            }
        },
        readClipboard: () => window.prompt("Paste here:") || "",
    };
})();
