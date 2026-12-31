/* What Satchel's pages ask of the app around them; see tools/preview.js. Answered in satchel_desktop.py. */
(() => {
    "use strict";
    const ask = (method, arg = "") => window.webkit.messageHandlers.satchel.postMessage(JSON.stringify([method, arg]));
    window.SatchelNative = {
        call(id, method, arg) {
            ask(method, arg).then(
                (message) => window.satchelApp.done(id, true, message),
                (error) => window.satchelApp.done(id, false, error?.message || String(error)),
            );
        },
        readClipboard: () => ask("readClipboard"),
    };
})();
