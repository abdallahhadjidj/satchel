/* Finds out which device this is, and shows its download, picture and help first. Without it the page shows everything. */
{
    const root = document.documentElement, get = (id) => document.getElementById(id);
    const agent = navigator.userAgent, touch = navigator.maxTouchPoints > 1;
    const mac = /Macintosh/.test(agent);

    // A tablet that asks for desktop pages says "Linux", and an iPad says "Macintosh": being touched gives them away.
    const android = /Android/.test(agent) || navigator.userAgentData?.platform === "Android"
        || (/Linux/.test(agent) && touch && matchMedia("(pointer: coarse) and (hover: none)").matches);
    const linux = !android && /Linux|X11/.test(agent) && !/CrOS/.test(agent);
    const windows = /Windows NT/.test(agent);
    const other = android || linux || windows ? null
        : /iPhone|iPod/.test(agent) ? "iPhone" : /iPad/.test(agent) || (mac && touch) ? "iPad"
            : /CrOS/.test(agent) ? "ChromeOS" : mac ? "Mac" : "this device";

    // Some browsers name the distro. Then its package is the main one.
    const distro = linux && (/Fedora/i.test(agent) ? "fedora" : /Ubuntu|Debian|Mint/i.test(agent) ? "debian" : null);
    if (distro) document.querySelector(`[data-distro=${distro}]`).classList.add("yours");
    if (other) {
        get("elsewhere").textContent = `Satchel isn't available for ${other}. You can use it on an Android phone, or on a Windows or Linux computer.`;
        get("elsewhere").hidden = false;
    }

    let system, view = "profile";
    const mark = (group, name, value) => {
        for (const button of get(group).children) button.setAttribute("aria-pressed", button.dataset[name] === value);
    };
    const names = { profile: "A TikTok profile", post: "An open video", library: "The library" };
    const sizes = { linux: [1280, 2560], windows: [1280, 2560], android: [540, 1080] };

    async function show() {
        const image = document.querySelector(`.frames [data-for=${system}]`);
        mark("views", "view", view);
        const [small, large] = sizes[system], file = (width) => `images/${system}-${view}-${width}.webp`;
        if (image.getAttribute("src") === file(small)) return image.classList.remove("changing");
        const next = new Image(), wanted = view;
        next.sizes = image.sizes;
        next.srcset = `${file(small)} ${small}w, ${file(large)} ${large}w`;
        image.classList.add("changing");
        await Promise.all([next.decode().catch(() => {}), new Promise((done) => setTimeout(done, 200))]);
        if (view !== wanted) return;            // another one was chosen meanwhile
        image.srcset = next.srcset;
        image.src = file(small);
        image.alt = `${names[view]} in Satchel on ${{ android: "Android", windows: "Windows", linux: "Linux" }[system]}`;
        image.classList.remove("changing");
    }

    function choose(name) {
        system = name;
        root.classList.remove("android", "windows", "linux");
        root.classList.add("ready", name);
        mark("systems", "system", name);
        show();
    }

    // A link to the help for one system, such as the one in the README
    function follow() {
        const target = location.hash.length > 1 && get(location.hash.slice(1));
        const wanted = target && target.closest("[data-for]")?.dataset.for;
        if (wanted && wanted !== system) choose(wanted);
        if (target?.matches?.("details")) target.open = true;
        if (target) target.scrollIntoView();
    }

    root.classList.toggle("on-android", android);
    get("systems").hidden = get("views").hidden = false;
    choose(linux ? "linux" : windows ? "windows" : "android");
    if (location.hash) follow();
    addEventListener("hashchange", follow);

    get("systems").addEventListener("click", ({ target }) => target.dataset.system && choose(target.dataset.system));
    get("views").addEventListener("click", ({ target }) => { if (target.dataset.view) { view = target.dataset.view; show(); } });
    get("apk").addEventListener("click", () => { get("apk-next").hidden = false; });
    get("setup").addEventListener("click", () => { get("setup-next").hidden = false; });
    get("distros").addEventListener("click", ({ target }) => { if (target.closest("a")) get("linux-next").hidden = false; });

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
