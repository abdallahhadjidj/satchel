/* The Accounts page. */
(() => {
    "use strict";

    const status = document.getElementById("accounts-status");
    const WAITING = { checkUpdates: "Checking for an update…", updateDownloader: "Checking for an update…", installUpdate: "Downloading the update…" };
    const buttons = [...document.querySelectorAll("[data-call]")];

    for (const button of buttons) {
        button.addEventListener("click", async () => {
            buttons.forEach((b) => { b.disabled = true; });
            status.textContent = WAITING[button.dataset.call] || "";
            try {
                const message = await window.satchelApp.call(button.dataset.call, button.dataset.arg || "");
                sessionStorage.setItem("accounts", message);
                location.reload();
            } catch (error) {
                status.textContent = error.message;
                buttons.forEach((b) => { b.disabled = false; });
            }
        });
    }
    status.textContent = sessionStorage.getItem("accounts") || "";
    sessionStorage.removeItem("accounts");
})();
