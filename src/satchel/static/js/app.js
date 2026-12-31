/* Talks to the app around this page, which provides window.SatchelNative. Loaded before the other scripts. */
(() => {
    "use strict";

    const native = window.SatchelNative;
    const waiting = new Map();
    let count = 0;

    window.satchelApp = {
        // Ask the app to do something; resolves with its message, or rejects with the reason.
        call(method, arg = "") {
            return new Promise((resolve, reject) => {
                const id = String(++count);
                waiting.set(id, { resolve, reject });
                native.call(id, method, typeof arg === "string" ? arg : JSON.stringify(arg));
            });
        },
        done(id, ok, message) {
            const call = waiting.get(id);
            waiting.delete(id);
            if (ok) call?.resolve(message);
            else call?.reject(new Error(message));
        },
        readClipboard: () => native.readClipboard(),
        tick: () => native.tick?.(),            // the short buzz of a long press
    };
})();
