// Draws maps with map.js and reports every cable that is missing, runs through a box, shares a path or crosses another.
import { arrange } from "../center/jackfield/static/map.js";
const H = 72;
function build(names, wires) {
  const count = {}, boxes = {}, cables = [];
  for (const n of names) boxes[n] = { id: n, w: 192, parent: null, group: false, ports: {} };
  wires.forEach(([a, b], n) => { const pa = `${a}${count[a] = (count[a] || 0) + 1}`, pb = `${b}${count[b] = (count[b] || 0) + 1}`; cables.push({ id: n, a, pa, b, pb, up: "a" }); boxes[b].parent ??= a; });
  for (const n of names) { const k = count[n] || 0, b = boxes[n]; b.h = H + (k ? 8 + 16 * k : 0);
    for (let i = 0; i < k; i++) b.ports[`${n}${i + 1}`] = [...["left", "right"].map((side) => ({ side, x: side === "left" ? 0 : 192, y: H + 8 + 16 * i, plain: true })),
      ...["top", "bottom"].flatMap((side) => [32, 64, 96, 128, 160].map((x) => ({ side, x, y: side === "top" ? 0 : b.h, price: Math.abs(x - 96) / 16 + (k === 1 ? 0 : 3) })))]; }
  return [Object.values(boxes), cables];
}
export function check(boxes, cables) {
  const r = arrange(boxes, cables), faults = [], cells = new Map(); let crossings = 0;
  if (r.wires.length !== cables.length) faults.push("a cable is missing");
  const list = boxes.map((b) => ({ ...b, ...r.at.get(b.id) }));
  list.forEach((a, n) => list.slice(n + 1).forEach((b) => { if (a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h) faults.push(`${a.id} lies on ${b.id}`); }));
  for (const w of r.wires) for (let n = 1; n < w.points.length; n++) {
    const [x1, y1] = w.points[n - 1], [x2, y2] = w.points[n], steps = Math.max(Math.abs(x1 - x2), Math.abs(y1 - y2)) / 4, dir = x1 === x2 ? "v" : "h";
    if (x1 !== x2 && y1 !== y2) faults.push("a slanted line");
    for (let k = 0; k <= steps; k++) { const x = x1 + ((x2 - x1) * k) / steps, y = y1 + ((y2 - y1) * k) / steps;
      if (list.some((b) => x > b.x && x < b.x + b.w && y > b.y && y < b.y + b.h)) faults.push(`cable ${w.id} is behind a box`);
      const other = cells.get(`${x},${y}`); if (other && other.id !== w.id) other.dir === dir ? faults.push(`cables ${w.id} and ${other.id} share a path`) : crossings++;
      else cells.set(`${x},${y}`, { id: w.id, dir }); }
  }
  return { faults: [...new Set(faults)], crossings, at: Object.fromEntries(r.at) };
}
const ring = [["up", "sw"], ["sw", "tik"], ["tik", "c1"], ["tik", "gs"], ["tik", "c2"], ["tik", "ts"], ["c1", "dn"], ["c2", "dn"]];
const many = [["r", "s1"], ["r", "s2"], ["s1", "s2"], ...Array.from({ length: 14 }, (_, n) => [n % 2 ? "s1" : "s2", `d${n}`]), ["d1", "d2"]];
const names = (w) => [...new Set(w.flat())];
console.log(JSON.stringify({ ring: check(...build(names(ring), ring)), more: check(...build([...names(ring), "x", "y"], [...ring, ["dn", "x"], ["dn", "y"]])), many: check(...build([...names(many), "alone"], many)) }));
