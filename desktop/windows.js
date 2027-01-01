/* Runs in Satchel's pages on Windows, next to bridge.js: the window's keys, and the question before closing during a
   save. GTK does both on Linux. Talks to satchel_windows.py. */
(() => {
    "use strict";
    const tell = (command) => window.chrome.webview.postMessage(command);
    let question = null;
    let before = null;                      // what had the keyboard

    // WebView2 often keeps the press of Escape to itself, and the page only hears of the release.
    let pressed = false;
    let small = -Infinity;
    window.addEventListener("keydown", (e) => { if (e.key === "Escape") pressed = true; }, true);
    document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement) small = performance.now(); });
    window.addEventListener("keyup", (e) => {
        if (e.key !== "Escape") return;
        const heard = pressed || performance.now() - small < 1000;       // it ended full screen: that was all
        pressed = false;
        if (heard) return;
        (document.activeElement || document.body).dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape", bubbles: true, cancelable: true, composed: true }));
        pressed = false;
    }, true);

    window.addEventListener("keydown", (e) => {
        if (question && e.key === "Escape") {
            e.preventDefault();
            e.stopImmediatePropagation();
            window.satchelKeepSaving();
            return;
        }
        const key = `${e.ctrlKey ? "Ctrl+" : ""}${e.altKey ? "Alt+" : ""}${e.key}`;
        const command = { "Alt+ArrowLeft": "back", F5: "reload", "Ctrl+r": "reload", F11: "fullscreen", "Ctrl+w": "close", "Ctrl+q": "close" }[key];
        if (!command) return;
        e.preventDefault();
        e.stopImmediatePropagation();
        if (!e.repeat) tell(command);
    }, true);

    const STYLE = `
        :host { position: fixed; inset: 0; z-index: 2147483647; display: grid; place-content: center; background: rgba(0, 0, 0, 0.7); }
        div { width: 360px; box-sizing: border-box; padding: 20px; background: #0a0a0a; border: 1px solid #3a3a3a; border-radius: 12px;
            color: #a3a3a3; font: 13px "Inter", "Segoe UI", sans-serif; }
        strong { display: block; margin-bottom: 6px; color: #fff; font-size: 17px; }
        p { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin: 20px 0 0; }
        button { min-height: 38px; border: 1px solid #3a3a3a; border-radius: 6px; background: none; color: #fff; font: inherit; font-weight: 600; transition: background 160ms; }
        button:hover { background: #1a1a1a; border-color: #a3a3a3; }
        button:focus-visible { outline: 1.5px solid #fff; outline-offset: 2px; }
        .solid, .solid:hover { background: #fff; border-color: #fff; color: #000; }`;

    window.satchelAskToClose = () => {
        if (question) return;
        before = document.activeElement;
        question = document.createElement("satchel-question");
        const inside = question.attachShadow({ mode: "closed" });
        inside.innerHTML = `<style>${STYLE}</style><div role="alertdialog" aria-label="Satchel is still saving"><strong>Satchel is still saving</strong>
            Closing now stops it. Files already saved stay.<p><button type="button">Close anyway</button><button type="button" class="solid">Keep saving</button></p></div>`;
        const [close, keep] = inside.querySelectorAll("button");
        close.addEventListener("click", () => tell("close-anyway"));
        keep.addEventListener("click", () => window.satchelKeepSaving());
        inside.addEventListener("keydown", (e) => {
            e.stopPropagation();
            if (e.key === "Tab") {                      // stays within the question
                e.preventDefault();
                (inside.activeElement === keep ? close : keep).focus();
            }
        });
        (document.fullscreenElement || document.body).append(question);
        keep.focus();
    };
    window.satchelKeepSaving = () => {
        question?.remove();
        question = null;
        before?.focus?.();
    };
})();
