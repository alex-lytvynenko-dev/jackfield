// Moves the map. One finger or the mouse on an empty place moves it, two fingers zoom, and a box that is held can be dragged.
// On a trackpad two fingers move it and a pinch zooms; on a mouse the wheel does, with Ctrl or ⌘ for zooming.
const READABLE = 0.8, LARGEST = 3, SLOP = 8, HOLD = 450;
const ABOVE = 12, BELOW = 68;       // free pixels over and under the map; the buttons lie below
const between = (low, x, high) => Math.min(Math.max(x, low), high);

// What part of the map is seen. "at" is kept by the caller, so that the place survives a new drawing: x and y are the middle,
// in the units of the map, and scale is pixels for each unit. Without a scale it starts at a readable size around "start".
export function movable(svg, { width, height }, at, start, { begin, end, hold }) {
  const size = () => { const r = svg.getBoundingClientRect(); return [r.width - 2, r.height - 2]; };       // without the border
  const fit = () => { const [w, h] = size(); return Math.min(w / width, Math.max(h - ABOVE - BELOW, 1) / height, 1); };
  const middle = (x, part, all, before = 0, after = 0) => (part >= before + all + after ? (all + after - before) / 2 : between(part / 2 - before, x, all + after - part / 2));
  const show = () => {
    const [w, h] = size();
    if (w < 1 || h < 1) return;
    if (!at.scale) Object.assign(at, { scale: Math.max(matchMedia("(pointer: fine)").matches ? 1 : READABLE, fit()), x: start.x, y: start.y });
    at.scale = between(Math.min(fit(), READABLE), at.scale, LARGEST);
    const vw = w / at.scale, vh = h / at.scale;
    at.x = middle(at.x, vw, width); at.y = middle(at.y, vh, height, ABOVE / at.scale, BELOW / at.scale);
    svg.classList.toggle("far", at.scale < 0.6);
    svg.setAttribute("viewBox", `${at.x - vw / 2} ${at.y - vh / 2} ${vw} ${vh}`);
  };
  new ResizeObserver(show).observe(svg);       // the first time, and when the phone is turned

  const fingers = new Map();
  let was = null, timer = null, busy = false, still = true;
  const centre = () => { const all = [...fingers.values()]; return { x: all.reduce((s, f) => s + f.x, 0) / all.length, y: all.reduce((s, f) => s + f.y, 0) / all.length }; };
  const apart = () => { const [a, b] = fingers.values(); return b ? Math.hypot(a.x - b.x, a.y - b.y) : 0; };
  const mark = () => { was = { ...centre(), apart: apart(), at: { ...at } }; };
  const stop = () => { clearTimeout(timer); fingers.clear(); removeEventListener("pointermove", move); removeEventListener("pointerup", up); removeEventListener("pointercancel", up); if (busy) { busy = false; end(); } };
  function move(e) {
    if (!fingers.has(e.pointerId)) return;
    fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const now = centre();
    if (!busy) {
      if (fingers.size < 2 && Math.hypot(now.x - was.x, now.y - was.y) < SLOP) return;
      clearTimeout(timer); busy = true; still = false; begin();
    }
    const r = svg.getBoundingClientRect(), mx = r.left + r.width / 2, my = r.top + r.height / 2;
    // The point of the map that was between the fingers stays between them.
    const px = was.at.x + (was.x - mx) / was.at.scale, py = was.at.y + (was.y - my) / was.at.scale;
    at.scale = between(Math.min(fit(), READABLE), was.apart ? was.at.scale * apart() / was.apart : was.at.scale, LARGEST);
    at.x = px - (now.x - mx) / at.scale; at.y = py - (now.y - my) / at.scale;
    show();
  }
  function up(e) {
    if (!fingers.delete(e.pointerId)) return;
    clearTimeout(timer);
    fingers.size ? mark() : stop();
  }
  svg.addEventListener("pointerdown", (e) => {
    if (e.pointerType !== "touch" && e.target.closest(".n")) return;       // a mouse drags a box at once, see drag() in app.js
    if (e.button || fingers.size > 1) return;
    if (!fingers.size) { still = true; addEventListener("pointermove", move); addEventListener("pointerup", up); addEventListener("pointercancel", up); }
    clearTimeout(timer); fingers.set(e.pointerId, { x: e.clientX, y: e.clientY }); mark();
    if (fingers.size === 1 && e.pointerType === "touch") timer = setTimeout(() => { still = false; stop(); hold(e); }, HOLD);
  });
  svg.addEventListener("click", (e) => { if (!still) { e.stopPropagation(); still = true; } }, true);       // the end of a movement is not a tap
  svg.addEventListener("contextmenu", (e) => e.preventDefault());

  // Zooms so that the point under the mouse stays there.
  const around = (x, y, scale) => {
    const r = svg.getBoundingClientRect(), dx = x - r.left - r.width / 2, dy = y - r.top - r.height / 2, old = at.scale;
    at.scale = between(Math.min(fit(), READABLE), scale, LARGEST);
    at.x += dx / old - dx / at.scale; at.y += dy / old - dy / at.scale; show();
  };
  svg.addEventListener("wheel", (e) => {
    const unit = e.deltaMode ? 16 : 1, before = `${at.x} ${at.y}`;
    if (e.ctrlKey || e.metaKey) { e.preventDefault(); return around(e.clientX, e.clientY, at.scale * Math.exp(-between(-50, e.deltaY * unit, 50) / 100)); }
    at.x += e.deltaX * unit / at.scale; at.y += e.deltaY * unit / at.scale; show();
    if (`${at.x} ${at.y}` !== before) e.preventDefault();       // at the edge of the map the page scrolls on
  }, { passive: false });
  // Safari on a Mac tells of a pinch in its own way. On an iPhone the fingers are counted above already.
  let pinched = 1;
  svg.addEventListener("gesturestart", (e) => { e.preventDefault(); pinched = at.scale; });
  svg.addEventListener("gesturechange", (e) => { e.preventDefault(); if (!fingers.size) around(e.clientX, e.clientY, pinched * e.scale); });
  // With the Tab key a box outside the picture comes into it.
  svg.addEventListener("focusin", (e) => {
    if (fingers.size || !e.target.matches(":focus-visible")) return;
    const r = svg.getBoundingClientRect(), b = e.target.getBoundingClientRect();
    if (b.left >= r.left && b.right <= r.right && b.top >= r.top && b.bottom <= r.bottom) return;
    at.x += (b.left + b.width / 2 - r.left - r.width / 2) / at.scale; at.y += (b.top + b.height / 2 - r.top - r.height / 2) / at.scale; show();
  });

  return {
    zoom(by) { at.scale *= by; show(); },
    // Brings one box into the middle.
    to(box) {
      const r = svg.getBoundingClientRect(), b = box.getBoundingClientRect();
      at.x += (b.left + b.width / 2 - r.left - r.width / 2) / at.scale; at.y += (b.top + b.height / 2 - r.top - r.height / 2) / at.scale; at.scale = Math.max(at.scale, 1); show();
    },
    all() { at.scale = fit(); show(); },
    // While a box is dragged to the edge, the map comes after it.
    follow(x, y) {
      const r = svg.getBoundingClientRect(), pull = (p, low, high) => (p < low + 36 ? -6 : p > high - 36 ? 6 : 0);
      at.x += pull(x, r.left, r.right) / at.scale; at.y += pull(y, r.top, r.bottom) / at.scale; show();
    },
  };
}
