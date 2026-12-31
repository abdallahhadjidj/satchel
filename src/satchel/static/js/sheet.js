/*
 * Panels that open over the page: from the bottom on a phone, as dialogs in the desktop app.
 */
(() => {
    "use strict";

    const backdrop = document.getElementById("sheet-backdrop");
    let open = null;
    let opener = null;

    function hide() {
        if (!open) return;
        open.classList.remove("sheet-open");
        open = null;
        backdrop.hidden = true;
        document.body.style.overflow = "";
        opener?.focus({ preventScroll: true });
    }

    function show(panel, button) {
        if (open) return;
        open = panel;
        opener = button;
        panel.classList.add("sheet-open");
        panel.scrollTop = 0;
        backdrop.hidden = false;
        document.body.style.overflow = "hidden";
        satchelNav.openLayer(hide);
    }

    document.querySelectorAll("[data-sheet]").forEach((button) => {
        button.addEventListener("click", () => show(document.getElementById(button.dataset.sheet), button));
    });
    document.querySelectorAll("[data-sheet-close]").forEach((button) => {
        button.addEventListener("click", () => { if (open) satchelNav.closeLayer(); });
    });
    backdrop.addEventListener("click", satchelNav.closeLayer);

    window.satchelSheet = { isOpen: () => !!open, show };
})();
