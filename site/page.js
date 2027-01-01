/* Puts the visitor's own system first and copies the command. The page works without it. */
{
    const agent = navigator.userAgent, get = (id) => document.getElementById(id);
    const android = /Android/.test(agent), linux = !android && /Linux|X11/.test(agent) && !/CrOS/.test(agent);
    if (android) document.body.classList.add("on-phone");
    if (linux) {
        get("get-android").classList.add("second");
        get("get-linux").classList.remove("second");
        get("get-android").before(get("get-linux"));
    } else if (!android) {
        get("facts").textContent += " Satchel is made for Android and Linux.";
    }

    const copy = get("copy");
    if (navigator.clipboard) {
        copy.hidden = false;
        copy.addEventListener("click", async () => {
            try {
                await navigator.clipboard.writeText(get("flatpak").textContent);
                copy.textContent = "Copied";
            } catch {
                getSelection().selectAllChildren(get("flatpak"));
                copy.textContent = "Selected";
            }
            setTimeout(() => { copy.textContent = "Copy"; }, 2000);
        });
    }
}
