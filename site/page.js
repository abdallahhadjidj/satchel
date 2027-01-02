/* The bag for this device is the white one in the middle, and the sign says what to do with the file. Without this the page
   shows three equal bags. */
{
    const get = (id) => document.getElementById(id);
    const agent = navigator.userAgent, touch = navigator.maxTouchPoints > 1, mac = /Macintosh/.test(agent);

    // The help used to be on this page
    const help = location.hash.match(/^#(android|windows|linux)-help$/);
    if (help) location.replace(`https://github.com/satchelapp/satchel/blob/main/docs/installing.md#${help[1]}`);

    // A tablet that asks for desktop pages says "Linux", and an iPad says "Macintosh": being touched gives them away.
    const android = /Android/.test(agent) || navigator.userAgentData?.platform === "Android"
        || (/Linux/.test(agent) && touch && matchMedia("(pointer: coarse) and (hover: none)").matches);
    const linux = !android && /Linux|X11/.test(agent) && !/CrOS/.test(agent), windows = /Windows NT/.test(agent);
    const mine = android ? "android" : windows ? "windows" : linux ? "linux" : null;
    const bags = [...document.querySelectorAll(".bag")], sign = get("sign");
    const say = (title, text, help) => {
        get("says").textContent = title;
        get("more").replaceChildren(text);
        if (!help) return;
        const link = Object.assign(document.createElement("a"), { href: `https://github.com/satchelapp/satchel/blob/main/docs/installing.md#${help}`, textContent: "Still stuck?" });
        get("more").append(" ", link);
        sign.classList.remove("news");
        void sign.offsetWidth;
        sign.classList.add("news");
    };
    if (mine) {
        document.body.classList.add("known");
        const own = bags.find((bag) => bag.dataset.system === mine), [left, right] = bags.filter((bag) => bag !== own);
        own.classList.add("yours");
        left.after(own);
        own.after(right);
    } else {
        const name = /iPhone|iPod/.test(agent) ? "iPhone" : /iPad/.test(agent) || (mac && touch) ? "iPad" : /CrOS/.test(agent) ? "ChromeOS" : mac ? "Mac" : "this device";
        say(`No bag for ${name}`, "Satchel runs on Android phones, and on Windows and Linux computers.");
    }

    const NEXT = {
        android: ["Now open the file", "Press Install. If Android asks, allow your browser to install apps."],
        windows: ["Now open the file", "If Windows warns you, choose More info, then Run anyway."],
        linux: ["Now open the file", "Then press Install."],
    };
    for (const bag of bags) {
        bag.querySelector(".files").addEventListener("click", ({ target }) => {
            if (!target.closest("a")) return;
            for (const one of bags) one.classList.toggle("picked", one === bag);
            say(...NEXT[bag.dataset.system], bag.dataset.system);
        });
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
