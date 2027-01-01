/* What Satchel's pages ask of the app around them; see tools/preview.js. Answered in requests_from_page.py. */
(() => {
    "use strict";
    const windows = window.chrome?.webview;             // WebView2; WebKit, on Linux, answers by itself
    const waiting = new Map();
    let count = 0;

    const ask = (method, arg = "") => {
        if (!windows) return window.webkit.messageHandlers.satchel.postMessage(JSON.stringify([method, arg]));
        return new Promise((resolve, reject) => {
            waiting.set(++count, { resolve, reject });
            windows.postMessage([count, method, arg]);
        });
    };
    windows?.addEventListener("message", ({ data: [id, ok, message] }) => {
        const question = waiting.get(id);
        waiting.delete(id);
        if (ok) question?.resolve(message);
        else question?.reject(new Error(message));
    });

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
