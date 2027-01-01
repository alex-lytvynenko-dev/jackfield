// A QR code for a short text: bytes, error correction level L, versions 1 to 6 (up to 134 characters).
const DATA = [19, 34, 55, 80, 108, 136], CHECK = [7, 10, 15, 20, 26, 18], BLOCKS = [1, 1, 1, 1, 1, 2];
const EXP = [], LOG = [];
for (let i = 0, x = 1; i < 255; i++) { EXP[i] = x; LOG[x] = i; x = x & 128 ? (x << 1) ^ 285 : x << 1; }
const times = (a, b) => (a && b ? EXP[(LOG[a] + LOG[b]) % 255] : 0);

function check(data, count) {
  let poly = [1];
  for (let i = 0; i < count; i++) poly = [...poly, 0].map((c, n) => c ^ (n ? times(poly[n - 1], EXP[i]) : 0));
  const rest = [...data, ...Array(count).fill(0)];
  data.forEach((_, i) => { const lead = rest[i]; if (lead) poly.forEach((c, n) => (rest[i + n] ^= times(c, lead))); });
  return rest.slice(data.length);
}

const MASKS = [(y, x) => (y + x) % 2, (y) => y % 2, (_, x) => x % 3, (y, x) => (y + x) % 3, (y, x) => (Math.floor(y / 2) + Math.floor(x / 3)) % 2,
  (y, x) => ((y * x) % 2) + ((y * x) % 3), (y, x) => (((y * x) % 2) + ((y * x) % 3)) % 2, (y, x) => (((y + x) % 2) + ((y * x) % 3)) % 2];

// The fewer long runs, blocks and false corner marks, the easier it is to read.
function penalty(m) {
  const size = m.length, lines = [...m, ...m.map((_, x) => m.map((row) => row[x]))].map((l) => l.map(Number).join(""));
  let sum = 0;
  for (const l of lines) {
    for (const run of l.match(/0{5,}|1{5,}/g) || []) sum += run.length - 2;
    for (const mark of ["10111010000", "00001011101"]) for (let at = l.indexOf(mark); at >= 0; at = l.indexOf(mark, at + 1)) sum += 40;
  }
  for (let y = 1; y < size; y++) for (let x = 1; x < size; x++) if (m[y][x] === m[y - 1][x] && m[y][x] === m[y][x - 1] && m[y][x] === m[y - 1][x - 1]) sum += 3;
  const dark = m.flat().filter(Boolean).length / size ** 2;
  return sum + Math.floor(Math.abs(dark * 20 - 10)) * 10;
}

// Returns the rows of the code; true is dark.
export function qr(text) {
  const bytes = [...new TextEncoder().encode(text)], v = DATA.findIndex((room) => bytes.length + 2 <= room);
  if (v < 0) throw new Error("too long for a QR code");
  const size = 21 + 4 * v, bits = [4, bytes.length >> 4, bytes.length & 15, ...bytes.flatMap((b) => [b >> 4, b & 15]), 0], words = [];
  for (let i = 0; i < bits.length; i += 2) words.push((bits[i] << 4) | (bits[i + 1] ?? 0));
  for (let i = 0; words.length < DATA[v]; i++) words.push(i % 2 ? 17 : 236);
  const each = DATA[v] / BLOCKS[v], parts = Array.from({ length: BLOCKS[v] }, (_, i) => words.slice(i * each, (i + 1) * each));
  const mix = (lists) => lists[0].flatMap((_, i) => lists.map((l) => l[i])), stream = [...mix(parts), ...mix(parts.map((p) => check(p, CHECK[v])))];

  const m = Array.from({ length: size }, () => Array(size).fill(false)), fixed = m.map((row) => [...row]);
  const put = (y, x, dark) => { if (y >= 0 && x >= 0 && y < size && x < size) { m[y][x] = dark; fixed[y][x] = true; } };
  for (let i = 0; i < size; i++) { put(6, i, i % 2 === 0); put(i, 6, i % 2 === 0); }
  const square = (cy, cx, r, rings) => { for (let y = -r; y <= r; y++) for (let x = -r; x <= r; x++) put(cy + y, cx + x, rings.includes(Math.max(Math.abs(y), Math.abs(x)))); };
  for (const [y, x] of [[3, 3], [3, size - 4], [size - 4, 3]]) square(y, x, 4, [0, 1, 3]);
  if (v) square(size - 7, size - 7, 2, [0, 2]);
  const format = (mask) => {
    let rest = (8 | mask) << 10;
    for (let i = 14; i >= 10; i--) if ((rest >> i) & 1) rest ^= 1335 << (i - 10);
    const code = (((8 | mask) << 10) | rest) ^ 21522, bit = (i) => ((code >> i) & 1) === 1;
    for (let i = 0; i < 15; i++) {
      put(i < 6 ? i : i < 8 ? i + 1 : size - 15 + i, 8, bit(i));
      put(8, i < 8 ? size - 1 - i : i < 9 ? 7 : 14 - i, bit(i));
    }
    put(size - 8, 8, true);
  };
  format(0);
  let n = 0;
  for (let right = size - 1, up = true; right > 0; right -= 2, up = !up) {
    if (right === 6) right--;
    for (let i = 0; i < size; i++) for (const x of [right, right - 1]) {
      const y = up ? size - 1 - i : i;
      if (!fixed[y][x]) { m[y][x] = ((stream[n >> 3] >> (7 - (n & 7))) & 1) === 1; n++; }
    }
  }
  const flip = (mask) => { for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) if (!fixed[y][x] && !MASKS[mask](y, x)) m[y][x] = !m[y][x]; };
  let best = 0, least = Infinity;
  for (let mask = 0; mask < 8; mask++) { format(mask); flip(mask); const p = penalty(m); flip(mask); if (p < least) [best, least] = [mask, p]; }
  format(best); flip(best);
  return m;
}
