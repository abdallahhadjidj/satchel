/* Accounts page of the Android app. */
(() => {
    "use strict";

    const status = document.getElementById("accounts-status");
    const buttons = [...document.querySelectorAll("[data-call]")];

    for (const button of buttons) {
        button.addEventListener("click", async () => {
            buttons.forEach((b) => { b.disabled = true; });
            status.textContent = ["checkUpdates", "updateDownloader"].includes(button.dataset.call) ? "Checking for an update…" : "";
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
