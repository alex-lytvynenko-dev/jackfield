import { arrange, path } from "./map.js";
import { t, say, known, lang, setLang, typeName, devices, ports, num, locale, away } from "./i18n.js";
import { qr } from "./qr.js";
import { movable } from "./pan.js";
// Everything a device sent is shown through text nodes only, never as HTML.
const $ = (q) => document.querySelector(q);
const invited = location.hash.match(/^#pair=([\w-]+)$/)?.[1];       // from the QR code on the Mac
if (invited) history.replaceState(null, "", "#devices");
let drawnSetup = false, state = null, view = location.hash.slice(1) || "devices", open = null, sort = "seen", room = null, find = "", tab = "about";

function h(tag, props = {}, ...kids) {
  const [name, ...classes] = tag.split(".");
  const svg = ["svg", "g", "path", "rect", "text", "tspan", "circle", "title", "style"].includes(name);
  const e = svg ? document.createElementNS("http://www.w3.org/2000/svg", name) : document.createElement(name);
  if (classes.length) e.setAttribute("class", classes.join(" "));
  for (const [k, v] of Object.entries(props || {})) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v === true) e.setAttribute(k, "");
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  e.append(...kids.flat(9).filter((k) => k != null && k !== false && k !== ""));
  return e;
}
let saving = 0;
let copied = 0;         // on a paired device: the time of the copy that is shown while the Mac does not answer
const api = async (path, body) => {
  if (copied && body !== undefined) throw new Error(t("Your Mac does not answer, so nothing can be changed now."));
  if (body !== undefined) saving++;
  try {
    const r = await fetch("/api/" + path, { ...(body !== undefined && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
      ...(away && { signal: AbortSignal.timeout(path === "state" ? 8000 : path.startsWith("wait") ? 30000 : 60000) }) });
    if (away && r.status === 502) throw new DOMException("no answer", "TimeoutError");       // Tailscale is there, Jackfield is not
    const data = await r.json();
    if (!r.ok) throw Object.assign(new Error(say(data.error || r.statusText)), { status: r.status });
    return data;
  } finally { if (body !== undefined) saving--; }
};
let toastTimer;
function toast(text) {
  $("#toast").textContent = text; $("#toast").hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => ($("#toast").hidden = true), 5000);
}
// What was deleted can be taken back for a while.
function offerUndo(text, word) {
  toast(text);
  $("#toast").append(h("button", { type: "button", onclick: act(async () => { $("#toast").hidden = true; await api("undo", { undo: word }); await refresh(); toast(t("It is back.")); }) }, t("Undo")));
  clearTimeout(toastTimer); toastTimer = setTimeout(() => ($("#toast").hidden = true), 15000);
}
const act = (job) => async (e) => { try { await job(e); } catch (err) { toast(err.message); } };

// ------------------------------------------------------------ words
const ICONS = {
  router: "M4 13h16v6H4zM8 13V6M16 13V6M7.5 16h.01M11 16h.01", switch: "M3 9h18v7H3zM6.5 12.5h.01M10 12.5h.01M13.5 12.5h.01M17 12.5h.01",
  wifi: "M4 10a12 12 0 0 1 16 0M7 13.5a7.5 7.5 0 0 1 10 0M12 18h.01", server: "M5 4h14v7H5zM5 13h14v7H5zM8.5 7.5h.01M8.5 16.5h.01",
  computer: "M4 5h16v11H4zM9 20h6M12 16v4", laptop: "M6 5h12v10H6zM3 19h18l-3-4H6z", phone: "M8 3h8v18H8zM11 18h2",
  tv: "M3 6h18v12H3zM8 21h8", speaker: "M7 3h10v18H7zM12 14.5m-2.5 0a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0M12 7h.01",
  printer: "M7 9V4h10v5M5 9h14v8H5zM8 14h8v6H8z", camera: "M4 8h11v9H4zM15 11l5-3v9l-5-3", home: "M4 11l8-7 8 7v9H4zM10 20v-5h4v5",
  gateway: "M3 13h18v6H3zM6.5 16h.01M10 16h.01M7 9c0-5 10-5 10 0l-2.5.8-.8-2a6 6 0 0 0-3.400 0l-.8 2z", station: "M3 4h18v11H3zM8 20h8M12 15v5M6.500 11.500l3-3 2.500 2 4.500-4",
  uplink: "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M3 12h18M12 3c-5 5-5 13 0 18M12 3c5 5 5 13 0 18",
  chip: "M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4", unknown: "M9 9a3 3 0 1 1 4 2.8c-.8.4-1 1-1 1.7M12 17h.01",
};
const ICON = { hub: "switch", "access point": "wifi", modem: "router", nas: "server", ups: "server", tablet: "phone", "voip phone": "phone", "voip gateway": "gateway", "control station": "station", "media player": "tv", "game console": "tv", "smart home": "home", microcontroller: "chip" };
const UI = {
  devices: "M4 4.500h16v6H4zM4 13.500h16v6H4zM7.500 7.500h.01M7.500 16.500h.01M11 7.500h5M11 16.500h5", map: "M9 3.500h6v5H9zM3 15.500h6v5H3zM15 15.500h6v5h-6zM12 8.500v3.500M6 15.500V12h12v3.500",
  history: "M4 5v4.500h4.500M4.300 9.500a8 8 0 1 1-.3 4M12 8v4.500l3 2", setup: "M4 7h9M17 7h3M4 17h3M11 17h9M15 4.500v5M9 14.500v5", ai: "M11 4l1.800 5.200L18 11l-5.200 1.800L11 18l-1.800-5.200L4 11l5.200-1.800zM18.500 15.500v5M16 18h5", note: "M5 4h14v11l-5 5H5zM14 20v-5h5M8.500 8.500h7M8.500 12h4",
  search: "M10.500 4a6.500 6.500 0 1 0 0 13a6.500 6.500 0 1 0 0-13M15.500 15.500L20 20", plus: "M12 5v14M5 12h14", minus: "M5 12h14", close: "M6 6l12 12M18 6L6 18", down: "M6 9.500l6 6 6-6", updown: "M8 9.500l4-4 4 4M8 14.500l4 4 4-4", menu: "M4 7h16M4 12h16M4 17h16",
  sun: "M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8M12 2.500v2M12 19.500v2M2.500 12h2M19.500 12h2M5.300 5.300l1.400 1.400M17.300 17.300l1.400 1.400M5.300 18.700l1.400-1.400M17.300 6.700l1.400-1.400", moon: "M19.500 14.500A8 8 0 0 1 9.500 4.500a8 8 0 1 0 10 10z", auto: "M3.500 5h17v11h-17zM8.500 20h7M12 16v4",
  power: "M12 3.500v8M7 6.500a7.500 7.500 0 1 0 10 0", save: "M12 4v11M7.500 11l4.500 4.500 4.500-4.500M5 20h14", whole: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5",
};
const ui = (name) => h("svg.ui", { viewBox: "0 0 24 24", "aria-hidden": "true" }, h("path", { d: UI[name] || ICONS[name] }));
document.querySelectorAll("[data-i]").forEach((e) => e.prepend(ui(e.dataset.i)));
const typeOf = (d) => d.type || d.guess?.type || (d.facts.network_behind || d.facts.unmanaged ? "switch" : "unknown");
const icon = (d) => h("svg.icon", { viewBox: "0 0 24 24", "aria-hidden": "true" }, h("path", { d: ICONS[ICON[typeOf(d)] || typeOf(d)] || ICONS.unknown }));
const KIND = { net: ["router", "switch", "hub", "access point", "modem", "gateway", "voip gateway", "uplink"], media: ["tv", "media player", "speaker", "game console", "phone", "voip phone", "tablet"], home: ["camera", "smart home", "microcontroller", "printer"] };
const tile = (d) => h("span.tile." + (Object.keys(KIND).find((k) => KIND[k].includes(typeOf(d))) || "other"), {}, icon(d));
const isGuess = (d) => !d.name && !!d.guess;
const assumed = (d) => d.facts.unmanaged && (d.facts.half_duplex ? t("Hub (probably)") : t("Unmanaged switch or hub"));
const nameOf = (d) => (d.members && d.name === "Internet uplink" ? t("Internet uplink") : d.name) || d.guess?.name || assumed(d) || d.facts.hostname || d.facts.vendor || d.mac || t("New device");
const sideName = (x) => x.side.toUpperCase() + (x.changes ? `, ${t("dynamic")}` : "");
const cardName = (x) => x.label || t`card ${x.card}`;       // one of several network cards
const withSide = (x) => (x.ip ? x.ip + (x.side ? ` (${sideName(x)})` : x.card ? ` (${cardName(x)})` : "") : "");
const isWifi = (p) => /wi-?fi|wlan|wireless/i.test(`${p.label} ${p.name}`);
const lentIp = (f) => Object.entries(f.ips || {}).find(([, src]) => src === "leased by Pi")?.[0];
// Below the main address: the others, or that the one of the WAN port is missing.
const moreIps = (a) => [...a.more.map(withSide), a.dynamic && ![a, ...a.more].some((x) => x.changes) ? t("WAN address is dynamic") : a.wan_unknown && t("WAN address not recorded")].filter(Boolean);
const portIp = (d, p) => p.ip || "";
const when = (time) => (time ? new Date(time * 1000).toLocaleString(locale(), { dateStyle: "medium", timeStyle: "short" }) : t("never plugged in"));
// Shorter where many stand below each other.
const DAY = 864e5, midnight = (time) => new Date(time).setHours(0, 0, 0, 0), clock = (time) => new Date(time * 1000).toLocaleTimeString(locale(), { timeStyle: "short" });
function dayOf(time) { const ago = Math.round((midnight(Date.now()) - midnight(time * 1000)) / DAY); return ago < 2 ? new Intl.RelativeTimeFormat(lang, { numeric: "auto" }).format(-ago, "day") : new Date(time * 1000).toLocaleDateString(locale(), { dateStyle: "medium" }); }
const capital = (x) => x[0].toUpperCase() + x.slice(1);
const lately = (time) => (!time ? "–" : Date.now() - time * 1000 < 2 * DAY ? `${capital(dayOf(time))}, ${clock(time)}` : dayOf(time));
const lasted = (s) => { if (!s.ended) return t("connected"); const n = Math.round(s.ended - s.started); return n < 90 ? t`${n} s` : n < 5400 ? t`${Math.round(n / 60)} min` : t`${num(n / 3600)} h`; };
const SOURCES = { arp: "seen in use", lldp: "announced", "dhcp server": "runs the network", "dhcp request": "asked for, so its usual address", mdns: "announced", traffic: "seen in use", ipv6: "IPv6, this link only", "leased by Pi": "temporary, from the analyzer" };

// ------------------------------------------------------------ live port
function jack() {
  return h("svg.jack", { viewBox: "0 0 116 100", "aria-hidden": "true" },
    h("path.shell", { d: "M14 6h88a6 6 0 0 1 6 6v58a6 6 0 0 1-6 6H84v12H32V76H14a6 6 0 0 1-6-6V12a6 6 0 0 1 6-6z" }), h("rect.led", { x: 16, y: 14, width: 14, height: 8, rx: 2 }), h("rect.led.b", { x: 86, y: 14, width: 14, height: 8, rx: 2 }),
    [0, 1, 2, 3, 4, 5, 6, 7].map((n) => h("path.pin", { d: `M${37 + n * 6} 15v14` })),
    h("g.plug", {}, h("path", { d: "M30 36h56v34H72v30H44V70H30z" }), h("path", { d: "M30 62h56v8H72v30h-6V70H30z" })));
}
const fact = (k, v, mono, less) => v ? h("div" + (less ? ".less" : ""), {}, h("dt", {}, k), h("dd" + (mono ? ".mono" : ""), {}, v)) : null;
let silentTimer, typingFor;
let editOpen = false;        // on a phone the fields of the port are folded away
function drawPort() {
  // Typing the port number must survive live updates.
  if (document.activeElement?.matches("#portnumber, #portlabel, #portip") && state.live?.session.id === typingFor && state.link.cable === typingFor) return;
  const link = state.link, live = state.live, s = link.cable && live?.session, box = $("#port");
  const d = s && live.device, elsewhere = s && s.network_id !== state.network, f = s?.findings, p = f?.primary;
  let body, buttons = [], edit = null;
  const unfold = h("button.link.unfold", { "aria-expanded": String(editOpen), onclick: () => { editOpen = !editOpen; drawPort(); } }, t("Port and address"), ui("down"));
  const say2 = (title, ...text) => [h("h2", {}, title), h("p.soft", {}, text)], again = () => h("button", { onclick: act(() => api("reconnect", {})) }, t("Try now"));
  const unset = notSetUp(link), first = unset && !away && !link.chosen && state.networks.every((n) => !n.devices);
  const u = state.update; $("#update").hidden = !u; if (u) { $("#update").href = u.page; $("#update").textContent = t`Version ${u.version} is available`; }
  drawStatus(link); $("#count").textContent = state.devices.length || "";
  if (first) return drawWelcome(link);
  if (firstGuess(link)) { box.className = ""; return box.replaceChildren(h("div.welcome", {}, askGuesses(t("One more question")))); }
  const now = () => h("span.state", {}, t("Connected now"));
  const where = () => elsewhere && h("p", {}, t`Saved in the network ${live.network}, which received new devices when you plugged it in.`);
  const details = () => [elsewhere ? h("button.main", { onclick: act(() => api(`session/${s.id}/move`, {})) }, t("Add to this network")) : h("button.main", { onclick: () => show(d.id) }, t("Open details"))];
  if (link.state === "stopped") {
    body = say2(t("The analyzer is stopped"), link.here ? t("The Ethernet port of this Mac is in normal use and nothing is identified. The analyzer also starts again the next time you start Jackfield.") : t("The Pi's Ethernet port is in normal use and nothing is identified. The analyzer also starts again when the Pi reboots."));
    buttons = [h("button.main", { onclick: service("start") }, t("Start analyzer"))];
  } else if (link.state === "gone" && away) {
    body = say2(t("Your Mac does not answer"), t("It may be asleep or switched off, or Tailscale is not connected on this device. The page comes back by itself."));
  } else if (link.state === "gone") {
    body = say2(t("The control center on this Mac does not answer"), t("Your devices and map are saved on this Mac. What you see below is from the last contact and cannot be changed until the control center runs again. Start it with ./jackfield in its folder."));
  } else if (unset) {
    body = say2(t("The analyzer is not set up yet"), link.here ? t("You can already add devices by hand and draw your map. To identify devices, finish setting up the Ethernet port of this Mac.") : t("You can already add devices by hand and draw your map. To identify devices, set up this Mac or a Raspberry Pi."));
    buttons = [!away && view !== "setup" && h("button.main", { onclick: () => go("setup") }, t("Set it up"))];
  } else if (link.state !== "online") {
    body = [h("h2", {}, link.state === "connecting" ? t("Connecting to the analyzer…") : link.here ? t("The Ethernet port of this Mac is not available") : t("The Pi is not reachable")),
      link.here && known(link.detail) && h("p", {}, say(link.detail)),
      h("p.soft", {}, t("Your devices and map are saved on this Mac, so you can go on viewing and editing them. The analyzer only identifies new devices. "))];
    buttons = [link.state === "offline" && again(), !away && h("button", { onclick: () => go("setup") }, t("Setup"))];
  } else if (link.cable && !s) {
    body = say2(t("A device is connected"), t("Its network was deleted. Unplug the cable and plug it in again to identify the device in this network."));
  } else if (!s) {
    body = say2(t("No cable"), link.here ? t("Connect this Mac to a device with an Ethernet cable to identify it.") : t("Plug the Pi into a device with an Ethernet cable to identify it."));
  } else if (s.kind === "main_lan") {
    body = say2(t("This cable leads to your main LAN"), link.here ? t("This Mac is on that network already, so nothing on it is analyzed or saved.") : t("The Pi reports over that network, so nothing on it is analyzed or saved."));
  } else if (!d) {
    const left = s.started * 1000 + 20000 - Date.now(), silent = left <= 0;
    clearTimeout(silentTimer); if (!silent) silentTimer = setTimeout(drawPort, left + 50);
    body = say2(silent ? t("The link is up, but nothing answers") : t("Cable connected, waiting for the device to speak"),
      silent ? t("This is probably an unmanaged switch or hub with nothing else plugged in. It could also be a device that is asleep or still starting. Plug a device into the switch and it will show up here.") : t("Most devices answer within a few seconds. One that is still starting up takes longer."));
  } else if (!p) {
    const n = f.unmanaged?.length || 0;
    buttons = details();
    body = [now(), h("h2", {}, nameOf(d)),
      h("p.soft", {}, t`${n} separate devices answer through this one cable, and no switch or router introduces itself. `, d.facts.half_duplex && t("The link is half duplex, which suggests a hub.")),
      h("dl.facts", {}, fact(t("Behind it"), f.others.map((o) => o.hostname || o.vendor || o.mac).slice(0, 6).join(", ") + (f.others.length > 6 ? t` and ${f.others.length - 6} more` : "")), fact(t("Link"), say(s.speed))),
      where()];
  } else {
    const lent = lentIp(p), port = d.port_list.find((x) => x.id === s.port_id), fresh = port?.first_seen >= s.started && d.port_list.filter((x) => x.mac).length > 1;
    const portField = (key) => ({ onfocus: () => (typingFor = s.id), onkeydown: (e) => e.key === "Enter" && e.target.blur(), onblur: () => (typingFor = null),
      onchange: act(async (e) => { typingFor = null; try { await api(`session/${s.id}/port`, { [key]: e.target.value }); } finally { await refresh(); } }) });
    const number = h("input", { id: "portnumber", value: port?.number || "", type: "number", min: 1, placeholder: t("not set"), style: "width:112px", ...portField("number") }), label = h("input", { id: "portlabel", value: port?.label || "", maxlength: 20, placeholder: "WAN…", style: "width:110px", ...portField("label") });
    const lentOnly = lent && (p.ip === lent || p.ip?.startsWith("fe80:")), at = port || d.port_list.find((x) => x.mac === p.mac) || (d.port_list.length === 1 ? d.port_list[0] : null), canSet = at && !at.uplinks, savedIp = at?.ip || (lentOnly ? "" : p.ip) || "";
    const ipNow = lentOnly ? t`${lent} (lent by the analyzer)` : savedIp && canSet ? "" : savedIp || t("none yet");
    const ip = h("input.mono", { id: "portip", value: savedIp, maxlength: 45, placeholder: t("not known"), style: "width:160px", onfocus: () => (typingFor = s.id), onkeydown: (e) => e.key === "Enter" && e.target.blur(), onblur: () => (typingFor = null),
      onchange: act(async (e) => { typingFor = null; try { await api(`port/${at.id}`, { ip: e.target.value }); } finally { await refresh(); } }) });
    body = [now(), h("div.row", {}, h("h2", {}, nameOf(d)), isGuess(d) && h("span.badge", {}, t`AI guess, ${t(d.guess.confidence)} confidence`), d.guess_state === "working" && h("span.soft", {}, t("AI is thinking…"))),
      h("dl.facts", {}, h(canSet && !ipNow ? "div.twice" : "div", {}, h("dt", {}, t("IP address")), h("dd.mono", {}, ipNow || savedIp || t("none yet"))), fact(t("MAC address"), port?.mac || p.mac, true), fact(t("Vendor"), p.vendor || (p.random_mac ? t("none (random address)") : t("unknown"))), fact(t("Hostname"), p.hostname, false, true), fact(t("Link"), say(s.speed), false, true),
        fact(t("Behind it"), f.others.length && t`${devices(f.others.length)} more`), fact(t("Identified in"), f.first_mac_ms != null && t`${num(f.first_mac_ms / 1000)} s`, false, true)), where()];
    buttons = [...details(), h("button", { onclick: act(async () => { await api("again", {}); toast(t("Asking the device again.")); }) }, t("Ask again")),
      state.demo && h("button", { onclick: act(() => api("demo/plug", {})) }, t("Plug in another device"))];
    edit = h("div.edit", {}, h("label", {}, t("Port number"), number), h("label", {}, t("Label"), label), canSet && h("label", {}, t("IP address"), ip), canSet && at.found_ip && at.found_ip !== at.ip && h("button.link", { onclick: act(() => api(`port/${at.id}`, { ip: "" })) }, t`Back to the recorded ${at.found_ip}`), port?.name && h("span.soft", {}, t`The device calls it ${port.name}.`),
      fresh && h("span.soft", {}, t("New port, added to this device.")), fresh && port.mac === p.mac && port.mac !== d.mac && h("button.link", { onclick: act(() => api(`port/${port.id}/separate`, {})) }, t("It is a different device")));
  }
  box.className = (s && link.state === "online" ? "live" : "") + (editOpen ? "" : " folded");
  const target = state.recording !== state.network && state.networks.find((n) => n.id === state.recording);
  box.replaceChildren(...[h("div.now", {}, h("div.socket", {}, jack()), h("div.what", {}, body, target && link.state !== "gone" && h("p.soft", {}, t`New devices are saved in ${target.name}.`, " ", h("button.link", { onclick: act(recordHere) }, t("Save them here instead")))), buttons.some(Boolean) && h("div.do", {}, buttons)), edit && unfold, edit].filter(Boolean));
}
const firstGuess = (link) => !away && state.asked === false && link.chosen && notSetUp(link);
const notSetUp = (link) => link.set_up === false && ["offline", "connecting"].includes(link.state);
const service = (action) => act(async (e) => { const b = e.currentTarget; b.disabled = true; try { await api("service", { action }); } catch (err) { b.disabled = false; throw err; } });
// Nothing is set up yet: the one question to begin with.
function drawWelcome(link) {
  const choose = (probe) => act(async () => { await api("probe", { probe }); await refresh(); if (state.asked) go("setup"); });
  $("#port").className = "";
  $("#port").replaceChildren(h("div.welcome", {}, h("h2", {}, t("What will you plug your devices into?")), h("p.soft", {}, t("Jackfield identifies whatever is at the other end of an Ethernet cable. Choose where that cable goes. You can change it later in Setup.")),
    h("div.choice", {}, document.documentElement.dataset.system !== "windows" && h("button", { onclick: choose("mac") }, ui("laptop"), h("strong", {}, t("This Mac")), h("span.soft", {}, t("The quickest way. It needs an Ethernet port or a USB-Ethernet adapter, and Wi-Fi or a second port for the Mac itself."))),
      h("button", { onclick: choose("pi") }, ui("chip"), h("strong", {}, t("A Raspberry Pi")), h("span.soft", {}, t("Carry it from device to device while the Mac stays where it is. It needs Wi-Fi and SSH.")))),
    h("p.soft", { style: "margin-top:16px" }, t`Is the analyzer on ${link.host} already? `, h("button.link", { onclick: act(() => api("reconnect", {})) }, t("Try now")))));
}
// The other question: nothing goes to an AI before it is answered with yes.
function askGuesses(step) {
  const answer = (auto) => act(async () => { await api("guessing", { auto }); await refresh(); if (notSetUp(state.link)) go("setup"); else toast(auto ? t("The AI guesses from now on. You can change this in Setup.") : t("Nothing is sent. You can change this in Setup.")); });
  return h("div.consent", {}, step && h("small.soft", {}, step), h("h2", {}, t("May an AI guess what your devices are?")),
    h("p.soft", {}, t("For each new device it suggests a name, type and model. For that, the recorded data of the device, such as its addresses, and your notes go to the AI provider. At first this is Anthropic, through Claude Code and your Claude plan. In Setup you can choose another one, also a model on this Mac.")),
    h("div.row", {}, h("button.main", { onclick: answer(true) }, t("Yes, guess")), h("button", { onclick: answer(false) }, t("No, send nothing"))),
    h("p.soft", {}, t("Everything else works without it, and the button Ask the AI asks only when you press it.")));
}
// The error itself stays out of the way until someone clicks on "Pi offline".
const CAUSES = [[/host is down|timed out|no route|unreachable/i, "The Pi does not answer. It may be switched off, still starting, or not on the Wi-Fi."], [/could not resolve/i, "The Mac cannot find the Pi under this name."], [/refused/i, "The Pi is on, but does not accept SSH connections."],
  [/permission denied|host key/i, "The Pi answers, but the SSH sign-in failed."], [/connection closed|closed by|broken pipe|reset/i, "The connection to the Pi was cut."]];
function drawStatus(link) {
  const on = link.here ? t("on this Mac") : t`on ${link.host}`;
  const [label, note] = notSetUp(link) ? [t("Not set up yet")] : { online: [t("Analyzer running"), on], stopped: [t("Analyzer stopped"), on], connecting: [t("Connecting"), link.here ? "" : t`to ${link.host}`], gone: [away ? t("Your Mac does not answer") : t("Control center stopped")] }[link.state] || [link.here ? t("No Ethernet port") : t("Pi offline")];
  const unset = notSetUp(link), off = !unset && (link.state === "offline" || link.state === "gone"), pi = $("#pi"), why = $("#why"), key = JSON.stringify([label, note, off, lang]);
  pi.className = document.body.dataset.link = unset ? "unset" : off ? "offline" : link.state;
  if (pi.dataset.key !== key) {
    pi.dataset.key = key; pi.querySelector(".box")?.remove();
    const text = [h("strong", {}, label), note && h("span", {}, note)].filter(Boolean), power = { online: "stop", stopped: "start" }[link.state], tip = power === "stop" ? t("Stop analyzer") : t("Start analyzer");
    pi.prepend(h("div.box", {}, off ? h("button.pill", { "aria-expanded": String(!why.hidden), "aria-controls": "why", title: t("Show the cause"), onclick: () => { why.hidden = !why.hidden; $("#pi .pill").setAttribute("aria-expanded", String(!why.hidden)); } }, text) : h("div.pill", {}, text),
      power && h("button.power", { title: tip, "aria-label": tip, onclick: service(power) }, ui("power"))));
  }
  if (!off) return closeWhy();
  // Some errors come from the Mac's own program and say everything already.
  const error = link.state === "gone" || known(link.detail) ? "" : link.detail || "", cause = link.state === "gone" && away ? t("It may be asleep or switched off, or Tailscale is not connected on this device. The page comes back by itself.") : link.state === "gone" ? t("The program on this Mac that saves and shows your devices is not running. Start it with ./jackfield in its folder.") : known(link.detail) ? say(link.detail) : link.here ? t("The analyzer on this Mac ended with an error.") : t(CAUSES.find(([r]) => r.test(error))?.[1] || t("The connection to the Pi failed."));
  if (why.textContent !== cause + error) why.replaceChildren(...[h("p", {}, cause), error && h("p.mono", {}, error)].filter(Boolean));
}
function closeWhy() { $("#why").hidden = true; $("#pi .pill")?.setAttribute("aria-expanded", "false"); }
addEventListener("pointerdown", (e) => { if (!$("#pi").contains(e.target)) closeWhy(); });

// ------------------------------------------------------------ networks
const recordHere = async () => { await api(`network/${state.network}/record`, {}); closeMenu(); await refresh(); };
function drawNetwork() {
  const n = state.networks.find((x) => x.id === state.network);
  $("#network span").textContent = n.name;
  if (!$("#menu").hidden && !$("#menu").querySelector("form")) drawMenu();
}
function closeMenu() { document.body.classList.contains("drawer") || ($("#shade").hidden = true); $("#menu").hidden = true; $("#network").setAttribute("aria-expanded", "false"); }
function drawMenu() {
  const n = state.networks.find((x) => x.id === state.network), menu = $("#menu");
  const item = (label, onclick, extra = "") => h("button.item" + extra, { onclick }, label);
  const leave = async (job) => { await job(); hide(); closeMenu(); await refresh(); };
  const ask = (label, value, button, path) => {
    const input = h("input", { value, maxlength: 80, required: true });
    menu.replaceChildren(h("form", { onsubmit: act(async (e) => { e.preventDefault(); await leave(() => api(path, { name: input.value })); }) }, h("label", {}, label, input), h("div.row", {}, h("button.main", {}, button), h("button", { type: "button", onclick: drawMenu }, t("Cancel")))));
    input.focus(); input.select();
  };
  const file = h("input", { type: "file", accept: ".json,application/json", hidden: true, onchange: act(async () => {
    let data; try { data = JSON.parse(await file.files[0].text()); } catch { throw new Error(t("This is not a saved network file.")); }
    await leave(() => api("network/import", data)); }) });
  menu.replaceChildren(...[
    h("div.nets", {}, state.networks.map((x) => h("button.item", { "aria-current": x.id === n.id ? "true" : null, onclick: act(() => leave(() => api(`network/${x.id}/open`, {}))) }, h("span", {}, x.name), h("span.soft", {}, devices(x.devices), state.recording !== state.network && x.id === state.recording && `, ${t("receives new devices")}`)))),
    state.recording !== n.id && item(t("Save new devices here"), act(recordHere)),
    item(t("New network…"), () => ask(t("Name of the new network"), "", t("Create"), "network")),
    item(t("Rename…"), () => ask(t("New name"), n.name, t("Rename"), `network/${n.id}/rename`)),
    item(t("Save a copy…"), () => ask(t("Name of the copy"), t`${n.name} copy`, t("Save copy"), `network/${n.id}/copy`)),
    item(t("Save to a file"), act(async () => { const data = await api(`network/${n.id}/export`); saveFile(`${fileName(n.name)}.json`, JSON.stringify(data, null, 1), "application/json"); closeMenu(); })),
    item(t("Open a file…"), () => file.click()), file,
    item(t("Delete…"), () => menu.replaceChildren(h("form", { onsubmit: act(async (e) => { e.preventDefault(); let undo; await leave(async () => { ({ undo } = await api(`network/${n.id}/delete`, {})); }); offerUndo(t`${n.name} was deleted.`, undo); }) }, h("p", {}, t`Delete ${n.name} with its ${devices(n.devices)}, map and history? You can undo it right afterwards.`), h("div.row", {}, h("button.danger", {}, t("Delete network")), h("button", { type: "button", onclick: drawMenu }, t("Cancel"))))), ".danger"),
    h("p.soft", {}, t("Changes are saved as you make them."))].filter(Boolean));
}
const narrow = matchMedia("(max-width: 760px), (max-height: 500px) and (pointer: coarse)");       // a phone, upright or turned; the same as in style.css
$("#network").addEventListener("click", () => { if (!$("#menu").hidden) return closeMenu(); $("#menu").hidden = false; if (narrow.matches) { drawer(false); $("#shade").hidden = false; } $("#network").setAttribute("aria-expanded", "true"); drawMenu(); });
addEventListener("pointerdown", (e) => { if (!$("#menu").contains(e.target) && !$("#network").contains(e.target)) closeMenu(); });

// ------------------------------------------------------------ devices
// Marking text in a row, to copy it, is not a click on the row.
const opens = (go) => () => { if (getSelection().isCollapsed) go(); };
const seenNow = (d) => state.link.state === "online" && !!state.link.cable && state.live?.device?.id === d.id && state.live.session.id === state.link.cable;
// Everything that is known of a device, to search in. A MAC address is found in any way of writing it.
const plain = (x) => x.toLowerCase().replace(/[:\-.]/g, "");
const wordsOf = (d) => [nameOf(d), d.model, d.room, d.notes, d.mac, typeName(typeOf(d)), d.guess?.manufacturer, d.guess?.model, d.facts.vendor, d.facts.hostname, d.address?.ip, ...(d.address?.more || []).map((x) => x.ip), ...d.port_list.flatMap((p) => [p.mac, p.ip, p.label, p.name])].filter(Boolean).join("\n").toLowerCase();
function matching(list) {
  const words = find.toLowerCase().split(/\s+/).filter(Boolean);
  return words.length ? list.filter((d) => { const all = wordsOf(d), bare = plain(all); return words.every((w) => all.includes(w) || (/^[\da-f:.-]{4,}$/.test(w) && (/[a-f:-]/.test(w) || /^\d{6,}$/.test(w)) && bare.includes(plain(w)))); }) : list;
}
// The sockets of a device as on its case: filled with the color of the cable that is in it.
const SOCKET = "M1.500 1.500h17v11h-4v4h-9v-4h-4z", SHOWN = 24;
function strip(d) {
  const list = [...d.port_list].sort(byNumber), live = seenNow(d) && state.live.session.port_id;
  return h("div.strip", {}, list.slice(0, SHOWN).map((p) => { const text = `${portTitle(p)}: ${p.peer_id ? `→ ${peerText(p)}` : isWifi(p) ? t("wireless") : t("not connected")}`;
    return h("button" + (p.peer_id ? ".in" : "") + (live === p.id ? ".live" : ""), { title: text, "aria-label": text, style: p.peer_id ? `--c:${colorOf(portAt(p.peer_id) && (p.color || ""))}` : null, onclick: (e) => { e.stopPropagation(); portForm(p.id); } }, h("svg", { viewBox: "0 0 20 18", "aria-hidden": "true" }, h("path", { d: SOCKET }))); }),
    list.length > SHOWN && h("small", {}, `+${list.length - SHOWN}`));
}
const about = (d) => [typeOf(d) !== "unknown" && typeName(typeOf(d)), d.model || d.guess?.model || d.facts.vendor].filter(Boolean).join(", ");
function drawDevices() {
  const by = { seen: (a, b) => seenNow(b) - seenNow(a) || (b.last_seen || 0) - (a.last_seen || 0), name: (a, b) => nameOf(a).localeCompare(nameOf(b)), room: (a, b) => (a.room || "\uffff").localeCompare(b.room || "\uffff") || nameOf(a).localeCompare(nameOf(b)) };
  const rooms = [...new Set(state.devices.map((d) => d.room).filter(Boolean))].sort((a, b) => a.localeCompare(b));
  if (room !== null && !rooms.includes(room)) room = null;
  const list = matching(state.devices).filter((d) => room === null || d.room === room).sort(by[sort]);
  const pick = h("select", { "aria-label": t("Sort by"), onchange: (e) => { sort = e.target.value; draw(); } }, Object.entries({ seen: t("Last seen first"), name: t("By name"), room: t("By room") }).map(([v, t]) => h("option", { value: v, selected: v === sort }, t)));
  const chip = (value, label) => h("button", { "aria-pressed": String(room === value), onclick: () => { room = value; draw(); } }, label);
  const portRow = (d) => (p, n, all) => h("tr.open.port" + (n === all.length - 1 ? ".last" : ""), { onclick: opens(() => portForm(p.id)) }, h("td", {}, h("button.link", {}, portTitle(p))), h("td.mono", {}, portIp(d, p) || (p.side === "wan" ? h("small.soft", {}, t("not recorded")) : "")),
    h("td", { colspan: 5 }, p.peer_id ? `→ ${peerText(p)}` : h("span.soft", {}, d.uplink_id ? t`in ${nameOf(groupOf(d))}` : isWifi(p) ? t("wireless") : t("not connected")), macOf(d, p) && d.port_list.length > 1 && h("span.mono.soft", {}, `  ${macOf(d, p)}`)));
  const row = (d) => { const chosen = picked?.has(d.id), live = seenNow(d), other = state.suggestions[d.id] && state.devices.find((x) => x.id === state.suggestions[d.id]), folds = !picked && d.port_list.length > 0;
    return [h("tr.open" + (isFolded(d) || picked ? "" : ".unfolded"), { "data-device": d.id, "aria-selected": String(picked ? chosen : open === d.id), onclick: (e) => (picked || e.metaKey || e.ctrlKey ? pickOne(d.id, e.shiftKey, list) : opens(() => show(d.id))()) },
      h("td", {}, h("div.name", {}, picked ? h("input.pick", { type: "checkbox", checked: chosen, "aria-label": nameOf(d) }) : tile(d), h("div", {}, h("button.link" + (isGuess(d) ? ".guess" : ""), {}, nameOf(d)), live && h("small.narrow", {}, h("span.state", {}, t("Connected now"))), about(d) && h("small", {}, about(d)),
        d.uplink_id && h("small", {}, `${nameOf(groupOf(d))}: ${d.active ? t("active") : t("reserve")}`), d.guess_state === "working" && h("small", {}, t("AI is thinking…")), other && h("button.link", { onclick: (e) => { e.stopPropagation(); joinForm(d.id); } }, t`Is this a port of ${nameOf(other)}?`)))),
      h("td.mono", {}, withSide(d.address) || "–", moreIps(d.address).map((t) => h("div", {}, h("small.soft", {}, t)))), h("td.ports", {}, strip(d)), h("td.mono.mac", {}, d.mac || "–"), h("td.room", {}, d.room || "–"), h("td.when", { title: when(d.last_seen) }, live ? h("span.state", {}, t("Connected now")) : lately(d.last_seen)),
      h("td.fold", {}, folds && h("button.round", { "aria-expanded": String(!isFolded(d)), "aria-label": isFolded(d) ? t`Show ${ports(d.port_list.length)}` : t`Hide ${ports(d.port_list.length)}`, title: isFolded(d) ? t`Show ${ports(d.port_list.length)}` : t`Hide ${ports(d.port_list.length)}`, onclick: (e) => { e.stopPropagation(); folded.set(d.id, !isFolded(d)); draw(); } }, ui("down")))),
      (isFolded(d) || picked ? [] : [...d.port_list].sort(byNumber)).map(portRow(d))]; };
  const ask = state.asked === false && !away && !(notSetUp(state.link)) && h("section.card", {}, askGuesses());
  if (!state.devices.length) return [ask, h("div.empty", {}, h("p", {}, t("Nothing identified yet. Connect the first device to the analyzer.")), h("button", { onclick: manyForm }, t("Add several by hand")))].filter(Boolean);
  return [ask, h("div.bar", {}, rooms.length > 1 ? h("div.chips", { role: "group", "aria-label": t("Room") }, chip(null, t("All rooms")), rooms.map((r) => chip(r, r))) : h("span"), h("div.row", {}, state.devices.length > 1 && h("button.choose", { "aria-pressed": String(!!picked), onclick: () => (picked ? endPicking() : startPicking()) }, t("Select")), pick)),
    list.length ? h("div.scroll", {}, h("table.devices", {}, h("thead", {}, h("tr", {}, [["", t("Device")], ["", t("IP address")], ["ports", t("Ports")], ["mac", t("MAC address")], ["room", t("Room")], ["when", t("Last seen")], ["fold", ""]].map(([c, x]) => h("th" + (c && `.${c}`), {}, x)))),
      h("tbody", {}, list.map((d, n) => [sort === "room" && room === null && (!n || list[n - 1].room !== d.room) && h("tr.group", {}, h("td", { colspan: 7 }, d.room || t("No room"))), row(d)]))))
      : h("div.empty", {}, h("p", {}, find ? t`Nothing found for ${find}.` : t("No devices here.")), h("button", { onclick: () => { room = null; setFind(""); } }, t("Show all devices")))].filter(Boolean);
}
// Several devices at once: chosen with Select, or with a click while Cmd or Ctrl is held.
let picked = null, lastPick = null;
const roomsNow = () => [...new Set(state.devices.map((d) => d.room).filter(Boolean))].sort((a, b) => a.localeCompare(b));
function startPicking() { hide(); picked = new Set(); lastPick = null; draw(); }
function endPicking() { picked = null; $("#picked").hidden = true; $("#picked").replaceChildren(); draw(); }
function pickOne(id, through, list) {
  if (!picked) startPicking();
  const at = list.findIndex((d) => d.id === lastPick), to = list.findIndex((d) => d.id === id);
  if (through && at >= 0) for (const d of list.slice(Math.min(at, to), Math.max(at, to) + 1)) picked.add(d.id);
  else if (!picked.delete(id)) picked.add(id);
  lastPick = id; getSelection().removeAllRanges(); draw();
}
// Stays in place while the list is drawn again, so that a room can be typed in peace.
function drawPicked() {
  const box = $("#picked");
  $("#rooms").replaceChildren(...roomsNow().map((r) => h("option", { value: r })));
  if (picked && view !== "devices") { picked = null; box.replaceChildren(); }
  box.hidden = !picked;
  if (!picked) return;
  for (const id of picked) if (!state.devices.some((d) => d.id === id)) picked.delete(id);
  if (!box.firstChild) {
    const change = async (changes) => { const n = picked.size, { undo } = await api("devices/edit", { ids: [...picked], changes }); await refresh(); offerUndo(t`${devices(n)} changed.`, undo); };
    const room = h("input", { list: "rooms", maxlength: 80, placeholder: t("Room"), "aria-label": t("Room") });
    const type = h("select", { "aria-label": t("Type"), onchange: act(async () => { const to = type.value; type.value = ""; await change({ type: to }); }) }, h("option", { value: "" }, t("Set the type…")), state.types.map((x) => h("option", { value: x }, typeName(x))));
    const link = h("select", { "aria-label": t("Connect to…"), onchange: act(async () => { const to = Number(link.value); link.value = ""; if (to) await change({ parent_id: to }); }) });
    box.append(h("strong", { role: "status" }), h("button.link.all", { type: "button", onclick: () => { matching(state.devices).filter((d) => room0(d)).forEach((d) => picked.add(d.id)); draw(); } }, t("Select all")),
      h("form.row", { onsubmit: act(async (e) => { e.preventDefault(); await change({ room: room.value }); room.value = ""; }) }, room, h("button", {}, t("Set room"))), type, link,
      h("button.danger", { type: "button", onclick: act(async () => { const n = picked.size, { undo } = await api("devices/delete", { ids: [...picked] }); endPicking(); await refresh(); offerUndo(n === 1 ? t("1 device was deleted.") : t`${devices(n)} were deleted.`, undo); }) }, t("Delete")),
      h("button.main", { type: "button", onclick: endPicking }, t("Done")));
  }
  const link = box.querySelectorAll("select")[1];
  if (document.activeElement !== link) link.replaceChildren(option("", t("Connect to…")), ...reachable().map((x) => option(x.id, nameOf(x))));
  box.firstChild.textContent = t`${picked.size} selected`;
  box.querySelectorAll("form button, select, .danger").forEach((b) => (b.disabled = !picked.size));
}
const room0 = (d) => room === null || d.room === room;
// Cable colors that can be told apart in the light and the dark theme. The first is the usual one.
const COLORS = { "": ["#0b6b57", "#54c9a9", "Green"], blue: ["#1f63d0", "#74a7ff", "Blue"], red: ["#c62828", "#ff7a70", "Red"], orange: ["#d96b00", "#ffa24d", "Orange"], yellow: ["#c09a00", "#f0d24a", "Yellow"],
  purple: ["#7b3fc4", "#bd93ff", "Purple"], pink: ["#cf3d8c", "#ff8ac4", "Pink"], grey: ["#75827d", "#a3b0ab", "Grey"] };
const colorOf = (c) => { const [light, dark] = COLORS[c] || COLORS[""]; return `light-dark(${light},${dark})`; };
const byNumber = (a, b) => Number(a.number) - Number(b.number);
const folded = new Map(), isFolded = (d) => folded.get(d.id) ?? true;
const groupOf = (d) => state.uplinks.find((g) => g.id === d.uplink_id);
const portAt = (id) => { for (const d of [...state.devices, ...state.uplinks]) for (const p of d.port_list) if (p.id === id) return { d, p }; return null; };
const peerText = (p) => { const at = portAt(p.peer_id); return at ? t`${nameOf(at.d)}, port ${shortPort(at.p)}` : ""; };
const byRouter = (p) => p.reported && t`from ${nameOf([...state.devices].find((x) => x.id === p.report.by) || { name: "MikroTik", facts: {} })}, ${when(p.report.time)}`;
const macOf = (d, p) => p.mac || (d.port_list.length === 1 ? d.mac : null);
const shortPort = (p) => p.number + (p.label ? ` ${p.label}` : "");
const portTitle = (p) => t`Port ${shortPort(p)}` + (p.name && p.name !== p.label ? ` (${p.name})` : "");
const option = (value, label, now) => h("option", { value, selected: String(value) === String(now ?? "") }, label);
const others = (d) => state.devices.filter((x) => x.id !== d?.id).sort((a, b) => nameOf(a).localeCompare(nameOf(b)));
// What a cable can go to: also an uplink group, but not the one a router belongs to, nor the routers in it.
const reachable = (d) => [...state.uplinks.filter((g) => g.id !== d?.id && g.id !== d?.uplink_id), ...others(d).filter((x) => x.uplink_id !== d?.id)];
const isSwitch = (d) => ["switch", "hub", "router", "access point", "voip gateway"].includes(typeOf(d)) || !!d.ports;
function openPanel(...kids) { open = null; marked(); $("#panel").hidden = false; $("#panel").classList.remove("wide"); $("#panel").replaceChildren(...kids.flat(9).filter(Boolean)); $("#panel").scrollTop = 0; if (!matchMedia("(pointer: coarse)").matches) $("#panel").querySelector("input,textarea")?.focus(); }       // on a phone the keyboard would cover half of it
const heading = (title) => h("div.bar", {}, h("h2", {}, title), closer());
const closer = () => h("button.round", { type: "button", onclick: hide, "aria-label": t("Close"), title: t("Close") }, ui("close"));

function addForm(kind) {
  const v = { type: kind, name: "", model: "", ports: "", mac: "", room: "", notes: "", parent_id: "" }, sw = kind === "switch";
  const bind = (key, extra = {}) => h("input", { value: v[key], oninput: (e) => (v[key] = e.target.value), ...extra });
  openPanel(heading(sw ? t("Add a switch") : t("Add a device")), h("form", { onsubmit: act(async (e) => {
      e.preventDefault();
      const body = Object.fromEntries(Object.entries(v).filter(([, x]) => String(x).trim()));
      const { id } = await api("device", body); await refresh(); show(id); }) },
    h("label", {}, t("Name"), bind("name", { required: true, placeholder: sw ? t("for example Bar switch") : "" })),
    h("label", {}, t("Type"), h("select", { onchange: (e) => (v.type = e.target.value) }, option("", t("not set"), v.type), state.types.map((t) => option(t, typeName(t), v.type)))),
    h("label", {}, t("Model"), bind("model", { placeholder: sw ? t("for example TP-Link TL-SG108") : "" })),
    sw && h("label", {}, t("Number of ports"), bind("ports", { type: "number", min: 1, max: 256 })),
    h("label", {}, t("MAC address, if it is on the label"), bind("mac", { placeholder: "50:c7:bf:12:34:56" })),
    h("p.hint", {}, t("With the MAC address, the analyzer recognizes the device when you plug it in later.")),
    h("label", {}, t("Room"), bind("room", { list: "rooms" })),
    h("label", {}, sw ? t("Its uplink goes to") : t("Connected to"), h("select", { onchange: (e) => (v.parent_id = e.target.value) }, option("", t("not set")), reachable().map((x) => option(x.id, nameOf(x))))),
    h("label", {}, t("Notes for you and the AI"), h("textarea", { rows: 3, oninput: (e) => (v.notes = e.target.value) })),
    sw && h("p.hint", {}, t("After adding it, click on a port to connect it to a port of another device.")),
    h("button.main", {}, sw ? t("Add switch") : t("Add device"))));
}

// A list from a spreadsheet, a router or another scanner: a device in each line, with its parts in any order.
const MAC = /\b[\da-f]{2}([:-])[\da-f]{2}(\1[\da-f]{2}){4}\b|\b[\da-f]{4}\.[\da-f]{4}\.[\da-f]{4}\b/i, IP = /\b(?:\d{1,3}\.){3}\d{1,3}\b/;
const COLUMNS = { name: /^(name|device( name)?|host ?name|host|client( name)?|description|назва|ім.я|пристрій|хост)$/i, main_ip: /^ip([ -]?(address|адреса))?$|^ipv4/i, mac: /^mac([ -]?(address|адреса))?$|^(physical|hardware) address$/i, room: /^(room|location|place|кімната|приміщення|місце)$/i, type: /^(type|kind|category|тип)$/i };
function fromList(text) {
  const types = new Map(state.types.flatMap((x) => [[x, x], [typeName(x).toLowerCase(), x]]));
  const bare = (x) => x.trim().replace(/^"(.*)"$/s, "$1").replaceAll('""', '"').trim();
  // A part in quotation marks may hold the sign that separates the parts.
  const cut = (l, by) => l.replace(/"(?:[^"]|"")*"/g, (x) => x.replace(/[,;\t ]/g, (c) => String.fromCharCode(0xe000 + c.charCodeAt(0)))).split(by).map((x) => bare(x.replace(/[\ue000-\ue0ff]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0xe000)))), lines = text.split(/\r?\n/).filter((l) => l.trim());
  // What the command arp -a prints. macOS leaves out the zeros in front, and lists addresses that did not answer or are for groups.
  const arp = lines.map((l) => l.match(/^(\S+) \(([\d.]+)\) at (\S+) /)).filter(Boolean);
  if (arp.length > lines.length / 2) return arp.filter(([, , ip, mac]) => /^[\da-f]{1,2}(:[\da-f]{1,2}){5}$/i.test(mac) && !/^(ff:){5}ff$/i.test(mac) && !/^(22[4-9]|23\d)\./.test(ip)).slice(0, 500)
    .map(([, name, ip, mac]) => ({ name: name === "?" ? "" : name.slice(0, 120), type: "", room: "", main_ip: ip, mac: mac.toLowerCase().split(":").map((x) => x.padStart(2, "0")).join(":") }));
  const by = [/\t/, /;/, /,/, /\s{2,}/].find((x) => x.test(lines[0])), part = (x, what) => x?.match(what)?.[0].toLowerCase() || "";
  // With a first line that says what is in the columns, each part is taken from its column.
  const heads = by ? cut(lines[0], by).map((x) => Object.keys(COLUMNS).find((key) => COLUMNS[key].test(x))) : [], headed = heads.filter(Boolean).length > 1;
  if (headed) return lines.slice(1, 501).map((l) => { const all = cut(l, by), at = (key) => all[heads.indexOf(key)] || "";
    return { name: at("name").slice(0, 120), type: types.get(at("type").toLowerCase()) || "", room: at("room").slice(0, 80), main_ip: part(at("main_ip"), IP), mac: part(at("mac"), MAC) }; });
  // Without one, the first words are the name. Only a room that is in use already is taken as a room, since routers list much else.
  const rooms = new Map(roomsNow().map((r) => [r.toLowerCase(), r]));
  return lines.slice(0, 500).map((l) => {
    const row = { name: "", type: "", room: "", main_ip: part(l, IP), mac: part(l, MAC) }, rest = cut(l.replace(MAC, "\t").replace(IP, "\t"), /\t|;|,|\s{2,}/).filter((x) => /[\p{L}\d]/u.test(x));
    row.name = (rest.shift() || "").slice(0, 120);
    for (const x of rest) { const word = x.toLowerCase(); if (!row.type && types.has(word)) row.type = types.get(word); else if (!row.room && rooms.has(word)) row.room = rooms.get(word); }
    return row; });
}
function manyForm() {
  const empty = () => ({ name: "", type: "", room: "", main_ip: "", mac: "" }), filled = (r) => Object.entries(r).some(([k, v]) => k !== "room" && v);
  let rows = [empty(), empty(), empty()], parent = "";
  const box = h("div.many"), button = h("button.main", {});
  const count = () => { const n = rows.filter(filled).length; button.textContent = n ? t`Add ${devices(n)}` : t("Add"); button.disabled = !n; };
  const paste = (n) => (e) => {
    const text = e.clipboardData.getData("text/plain");
    if (!/\n./.test(text.trim())) return;
    e.preventDefault(); const list = fromList(text); rows = [...rows.slice(0, n).filter(filled), ...list, ...rows.slice(n).filter(filled)]; drawRows();
    toast(t`${devices(list.length)} read from the list. Check them before you add them.`);
  };
  const drawRows = (focus) => {
    box.replaceChildren(...rows.map((r, n) => {
      const field = (key, label, extra = {}) => h("input", { value: r[key], "aria-label": `${label}, ${n + 1}`, placeholder: label, oninput: (e) => { r[key] = e.target.value; count(); }, onpaste: paste(n), ...extra });
      const next = (e) => { if (e.key !== "Enter") return; e.preventDefault(); if (!rows[n + 1]) rows.push({ ...empty(), room: r.room }); else if (!filled(rows[n + 1])) rows[n + 1].room ||= r.room; drawRows(n + 1); };
      return h("div.one", {}, field("name", t("Name"), { maxlength: 120, onkeydown: next }), h("select", { "aria-label": `${t("Type")}, ${n + 1}`, onchange: (e) => { r.type = e.target.value; count(); } }, option("", t("Type"), r.type), state.types.map((x) => option(x, typeName(x), r.type))),
        h("button.round", { type: "button", "aria-label": t("Remove this line"), title: t("Remove this line"), onclick: () => { rows.splice(n, 1); if (!rows.length) rows.push(empty()); drawRows(); } }, ui("close")),
        h("div.more", {}, field("room", t("Room"), { list: "rooms", maxlength: 80 }), field("main_ip", "IP", { class: "mono", maxlength: 45, title: t("IP address") }), field("mac", "MAC", { class: "mono", maxlength: 17, title: t("MAC address") }))); }));
    count(); if (focus != null) box.children[focus]?.querySelector("input").focus();
  };
  openPanel(heading(t("Add several devices")), h("p.soft", {}, t("Press Enter after a name for the next line. It takes over the room. You can also paste a list from a spreadsheet, your router, another scanner or the command arp -a here, one device in each line.")),
    h("form", { onsubmit: act(async (e) => {
      e.preventDefault();
      const { ids, known } = await api("devices", { devices: rows.filter(filled), parent_id: parent ? Number(parent) : null });
      hide(); await refresh(); go("devices"); toast([t`${devices(ids.length)} added.`, known && t`Already there, by MAC address: ${known}.`].filter(Boolean).join(" ")); }) },
      box, h("p", {}, h("button", { type: "button", onclick: () => { rows.push({ ...empty(), room: rows.at(-1)?.room || "" }); drawRows(rows.length - 1); } }, t("Another line"))),
      h("label", {}, t("All connected to"), h("select", { onchange: (e) => (parent = e.target.value) }, option("", t("not set")), reachable().map((x) => option(x.id, nameOf(x))))),
      h("p.hint", {}, t("Each one takes the next free port there.")), button));
  drawRows(0);
}

function contextForm() {
  const id = state.network, n = state.networks.find((x) => x.id === id), asks = state.devices.filter((d) => !d.type && (d.mac || d.notes || d.model)).length;
  const box = h("textarea", { rows: 14, maxlength: 20000, placeholder: t("For example: This is a restaurant. Two TP-Link switches: one behind the bar, one in the office. The MikroTik belongs to the internet provider. All cameras are Hikvision.") });
  box.value = state.context;
  const save = async () => { await api(`network/${id}/context`, { context: box.value }); };
  openPanel(heading(t("Notes for the AI")), h("p", {}, t`Tell the AI what you know about ${n.name}. It reads this with every guess in this network.`),
    h("label", {}, t("Context"), box), h("p.hint", {}, t("What concerns a single device goes into that device's notes. The text is sent to the AI provider chosen in Setup.")),
    h("div.row", {}, h("button.main", { onclick: act(async () => { await save(); toast("Saved. It is used from the next guess on."); }) }, t("Save")),
      asks > 0 && h("button", { onclick: act(async () => { await save(); await api(`network/${id}/guess`, {}); toast(t`Saved. The AI is looking at ${devices(asks)} again.`); }) }, t`Save and guess ${devices(asks)} again`)));
}
$("#context").addEventListener("click", () => { if (state) { drawer(false); contextForm(); } });
$("#ask").addEventListener("click", () => { if (state) { drawer(false); talkForm(); } });

const nextNumber = (d) => { const used = d.port_list.map((p) => Number(p.number)); let n = 1; while (used.includes(n)) n++; return n; };

// ------------------------------------------------------------ what the AI thinks of the whole network
// The few signs of formatting the AI may use, made into elements and never into HTML.
function prose(text) {
  const bold = (s) => s.split(/\*\*(.+?)\*\*/).map((x, n) => (n % 2 ? h("strong", {}, x) : x)), out = [];
  let list = null;
  for (const line of text.split("\n").map((x) => x.trim())) {
    const item = line.match(/^(?:[-*•]|\d+[.)])\s+(.*)/), head = line.match(/^#+\s+(.*)/);
    if (item) { if (!list) out.push(list = h(/^\d/.test(line) ? "ol" : "ul")); list.append(h("li", {}, bold(item[1]))); }
    else if (line) { list = null; out.push(head ? h("h3", {}, bold(head[1])) : h("p", {}, bold(line))); }
  }
  return out;
}
const talkTo = (body) => api(`network/${state.network}/talk`, body);
function talkForm() {
  const box = h("textarea", { rows: 3, maxlength: 4000, "aria-label": t("Your question"), placeholder: t("For example: What happens if the TL-SG108 fails?") });
  const send = act(async (e) => { e?.preventDefault(); const text = box.value.trim(); if (!text) return box.focus(); await talkTo({ text }); box.value = ""; });
  box.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) send(e); });
  openPanel(heading(t("Ask the AI about this network")), h("p.hint", {}, t("It reads the map with all devices, ports, addresses, notes and your notes for the AI, which go to the AI provider chosen in Setup. It only advises and changes nothing.")),
    h("div", { id: "talk", "aria-live": "polite" }), h("form", { onsubmit: send }, h("label", {}, t("Your question"), box), h("div.row", { id: "talkbuttons" })));
  $("#panel").classList.add("wide"); drawTalk();
}
function drawTalk() {
  const at = $("#talk"), k = state.talk;
  if (!at) return;
  const key = JSON.stringify([state.network, k, lang]);
  if (at.dataset.key === key) return;
  const opinion = (label, main) => h("button" + (main ? ".main" : ""), { type: "button", disabled: k.working, onclick: act(() => talkTo({ text: "" })) }, label);
  const last = k.messages.at(-1), waiting = last?.role === "user" && !k.working, grown = at.childElementCount && at.dataset.key;
  at.dataset.key = key;
  at.replaceChildren(...[k.messages.length ? k.messages.map((m) => m.role === "user" ? h("p.said", {}, m.text || t("What do you think of this network?")) : h("div.ai", {}, prose(m.text), h("small.soft", {}, `${when(m.time)}, ${m.by}`)))
      : h("p", {}, opinion(t("Get an opinion on the network"), true)),
    k.working && h("p.soft", {}, t("AI is thinking… This can take a minute.")), k.failed && h("p.bad", {}, say(k.failed)),
    waiting && h("p", {}, h("button", { type: "button", onclick: act(() => talkTo({})) }, t("Try again")))].flat(9).filter(Boolean));
  $("#talkbuttons").replaceChildren(...[h("button.main", { disabled: k.working }, t("Ask")), k.messages.length > 0 && opinion(t("New opinion")),
    k.messages.length > 0 && h("button", { type: "button", onclick: act(() => api(`network/${state.network}/talk/clear`, {})) }, t("Clear"))].filter(Boolean));
  if (grown) [...at.children].filter((x) => x.matches(".said")).at(-1)?.scrollIntoView({ block: "start" });
}

// ------------------------------------------------------------ uplink group
const activate = (group, d) => act(async () => { await api(`uplink/${group}`, { active: d.id }); await refresh(); toast(t`${nameOf(d)} is active now.`); if (open === d.id) drawPanel(true); });
const changeTable = (g) => h("div.scroll", {}, h("table", {}, h("thead", {}, h("tr", {}, [t("Active since"), t("Router"), t("Until")].map((t) => h("th", {}, t)))),
  h("tbody", {}, g.changes.map((c, n) => { const d = state.devices.find((x) => x.id === c.device_id); return h("tr", {}, h("td", {}, when(c.time)), h("td", {}, d ? nameOf(d) : c.name), h("td", {}, n ? when(g.changes[n - 1].time) : t("now"))); }))));
function uplinkForm(id) {
  const g = state.uplinks.find((x) => x.id === id), routers = others().filter((x) => !x.uplink_id && ["router", "modem"].includes(typeOf(x))), rest = others().filter((x) => !x.uplink_id && !routers.includes(x));
  const choices = [...routers, ...rest].map((x) => option(x.id, nameOf(x)));
  if (!g) {
    const v = { active: "", reserve: "" };
    return openPanel(heading(t("Internet uplink")), h("p", {}, t("Routers that stand in for each other share one place at the top of the map. Everything below stays as it is when you switch between them.")),
      h("form", { onsubmit: act(async (e) => { e.preventDefault(); const r = await api("uplink", { members: [v.active, v.reserve].filter(Boolean).map(Number), active: Number(v.active) }); await refresh(); uplinkForm(r.id); }) },
        h("label", {}, t("Active now"), h("select", { required: true, onchange: (e) => (v.active = e.target.value) }, option("", t("choose a router…")), choices)),
        h("label", {}, t("In reserve"), h("select", { onchange: (e) => (v.reserve = e.target.value) }, option("", t("none yet")), choices.map((o) => o.cloneNode(true)))), h("button.main", {}, t("Create uplink group"))));
  }
  const send = (body) => act(async () => { try { await api(`uplink/${id}`, body); } finally { await refresh(); state.uplinks.some((x) => x.id === id) ? uplinkForm(id) : hide(); } });
  const members = g.members.map((m) => state.devices.find((x) => x.id === m)).filter(Boolean);
  openPanel(heading(nameOf(g)),
    members.map((d) => h("div.ai", {}, h("div.row", {}, icon(d), h("button.link", { onclick: () => show(d.id) }, nameOf(d)), h(d.active ? "strong" : "span.soft", {}, d.active ? t("active") : t("reserve"))),
      h("div.row", { style: "margin-top:10px" }, !d.active && h("button.main", { onclick: send({ active: d.id }) }, t("Make active")), h("button", { onclick: send({ remove: d.id }) }, t("Take out"))))),
    h("p.hint", {}, t("The analyzer cannot notice a switch by itself, so press Make active when you change over.")),
    choices.length > 0 && h("label", {}, t("Add a router"), h("select", { onchange: (e) => e.target.value && send({ add: Number(e.target.value) })() }, option("", t("choose…")), choices)),
    h("h3", {}, t("Cables to the rest of the network")), [...g.port_list].sort(byNumber).map((p) => h("p", {}, h("button.link", { onclick: () => portForm(p.id) }, `${portTitle(p)}: ${p.peer_id ? `→ ${peerText(p)}` : t("not connected")}`))),
    h("p.hint", {}, t("One cable stands for the router that is active. If both routers stay plugged in, add a second cable: click on a port of the other device and choose this group and \"Add port\".")),
    h("label", {}, t("Name of the group"), h("input", { value: g.name, maxlength: 120, onchange: (e) => send({ name: e.target.value })() })),
    h("h3", {}, t("Which router was active")), changeTable(g),
    h("p", { style: "margin-top:22px" }, h("button.danger", { onclick: act(async () => { if (confirm(t`Remove the group ${nameOf(g)}? The routers stay, and the active one keeps the cables.`)) { const name = nameOf(g), { undo } = await api(`uplink/${id}/delete`, {}); await refresh(); hide(); offerUndo(t`${name} was deleted.`, undo); } }) }, t("Remove the group"))));
}

// Another entry turns out to be a port of a device that is already there.
function joinForm(id) {
  const d = state.devices.find((x) => x.id === id), hint = state.suggestions[id];
  if (!d) return hide();
  const own = d.port_list.length === 1 ? d.port_list[0] : null, v = { into: hint || "", number: "", label: own?.label || "" }, list = others(d);
  // Its number is kept, unless the other device has that port already.
  const suggest = () => { const x = list.find((y) => y.id === Number(v.into)); v.number = own && x ? (x.port_list.length === 1 && x.port_list[0].auto || !x.port_list.some((y) => y.number === own.number) ? own.number : nextNumber(x)) : ""; };
  suggest();
  const number = h("input", { value: v.number, type: "number", min: 1, oninput: (e) => (v.number = e.target.value) });
  openPanel(heading(t("Move into another device")), h("p", {}, d.mac ? t`${nameOf(d)} (${d.mac}) becomes a port of the device you choose. Its MAC address, IP address, cable connections, notes and history move along, and this entry disappears.` : t`${nameOf(d)} becomes a port of the device you choose. Its number, cable connections, notes and history move along, and this entry disappears.`),
    h("form", { onsubmit: act(async (e) => { e.preventDefault(); const into = Number(v.into); await api(`device/${id}/join`, own ? { into, number: v.number, label: v.label } : { into }); await refresh(); show(into); toast("Moved. The next time you plug into this port, it is recognized as part of this device."); }) },
      h("label", {}, t("It is a port of"), h("select", { required: true, onchange: (e) => { v.into = e.target.value; suggest(); number.value = v.number; } }, option("", t("choose the device…"), v.into), list.map((x) => option(x.id, `${nameOf(x)}${x.mac ? ` (${x.mac})` : ""}`, v.into)))),
      own && [h("label", {}, t("Port number there, counted from left to right"), number), h("label", {}, t("Label, for example WAN (optional)"), h("input", { value: v.label, maxlength: 20, oninput: (e) => (v.label = e.target.value) }))],
      h("div.row", { style: "margin-top:14px" }, h("button.main", {}, t("Move")), h("button", { type: "button", onclick: () => show(id) }, t("Cancel")),
        hint && h("button", { type: "button", onclick: act(async () => { await api(`device/${id}/apart`, { other: hint }); await refresh(); show(id); }) }, t("No, a separate device")))));
}

// Where the cable in one port goes.
function portForm(id) {
  const at = portAt(id);
  if (!at) return hide();
  const { d, p } = at, peer = portAt(p.peer_id), list = reachable(d);
  const again = async () => { await refresh(); portForm(id); };
  const v = { device: peer?.d.id || "", port: peer?.p.id || "" };
  const ports = h("select", { onchange: (e) => (v.port = e.target.value) }), portLabel = h("label", {}, t("Its port"), ports), go = h("button.main", {}, peer ? t("Change connection") : t("Connect"));
  const fill = () => {
    const x = list.find((y) => y.id === Number(v.device));
    portLabel.hidden = !x; go.disabled = !x;
    if (!x) return;
    const all = [...x.port_list].sort(byNumber), max = Number(x.ports) || 0, next = max && nextNumber(x) > max ? null : nextNumber(x);
    const free = all.find((y) => (!y.peer_id && !isWifi(y)) || y.peer_id === p.id);
    v.port = x.id === peer?.d.id ? peer.p.id : free ? free.id : next ? "new" : "";
    ports.replaceChildren(...all.map((y) => h("option", { value: y.id, disabled: !!y.peer_id && y.peer_id !== p.id, selected: y.id === v.port }, portTitle(y) + (y.peer_id && y.peer_id !== p.id ? t`, in use by ${peerText(y)}` : ""))),
      ...(next ? [h("option", { value: "new", selected: v.port === "new" }, t`Add port ${next}`)] : []));
    go.disabled = !v.port;
  };
  const device = h("select", { onchange: (e) => { v.device = e.target.value; fill(); } }, option("", t("choose a device…"), v.device), list.map((x) => option(x.id, nameOf(x), v.device)));
  openPanel(heading(portTitle(p)), h("p", {}, t("On "), h("button.link", { onclick: () => show(d.id) }, nameOf(d))),
    macField(d, p, t("MAC address of this port"), again), portIpField(d, p, t("IP address of this port"), again), p.reported && h("p.hint", {}, t`Recorded address ${byRouter(p)}`), p.side === "wan" && !p.ip && !p.uplinks && h("p.hint", {}, t("This port leads towards the internet. Its real IP address is not recorded: the analyzer only sees it when the device keeps using it on this cable.")),
    p.uplinks && h("div", {}, h("h3", {}, t("IP address of this port behind each router")), p.uplinks.map((u) => { const r = state.devices.find((x) => x.id === u.id);
      return h("label", {}, `${nameOf(r)} (${u.active ? t("active") : t("reserve")})`, h("input.mono", { value: u.ip, maxlength: 45, placeholder: t("not known"), onchange: act(async (e) => { try { await api(`port/${id}/uplink`, { device: u.id, ip: e.target.value }); } finally { await again(); } }) })); }),
      h("p.hint", {}, t("The dashboard shows the one that belongs to the active router."))),
    h("div.ai", {}, peer ? [h("strong", {}, t("Connected to ")), h("button.link", { onclick: () => portForm(peer.p.id) }, peerText(p)), h("div.row", { style: "margin-top:10px" }, h("button", { onclick: act(async () => { await api(`port/${id}/disconnect`, {}); await again(); }) }, t("Disconnect"))),
      macField(peer.d, peer.p, t`MAC address of ${nameOf(peer.d)}`, again), portIpField(peer.d, peer.p, t`IP address of ${nameOf(peer.d)}`, again),
      h("div.swatches", { role: "group", "aria-label": t("Cable color") }, h("span.soft", {}, t("Cable color")), Object.entries(COLORS).map(([c, [, , name]]) => h("button", { type: "button", title: t(name), "aria-label": t(name), "aria-pressed": String(c === (p.color || "")), style: `background:${colorOf(c)}`, onclick: act(async () => { await api(`port/${id}/color`, { color: c }); await again(); }) })))] : h("strong", {}, isWifi(p) ? t("Wireless") : t("Not connected"))),
    isWifi(p) && !peer ? h("p.hint", {}, t("This is a wireless card, so it needs no cable.")) : list.length ? h("form", { onsubmit: act(async (e) => { e.preventDefault(); await api(`port/${id}/connect`, { device: Number(v.device), port: v.port === "new" ? "new" : Number(v.port) || null }); await again(); }) },
      h("label", {}, peer ? t("Connect to a different device") : t("Connect to device"), device), portLabel, h("p.hint", {}, t("Each port takes one cable. Ports in use cannot be chosen.")), go) : h("p.hint", {}, t("There is no other device in this network yet.")),
    h("label", { style: "margin-top:26px" }, t("Number, counted from left to right"), h("input", { value: p.number, type: "number", min: 1, onchange: act(async (e) => { try { const r = await api(`port/${id}`, { number: e.target.value }); id = r.id || id; } finally { await again(); } }) })),
    h("label", {}, t("Label, for example WAN (optional)"), h("input", { value: p.label, maxlength: 20, onchange: act(async (e) => { await api(`port/${id}`, { label: e.target.value }); await again(); }) })));
  fill();
  if (peer) device.blur();
}

// The MAC address of a port, with the addresses that are not on the map yet to choose from.
function macField(d, p, label, done) {
  const mac = macOf(d, p) || "", recorded = mac && (p.first_seen || d.first_seen);
  const list = `macs${p.id}`, free = state.devices.flatMap((x) => x.router?.entries || []).filter((e) => !hasMac(e.mac));
  const save = act(async (e) => {
    try {
      if (!recorded || confirm(t`The analyzer recorded ${mac} for this port. If you change it, the analyzer will not recognize this port by that address anymore. Change it?`)) await api(`port/${p.id}`, { mac: e.target.value });
    } finally { await done(); }
  });
  return h("label", {}, label, h("input.mono", { value: mac, maxlength: 23, list, placeholder: t("not known"), onchange: save }),
    h("datalist", { id: list }, free.map((e) => h("option", { value: e.mac }, [e.ip, e.name || e.vendor].filter(Boolean).join(", ")))));
}
const hasMac = (mac) => state.devices.some((x) => x.mac === mac || x.port_list.some((p) => p.mac === mac));

// The ports of the device itself: seen by the Pi or typed in.
function portGroup(d) {
  const redraw = async () => { await refresh(); if (open === d.id) drawPanel(true); };
  const job = (path, body = {}) => act(async () => { try { await api(path, body); } finally { await redraw(); } });
  const v = { number: "", label: "", mac: "" }, rows = [...d.port_list].sort(byNumber).map((p) => [
    h("div", {}, ["number", "label"].map((key) => h("input", { value: p[key], ...(key === "number" ? { type: "number", min: 1 } : { maxlength: 20, placeholder: t("Label") }), "aria-label": key === "number" ? t`Number of port ${p.number}` : t`Label of port ${p.number}`,
      onchange: act(async (e) => { try { await api(`port/${p.id}`, { [key]: e.target.value }); } finally { await redraw(); } }) }))),
    h("div", {}, h("span.mono", {}, macOf(d, p) || t("no MAC address")), h("br"), h("small.soft", {}, [p.name, portIp(d, p), byRouter(p), p.last_seen && t`plugged in ${when(p.last_seen)}`].filter(Boolean).join(", ")), (p.name || p.last_seen || p.ip) && h("br"),
      h("button.link", { type: "button", onclick: () => portForm(p.id) }, p.peer_id ? `→ ${peerText(p)}` : t("Connect…"))),
    h("div.row", {}, p.first_seen && p.mac && p.mac !== d.mac && h("button", { title: t("This address belongs to a different device"), onclick: job(`port/${p.id}/separate`) }, t("Separate")), d.port_list.length > 1 && h("button", { "aria-label": t`Remove port ${p.number}`, onclick: job(`port/${p.id}/delete`) }, t("Remove")))]);
  return h("details", { open: true }, h("summary", {}, t("Its ports") + (d.port_list.length ? ` (${d.port_list.length})` : "")),
    h("p.hint", {}, t("Click on a connection to change it. A port you plug the analyzer into is added here once, with its MAC address if it has its own.")),
    rows.length > 0 && h("div.portlist", {}, rows),
    h("form.portlist", { style: "margin-top:10px", onsubmit: act(async (e) => { e.preventDefault(); await api(`device/${d.id}/port`, v); await redraw(); }) },
      h("div", {}, h("input", { "aria-label": t("Number of the new port"), placeholder: String(nextNumber(d)), type: "number", min: 1, oninput: (e) => (v.number = e.target.value) }), h("input", { "aria-label": t("Label of the new port"), placeholder: t("Label"), maxlength: 20, oninput: (e) => (v.label = e.target.value) })), h("input", { "aria-label": t("MAC address of the new port"), placeholder: t("MAC address, if known"), oninput: (e) => (v.mac = e.target.value) }), h("button", {}, t("Add port"))),
    joinPick(d, redraw));
}
function joinPick(d, redraw) {
  const same = others(d);
  return same.length > 0 && h("label", {}, d.cards ? t("Is another entry a network card of this device?") : t("Is another entry a port of this device?"), h("select", { onchange: act(async (e) => {
      const x = same.find((y) => y.id === Number(e.target.value)); e.target.value = "";
      if (x && confirm(t`Join ${nameOf(x)} (${x.mac || t("no MAC address")}) into ${nameOf(d)}? Its MAC address becomes a port, and its notes and history move here.`)) { await api(`device/${x.id}/join`, { into: d.id }); await redraw(); } }) },
      option("", t("choose the entry to join…")), same.map((x) => option(x.id, `${nameOf(x)}${x.mac ? ` (${x.mac})` : ""}`))));
}

// A computer can have several network cards, wired or Wi-Fi. Each is a port with an IP and a MAC address of its own.
function cardFields(d) {
  const redraw = async () => { await refresh(); if (open === d.id) drawPanel(true); };
  const job = (path, body = {}) => act(async () => { try { await api(path, body); } finally { await redraw(); } });
  const cards = [...d.port_list].sort(byNumber), all = [d.address, ...d.address.more].filter((x) => x.ip);
  return h("div", {}, h("h3", {}, t`Network cards (${cards.length})`),
    h("p.hint", {}, t("Each card has its own IP and MAC address. They are filled in when the analyzer finds them. You can change them, and what you enter stays when the device is plugged in again.")),
    cards.map((p) => h("div.netcard", {},
      h("div.row", {}, h("strong", {}, t`Card ${p.number}`), h("input", { value: p.label, maxlength: 20, placeholder: "Ethernet, Wi-Fi…", "aria-label": t`Label of card ${p.number}`, onchange: (e) => job(`port/${p.id}`, { label: e.target.value })() }),
        cards.length > 1 && h("button", { "aria-label": t`Remove card ${p.number}`, onclick: (e) => { if (!(p.ip || p.mac || p.peer_id) || confirm(t`Remove card ${p.number} with its addresses and its cable?`)) job(`port/${p.id}/delete`)(e); } }, t("Remove"))),
      h("div.pair", {}, portIpField(d, p, t("IP address"), redraw), macField(d, p, t("MAC address"), redraw)),
      h("div.row", {}, isWifi(p) && !p.peer_id ? h("span.soft", {}, t("Wireless")) : h("button.link", { type: "button", onclick: () => portForm(p.id) }, p.peer_id ? `→ ${peerText(p)}` : t("Connect…")),
        p.first_seen && p.mac && p.mac !== d.mac && h("button.link", { title: t("This address belongs to a different device"), onclick: job(`port/${p.id}/separate`) }, t("It is a different device"))),
      (p.last_seen || p.reported) && h("small.soft", {}, [p.name, byRouter(p), p.last_seen && t`plugged in ${when(p.last_seen)}`].filter(Boolean).join(", ")))),
    h("div.row", { style: "margin-top:12px" }, h("button", { onclick: job(`device/${d.id}/port`, { card: true }) }, t("Add network card")), h("button", { onclick: job(`device/${d.id}/port`, { card: true, label: "Wi-Fi" }) }, t("Add Wi-Fi card"))),
    all.length > 1 && h("label", {}, t("Address shown first"), h("select", { onchange: (e) => job(`device/${d.id}`, { main_ip: e.target.value })() }, option("", t("Automatic"), d.main_ip), all.map((x) => option(x.ip, withSide(x), d.main_ip)))),
    joinPick(d, redraw));
}

// ------------------------------------------------------------ the address list of a MikroTik
const HOW = { lease: "DHCP lease", "old lease": "earlier DHCP lease, not connected now", arp: "seen on the network", answered: "answered the analyzer" };
// The network of the router, such as 192.168.88.0/24, to keep its service and the login to that.
function lanOf(d) {
  const { server, mask } = d.facts.dhcp_server || {}, num = (ip) => ip.split(".").reduce((n, x) => n * 256 + Number(x), 0);
  if (!server || !mask) return "";
  const m = num(mask), base = Number(BigInt(num(server)) & BigInt(m));
  return `${[24, 16, 8, 0].map((b) => Math.floor(base / 2 ** b) % 256).join(".")}/${m.toString(2).split("1").length - 1}`;
}
// The device this entry most likely is: the one the owner gave this address, or the one drawn at that port of the router, if nothing else is there.
function likely(d, e, unknown) {
  const named = state.devices.filter((x) => x.id !== d.id && !x.mac && x.main_ip === e.ip);
  if (named.length === 1) return named[0];
  const at = d.port_list.find((p) => e.port && p.number === e.port), peer = at && portAt(at.peer_id);
  return peer && !peer.p.mac && !["switch", "hub"].includes(typeOf(peer.d)) && !state.uplinks.includes(peer.d) && unknown.filter((x) => x.port === e.port).length === 1 ? peer.d : null;
}
function routerBox(d) {
  const r = d.router || {}, redraw = async () => { await refresh(); if (open === d.id) drawPanel(true); };
  const job = (name, body = () => ({}), busy) => act(async (e) => { e.preventDefault(); const b = e.submitter || e.currentTarget; b.disabled = true; if (busy) b.textContent = busy; try { await api(`router/${d.id}/${name}`, body()); } finally { await redraw(); } });
  const v = { user: r.user || "jackfield", password: "" };
  const unknown = (r.entries || []).filter((e) => !hasMac(e.mac)), here = state.live?.device?.id === d.id, lan = lanOf(d), limit = lan && ` address=${lan}`;
  return h("details", { open: true }, h("summary", {}, t("Addresses in its network")),
    h("p.hint", {}, t("When the analyzer gets an address from this router, it asks all addresses in the router's network who is there, and fills in the known devices by MAC address. Devices that are switched off do not answer.")),
    r.swept && h("p", {}, t`Asked ${r.swept.network}, ${when(r.swept.time)}: ${r.swept.count} devices answered.`),
    r.user && r.error && h("p.bad", {}, say(r.error)),
    r.time && h("p", {}, t`Read from the router ${when(r.time)}.`),
    unknown.length > 0 && [h("h3", {}, t`Not on your map yet (${unknown.length})`), h("p.hint", {}, t("Say which device each one is. Its MAC address is then saved, and the address follows by itself. To tell them apart, switch one on or off and search again.")),
      unknown.map((e) => { const guess = likely(d, e, unknown), pick = h("select", { "aria-label": t`Which device is ${e.ip}?` }, option("new", t("A new device"), guess ? null : "new"), others(d).map((x) => option(x.id, nameOf(x), guess?.id)));
        return h("div.lease", {}, h("span.mono", {}, e.ip), " ", h("strong", {}, e.name), h("br"), h("small.soft", {}, [h("span.mono", {}, e.mac), ", ", [e.vendor || (parseInt(e.mac[1], 16) & 2 ? t("random address") : ""), t(HOW[e.how]), e.time && when(e.time), e.port && t`port ${e.port}`].filter(Boolean).join(", ")]),
          h("div.row", {}, pick, h("button", { type: "button", onclick: job("assign", () => ({ mac: e.mac, device: pick.value === "new" ? "new" : Number(pick.value) })) }, t("Save")))); })],
    h("div.row", {}, h("button", { type: "button", disabled: !here, title: here ? "" : t("Connect the analyzer to this router first."), onclick: act(async (e) => { e.currentTarget.disabled = true; await api("again", {}); toast(t("Searching. New devices appear here within 15 seconds.")); }) }, t("Search again")), r.user && h("button", { type: "button", disabled: !here, title: here ? "" : t("Connect the analyzer to this router first."), onclick: job("read", undefined, t("Reading…")) }, t("Read now"))),
    away ? h("p.hint", {}, t("The login can only be entered on the Mac.")) : h("details", { open: !!(r.user && r.error) }, h("summary", {}, r.user ? t`Login: ${r.user}` : t("With the password of the router (optional)")),
      h("p.hint", {}, t("With a login the dashboard also reads the address list of the router itself, which can include devices that are off. It never changes the router.")),
      h("form", { onsubmit: job("login", () => v) },
        h("label", {}, t("User name in the router"), h("input", { value: v.user, maxlength: 60, autocomplete: "off", oninput: (e) => (v.user = e.target.value) })),
        h("label", {}, t("Password"), h("input", { type: "password", autocomplete: "new-password", placeholder: r.user ? t("saved, leave empty to keep it") : "", oninput: (e) => (v.password = e.target.value) })),
        h("p.hint", {}, t("The password stays in the Keychain of this Mac. The analyzer does not get to see it.")),
        h("div.row", {}, h("button.main", {}, t("Save login")), r.user && h("button", { type: "button", onclick: job("forget") }, t("Forget login")))),
      h("p.hint", {}, t("The router needs a user who may only read, and its encrypted API turned on. In WinBox open New Terminal and enter these lines, with a password of your own:")),
      h("pre", {}, `/user group add name=jackfield policy=read,api\n/user add name=jackfield group=jackfield password="YOUR-PASSWORD"${limit}\n/ip service set api-ssl disabled=no${limit}`)));
}

// ------------------------------------------------------------ the addresses of a device
// Whatever connects two networks has one address in each. The WAN side need not be a port: it may be a SIM card.
function addressFields(d) {
  const save = (path, body) => act(async () => { try { await api(path, body); } finally { await refresh(); if (open === d.id) drawPanel(true); } })();
  const set = (key) => (value) => save(`device/${d.id}`, { [key]: value }), f = d.found;
  const all = [d.address, ...d.address.more, ...f.all].filter((x, n, l) => x.ip && l.findIndex((y) => y.ip === x.ip) === n);
  const first = (text) => all.length > 1 && h("label", {}, t("Address shown first"), h("select", { onchange: (e) => set("main_ip")(e.target.value) }, option("", text, d.main_ip), all.map((x) => option(x.ip, withSide(x), d.main_ip))));
  const hint = h("p.hint", {}, t("Filled in when the analyzer finds it. You can change it, and what you enter stays when the device is plugged in again."));
  if (!d.sides) return [ipField(t("IP address"), d.address.ip, f.ip, set("main_ip")), hint, first(t("Automatic"))];
  // Behind an uplink group the address depends on the router that is active, so it is kept for each of them.
  const port = d.port_list.find((p) => p.side === "wan" && p.uplinks), active = port?.uplinks.find((u) => u.active);
  return [h("div.pair", {},
    active ? ipField(t("WAN address"), active.ip, active.found, (ip) => save(`port/${port.id}/uplink`, { device: active.id, ip })) : ipField(t("WAN address"), d.wan_ip || f.wan, f.wan, set("wan_ip")),
    ipField(t("LAN address"), d.lan_ip || f.lan, f.lan, set("lan_ip"))),
    h("label.check", {}, h("input", { type: "checkbox", checked: !!d.wan_dynamic, onchange: (e) => set("wan_dynamic")(e.target.checked ? "1" : "") }), t("The WAN address is dynamic, it changes from time to time")),
    active && h("p.hint", {}, t`This is the WAN address behind ${nameOf(state.devices.find((x) => x.id === active.id))}, the active router.`),
    h("p.hint", {}, t("WAN is the side towards the internet, LAN the device's own network.")), hint, first(t("Automatic, WAN if known"))];
}
// An address as real text. Typing the recorded one again, or the button, goes back to what the Pi records.
function ipField(label, value, found, save) {
  const set = (v) => save(v.trim() === found ? "" : v);
  return h("div", {}, h("label", {}, label, h("input.mono", { value: value || "", maxlength: 45, placeholder: t("not known"), onchange: (e) => set(e.target.value) })),
    found && value !== found && h("button.link.back", { type: "button", onclick: () => set(found) }, t`Back to the recorded ${found}`));
}
const portIpField = (d, p, label, done) => !d.members && !p.uplinks && ipField(label, p.ip, p.found_ip, (ip) => act(async () => { try { await api(`port/${p.id}`, { ip }); } finally { await done(); } })());

// ------------------------------------------------------------ details panel
function show(id) { if (state.uplinks.some((g) => g.id === id)) return uplinkForm(id); if (open !== id) tab = "about"; open = id; drawPanel(true); }
const marked = () => document.querySelectorAll("[data-device]").forEach((e) => e.setAttribute("aria-selected", String(Number(e.dataset.device) === open)));
function hide() { open = null; marked(); $("#panel").hidden = true; setTimeout(renew, 300); }
function drawPanel(fresh) {
  const panel = $("#panel"), d = state.devices.find((x) => x.id === open);
  if (!d) return hide();
  // Typing must survive live updates: while a field is being edited only the rest is refreshed.
  const editing = !fresh && panel.contains(document.activeElement) && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName);
  if (editing) { panel.querySelector(".about")?.replaceWith(aiBox(d)); return; }
  const save = (key) => act(async (e) => { await api(`device/${d.id}`, { [key]: e.target.value }); });
  const field = (label, key, extra = {}) => h("label", {}, label, h("input", { value: d[key], onchange: save(key), ...extra }));
  const f = d.facts;
  const notes = h("textarea", { rows: 3, placeholder: t("Anything you know: label on the case, where the cable goes…"), onchange: save("notes") }); notes.value = d.notes;
  const last = state.sessions.find((s) => s.device_id === d.id), mine = new Set([d.mac, ...d.port_list.map((x) => x.mac)]), behind = (last?.findings?.others || []).filter((o) => !mine.has(o.mac));
  const text = (v) => (v == null || v === "" ? null : typeof v !== "object" ? String(v) : Array.isArray(v) ? v.map(text).join(", ") : Object.entries(v).map(([k, x]) => `${k}: ${text(x)}`).join("\n"));
  const line = (k, v, mono) => (v = text(v)) && [h("dt", {}, k), h("dd" + (mono ? ".mono" : ""), { style: "white-space:pre-wrap" }, v)];
  const at = panel.dataset.at === `${d.id} ${tab}` ? panel.scrollTop : 0, tabs = { about: t("Overview"), ports: d.cards ? t("Network cards") : t("Ports and addresses"), found: t("Recorded") };
  const sheet = (key, ...kids) => tab === key && kids;
  panel.hidden = false; panel.classList.remove("wide"); marked();
  panel.replaceChildren(...[
    h("div.head", {}, h("div.bar", {}, h("div.name", {}, tile(d), h("div", {}, h("h2", {}, nameOf(d)), h("small", {}, seenNow(d) ? h("span.state", {}, t("Connected now")) : about(d)))), closer()),
      h("div.tabs", { role: "tablist" }, Object.entries(tabs).map(([key, label]) => h("button", { type: "button", role: "tab", "aria-selected": String(key === tab), onclick: () => { tab = key; drawPanel(true); } }, label)))),
    sheet("about",
    state.suggestions[d.id] && h("p", {}, h("button", { onclick: () => joinForm(d.id) }, t`Is this a port of ${nameOf(state.devices.find((x) => x.id === state.suggestions[d.id]))}?`)),
    d.uplink_id && h("div.ai", {}, h("p", {}, h("strong", {}, d.active ? t("The active router") : t("A reserve router")), t(" of "), h("button.link", { onclick: () => uplinkForm(d.uplink_id) }, nameOf(groupOf(d))), "."),
      !d.active && h("button.main", { onclick: activate(d.uplink_id, d) }, t("Make active"))),
    aiBox(d),
    field(t("Name"), "name", { placeholder: d.guess?.name || "" }), field(t("Model"), "model", { placeholder: f.switch?.model || f.neighbor?.model || d.guess?.model || "" }),
    h("label", {}, t("Type"), h("select", { onchange: save("type") }, h("option", { value: "" }, d.guess ? t`as guessed (${typeName(d.guess.type)})` : t("not set")), state.types.map((t) => h("option", { value: t, selected: t === d.type }, typeName(t))))),
    h("label", {}, t("Notes for you and the AI"), notes),
    field(t("Room"), "room", { list: "rooms" }), 
    h("p", { style: "margin-top:28px" }, h("button.danger", { onclick: act(async () => { const name = nameOf(d), { undo } = await api(`device/${d.id}/delete`, {}); hide(); await refresh(); offerUndo(t`${name} was deleted.`, undo); }) }, t("Delete device")))),
    sheet("ports",
    d.cards ? cardFields(d) : addressFields(d),
    isSwitch(d) && [field(t("Number of ports"), "ports", { type: "number", min: 1, max: 256, placeholder: f.switch?.ports || f.neighbor?.ports || "", onchange: act(async (e) => { await api(`device/${d.id}`, { ports: e.target.value }); await refresh(); drawPanel(true); }) })],
    !d.cards && portGroup(d),
    (d.router || /mikrotik|routerboard/i.test([f.vendor, f.neighbor?.platform].join())) && routerBox(d),
    !d.cards && !d.first_seen && !f.unmanaged && field(t("MAC address"), "mac", { value: d.mac || "", placeholder: t("from the label, if there is one") }),
    others(d).length > 0 && h("p", {}, h("button", { onclick: () => joinForm(d.id) }, t("This is a port of another device…")))),
    sheet("found",
    d.first_seen && d.mac ? h("dl", {}, line(t("MAC address"), d.mac, true), line(t("Vendor"), f.vendor || (f.random_mac ? t("none, the address is random") : t("unknown"))), line(t("Hostname"), f.hostname),
      Object.entries(f.ips || {}).map(([ip, src], n) => [h("dt", {}, n ? "" : t("IP addresses")), h("dd", {}, h("span.mono", {}, ip), h("small.soft", {}, " " + (t(SOURCES[src] || src))))]),
      line(t("Neighbor data"), f.neighbor), line(t("Switch"), f.switch), line(t("Its network"), f.dhcp_server), line(t("Open ports"), f.open_ports), line(t("Web pages"), f.web), line(t("Banners"), f.banners), line("UPnP", f.upnp), line(t("Services"), f.services), line(t("Details"), f.mdns_details),
      line(t("DHCP class"), f.dhcp_vendor_class), line(t("DHCP options"), f.dhcp_fingerprint, true), line(t("First seen"), when(d.first_seen)), line(t("Last seen"), when(d.last_seen))) : d.facts.unmanaged ? h("p.soft", {}, [t("Assumed, because several devices answered through one cable. A switch like this has no address, so its brand and model cannot be detected."), f.link && t`Link: ${say(f.link)}.`, t`Last seen: ${when(d.last_seen)}.`].filter(Boolean).join(" ")) : h("p.soft", {}, t("Added by hand, never connected to the analyzer.")),
    behind.length ? [h("h3", {}, t`Seen behind it (${behind.length})`), behind.map((o) => { const known = state.devices.find((x) => x.mac === o.mac || x.port_list.some((y) => y.mac === o.mac));
      return h("p.row", { style: "margin:7px 0" }, h("span", { style: "flex:1;min-width:0" }, known ? nameOf(known) : o.hostname || o.vendor || t("Unknown"), h("br"), h("small.mono.soft", {}, [o.ip, o.mac].filter(Boolean).join("  "))),
        known ? h("button", { onclick: () => show(known.id) }, t("Open")) : h("button", { onclick: act(async () => { await api(`session/${last.id}/adopt`, { mac: o.mac }); }) }, t("Add to map"))); })] : "")].flat(9).filter(Boolean));
  panel.dataset.at = `${d.id} ${tab}`; panel.scrollTop = at;
}
function aiBox(d) {
  const g = d.guess, busy = d.guess_state === "working", failed = d.guess_state.startsWith("failed: ") && say(d.guess_state.slice(8));
  return h("div.ai.about", {}, g ? [h("strong", {}, t`AI guess: ${g.name}`), h("p.soft", {}, [typeName(g.type), g.manufacturer, g.model, t`${t(g.confidence)} confidence`].filter(Boolean).join(", ")), h("p", {}, g.reasoning), g.question && h("p", {}, h("strong", {}, t("It would help to know: ")), g.question)] : h("p", {}, busy ? "" : t("No AI guess yet.")),
    failed && h("p.bad", {}, failed),
    h("div.row", {}, h("button", { disabled: busy, onclick: act(() => api(`device/${d.id}/guess`, {})) }, busy ? t("AI is thinking…") : g ? t("Guess again") : t("Ask the AI")),
      g && !busy && (d.name !== g.name || d.type !== g.type) && h("button", { onclick: act(async () => { await api(`device/${d.id}`, { name: g.name, type: g.type }); drawPanel(true); }) }, t("Use this"))),
    g && h("small.soft", {}, g.by));
}

// ------------------------------------------------------------ map
// Sizes are multiples of 8, the grid on which map.js lays the cables.
const W = 192, H = 72, GX = 32, MAPPED = 8;
const PAD = 16, HEAD = 40, WIRE = 32;
const membersOf = (d) => (d.members || []).map((m) => state.devices.find((x) => x.id === m)).filter(Boolean);
// The note above the devices without a cable, in two lines on a narrow map or a phone.
const hintLines = (text, narrow) => (narrow ? text.match(/.{1,58}(?=\s|$)/g).map((x) => x.trim()) : [text]);
// One line for each address of a device, so that a router shows both its WAN and its LAN side.
function addressLines(d) {
  const a = d.address, lines = [a, ...a.more].filter((x) => x.ip), side = (x) => x.side === "wan";
  if (!lines.some(side) && (a.dynamic || a.wan_unknown)) lines.unshift({ side: "wan", note: a.dynamic ? t("dynamic") : t("not recorded") });
  return lines.length ? lines.slice(0, d.cards ? MAPPED : 4) : [{ ip: d.mac || "" }];
}
const rowsOf = (d) => { const n = d.port_list.length; return n ? 8 + 16 * Math.min(n, MAPPED + 1) : 0; };
const above = (d) => (d.members ? HEAD + Math.max(H, ...membersOf(d).map(tall)) + WIRE : H + 16 * (addressLines(d).length - 1));     // height over the port rows
const tall = (d) => above(d) + rowsOf(d);
const wide = (d) => (d.members ? Math.max(1, d.members.length) * (W + GX) - GX + 2 * PAD : W);
// The box a device is drawn in: its own, or that of its uplink group.
const boxId = (id) => state.devices.find((d) => d.id === id)?.uplink_id || id;
// Where a cable can reach a port: at its row on the left and right, or at the top and bottom of the box.
function sitesOf(d, p, index) {
  const y = above(d) + 8 + 16 * Math.min(index, MAPPED), w = wide(d), hidden = index >= MAPPED, one = d.port_list.length === 1, sites = [];
  for (const side of ["left", "right"]) sites.push({ side, x: side === "left" ? 0 : w, y, plain: !hidden });
  for (const side of ["top", "bottom"]) for (let x = w / 2 - 64; x <= w / 2 + 64; x += 32) sites.push({ side, x, y: side === "top" ? 0 : tall(d), plain: one, price: Math.abs(x - w / 2) / 16 + (one ? 0 : 3) });
  return sites;
}
function boxOf(d) {
  const ports = {}, rows = (x) => [...x.port_list].sort(byNumber);
  rows(d).forEach((p, n) => (ports[p.id] = sitesOf(d, p, n)));
  // A cable of one router in the group goes in at the side of the group next to it, else from above.
  membersOf(d).forEach((m, k, all) => rows(m).forEach((p, n) => {
    const y = HEAD + above(m) + 8 + 16 * Math.min(n, MAPPED), left = PAD + k * (W + GX), list = [];
    if (!k) list.push({ side: "left", x: 0, y, inner: [PAD, 0], plain: n < MAPPED });
    if (k === all.length - 1) list.push({ side: "right", x: wide(d), y, inner: [-PAD, 0], plain: n < MAPPED });
    if (!list.length) list.push(...[64, 128, 160].map((x) => ({ side: "top", x: left + x, y: 0, inner: [0, HEAD] })));
    ports[p.id] = list;
  }));
  return { id: d.id, w: wide(d), h: tall(d), parent: boxId(d.parent_id), group: !!d.members, ports };
}
let arranged = { key: "" };
function layout() {
  const all = [...state.uplinks, ...state.devices.filter((d) => !d.uplink_id)], cables = [];
  for (const d of [...state.uplinks, ...state.devices]) for (const p of d.port_list) {
    const o = portAt(p.peer_id);
    if (o && p.id < o.p.id && boxId(o.d.id) !== boxId(d.id)) cables.push({ id: p.id, a: boxId(d.id), pa: p.id, b: boxId(o.d.id), pb: o.p.id, up: p.side === "wan" && o.p.side !== "wan" ? "b" : o.p.side === "wan" && p.side !== "wan" ? "a" : null });
  }
  const boxes = all.map(boxOf), key = JSON.stringify([boxes, cables]);
  if (arranged.key !== key) arranged = { key, ...arrange(boxes, cables) };       // the same picture is not worked out twice
  const at = new Map(all.map((d) => [d.id, { ...arranged.at.get(d.id), d }]));
  for (const g of [...at.values()].filter((p) => p.d.members)) membersOf(g.d).forEach((d, k) => at.set(d.id, { x: g.x + PAD + k * (W + GX), y: g.y + HEAD, d, inside: g }));
  return { ...arranged, at };
}
const cut = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
let dragging = false, missed = false, mapView = null, tapped = false;       // missed: something changed during a movement
const settled = () => { dragging = false; if (missed) draw(); };
// For buttons anywhere on the page.
let mapLook = null;
const zoomIn = () => mapLook?.zoom(1.4), zoomOut = () => mapLook?.zoom(1 / 1.4), wholeMap = () => mapLook?.all();
function drawMap() {
  const { at, width, height, line, wires } = layout(), byFinger = matchMedia("(pointer: coarse)").matches;
  let held = null, look = null;
  // A box is dragged at once with a mouse. A finger has to hold it first, because it also moves the map.
  const grab = (g, p) => {
    g.addEventListener("pointerdown", (e) => { tapped = e.pointerType === "touch"; if (tapped) held = { g, p }; else drag(e, $("#map"), g, p, at, look); });
    g.addEventListener("click", (e) => { if (!tapped) return; const port = Number(e.target.closest("[data-port]")?.dataset.port); port ? portForm(port) : show(p.d.id); });
    return g; };
  const css = `text{font:13px Onest,-apple-system,system-ui,sans-serif;fill:light-dark(#14213a,#eef1f6)}.h{font-weight:600}.g{font-weight:400;font-style:italic}.q{font:11px Onest,-apple-system,system-ui,sans-serif}.s{font-size:11px;fill:light-dark(#5b667a,#9dabc1)}.m{font:11px ui-monospace,Menlo,monospace;fill:light-dark(#5b667a,#9dabc1)}.b{fill:light-dark(#fff,#1a273c);stroke:light-dark(#c3cad4,#3b4d69)}.n{cursor:grab}.t .b{stroke:light-dark(#1b578f,#8fc1f2);stroke-width:3}.d{stroke:light-dark(#c3cad4,#3b4d69)}.w{fill:none;stroke:light-dark(#0b6b57,#54c9a9);stroke-width:2}.k{fill:none;stroke:transparent;stroke-width:12}.c{cursor:pointer}.c:hover .w{stroke-width:3}.o{fill:light-dark(#0b6b57,#54c9a9)}.r text,.r path{opacity:.6}.v{fill:none;stroke:light-dark(#97a2b3,#62748f);stroke-width:1.4}.p{cursor:pointer}.p rect{fill:transparent}.p:hover text,.p:focus text{fill:light-dark(#1b578f,#8fc1f2);font-weight:600}.i{fill:none;stroke:light-dark(#1b578f,#8fc1f2);stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}.held .b{stroke:light-dark(#1b578f,#8fc1f2);stroke-width:3}.live .b{stroke:light-dark(#14804a,#46d98a);stroke-width:2.5}`;
  const live = state.sessions.find((s) => s.id === state.link.cable)?.device_id;
  const portRows = (d) => { const top = above(d); return [[...d.port_list].sort(byNumber).slice(0, MAPPED).map((x, n) => h("g.p", { "data-port": x.id, tabindex: 0, role: "button", "aria-label": `${nameOf(d)}, ${portTitle(x)}`, onkeydown: (e) => { if (e.key === "Enter") { e.stopPropagation(); portForm(x.id); } } },
          h("rect", { x: 2, y: top + n * 16, width: wide(d) - 4, height: 16 }), h("text.s", { x: 12, y: top + 12 + n * 16 }, cut(shortPort(x), 9)), h(macOf(d, x) ? "text.m" : "text.s", { x: 72, y: top + 12 + n * 16 }, macOf(d, x) || (x.peer_id ? cut(`→ ${nameOf(portAt(x.peer_id).d)}`, 20) : d.uplink_id ? "" : isWifi(x) ? t("wireless") : t("not connected"))))),
        d.port_list.length > MAPPED && h("text.s", { x: 12, y: top + 12 + MAPPED * 16 }, t`and ${ports(d.port_list.length - MAPPED)} more`)]; };
  // Routers that stand in for each other: the active one with a solid line to the ports of the group.
  const drawGroup = (p) => { const d = p.d, w = wide(d), bus = above(d) - 14, list = membersOf(d);
    const g = h("g.n", { "data-box": d.id, transform: `translate(${p.x} ${p.y})`, tabindex: 0, role: "button", "aria-label": nameOf(d), style: "cursor:pointer", onkeydown: (e) => e.key === "Enter" && show(d.id) },
      h("rect.b", { width: w, height: tall(d), rx: 12 }), h("g", { transform: "translate(12 10) scale(.85)" }, h("path.i", { d: ICONS.uplink })), h("text.h", { x: 39, y: 25 }, cut(nameOf(d), Math.floor(w / 9))),
      [...list].sort((a, b) => a.active - b.active).map((m) => h(m.active ? "path.w" : "path.v", { d: `M${PAD + list.indexOf(m) * (W + GX) + W / 2} ${HEAD + tall(m)}V${bus}H${w / 2}V${bus + 12}` })),
      h("path.d", { d: `M10 ${above(d) - 2}H${w - 10}` }), portRows(d));
    return grab(g, p); };
  const svg = h("svg", { id: "map", viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": t("Network map") }, h("style", {}, css),
    wires.map((w) => { const [a, b] = w.ends.map((e) => portAt(e.port));
      return h("g.c", { onclick: () => portForm(a.p.id) }, h("title", {}, t`${nameOf(a.d)}, port ${shortPort(a.p)} to ${nameOf(b.d)}, port ${shortPort(b.p)}`), h("path.k", { d: path(w.points) }), h("path.w", { d: path(w.points), style: a.p.color ? `stroke:${colorOf(a.p.color)}` : null }),
        w.ends.map((e, n) => [h("circle.o", { cx: e.x, cy: e.y, r: 2.5, style: a.p.color ? `fill:${colorOf(a.p.color)}` : null }),
          !e.plain && h("text.s", { x: e.x + (e.side === "left" ? -14 : 5), y: e.y + (e.side === "bottom" ? 12 : -5) }, [a, b][n].p.number)])); }),
    line != null && hintLines(byFinger ? t("Not connected on the map yet. Hold a device, then drag it onto the one it is wired to.") : t("Not connected on the map yet. Drag a device onto the one it is wired to."), byFinger || width < 620).map((x, n, all) => h("text.s", { x: 40, y: line - 15 * (all.length - 1 - n) }, x)),
    [...at.values()].map((p) => { const d = p.d;
      if (d.members) return drawGroup(p);
      const g = h("g.n" + (d.id === live ? ".live" : "") + (p.inside && !d.active ? ".r" : ""), { "data-box": d.id, transform: `translate(${p.x} ${p.y})`, tabindex: 0, role: "button", "aria-label": nameOf(d), onkeydown: (e) => e.key === "Enter" && show(d.id) },
        h("title", {}, [nameOf(d), ...[d.address, ...d.address.more].map(withSide).filter(Boolean)].join("\n")), h("rect.b", { width: W, height: tall(d), rx: 9 }), h("g", { transform: "translate(10 11) scale(.85)" }, h("path.i", { d: ICONS[ICON[typeOf(d)] || typeOf(d)] || ICONS.unknown })),
        h("text" + (isGuess(d) ? ".g" : ".h"), { x: 37, y: 26 }, cut(nameOf(d), 17)), addressLines(d).map((x, n) => [x.side && h("text.s", { x: 12, y: 46 + n * 16 }, x.side.toUpperCase()),
          h("text.m", { x: x.side ? 43 : 12, y: 46 + n * 16 }, x.ip && cut(x.ip, x.side ? 21 : 25), x.card && x.ip.length < 20 && h("tspan.q", { dx: 5 }, cut(cardName(x), 25 - x.ip.length)), (x.note || x.changes) && h("tspan.q", { dx: x.ip ? 5 : 0 }, x.note || (x.ip.length > 12 ? t("dyn.") : t("dynamic"))))]),
        h("text.s", { x: 12, y: above(d) - 10 }, cut([typeName(typeOf(d)), p.inside && (d.active ? t("active") : t("reserve")), d.room].filter(Boolean).join(", "), 26)),
        d.port_list.length > 0 && h("path.d", { d: `M10 ${above(d) - 2}H${W - 10}` }),
        portRows(d));
      return grab(g, p); }));
  const whole = () => { const all = svg.cloneNode(true); all.setAttribute("viewBox", `0 0 ${width} ${height}`); return all; };
  if (mapView?.network !== state.network) mapView = { network: state.network };
  const first = [...at.values()].sort((a, b) => a.y - b.y)[0];
  if (first) look = movable(svg, { width, height }, mapView, { x: first.x + wide(first.d) / 2, y: first.y + tall(first.d) / 2 }, {
    begin: () => { dragging = true; held = null; }, end: settled,
    hold: (e) => { if (!held || held.p.d.members || held.p.inside || !e.target.closest(".n")) return; navigator.vibrate?.(15); drag(e, svg, held.g, held.p, at, look); } });
  mapLook = look;
  const key = (sign, label, go) => h("button", { type: "button", "aria-label": label, title: label, onclick: go }, ui(sign));
  const save = drop(h("button", { title: t("Save the map"), "aria-label": t("Save the map") }, ui("save"), h("span", {}, t("Save"))), [[t("Save as PDF"), savePdf], [t("Save as SVG"), () => saveFile("network-map.svg", '<?xml version="1.0"?>' + new XMLSerializer().serializeToString(whole()), "image/svg+xml")]]);
  const tools = h("div.tools", {}, h("button", { onclick: () => uplinkForm(state.uplinks[0]?.id) }, ui("uplink"), h("span", {}, state.uplinks.length ? t("Internet uplink") : t("Add uplink group"))), state.devices.length > 0 && save);
  return [state.devices.length ? h("div.look", {}, svg, tools, h("div.keys", {}, key("plus", t("Zoom in"), zoomIn), key("minus", t("Zoom out"), zoomOut), key("whole", t("Whole map"), wholeMap))) : h("div.empty", {}, t("The map fills as you connect devices to the analyzer."))];
}
function drag(e, svg, g, p, at, look) {
  if (e.button) return;
  if (p.d.members || p.inside) {       // stays where it is, but can be clicked
    const port = Number(e.target.closest("[data-port]")?.dataset.port);
    return addEventListener("pointerup", () => (port ? portForm(port) : show(p.d.id)), { once: true });
  }
  const point = (ev) => new DOMPoint(ev.clientX, ev.clientY).matrixTransform(svg.getScreenCTM().inverse()), from = point(e);
  let moved = false, target = null, last = e;
  dragging = true; svg.append(g); e.preventDefault(); if (e.pointerType === "touch") g.classList.add("held");
  const follow = look && setInterval(() => { if (moved) { look.follow(last.clientX, last.clientY); move(last); } }, 30);
  const move = (ev) => { if (ev.pointerId !== e.pointerId) return; last = ev; const q = point(ev), dx = q.x - from.x, dy = q.y - from.y; if (Math.hypot(dx, dy) > 5) moved = true; if (!moved) return;
    g.setAttribute("transform", `translate(${p.x + dx} ${p.y + dy})`);
    target = [...at.values()].find((t) => t !== p && q.x > t.x && q.x < t.x + wide(t.d) && q.y > t.y && q.y < t.y + tall(t.d));
    svg.querySelectorAll(".n").forEach((n) => n.classList.toggle("t", !!target && n.getAttribute("aria-label") === nameOf(target.d) && n.getAttribute("transform") === `translate(${target.x} ${target.y})`)); };
  const end = (ev) => { if (ev.pointerId !== e.pointerId) return; clearInterval(follow); removeEventListener("pointermove", move); removeEventListener("pointerup", end); removeEventListener("pointercancel", end); dragging = false;
    const port = Number(e.target.closest("[data-port]")?.dataset.port);
    if (ev.type === "pointerup" && !moved) e.pointerType === "touch" ? 0 : port ? portForm(port) : show(p.d.id);
    else if (ev.type === "pointerup" && target) act(async () => { await api(`device/${p.d.id}`, { parent_id: target.d.id }); await refresh(); const box = boxId(target.d.id), up = state.devices.find((x) => x.id === p.d.id).port_list.map((x) => ({ here: x, at: portAt(x.peer_id) })).find((x) => x.at && boxId(x.at.d.id) === box);
      if (up) toast(t`Port ${up.here.number} is connected to port ${up.at.p.number} of ${nameOf(up.at.d)}. Click on a port to change it.`); })();
    draw(); };
  addEventListener("pointermove", move); addEventListener("pointerup", end); addEventListener("pointercancel", end);
}
const savePdf = act(async (e) => {
  const svg = $("#map").cloneNode(true), { x, y, width, height } = $("#map").getBBox(), name = state.networks.find((x) => x.id === state.network).name;
  svg.removeAttribute("style"); svg.setAttribute("viewBox", `${x - 4} ${y - 4} ${width + 8} ${height + 8}`); svg.setAttribute("preserveAspectRatio", "xMidYMin");      // without the empty margins
  toast(t("Preparing…"));
  const r = await fetch("/api/pdf", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ svg: new XMLSerializer().serializeToString(svg), title: name, note: when(Date.now() / 1000), wide: width > height }) });
  if (!r.ok) throw new Error(say((await r.json()).error));
  saveFile(`${fileName(name)}.pdf`, await r.arrayBuffer(), "application/pdf");
});
const fileName = (name) => name.replace(/[^\p{L}\p{N} _-]/gu, "") || "network";
function saveFile(name, text, type) {
  const a = h("a", { href: URL.createObjectURL(new Blob([text], { type })), download: name }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// ------------------------------------------------------------ history and setup
function drawHistory() {
  const what = { main_lan: t("Your main LAN, not analyzed"), waiting: t("Nothing answered, perhaps an empty switch") }, days = [];
  for (const s of state.sessions) { const day = capital(dayOf(s.started)); if (days.at(-1)?.[0] !== day) days.push([day, []]); days.at(-1)[1].push(s); }
  const line = (s) => { const d = state.devices.find((x) => x.id === s.device_id), p = s.findings?.primary;
    return h("button.item", { disabled: !d, onclick: () => show(d.id) }, h("span.soft", { title: when(s.started) }, clock(s.started)), d ? tile(d) : h("span.tile.other", {}, ui("unknown")), h("strong", {}, d ? nameOf(d) : what[s.kind] || p?.vendor || t("Deleted device")), h("span.mono.soft.mac", {}, p?.mac || ""), h("span.soft.speed", {}, say(s.speed) || ""), s.ended ? h("span.soft", {}, lasted(s)) : h("span.state", {}, lasted(s))); };
  return [days.length ? h("div.days", {}, days.map(([day, list]) => [h("h3", {}, day), h("div.log", {}, list.map(line))])) : h("div.empty", {}, t("Every cable you plug in is listed here.")),
    state.uplinks.map((g) => [h("div.bar.next", {}, h("h2", {}, nameOf(g))), changeTable(g)])];
}
let places;
async function drawSetup() {
  const c = await api("setup"); places = c;
  const form = h("form", { id: "setup", onsubmit: act(async (e) => { e.preventDefault(); await api("setup", c); toast("Saved."); draw(); }) });
  const thisMac = () => [
    h("label", {}, t("Ethernet port"), h("select", { onchange: (e) => { c.mac_port = e.target.value; render(); drawInstall(); } }, h("option", { value: "" }, t("Automatic: the one with a cable")), Object.entries({ ...(c.mac_port && { [c.mac_port]: t("not plugged in") }), ...c.mac_ports }).map(([port, name]) => h("option", { value: port, selected: port === c.mac_port }, `${name} (${port})`)))),
    !Object.keys(c.mac_ports).length && h("p.soft", {}, t("This Mac has no Ethernet port right now. Plug in a USB-Ethernet adapter.")),
    h("p.soft", {}, t("While the analyzer runs, macOS does not use this port, so the Mac needs Wi-Fi or a second port for its own connection. When the analyzer stops, the port is back in normal use.")),
    c.obstacles.lacks && h("p.bad", {}, say(c.obstacles.lacks), " ", t("With a Raspberry Pi, Jackfield works here as it is.")),
    !c.obstacles.lacks && (c.mac_port ? c.obstacles.only.includes(c.mac_port) : c.obstacles.only.length > 0 && c.obstacles.only.length === Object.keys(c.mac_ports).length) && h("p.bad", {}, say("This Mac has no other connection than its Ethernet port. Connect it by Wi-Fi or through a second port first.")),
    h("div.row", {}, h("button", { type: "button", disabled: !!c.obstacles.lacks, onclick: act(async () => { await api("setup", c); await api("install", { here: true }); }) }, c.mac_ready ? t("Set up this Mac again") : t("Set up this Mac")), c.mac_ready && h("button.danger", { type: "button", onclick: act(async () => { if (confirm(t("Remove the direct connection from this Mac? Saved findings stay."))) await api("install", { here: true, remove: true }); }) }, t("Remove it"))),
    h("p.soft", {}, t("Needed once. macOS asks for an administrator password, because only an administrator may read an Ethernet port directly. The list of device vendors is downloaded as well."))];
  const render = () => {
    const p = c.providers[c.provider], bind = (o, k) => ({ value: o[k] || "", oninput: (e) => (o[k] = e.target.value) });
    form.replaceChildren(
      h("fieldset", {}, h("legend", {}, t("Analyzer")), c.direct && h("label", {}, t("Devices are connected to"), h("select", { id: "probe", onchange: (e) => { c.probe = e.target.value; render(); drawInstall(); } }, [["pi", t("a Raspberry Pi")], ["mac", t("this Mac, directly")]].map(([k, label]) => h("option", { value: k, selected: k === c.probe }, label)))),
        c.probe === "mac" ? thisMac() : [h("label", {}, t("SSH host"), h("input", { ...bind(c, "pi_host"), required: true })), h("p.soft", {}, t("A name from your SSH config or user@address. It must sign in with a key, without a password.")),
        h("div.row", {}, h("button", { type: "button", onclick: act(() => api("install", { host: c.pi_host })) }, t("Install or update the agent")), h("button.danger", { type: "button", onclick: act(async () => { if (confirm(t`Remove the agent from ${c.pi_host}? Its Ethernet port returns to normal use. Findings saved on this Mac stay.`)) await api("install", { host: c.pi_host, remove: true }); }) }, t("Remove it"))),
        h("p.soft", {}, t("Works for any Raspberry Pi with Raspberry Pi OS 12 or newer that is on Wi-Fi. The agent takes over its Ethernet port. After installing, the dashboard switches to that Pi."))],
        h("div", { id: "install" })),
      h("fieldset", {}, h("legend", {}, t("AI")), h("label", {}, t("Provider"), h("select", { onchange: (e) => { c.provider = e.target.value; render(); } }, Object.entries(c.providers).map(([k, v]) => h("option", { value: k, selected: k === c.provider }, say(v.label))))),
        p.url != null && h("label", {}, t("Address"), h("input", { ...bind(p, "url"), required: true })),
        h("label", {}, t("Model"), h("input", { ...bind(p, "model"), list: "models", required: true })), h("datalist", { id: "models" }, c.provider === "claude" ? ["haiku", "sonnet", "opus"].map((m) => h("option", { value: m })) : []),
        c.provider === "openai" && h("p", {}, h("button", { type: "button", onclick: act(async () => { await api("setup", c); const list = await api("models"); form.querySelector("#models").replaceChildren(...list.map((m) => h("option", { value: m }))); toast(list.length ? t`${list.length} models found. Pick one in the Model field.` : t("The provider lists no models.")); }) }, t("Save and list its models"))),
        p.has_key != null && h("label", {}, p.has_key ? t("API key (saved in the Keychain, leave empty to keep it)") : c.provider === "openai" ? t("API key (a local model usually needs none)") : t("API key"), h("input", { type: "password", autocomplete: "off", oninput: (e) => (p.key = e.target.value) })),
        p.has_key && h("label.check", {}, h("input", { type: "checkbox", onchange: (e) => (p.forget_key = e.target.checked) }), t("Remove the saved key")),
        h("label.check", {}, h("input", { type: "checkbox", checked: c.auto, onchange: (e) => (c.auto = e.target.checked) }), t("Guess automatically when a new device is connected")),
        h("p.soft", {}, c.provider === "claude" ? t("Uses your Claude plan's limits through Claude Code. The recorded data of the device goes to Anthropic.") : c.provider === "anthropic" ? t("Billed to your API account. The recorded data of the device goes to Anthropic.") : t("The recorded data of the device goes to the address above.")),
        c.secrets_file && h("p.soft", {}, t("This computer offers no password store, so saved passwords and keys are in a file that only your account can read:"), " ", h("span.mono", {}, c.secrets_file))),
      h("fieldset", {}, h("legend", {}, t("New versions")), h("label.check", {}, h("input", { type: "checkbox", checked: c.updates, onchange: (e) => (c.updates = e.target.checked) }), t("Look for a new version once a day")),
        h("p.soft", {}, t`This is version ${c.version}. GitHub is asked for the latest one. The question says nothing about you or your devices, and nothing is installed by itself.`)),
      h("button.main", {}, t("Save")));
  };
  render(); return [h("section", { id: "shell" }), form, h("section", { id: "share" }), h("section", { id: "deleted" }), h("section", { id: "copies" })];
}
// A little longer than the button Undo is in sight.
async function drawDeleted() {
  const box = $("#deleted"), list = await api("deleted");
  box?.replaceChildren(...(list.length ? [h("fieldset", {}, h("legend", {}, t("Recently deleted")), h("p.soft", {}, t("For an hour, unless Jackfield is closed before. After that there are the daily copies.")),
    list.map((x) => h("div.device", {}, h("div", {}, h("div", {}, x.what), h("small.soft", {}, when(x.time))),
      h("button", { type: "button", onclick: act(async () => { await api("undo", { undo: x.undo }); await refresh(); await drawDeleted(); toast(t("It is back.")); }) }, t("Bring back")))))] : []));
}
// Only in the Mac app, which answers through this. See mac/Jackfield.swift.
const shell = (ask) => window.webkit?.messageHandlers?.jackfield?.postMessage(ask);
async function drawShell() {
  const now = await shell({}), box = $("#shell");
  if (!now && box && places?.quit) {     // on Linux the control center does it
    const on = h("input", { type: "checkbox", checked: places.login, onchange: async () => { try { on.checked = (await api("login", { on: on.checked })).on; } catch (err) { on.checked = !on.checked; toast(err.message); } } });
    box.replaceChildren(h("fieldset", {}, h("legend", {}, t("The app")), places.login != null && [h("label.check", {}, on, t("Start Jackfield when you log in to the Mac")),
      h("p.soft", {}, t("It then runs in the background, without a terminal, so that plug-ins are saved and paired phones can use it."))],
      h("button", { type: "button", onclick: act(async () => { if (confirm(t("Quit Jackfield? Plug-ins are not saved and phones cannot use it until you start it again."))) await api("quit", {}); }) }, t("Quit Jackfield"))));
  }
  if (!now || !box) return;
  const tick = h("input", { type: "checkbox", checked: now.login, onchange: async () => { try { tick.checked = (await shell({ login: tick.checked })).login; } catch (err) { tick.checked = !tick.checked; toast(err.message); } } });
  box.replaceChildren(h("fieldset", {}, h("legend", {}, t("The app")), h("label.check", {}, tick, t("Open Jackfield when you log in to the Mac")),
    h("p.soft", {}, t("It then waits in the menu bar. Closing the window leaves it running, so that plug-ins are saved and paired phones can use it."))));
}
async function drawCopies() {
  const box = $("#copies"), all = await api("copies");
  const date = (day) => new Date(`${day}T12:00`).toLocaleDateString(locale(), { dateStyle: "long" }), list = h("div");
  const fill = (day) => list.replaceChildren(...(all.find((c) => c.day === day)?.networks || []).map((n) => h("div.device", {}, h("div", {}, h("div", {}, n.name), h("small.soft", {}, devices(n.devices))),
    h("button", { type: "button", onclick: act(async (e) => { const b = e.currentTarget; b.disabled = true; try { await api("copies", { day, network: n.id }); } finally { b.disabled = false; } await refresh(); go("devices"); toast(t("The network was added next to the others and is open now.")); }) }, t("Bring back")))));
  box?.replaceChildren(h("fieldset", {}, h("legend", {}, t("Daily copies")), h("p.soft", {}, t("Once a day Jackfield keeps a copy of all networks. Bringing one back adds it under its name and the date. Nothing you have now is replaced.")),
    places && !state.demo && h("p.soft", {}, t("Your data and these copies are in this folder. Removing or updating the program does not touch it:"), " ", h("span.mono", {}, places.data), " ", h("button.link", { type: "button", onclick: act(() => api("folder", {})) }, t("Open the folder"))),
    places?.old_data && h("p.soft", {}, t`An older copy stayed with the program in ${places.old_data}. It is not used anymore.`),
    all.length ? [h("label", {}, t("Copy from"), h("select", { onchange: (e) => fill(e.target.value) }, all.map((c) => h("option", { value: c.day }, date(c.day))))), list] : h("p", {}, t("There is no copy yet."))));
  if (all.length) fill(all[0].day);
}

// ------------------------------------------------------------ phones and other computers
let shareFound = null, shareTimer;
async function lookForTailscale() { shareFound = null; drawShare(); try { shareFound = await api("share"); } catch (err) { shareFound = { missing: err.message }; } drawShare(); }
function drawShare() {
  const box = $("#share"), s = state?.share;
  if (!box || !s) return;
  const code = s.code?.until * 1000 > Date.now() && s.code, link = (href, text) => h("a", { href, target: "_blank", rel: "noreferrer" }, text);
  clearTimeout(shareTimer); if (code) shareTimer = setTimeout(drawShare, code.until * 1000 - Date.now() + 100);
  const change = (label, busy, job) => h("button", { type: "button", onclick: act(async (e) => { const b = e.currentTarget; b.disabled = true; b.textContent = busy; try { await job(); } finally { await refresh(); await lookForTailscale(); } }) }, label);
  const problem = s.problem || shareFound?.missing;
  box.replaceChildren(h("fieldset", {}, h("legend", {}, t("Phones and other computers")),
    !s.on && h("p.soft", {}, t("Use this Jackfield on a phone or another computer. The data stays on this Mac, and the connection goes through Tailscale, a private network between your own devices. It takes three steps:")),
    !s.on && h("ol.soft", {}, h("li", {}, t("Install Tailscale on this Mac and on the other device, and sign in to the same account on both.")), h("li", {}, t("Turn on sharing here.")), h("li", {}, t("Scan the code that appears with the other device."))),
    problem && h("p.bad", {}, say(problem)), !shareFound && !s.on && h("p.soft", {}, t("Looking for Tailscale…")),
    !s.on && shareFound?.name && [h("p.soft", {}, t`The address will contain the name ${shareFound.name}. It is entered in a public register of certificates. If it says something about you, rename this Mac in Tailscale first. Only your own devices can open the address.`),
      s.link && h("p", {}, link(s.link, t("Give permission in Tailscale"))), change(t("Turn on sharing"), t("Turning on…"), () => api("share/on", {}))],
    !s.on && shareFound && !shareFound.name && h("div.row", {}, link("https://tailscale.com/download", t("Get Tailscale")), h("button", { type: "button", onclick: act(lookForTailscale) }, t("Try again"))),
    s.on && [h("p", {}, t`Shared at ${s.address}`), h("p.soft", {}, t("While this Mac sleeps, the other devices show their last copy.")),
      code ? [h("p", {}, t("Scan this with the camera of the phone, or open the address and enter the code:")), qrPicture(`${s.address}/#pair=${code.text}`), h("p.code", {}, code.text),
          h("div.row", {}, h("span.soft", {}, t`The code works once, until ${new Date(code.until * 1000).toLocaleTimeString(locale(), { timeStyle: "short" })}.`), h("button", { type: "button", onclick: act(() => api("share/nocode", {})) }, t("Cancel")))]
        : h("p", {}, h("button.main", { type: "button", onclick: act(() => api("share/code", {})) }, t("Add a phone or computer"))),
      s.devices.length ? [h("p.soft", {}, t("They can view and change networks, devices and the map. Setup, keys and passwords stay on this Mac.")),
          s.devices.map((d) => h("div.device", {}, h("div", {}, h("div", {}, d.name), h("small.soft", {}, t`last used ${when(d.seen)}`)), h("button.danger", { type: "button", onclick: act(async () => { if (confirm(t`Remove ${d.name}? It loses access at once.`)) await api("share/remove", { device: d.id }); }) }, t("Remove"))))]
        : h("p.soft", {}, t("No other device is paired yet.")),
      change(t("Turn off sharing"), "…", () => api("share/off", {}))]));
}
function qrPicture(text) {
  const rows = qr(text), size = rows.length + 8;
  return h("svg.qr", { viewBox: `0 0 ${size} ${size}`, role: "img", "aria-label": text, "shape-rendering": "crispEdges" }, h("path", { fill: "#000", d: rows.flatMap((row, y) => row.map((dark, x) => dark && `M${x + 4} ${y + 4}h1v1h-1z`)).filter(Boolean).join("") }));
}

// On the other device: what it shows before it is paired, and its copy for the time when the Mac does not answer.
const COPY = "jackfield-data";
const keepCopy = async () => { if (away && window.caches) await (await caches.open(COPY)).put("/last", new Response(JSON.stringify({ time: Date.now() / 1000, state }))); };
async function showCopy() {
  if (!copied) {
    const last = window.caches && (await (await caches.open(COPY)).match("/last"));
    if (!last) return;
    const { time, state: old } = await last.json();
    if (!state) { state = old; if (state.lang !== lang) speak(state.lang); }
    state.link = { ...state.link, state: "gone", cable: null }; copied = time;
    await draw();
  }
  $("#copy").hidden = false; $("#copy").textContent = t`This is the copy from ${when(copied)}. Your Mac does not answer, so nothing can be changed.`;
}
const ownName = () => { const a = navigator.userAgent; return /iPhone/.test(a) ? "iPhone" : /iPad/.test(a) ? "iPad" : /Android/.test(a) ? t("Android phone") : /Windows/.test(a) ? t("Windows computer") : /Mac/.test(a) ? "Mac" : /Linux/.test(a) ? t("Linux computer") : t("Computer"); };
let asked = false;
async function pairing() {
  state = null; copied = 0; hide(); $("#copy").hidden = true;
  if (window.caches) await caches.delete(COPY);
  document.body.classList.add("unpaired");
  await new Promise((paired) => {
    const draw = () => {
      const code = h("input", { name: "code", required: true, autocomplete: "off", autocapitalize: "characters", spellcheck: "false", maxlength: 12, value: asked ? "" : invited || "" }), name = h("input", { value: ownName(), maxlength: 60 });
      $("#view").replaceChildren(h("form", { id: "pair", onsubmit: act(async (e) => { e.preventDefault(); asked = true; await api("pair", { code: code.value, name: name.value }); paired(); }) }, h("h2", {}, t("Pair this device")),
        h("p.soft", {}, t("On the Mac, open Setup in Jackfield and press Add a phone or computer. Enter the code it shows.")), h("label", {}, t("Code"), code), h("label", {}, t("Name of this device"), name), h("button.main", {}, t("Pair"))));
    };
    draw(); pairing.redraw = draw;
  });
  pairing.redraw = null; document.body.classList.remove("unpaired"); drawnView = "";
}

function drawInstall() {
  const box = $("#install"), j = state.install;
  if (!box || !j) return;
  box.replaceChildren(h("p" + (j.ok === false ? ".bad" : ""), { role: "status" }, j.running ? t`Working on ${t(j.host)}…` : j.ok ? t`Done on ${t(j.host)}.` : t`This did not work on ${t(j.host)}.`), h("pre.mono", { style: "white-space:pre-wrap;margin:0" }, j.output.split("\n").map(say).join("\n")));
}

// ------------------------------------------------------------ loop
// Marked text stays marked: a part that holds some is drawn again when the mark is gone.
let later = false, cardOf = "", drawnView = "";
const held = (part) => { const s = getSelection(), yes = !s.isCollapsed && $(part).contains(s.anchorNode); later ||= yes; return yes; };
document.addEventListener("selectionchange", () => { if (later && getSelection().isCollapsed) { later = false; draw(); } });
async function draw() {
  document.querySelectorAll("nav [data-view]").forEach((b) => (b.dataset.view === view ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current")));
  document.body.dataset.view = view; document.body.classList.toggle("finding", !!find.trim()); $("#title").textContent = { devices: t("Devices"), map: t("Map"), history: t("History"), setup: t("Setup") }[view];
  if (!state) return;
  // A fault in one part must never take the devices and the map away.
  const card = `${state.link.state} ${state.link.cable}`, same = card === cardOf; cardOf = card;       // plugging in or out always shows at once
  for (const part of [drawNetwork, () => (same && held("#port")) || drawPort(), () => open && !held("#panel") && drawPanel(), drawTalk, drawInstall, drawShare, drawPicked]) try { part(); } catch (err) { console.error(err); toast(err.message); }
  missed = dragging;
  if (dragging) return;
  if (away && view === "setup") view = "devices";
  if (view === "setup") { if (!drawnSetup) { drawnSetup = true; $("#view").replaceChildren(...(await drawSetup())); drawInstall(); lookForTailscale(); drawShell(); drawDeleted().catch(() => {}); drawCopies().catch((err) => toast(err.message)); } return; }
  drawnSetup = false;
  if (view === drawnView && held("#view")) return;
  drawnView = view;
  $("#view").replaceChildren(...{ devices: drawDevices, map: drawMap, history: drawHistory }[view]().flat(9));
}
// A page left open over an update would go on with the old program, so it reloads itself and opens the same
// device again. While something is being filled in, it only says that there is a new version.
let page = document.documentElement.dataset.page, stale = false;
function current(now) {
  page ??= now;
  if (now && now !== page) { stale = true; renew(); }
}
function renew(sure) {
  if (!stale) return;
  const busy = saving > 0 || dragging || view === "setup" || /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName) || (!$("#panel").hidden && open == null) || !$("#menu").hidden;
  if (busy && !sure) return void ($("#stale").hidden = false);
  sessionStorage.setItem("back", JSON.stringify({ open, y: scrollY }));
  location.reload();
}
$("#stale button").addEventListener("click", () => renew(true));
addEventListener("focusout", () => setTimeout(renew, 1000));       // what was typed is saved first
function goBack() {
  const back = JSON.parse(sessionStorage.getItem("back") || "null"); sessionStorage.removeItem("back");
  if (!back) return;
  if (state.devices.some((d) => d.id === back.open)) show(back.open);
  scrollTo(0, back.y);
}
async function refresh() { state = await api("state"); if (state.lang !== lang) speak(state.lang); copied = 0; $("#copy").hidden = true; await draw(); await keepCopy().catch(console.error); }
// Texts of the page itself; everything else is drawn anew.
function speak(to) {
  setLang(to); document.documentElement.lang = lang; document.title = "Jackfield"; drawnSetup = false;
  document.querySelectorAll("[data-t]").forEach((e) => (e.textContent = t(e.dataset.t)));
  document.querySelectorAll("#lang button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
  if (speak.ready) { look(); drawAdd(); hintFind(); } speak.ready = true;
}
document.querySelectorAll("#lang button").forEach((b) => b.addEventListener("click", act(async () => {
  if (b.dataset.lang === lang) return;
  if (!state) { speak(b.dataset.lang); return pairing.redraw?.(); }
  await api("language", { lang: b.dataset.lang }); hide(); closeMenu(); closeWhy(); await refresh(); })));
speak(lang);
function go(to) { view = to; history.replaceState(null, "", "#" + view); drawnSetup = false; drawer(false); showHits(); draw(); scrollTo(0, 0); }
document.querySelectorAll("nav [data-view]").forEach((b) => b.addEventListener("click", () => go(b.dataset.view)));
// On a phone the side menu comes up from below.
function drawer(on) { document.body.classList.toggle("drawer", on); $("#shade").hidden = !on; $("#more").setAttribute("aria-expanded", String(on)); }
$("#more").addEventListener("click", () => drawer(!document.body.classList.contains("drawer")));
$("#shade").addEventListener("click", () => { drawer(false); closeMenu(); });

// A button with a list of things to do.
function drop(button, list) {
  const box = h("div.list", { hidden: true }, list.map(([label, job, sign]) => h("button.item", { type: "button", onclick: (e) => { set(false); job(e); } }, sign && ui(sign), label))), set = (on) => { box.hidden = !on; button.setAttribute("aria-expanded", String(on)); };
  button.setAttribute("aria-haspopup", "true"); button.addEventListener("click", () => set(box.hidden));
  const all = h("div.drop", {}, button, box);
  all.addEventListener("focusout", (e) => { if (!all.contains(e.relatedTarget)) setTimeout(() => all.contains(document.activeElement) || set(false), 150); });
  all.addEventListener("keydown", (e) => { if (e.key === "Escape" && !box.hidden) { e.stopPropagation(); set(false); button.focus(); } });
  return all;
}
const addButton = $("#add button");
const drawAdd = () => { const all = drop(addButton, [[t("Device"), () => state && addForm(""), "computer"], [t("Several devices"), () => state && manyForm(), "station"], [t("Switch"), () => state && addForm("switch"), "switch"], [t("Uplink group"), () => state && uplinkForm(state.uplinks[0]?.id), "uplink"]]); all.id = "add"; $("#add").replaceWith(all); };

// The search narrows the list of devices. On the other pages it offers what it finds.
function setFind(text) { find = text; $("#find").value = text; draw(); }
let chosen = 0;
function showHits() {
  const box = $("#hits"), found = state && find.trim() && view !== "devices" && document.activeElement === $("#find") ? matching(state.devices).slice(0, 8) : null;
  box.hidden = !found; if (!found) return;
  chosen = Math.min(chosen, Math.max(found.length - 1, 0));
  box.replaceChildren(...(found.length ? found.map((d, n) => h("button.item" + (n === chosen ? ".now" : ""), { type: "button", tabindex: -1, onpointerdown: (e) => e.preventDefault(), onclick: () => pickHit(d) }, tile(d), h("span.grow", {}, nameOf(d), h("small.soft", {}, [d.address.ip, d.room].filter(Boolean).join(", "))))) : [h("p.soft", {}, t`Nothing found for ${find}.`)]));
}
function pickHit(d) { if (!d) return; $("#find").blur(); if (view !== "devices") setFind(""); showHits(); show(d.id); if (view === "map") setTimeout(showOnMap, 100, d.id); }        // once the details have taken their room
function showOnMap(id) { const g = document.querySelector(`#map [data-box="${id}"]`); if (g && mapLook) mapLook.to(g); }
$("#find").addEventListener("input", (e) => { find = e.target.value; chosen = 0; if (view === "devices") draw(); showHits(); });
$("#find").addEventListener("focus", showHits); $("#find").addEventListener("blur", () => setTimeout(showHits, 120));
$("#find").addEventListener("keydown", (e) => {
  const list = state ? matching(state.devices) : [], step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
  if (e.key === "Escape") { e.stopPropagation(); find ? setFind("") : e.target.blur(); showHits(); }
  else if (e.key === "Enter" && find.trim()) view === "devices" ? (e.target.blur(), document.querySelector("tr[data-device]")?.click()) : pickHit(list[chosen]);
  else if (step && view !== "devices") { e.preventDefault(); chosen = Math.min(Math.max(chosen + step, 0), Math.min(list.length, 8) - 1); showHits(); }
});
addEventListener("keydown", (e) => { if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && e.code === "KeyK") { e.preventDefault(); $("#find").focus(); $("#find").select(); } });
$("#key").textContent = /Mac|iP/.test(navigator.platform) ? "⌘K" : "Ctrl K";

// Light, dark or as the system has it, on each device for itself.
const hintFind = () => { $("#find").placeholder = narrow.matches ? t("Search") : t("Search devices, addresses, rooms"); $("#find").setAttribute("aria-label", t("Search devices, addresses, rooms")); };
narrow.addEventListener("change", hintFind);
function look(to) {
  if (to !== undefined) { to ? (document.documentElement.dataset.theme = to) : delete document.documentElement.dataset.theme; try { to ? (localStorage.theme = to) : delete localStorage.theme; } catch { /* then only until the page is closed */ } }
  const now = document.documentElement.dataset.theme || "";
  document.querySelectorAll("#theme button").forEach((b) => { b.setAttribute("aria-pressed", String(b.dataset.themeTo === now)); b.title = t(b.dataset.title); b.setAttribute("aria-label", b.title); });
}
document.querySelectorAll("#theme button").forEach((b) => b.addEventListener("click", () => look(b.dataset.themeTo)));
look(); drawAdd(); hintFind();
// On a phone the button to go back closes the details instead of leaving Jackfield.
new MutationObserver(() => {
  const shown = !$("#panel").hidden;
  if (shown && narrow.matches && !history.state?.panel) history.pushState({ panel: true }, "");
  else if (!shown && history.state?.panel) history.back();
}).observe($("#panel"), { attributes: true, attributeFilter: ["hidden"] });
addEventListener("popstate", () => { if (!history.state?.panel && !$("#panel").hidden) hide(); });
addEventListener("keydown", (e) => e.key === "Escape" && (!$("#why").hidden ? closeWhy() : !$("#menu").hidden ? closeMenu() : document.body.classList.contains("drawer") ? drawer(false) : hide()));
if (!["devices", "map", "history", "setup"].includes(view)) view = "devices";
if (away) { $("#side [data-view=setup]").hidden = true; navigator.serviceWorker?.register("sw.js").catch(console.error); }
for (;;) {
  try { await refresh(); goBack(); current(state.page); for (;;) { const now = await api(`wait?v=${state.version}`); current(now.page); if (now.version !== state.version) break; } }
  catch (err) {
    if (err.status === 401) { await pairing(); continue; }
    console.error(err);
    const lost = err.name === "TimeoutError" || (err instanceof TypeError && /fetch|load|network/i.test(err.message));
    if (!lost) toast(err.message);       // say what it is
    else if (away) await showCopy().catch(console.error);
    else if (state) { state.link = { ...state.link, state: "gone", cable: null }; drawPort(); }
    if (!$("#view").children.length || $("#loading")) $("#view").replaceChildren(h("div.empty", {id: "loading"}, away ? t("Your Mac does not answer, and this device has no copy of the data yet.") : t("The control center on this Mac does not answer. Your devices and map are saved there and come back as soon as it runs again.")));
    await new Promise((r) => setTimeout(r, 2000)); }
}
