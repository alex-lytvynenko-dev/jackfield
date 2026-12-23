// Places the boxes of the map and finds a way for each cable between them. Knows nothing about devices or the page.
// box:   { id, w, h, parent, group, ports: { port: [{ x, y, side, inner, plain }] } }   sizes in steps of G
// cable: { id, a, pa, b, pb, up }     up is "a" or "b" when that end is on the side of the internet
const G = 8, GAP = 56, EDGE = 40, STACK = 5;
const STEP = { left: [-1, 0], right: [1, 0], top: [0, -1], bottom: [0, 1] }, DIRS = [[1, 0], [0, 1], [-1, 0], [0, -1]];

export function arrange(boxes, cables, least = 1120) {
  const place = placeBoxes(boxes, cables, least);
  return { ...place, wires: routeAll(boxes, cables, place) };
}

// ------------------------------------------------------------ boxes
function placeBoxes(boxes, cables, least) {
  const by = new Map(boxes.map((b) => [b.id, b])), links = new Map(boxes.map((b) => [b.id, []]));
  for (const c of cables) { links.get(c.a).push({ to: c.b, port: c.pa, lifts: c.up === "b" }); links.get(c.b).push({ to: c.a, port: c.pb, lifts: c.up === "a" }); }
  const depth = new Map(), kids = new Map(boxes.map((b) => [b.id, []])), roots = [], loose = [];
  const spread = (start) => {
    const todo = [start]; depth.set(start, 0); roots.push(start);
    for (const id of todo) for (const l of [...links.get(id)].sort((p, q) => portY(by.get(id), p.port) - portY(by.get(id), q.port)))
      if (!l.lifts && !depth.has(l.to)) { depth.set(l.to, depth.get(id) + 1); kids.get(id).push(l.to); todo.push(l.to); }
  };
  const linked = boxes.filter((b) => links.get(b.id).length || b.group);
  for (const b of linked) if (!by.has(b.parent) && !depth.has(b.id)) spread(b.id);
  for (const b of linked) if (!depth.has(b.id)) spread(b.id);
  for (const b of boxes) if (!depth.has(b.id)) loose.push(b);

  // A device reached only through several others that hang on one box stands beside that box, with the others between the two.
  const rings = new Map();
  for (const b of linked) {
    const over = [...new Set(links.get(b.id).map((l) => l.to))].filter((k) => depth.get(k) < depth.get(b.id)), top = [...kids].find(([, list]) => list.includes(over[0]))?.[0];
    if (over.length < 2 || over.length > STACK || top === undefined || rings.has(top)) continue;
    if (!over.every((k) => kids.get(top).includes(k) && kids.get(k).every((x) => x === b.id) && links.get(k).every((l) => l.to === top || l.to === b.id))) continue;
    for (const k of over) kids.set(k, []);
    kids.set(top, kids.get(top).filter((k) => !over.includes(k)));
    rings.set(top, { between: over, beside: b.id });
    const lift = (id) => { depth.set(id, depth.get(id) - 2); kids.get(id).forEach(lift); if (rings.has(id)) { rings.get(id).between.forEach(lift); lift(rings.get(id).beside); } };
    lift(b.id);
  }
  const between = new Set([...rings.values()].flatMap((r) => r.between));

  // Many devices without anything below them stand in columns instead of one endless row.
  const blocks = (id) => {
    const own = kids.get(id), ends = own.filter((k) => !kids.get(k).length);
    if (ends.length <= STACK) return own.map((k) => [k]);
    const per = Math.ceil(ends.length / STACK), rest = own.filter((k) => kids.get(k).length).map((k) => [k]);
    for (let n = 0; n < ends.length; n += per) rest.push(ends.slice(n, n + per));
    return rest;
  };
  const crowd = (d) => cables.filter((c) => Math.min(depth.get(c.a), depth.get(c.b)) <= d && Math.max(depth.get(c.a), depth.get(c.b)) >= d).length;
  const lay = () => {
    const at = new Map(), column = new Map(); let x = EDGE;
    const put = (group) => {
      const start = x, before = new Set(at.keys()), w = Math.max(...group.map((k) => by.get(k).w));
      const mids = group.length === 1 ? blocks(group[0]).map(put) : [], ring = group.length === 1 && rings.get(group[0]); let limit = Infinity;
      if (ring) {
        mids.push(put(ring.between));
        const known = new Set(at.keys()); put([ring.beside]);
        const shift = Math.max(0, start + w + GAP - at.get(ring.beside).x);
        for (const [id, p] of at) if (!known.has(id)) p.x += shift;
        x += shift; limit = at.get(ring.beside).x - GAP - w / 2;
      }
      const missing = Math.max(0, w + GAP - (x - start));
      let mid = mids.length ? (mids[0] + mids.at(-1)) / 2 : start + w / 2;
      if (missing) {
        const shift = grid(missing / 2);
        if (mids.length) { for (const [id, p] of at) if (!before.has(id)) p.x += shift; mid += shift; }
        x = start + w + GAP;
      }
      mid = Math.min(Math.max(mid, start + w / 2), x - GAP - w / 2, limit);
      let below = 0;
      for (const k of group) { at.set(k, { x: grid(mid - by.get(k).w / 2), below }); below += by.get(k).h + 32; }
      column.set(group[0], below - 32);
      return mid;
    };
    for (const r of roots) put([r]);
    const rows = [], y = [EDGE - 16];
    for (const [id, h] of column) rows[depth.get(id)] = Math.max(rows[depth.get(id)] || 0, h);
    rows.forEach((h, d) => (y[d + 1] = y[d] + h + Math.max(48, 32 + 8 * Math.min(crowd(d), 10))));
    for (const [id, p] of at) p.y = y[depth.get(id)] + p.below;
    // One that hangs on several boxes stands between them, if there is room.
    for (const b of boxes.filter((k) => at.has(k.id) && !kids.get(k.id).length && !between.has(k.id))) {
      const p = at.get(b.id), over = [...new Set(links.get(b.id).map((l) => l.to))].filter((k) => depth.get(k) < depth.get(b.id));
      if (over.length < 2) continue;
      const want = grid(over.reduce((s, k) => s + at.get(k).x + by.get(k).w / 2, 0) / over.length - b.w / 2);
      if (![...at].some(([k, q]) => k !== b.id && q.y < p.y + b.h && q.y + by.get(k).h > p.y && q.x < want + b.w + GAP && q.x + by.get(k).w + GAP > want)) p.x = want;
    }
    return { at, width: x, bottom: at.size ? Math.max(...[...at].map(([id, p]) => p.y + by.get(id).h)) : 0 };
  };
  const middle = (id, at) => { const p = at.get(id), b = by.get(id); return [p.x + b.w / 2, p.y + b.h / 2]; };
  const score = ({ at }) => {
    const lines = cables.map((c) => [...middle(c.a, at), ...middle(c.b, at), c]); let sum = 0;
    lines.forEach(([x1, y1, x2, y2, c], n) => {
      sum += Math.abs(x1 - x2) + Math.abs(y1 - y2) / 4;
      for (const [id, p] of at) if (id !== c.a && id !== c.b && hits(x1, y1, x2, y2, p, by.get(id))) sum += 500;
      for (let m = 0; m < n; m++) if (crosses(lines[n], lines[m])) sum += 300;
    });
    return sum;
  };
  let best = lay(), value = score(best); const until = Date.now() + 250;
  for (let better = true; better && Date.now() < until; ) {
    better = false;
    for (const list of [...kids.values(), ...[...rings.values()].map((r) => r.between)]) for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length && Date.now() < until; j++) {
      [list[i], list[j]] = [list[j], list[i]];
      const next = lay(), v = score(next);
      if (v < value - 1) { best = next; value = v; better = true; } else [list[i], list[j]] = [list[j], list[i]];
    }
  }
  const { at, bottom } = best, width = Math.max(best.width - GAP + EDGE, least), per = Math.max(1, Math.floor((width - EDGE) / (Math.max(192, ...loose.map((b) => b.w)) + GAP)));
  let y = at.size ? bottom + 72 : 48; const line = loose.length ? y - 16 : null;
  for (let n = 0; n < loose.length; n += per) {
    const row = loose.slice(n, n + per);
    row.forEach((b, k) => at.set(b.id, { x: EDGE + k * (b.w + GAP), y }));
    y += Math.max(...row.map((b) => b.h)) + 24;
  }
  return { at, width, height: Math.max(...[...at].map(([id, p]) => p.y + by.get(id).h), 80) + 32, line };
}
const grid = (v) => Math.round(v / G) * G;
const portY = (box, port) => box.ports[port]?.[0]?.y ?? 0;
const turn = (ax, ay, bx, by, cx, cy) => Math.sign((bx - ax) * (cy - ay) - (by - ay) * (cx - ax));
function crosses([a, b, c, d, p], [e, f, g, i, q]) {
  if (p.a === q.a || p.a === q.b || p.b === q.a || p.b === q.b) return false;
  return turn(a, b, c, d, e, f) * turn(a, b, c, d, g, i) < 0 && turn(e, f, g, i, a, b) * turn(e, f, g, i, c, d) < 0;
}
function hits(x1, y1, x2, y2, p, b) {
  for (let n = 1; n < 20; n++) { const x = x1 + ((x2 - x1) * n) / 20, y = y1 + ((y2 - y1) * n) / 20; if (x > p.x && x < p.x + b.w && y > p.y && y < p.y + b.h) return true; }
  return false;
}

// ------------------------------------------------------------ cables
// Each one takes the cheapest way over a grid: short, with few bends, never through a box or along another cable.
function routeAll(boxes, cables, { at, width, height }) {
  const cols = Math.ceil(width / G) + 1, rowsN = Math.ceil(height / G) + 1, shut = new Uint8Array(cols * rowsN), near = new Uint8Array(cols * rowsN);
  const used = new Map();     // cell: cables there, each with the directions it takes
  for (const b of boxes) {
    const p = at.get(b.id);
    for (let x = p.x / G - 1; x <= (p.x + b.w) / G + 1; x++) for (let y = p.y / G - 1; y <= (p.y + b.h) / G + 1; y++) {
      if (x < 0 || y < 0 || x >= cols || y >= rowsN) continue;
      const inside = x * G >= p.x && x * G <= p.x + b.w && y * G >= p.y && y * G <= p.y + b.h;
      if (inside) shut[y * cols + x] = 1; else near[y * cols + x] = 1;
    }
  }
  const by = new Map(boxes.map((b) => [b.id, b]));
  const ends = (box, port) => (by.get(box).ports[port] || []).map((s) => { const p = at.get(box), x = (p.x + s.x) / G, y = (p.y + s.y) / G, [dx, dy] = STEP[s.side];
    return { ...s, x, y, cell: (y + dy) * cols + x + dx, dir: DIRS.findIndex((d) => d[0] === dx && d[1] === dy) }; });
  const find = (c) => {
    const from = ends(c.a, c.pa), to = ends(c.b, c.pb), goal = new Map();
    const free = (e) => !(used.get(e.y * cols + e.x)?.length);
    for (const e of to.filter(free)) goal.set(e.cell * 4 + ((e.dir + 2) % 4), e);       // it arrives against the direction of that side
    if (!goal.size) return null;
    const x1 = Math.min(...to.map((e) => e.x)) - 1, x2 = Math.max(...to.map((e) => e.x)) + 1, y1 = Math.min(...to.map((e) => e.y)) - 1, y2 = Math.max(...to.map((e) => e.y)) + 1;
    const rest = (cell) => { const x = cell % cols, y = (cell - x) / cols; return Math.max(0, x1 - x, x - x2) + Math.max(0, y1 - y, y - y2); };
    const cost = new Map(), back = new Map(), heap = new Heap();
    const enter = (cell, dir) => {
      let sum = 1 + near[cell] * 0.6;
      for (const u of used.get(cell) || []) sum += u.dirs.length === 1 && u.dirs[0] % 2 !== dir % 2 ? 14 : 90;        // crossing, or running along it
      for (const s of dir % 2 ? [1, -1] : [cols, -cols]) for (const u of used.get(cell + s) || []) if (u.dirs.some((d) => d % 2 === dir % 2)) sum += 0.8;
      return sum;
    };
    for (const e of from.filter(free)) {
      const key = e.cell * 4 + e.dir, v = (e.price || 0) + enter(e.cell, e.dir);
      if (!shut[e.cell] && v < (cost.get(key) ?? Infinity)) { cost.set(key, v); back.set(key, e); heap.push(v + rest(e.cell), key); }
    }
    let done = null, bound = Infinity;
    while (heap.size) {
      const [f, key] = heap.pop();
      if (f >= bound) break;
      const v = cost.get(key), dir = key % 4, cell = (key - dir) / 4;
      if (f > v + rest(cell) + 1e-9) continue;
      const g = goal.get(key);
      if (g && v + (g.price || 0) < bound) { bound = v + (g.price || 0); done = key; }
      for (const t of [0, 1, 3]) {
        const d = (dir + t) % 4, [dx, dy] = DIRS[d], x = (cell % cols) + dx, y = Math.floor(cell / cols) + dy;
        if (x < 1 || y < 1 || x >= cols - 1 || y >= rowsN - 1) continue;
        const next = y * cols + x;
        if (shut[next]) continue;
        const bend = t ? 5 + (used.get(cell)?.length ? 90 : 0) : 0, nv = v + bend + enter(next, d), k = next * 4 + d;
        if (nv < (cost.get(k) ?? Infinity) - 1e-9) { cost.set(k, nv); back.set(k, key); heap.push(nv + rest(next), k); }
      }
    }
    if (done === null) return null;
    const last = goal.get(done), cells = []; let k = done, first;
    for (;;) { cells.unshift([(k - (k % 4)) / 4, k % 4]); const b = back.get(k); if (typeof b === "object") { first = b; break; } k = b; }
    return { c, cells, first, last };
  };
  const mark = (r, add) => {
    const put = (cell, dirs) => { const list = (used.get(cell) || []).filter((u) => u.id !== r.c.id); if (add) list.push({ id: r.c.id, dirs }); used.set(cell, list); };
    r.cells.forEach(([cell, d], n) => { const next = r.cells[n + 1]?.[1] ?? d; put(cell, d === next ? [d] : [d, next]); });
    for (const e of [r.first, r.last]) put(e.y * cols + e.x, [e.dir]);
  };
  const far = (c) => { const p = at.get(c.a), q = at.get(c.b); return Math.abs(p.x - q.x) + Math.abs(p.y - q.y); };
  const order = [...cables].sort((c, d) => far(c) - far(d)), routes = new Map();
  for (const c of order) { const r = find(c); if (r) { mark(r, true); routes.set(c.id, r); } }
  for (let round = 0; round < 2; round++) for (const c of order) {       // again, now that all the others are known
    const r = routes.get(c.id); if (r) mark(r, false);
    const again = find(c) || r; if (again) { mark(again, true); routes.set(c.id, again); }
  }
  return [...routes.values()].map(({ c, cells, first, last }) => {
    const points = [first, ...cells.map(([cell]) => ({ x: cell % cols, y: Math.floor(cell / cols) })), last].map((p) => [p.x * G, p.y * G]);
    const corners = points.filter((p, n) => { const a = points[n - 1], b = points[n + 1]; return !a || !b || !((a[0] === p[0] && p[0] === b[0]) || (a[1] === p[1] && p[1] === b[1])); });
    for (const [e, add] of [[first, "unshift"], [last, "push"]]) if (e.inner) corners[add]([e.x * G + e.inner[0], e.y * G + e.inner[1]]);
    const end = (e, port) => ({ x: e.x * G, y: e.y * G, side: e.side, plain: !!e.plain, port });
    return { id: c.id, points: corners, ends: [end(first, c.pa), end(last, c.pb)] };
  });
}

// A line with rounded corners.
export function path(points, r = 6) {
  let d = `M${points[0]}`;
  for (let n = 1; n < points.length - 1; n++) {
    const [p, q, s] = [points[n - 1], points[n], points[n + 1]], cut = (a) => { const l = Math.hypot(a[0] - q[0], a[1] - q[1]) || 1, k = Math.min(r, l / 2) / l; return [q[0] + (a[0] - q[0]) * k, q[1] + (a[1] - q[1]) * k]; };
    d += `L${cut(p)}Q${q} ${cut(s)}`;
  }
  return d + `L${points.at(-1)}`;
}

class Heap {
  list = [];
  get size() { return this.list.length; }
  push(v, key) { const a = this.list; let n = a.push([v, key]) - 1; while (n) { const up = (n - 1) >> 1; if (a[up][0] <= a[n][0]) break; [a[up], a[n]] = [a[n], a[up]]; n = up; } }
  pop() {
    const a = this.list, top = a[0], end = a.pop();
    if (a.length) { a[0] = end; for (let n = 0; ; ) { let m = n; for (const k of [2 * n + 1, 2 * n + 2]) if (k < a.length && a[k][0] < a[m][0]) m = k; if (m === n) break; [a[m], a[n]] = [a[n], a[m]]; n = m; } }
    return top;
  }
}
