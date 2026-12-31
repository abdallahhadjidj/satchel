/*
 * Satchel's own video player, and the volume control it shares with the sound of photo posts.
 */
(() => {
    "use strict";

    const SPEEDS = [1, 1.25, 1.5, 2, 0.5];
    const IDLE = 2200;              // ms without a movement until the controls fade
    const icon = (path) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
    const ICONS = {
        play: icon("M8 5v14l11-7z"),
        pause: icon("M7 5h4v14H7zM13 5h4v14h-4z"),
        loud: icon("M4 9v6h4l5 5V4L8 9zM16 8.200v7.600a4.500 4.500 0 0 0 0-7.600z"),
        mute: icon("M4 9v6h4l5 5V4L8 9zM21 9.400 19.600 8 17.500 10.100 15.400 8 14 9.400l2.100 2.100L14 13.600 15.400 15l2.100-2.100 2.100 2.100 1.400-1.400-2.100-2.100z"),
        full: icon("M5 5h6v2H7v4H5zM13 5h6v6h-2V7h-4zM5 13h2v4h4v2H5zM17 13h2v6h-6v-2h4z"),
        small: icon("M9 5h2v6H5V9h4zM13 5h2v4h4v2h-6zM5 13h6v6H9v-4H5zM13 13h6v2h-4v4h-2z"),
    };
    ICONS.shot = icon("M9 4 7.200 6H4a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-3.200L15 4zM12 8.500a4.500 4.500 0 1 1 0 9 4.500 4.500 0 0 1 0-9zm0 2a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5z");
    const clock = (s) => (Number.isFinite(s) ? `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}` : "0:00");

    function button(name, label, run) {
        const node = document.createElement("button");
        node.type = "button";
        node.className = `vp-btn vp-${name}`;
        node.setAttribute("aria-label", label);
        node.title = label;
        node.addEventListener("click", (e) => { e.stopPropagation(); run(); });
        return node;
    }

    function slider(name, label, max, step) {
        const node = document.createElement("input");
        Object.assign(node, { type: "range", min: 0, max, step, value: 0, className: `vp-range vp-${name}` });
        node.setAttribute("aria-label", label);
        node.addEventListener("change", () => node.blur());      // the arrow keys belong to the posts again
        return node;
    }

    // ---- screenshots: the picture on screen in the video's own size, as a PNG, which loses nothing
    function picture(video) {
        const canvas = document.createElement("canvas");
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        canvas.getContext("2d").drawImage(video, 0, 0);
        return canvas;
    }
    const png = (canvas) => new Promise((resolve, reject) => {
        canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("Couldn't take a screenshot."))), "image/png");
    });

    // A page can't read the picture of a video that comes from another site, as Instagram's do.
    // So the same moment is opened once more, through Satchel's server.
    async function sameMoment(src, at) {
        const copy = document.createElement("video");
        const reached = (name) => new Promise((resolve, reject) => {
            copy.addEventListener(name, resolve, { once: true });
            copy.addEventListener("error", () => reject(new Error("Couldn't take a screenshot of this video.")), { once: true });
            setTimeout(() => reject(new Error("The screenshot took too long. Try again.")), 20000);
        });
        copy.muted = copy.playsInline = true;
        copy.preload = "auto";
        copy.className = "vp-copy";             // only a video that is in the page gets a picture
        document.body.append(copy);
        try {
            const ready = reached("loadeddata");
            copy.src = `${src}${src.includes("?") ? "&" : "?"}proxy=1`;
            await ready;
            const there = reached("seeked");
            copy.currentTime = Math.max(at, 0.001);
            await there;
            // The picture can be a little later than the event.
            for (let i = 0; i < 40; i++) {
                const canvas = picture(copy);
                if (canvas.getContext("2d").getImageData(canvas.width >> 1, canvas.height >> 1, 1, 1).data[3]) return await png(canvas);
                await new Promise((resolve) => setTimeout(resolve, 50));
            }
            throw new Error("Couldn't take a screenshot of this video.");
        } finally {
            copy.removeAttribute("src");
            copy.load();
            copy.remove();
        }
    }

    async function screenshot(video, name) {
        const at = video.currentTime, src = video.getAttribute("src"), canvas = picture(video);     // the moment of the click
        const blob = await png(canvas).catch((error) => {
            if (error.name === "SecurityError") return sameMoment(src, at);
            throw error;
        });
        const { path } = await satchel.json("/screenshot", { method: "POST", headers: { "Content-Type": "image/png" }, body: blob });
        const moment = `${Math.floor(at / 60)}m${String(Math.floor(at % 60)).padStart(2, "0")}s${String(Math.floor((at % 1) * 100)).padStart(2, "0")}`;
        await satchel.saveFile(path, `${name}_${moment}.png`);
        return `${canvas.width}×${canvas.height}`;
    }

    window.satchelScreenshot = screenshot;

    // A mute button; on a computer also a slider. On a phone the volume keys do that.
    window.satchelVolume = (media) => {
        const box = document.createElement("span");
        box.className = "vp-volume";
        const mute = button("mute", "Mute (M)", () => { media.muted = !media.muted; });
        const level = slider("level", "Volume", 1, 0.01);
        level.addEventListener("input", () => {
            media.volume = Number(level.value) ** 2;            // even steps for the ear
            media.muted = media.volume === 0;
        });
        const show = () => {
            const quiet = media.muted || media.volume === 0;
            mute.innerHTML = quiet ? ICONS.mute : ICONS.loud;
            level.value = quiet ? 0 : Math.sqrt(media.volume);
            level.style.setProperty("--at", `${level.value * 100}%`);
        };
        media.addEventListener("volumechange", show);
        show();
        box.append(mute, level);
        return box;
    };

    // Puts `video` into a player and returns the player. `name` is what its screenshots are called.
    window.satchelPlayer = (video, name = "video") => {
        const box = document.createElement("div");
        box.className = "vp waiting";
        box.tabIndex = -1;

        const play = button("play", "Play or pause (Space)", () => toggle());
        const time = document.createElement("span");
        time.className = "vp-time";
        const seek = slider("seek", "Position", 1000, "any");
        const tip = document.createElement("span");
        tip.className = "vp-tip";
        const speed = button("speed", "Speed", () => {
            const next = SPEEDS[(SPEEDS.indexOf(video.playbackRate) + 1) % SPEEDS.length];
            video.playbackRate = next;
            satchel.store.set("speed", next);
        });
        const full = button("full", "Full screen (F)", () => fullscreen());
        const shot = button("shot", "Save a screenshot (S)", () => shoot());
        shot.innerHTML = ICONS.shot;
        async function shoot() {
            if (shot.disabled || !video.videoWidth) return;
            shot.disabled = true;
            box.classList.remove("shot");
            void box.offsetWidth;                   // so the flash starts again
            box.classList.add("shot");
            wake();
            try {
                window.satchelToast?.(`Screenshot saved · ${await screenshot(video, name)}`, "ok");
            } catch (error) {
                window.satchelToast?.(error.message, "err");
            }
            shot.disabled = false;
        }
        const bar = document.createElement("div"), row = document.createElement("div"), spin = document.createElement("div"), mark = document.createElement("div");
        bar.className = "vp-bar";
        row.className = "vp-row";
        spin.className = "vp-spin";
        mark.className = "vp-mark";
        row.append(play, time, window.satchelVolume(video), speed, shot, full);
        bar.append(seek, tip, row);
        box.append(video, spin, mark, bar);
        video.controls = false;
        full.innerHTML = ICONS.full;

        // ---- playing
        function toggle() {
            if (video.paused) video.play().catch(() => {});
            else video.pause();
            wake();
        }
        function showPlaying() {
            const paused = video.paused && !video.ended;
            play.innerHTML = paused ? ICONS.play : ICONS.pause;
            box.classList.toggle("paused", paused);
            if (!video.paused) requestAnimationFrame(follow);
        }
        // Starts over by itself. Not with `loop`: in WebKitGTK that breaks jumping to the last seconds.
        video.addEventListener("ended", () => {
            if (dragging) return;
            video.currentTime = 0;
            video.play().catch(() => {});
        });
        video.addEventListener("play", showPlaying);
        video.addEventListener("pause", showPlaying);
        for (const name of ["waiting", "seeking", "loadstart"]) video.addEventListener(name, () => box.classList.add("waiting"));
        for (const name of ["playing", "seeked", "canplay", "error"]) video.addEventListener(name, () => box.classList.remove("waiting"));
        video.addEventListener("loadedmetadata", () => { video.playbackRate = satchel.store.get("speed", 1); });
        video.addEventListener("ratechange", showSpeed);
        function showSpeed() { speed.textContent = `${video.playbackRate}×`; }

        // ---- position: moves with every frame, not four times a second
        let dragging = false, wanted = null, resume = false;
        function showTime() {
            const { duration } = video, at = wanted ?? video.currentTime;
            if (!dragging) seek.value = duration ? (at / duration) * 1000 : 0;
            const ranges = video.buffered;
            let ready = 0;
            for (let i = 0; i < ranges.length; i++) if (ranges.start(i) <= at + 0.5) ready = Math.max(ready, ranges.end(i));
            seek.style.setProperty("--at", `${seek.value / 10}%`);
            seek.style.setProperty("--ready", `${duration ? (ready / duration) * 100 : 0}%`);
            const text = `${clock(at)} / ${clock(duration)}`;
            if (time.textContent !== text) time.textContent = text;
        }
        function follow() {
            if (!box.isConnected || video.paused) return;
            showTime();
            requestAnimationFrame(follow);
        }
        for (const name of ["timeupdate", "progress", "durationchange", "seeked"]) video.addEventListener(name, showTime);
        // One jump at a time: the next starts when the picture of the last one is there.
        function jump(to) {
            const limited = Math.max(0, Math.min(video.duration || 0, to));
            if (video.seeking) { wanted = limited; return; }
            video.currentTime = limited;
        }
        video.addEventListener("seeked", () => {
            const to = wanted;
            wanted = null;
            if (to !== null) jump(to);
        });
        seek.addEventListener("input", () => {
            if (!dragging) {
                dragging = true;
                resume = !video.paused;
                video.pause();
            }
            jump((seek.value / 1000) * video.duration);
            showTime();
            wake();
        });
        seek.addEventListener("change", () => {
            dragging = false;
            if (resume) video.play().catch(() => {});
        });
        seek.addEventListener("pointermove", (e) => {
            const { left, width } = seek.getBoundingClientRect(), part = Math.max(0, Math.min(1, (e.clientX - left) / width));
            tip.textContent = clock(part * video.duration);
            tip.style.left = `${part * 100}%`;
        });

        // ---- controls fade while nothing moves
        let idle = 0;
        function wake() {
            box.classList.remove("idle");
            clearTimeout(idle);
            idle = setTimeout(() => { if (!video.paused && !dragging) box.classList.add("idle"); }, IDLE);
        }
        box.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse") wake(); });
        box.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse" && !video.paused && !dragging) box.classList.add("idle"); });
        bar.addEventListener("pointerdown", wake);
        video.addEventListener("pause", wake);

        // ---- the picture: press to pause, hold for double speed
        let hold = 0, held = false, before = 1, from = [0, 0];
        function release() {
            clearTimeout(hold);
            if (!box.classList.contains("fast")) return;
            box.classList.remove("fast");
            video.playbackRate = before;
        }
        video.addEventListener("pointerdown", (e) => {
            held = false;
            from = [e.clientX, e.clientY];
            clearTimeout(hold);
            if (e.button || video.paused) return;
            hold = setTimeout(() => {
                held = true;
                before = video.playbackRate;
                box.classList.add("fast");
                video.playbackRate = 2;
            }, 450);
        });
        video.addEventListener("pointermove", (e) => { if (!held && Math.hypot(e.clientX - from[0], e.clientY - from[1]) > 8) clearTimeout(hold); });
        for (const name of ["pointerup", "pointercancel", "pointerleave"]) video.addEventListener(name, release);
        video.addEventListener("click", () => {
            if (!held) toggle();
            held = false;
        });
        video.addEventListener("dblclick", () => fullscreen());

        // ---- full screen, with these controls instead of the system's
        function fullscreen() {
            if (document.fullscreenElement) document.exitFullscreen();
            else box.requestFullscreen?.().catch(() => {});
        }
        box.addEventListener("fullscreenchange", () => {
            full.innerHTML = document.fullscreenElement ? ICONS.small : ICONS.full;
            wake();
        });

        box.player = { toggle, fullscreen, shoot, skip: (seconds) => { jump((wanted ?? video.currentTime) + seconds); showTime(); wake(); } };
        showPlaying();
        showSpeed();
        showTime();
        wake();
        return box;
    };
})();
