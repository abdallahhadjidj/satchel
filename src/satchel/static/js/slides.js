/*
 * Moving through a post: slides that follow the finger, trackpad or mouse, and photos that zoom.
 */
(() => {
    "use strict";

    const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
    const GLIDE = 380;              // ms from one slide to the next
    const between = (value, low, high) => Math.max(low, Math.min(high, value));

    // Lets the photo `img` zoom inside `box`. `onzoom` hears when it starts and stops being zoomed.
    window.satchelZoom = (box, img, onzoom = () => {}) => {
        const now = { s: 1, x: 0, y: 0 }, goal = { s: 1, x: 0, y: 0 };
        let frame = 0, last = 0, zoomed = false;

        // How far the photo may move: until its edge reaches the edge of the box.
        function limit(to) {
            const { clientWidth: w, clientHeight: h } = box, fit = Math.min(w / (img.naturalWidth || w), h / (img.naturalHeight || h));
            const x = Math.max(0, ((img.naturalWidth || w) * fit * to.s - w) / 2), y = Math.max(0, ((img.naturalHeight || h) * fit * to.s - h) / 2);
            to.x = between(to.x, -x, x);
            to.y = between(to.y, -y, y);
        }
        const most = () => Math.max(4, (img.naturalWidth / Math.max(1, box.clientWidth)) * 3);

        function draw() {
            img.style.transform = now.s === 1 && !now.x && !now.y ? "" : `translate(${now.x}px, ${now.y}px) scale(${now.s})`;
            const is = goal.s > 1.01;
            if (is === zoomed) return;
            zoomed = is;
            box.classList.toggle("zoomed", is);
            onzoom(is);
        }
        // Glide towards the goal, equally fast on every screen.
        function glide(time) {
            const step = calm.matches ? 1 : 1 - Math.exp(-(Math.min(50, time - last) || 16) / 55);
            last = time;
            let far = 0;
            for (const key of ["s", "x", "y"]) {
                now[key] += (goal[key] - now[key]) * step;
                far = Math.max(far, Math.abs(goal[key] - now[key]) * (key === "s" ? 300 : 1));
            }
            if (far < 0.3) Object.assign(now, goal);
            draw();
            frame = far < 0.3 ? 0 : requestAnimationFrame(glide);
            if (!frame) img.style.willChange = "";              // drawn again at full sharpness
        }
        function go(jump = false) {
            if (jump) Object.assign(now, goal);
            draw();
            if (frame || jump) return;
            img.style.willChange = "transform";
            last = performance.now();
            frame = requestAnimationFrame(glide);
        }

        // Change the size while the point under the cursor stays where it is.
        function zoomTo(size, clientX, clientY, { loose = false, jump = false } = {}) {
            const { left, top, width, height } = box.getBoundingClientRect();
            const x = (clientX ?? left + width / 2) - left - width / 2, y = (clientY ?? top + height / 2) - top - height / 2;
            const next = between(size, loose ? 0.7 : 1, most() * (loose ? 1.25 : 1)), ratio = next / goal.s;
            Object.assign(goal, { s: next, x: x - (x - goal.x) * ratio, y: y - (y - goal.y) * ratio });
            if (!loose) limit(goal);
            go(jump);
        }
        const reset = () => { Object.assign(goal, { s: 1, x: 0, y: 0 }); go(); };
        const toggle = (x, y) => (goal.s > 1.01 ? reset() : zoomTo(2.5, x, y));

        box.addEventListener("wheel", (e) => {
            if (Math.abs(e.deltaX) > Math.abs(e.deltaY) && goal.s <= 1.01) return;      // sideways: to the next slide
            e.preventDefault();
            e.stopPropagation();
            const lines = e.deltaMode === 1 ? 33 : 1;
            zoomTo(goal.s * Math.exp(-between(e.deltaY * lines, -160, 160) * (e.ctrlKey ? 0.008 : 0.0022)), e.clientX, e.clientY);
        }, { passive: false });

        // Mouse: drag a zoomed photo, press twice to zoom.
        let drag = null;
        box.addEventListener("pointerdown", (e) => {
            if (e.pointerType !== "mouse" || e.button || goal.s <= 1.01) return;
            e.preventDefault();
            e.stopPropagation();
            drag = [e.clientX - goal.x, e.clientY - goal.y];
            box.setPointerCapture(e.pointerId);
            box.classList.add("grabbing");
        });
        box.addEventListener("pointermove", (e) => {
            if (!drag) return;
            Object.assign(goal, { x: e.clientX - drag[0], y: e.clientY - drag[1] });
            limit(goal);
            go();
        });
        const drop = () => { drag = null; box.classList.remove("grabbing"); };
        box.addEventListener("pointerup", drop);
        box.addEventListener("pointercancel", drop);
        box.addEventListener("dblclick", (e) => { if (!touched) toggle(e.clientX, e.clientY); });

        // Fingers: two to zoom, one to move a zoomed photo, a double tap to zoom in and out.
        let pinch = null, finger = null, tap = null, touched = false;
        const spread = ([a, b]) => ({ d: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY), x: (a.clientX + b.clientX) / 2, y: (a.clientY + b.clientY) / 2 });
        box.addEventListener("touchstart", (e) => {
            touched = true;
            const [one] = e.touches;
            if (e.touches.length === 2) {
                e.preventDefault();
                pinch = { ...spread(e.touches), s: goal.s };
                finger = tap = null;
            } else if (e.touches.length === 1) {
                finger = { x: one.clientX, y: one.clientY, moved: false, time: e.timeStamp };
                if (goal.s > 1.01) e.preventDefault();
            }
        }, { passive: false });
        box.addEventListener("touchmove", (e) => {
            if (pinch && e.touches.length === 2) {
                if (e.cancelable) e.preventDefault();
                const at = spread(e.touches);
                goal.x += at.x - pinch.x;
                goal.y += at.y - pinch.y;
                [pinch.x, pinch.y] = [at.x, at.y];
                zoomTo(pinch.s * (at.d / pinch.d), at.x, at.y, { loose: true, jump: true });
            } else if (finger && e.touches.length === 1) {
                const [one] = e.touches, dx = one.clientX - finger.x, dy = one.clientY - finger.y;
                if (Math.hypot(dx, dy) > 8) finger.moved = true;
                if (goal.s <= 1.01) return;
                if (e.cancelable) e.preventDefault();
                Object.assign(finger, { x: one.clientX, y: one.clientY });
                Object.assign(goal, { x: goal.x + dx, y: goal.y + dy });
                limit(goal);
                go(true);
            }
        }, { passive: false });
        box.addEventListener("touchend", (e) => {
            if (pinch && e.touches.length < 2) {
                pinch = finger = null;
                if (goal.s < 1.05) reset();
                else { goal.s = Math.min(goal.s, most()); limit(goal); go(); }
                return;
            }
            if (!finger || finger.moved || e.timeStamp - finger.time > 300) { tap = null; return; }
            if (tap && e.timeStamp - tap.time < 320 && Math.hypot(finger.x - tap.x, finger.y - tap.y) < 30) {
                if (e.cancelable) e.preventDefault();
                toggle(finger.x, finger.y);
                tap = null;
            } else tap = { x: finger.x, y: finger.y, time: e.timeStamp };
        });

        return { reset, by: (factor) => zoomTo(goal.s * factor), isZoomed: () => goal.s > 1.01 };
    };

    // A row of slides in `stage`. `onslide(index)` hears where the person moved to.
    window.satchelSlides = (stage, onslide) => {
        const track = document.createElement("div"), dots = document.createElement("div");
        track.className = "pv-track";
        dots.className = "pv-dots";
        dots.setAttribute("aria-hidden", "true");
        stage.append(track, dots);
        let at = 0, goal = 0, width = 0;

        // A glide of its own: the browser's is very short on some systems, and different on each.
        let gliding = 0;
        function stop() {
            cancelAnimationFrame(gliding);
            gliding = 0;
            track.classList.remove("gliding");
        }
        function place(index, smooth) {
            stop();
            const to = index * track.clientWidth, from = track.scrollLeft;
            if (!smooth || calm.matches || Math.abs(to - from) < 2) {
                track.scrollLeft = to;
                return;
            }
            track.classList.add("gliding");             // snapping would fight it
            let start = 0;
            const step = (time) => {
                start ||= time;
                const part = Math.min(1, (time - start) / GLIDE);
                track.scrollLeft = from + (to - from) * (1 - (1 - part) ** 3);
                if (part < 1) gliding = requestAnimationFrame(step);
                else stop();
            };
            gliding = requestAnimationFrame(step);
        }
        for (const name of ["touchstart", "wheel"]) track.addEventListener(name, stop, { passive: true });
        function mark() {
            for (const [i, dot] of [...dots.children].entries()) dot.classList.toggle("on", i === at);
        }

        function setCount(count) {
            while (track.children.length > count) track.lastChild.remove();
            while (track.children.length < count) {
                const slide = document.createElement("div");
                slide.className = "pv-slide";
                track.append(slide);
            }
            dots.hidden = count < 2 || count > 20;
            if (dots.children.length !== count) dots.replaceChildren(...Array.from({ length: count }, () => document.createElement("i")));
            mark();
        }
        function go(index, smooth = true) {
            goal = between(index, 0, track.children.length - 1);
            if (!smooth) at = goal;
            place(goal, smooth);
            mark();
        }

        track.addEventListener("scroll", () => {
            if (!track.clientWidth || track.clientWidth !== width) return;      // being resized
            const index = between(Math.round(track.scrollLeft / width), 0, track.children.length - 1);
            if (index === at) return;
            at = index;
            mark();
            onslide(at);
        }, { passive: true });
        track.addEventListener("scrollend", () => { if (!gliding) goal = at; });
        // A new size keeps the slide.
        new ResizeObserver(() => {
            width = track.clientWidth;
            if (width) place(at, false);
        }).observe(track);

        // The mouse can pull the slides, too.
        let pull = null;
        track.addEventListener("pointerdown", (e) => {
            if (e.pointerType !== "mouse" || e.button || track.children.length < 2 || e.target.closest(".vp-bar, button, a")) return;
            pull = { x: e.clientX, left: track.scrollLeft, moved: false, id: e.pointerId, speed: 0, last: e.clientX, time: e.timeStamp };
        });
        track.addEventListener("pointermove", (e) => {
            if (!pull) return;
            const dx = e.clientX - pull.x;
            if (!pull.moved && Math.abs(dx) < 6) return;
            if (!pull.moved) {
                stop();
                pull.left = track.scrollLeft;
                pull.moved = true;
                track.setPointerCapture(pull.id);
                track.classList.add("pulling");
            }
            pull.speed = (e.clientX - pull.last) / Math.max(1, e.timeStamp - pull.time);
            Object.assign(pull, { last: e.clientX, time: e.timeStamp });
            track.scrollLeft = pull.left - dx;
        });
        function let_go(e) {
            if (!pull) return;
            const { moved, speed, left } = pull;
            pull = null;
            if (!moved) return;
            const start = Math.round(left / width), flick = Math.abs(speed) > 0.4 && e.timeStamp ? -Math.sign(speed) : 0;
            go(flick ? start + flick : Math.round(track.scrollLeft / width));
            track.classList.remove("pulling");
            track.addEventListener("click", (click) => { click.stopPropagation(); click.preventDefault(); }, { capture: true, once: true });
            setTimeout(() => track.dispatchEvent(new Event("click")), 0);       // use the listener up if no click follows
        }
        track.addEventListener("pointerup", let_go);
        track.addEventListener("pointercancel", let_go);

        return { track, setCount, go, slide: (index) => track.children[index], next: (step) => go(goal + step) };
    };
})();
