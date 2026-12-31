/* Profile picture popup: the largest version the platform offers, with a download button. */
(() => {
    "use strict";

    let root = null, ui = {}, opener = null, prevOverflow = "", current = null;

    function build() {
        root = document.createElement("div");
        root.className = "pv-overlay";
        root.hidden = true;
        root.innerHTML = `
            <div class="pv-panel av-panel" role="dialog" aria-modal="true" aria-label="Profile picture">
                <div class="pv-head">
                    <span class="av-title"></span>
                    <button class="pv-close" type="button" aria-label="Close">✕</button>
                </div>
                <div class="av-stage"></div>
                <div class="av-foot">
                    <div class="pv-meta" role="status"></div>
                    <button class="pv-download av-save" type="button">↓ Download picture</button>
                    <a class="pv-download pv-open" target="_blank" rel="noopener">Open in new tab</a>
                </div>
            </div>`;
        document.body.append(root);
        const q = (s) => root.querySelector(s);
        ui = { title: q(".av-title"), stage: q(".av-stage"), meta: q(".pv-meta"), save: q(".av-save"), open: q(".pv-open"), close: q(".pv-close") };
        root.addEventListener("click", (e) => { if (e.target === root) satchelNav.closeLayer(); });
        ui.close.addEventListener("click", satchelNav.closeLayer);
        ui.save.addEventListener("click", async () => {
            ui.save.disabled = true;
            try {
                await satchel.saveFile(current.src, `${current.user}_avatar.jpg`);
                window.satchelToast?.(satchel.savedText, "ok");
            } catch (error) {
                window.satchelToast?.(error.message, "err");
            } finally {
                ui.save.disabled = false;
            }
        });
    }

    function onKey(e) {
        if (e.key === "Escape") satchelNav.closeLayer();
        if (e.key !== "Tab") return;
        const stops = [ui.close, ui.save, ui.open].filter((node) => !node.disabled);
        const edge = e.shiftKey ? stops[0] : stops[stops.length - 1];
        if (document.activeElement === edge || !root.contains(document.activeElement)) {
            e.preventDefault();
            (e.shiftKey ? stops[stops.length - 1] : stops[0]).focus();
        }
    }

    function close() {
        if (!root || root.hidden) return;
        root.hidden = true;
        ui.stage.replaceChildren();
        document.body.style.overflow = prevOverflow;
        document.removeEventListener("keydown", onKey);
        opener?.focus();
    }

    window.openAvatar = function (src, user) {
        if (!src) return;
        if (!root) build();
        current = { src, user };
        opener = document.activeElement;
        ui.title.textContent = `@${user}`;
        ui.meta.textContent = "Loading…";
        ui.save.disabled = true;
        ui.open.href = src;

        const img = new Image();
        img.alt = `Profile picture of @${user}`;
        img.addEventListener("load", () => {
            if (!img.isConnected) return;
            ui.meta.textContent = `${img.naturalWidth}×${img.naturalHeight}`;
            ui.save.disabled = false;
        });
        const frame = document.createElement("div");
        frame.className = "pv-photo";
        frame.append(img);
        ui.stage.replaceChildren(frame);
        window.satchelZoom(frame, img);
        satchel.load(img, src, { onfail: () => {
            if (!img.isConnected) return;
            img.remove();
            ui.meta.textContent = "This picture couldn't be loaded. Look the profile up again.";
        } });

        prevOverflow = document.body.style.overflow;
        document.body.style.overflow = "hidden";
        document.addEventListener("keydown", onKey);
        root.hidden = false;
        satchelNav.openLayer(close);
        ui.close.focus();
    };
})();
