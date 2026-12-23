"""What is known about whatever is on the other end of the cable, for one plug-in."""
import struct
from ipaddress import IPv4Address

from . import packets as pk

MAX_HOSTS, MAX_IPS = 512, 16
# How much an address source can be trusted, best first.
IP_RANK = ["arp", "lldp", "dhcp server", "dhcp request", "mdns", "traffic", "ipv6", "leased by Pi"]
NAME_RANK = ["dhcp", "lldp", "netbios", "mdns", "upnp"]


class Host:
    def __init__(self, mac):
        self.mac, self.ips, self.names, self.facts, self.services = mac, {}, {}, {}, []

    def best_ip(self):
        ranked = sorted(self.ips, key=lambda ip: IP_RANK.index(self.ips[ip]))
        return ranked[0] if ranked else None

    def export(self, vendor):
        names = [self.names[k] for k in NAME_RANK if k in self.names]
        return {"mac": self.mac, "vendor": vendor(self.mac), "random_mac": bool(int(self.mac[:2], 16) & 2),
                "ip": self.best_ip(), "ips": dict(self.ips), "hostname": names[0] if names else None,
                "names": dict(self.names), "services": list(self.services), **self.facts}


class Session:
    """Feed it frames; it keeps the findings. It never sends anything itself."""

    def __init__(self, own_mac, started, uplink=None):
        self.own_mac, self.started = own_mac, started
        self.uplink = uplink or {}          # {"mac", "ip", "gateway_ip", "gateway_mac"} of the reporting LAN
        self.hosts, self.neighbor, self.dhcp_server = {}, {}, {}
        self.main_lan = False
        self.bridge_seen = self.router_seen = False
        self.settled = False                # routers had their time to answer; see settle()
        self.asked_gateway = None           # the gateway address the device looks for
        self.dirty = self.urgent = False
        self.first_mac_ms = self.first_ip_ms = None
        self.our_ips = set()
        self.swept = None                   # the network whose addresses were all asked, see Agent.sweep
        self.leased = {}                    # mac -> address the Pi handed out

    # -------------------------------------------------------- bookkeeping

    def host(self, mac):
        if mac not in self.hosts:
            if len(self.hosts) >= MAX_HOSTS:
                return Host(mac)
            self.hosts[mac] = Host(mac)
            self.dirty = True
            if len(self.hosts) < 3:
                self.urgent = True
        return self.hosts[mac]

    def add_ip(self, mac, ip, source):
        if not ip or ip in self.our_ips or not pk.is_unicast(mac) or mac == self.own_mac:
            return
        if ":" not in ip:
            a = IPv4Address(ip)
            if a.is_unspecified or a.is_multicast or a.is_loopback or int(a) & 0xFF == 0xFF:
                return
        elif not ip.startswith(("fe8", "fd", "fc")):
            return
        if self.leased.get(mac) == ip:
            source = "leased by Pi"
        host = self.host(mac)
        old = host.ips.get(ip)
        if old is None and len(host.ips) >= MAX_IPS:
            return
        if old is None or IP_RANK.index(source) < IP_RANK.index(old):
            before = host.best_ip()
            host.ips[ip] = source
            self.dirty = True
            if host.best_ip() != before:
                self.urgent = True

    def add_name(self, mac, name, source):
        name = pk.clean(name or "")
        if name and pk.is_unicast(mac) and self.host(mac).names.get(source) != name:
            self.host(mac).names[source] = name
            self.dirty = True

    def add_fact(self, mac, key, value):
        if value and self.host(mac).facts.get(key) != value:
            self.host(mac).facts[key] = value
            self.dirty = True

    def add_services(self, mac, services):
        host = self.host(mac)
        for service in services:
            if service not in host.services and len(host.services) < 60:
                host.services.append(service)
                self.dirty = True

    def set_neighbor(self, src, info):
        known = self.neighbor.get("protocol")
        if info.get("protocol") == "STP" and known not in (None, "STP"):
            return      # it already introduced itself in more detail
        if known == "STP" and info.get("protocol") != "STP":
            old = self.hosts.get(self.neighbor.get("mac"))
            if old and not old.ips and not old.names:
                del self.hosts[old.mac]
            self.neighbor = {}
        merged = {**self.neighbor, **info}
        if merged != self.neighbor:
            self.neighbor, self.dirty, self.urgent = merged, True, True
        mac = info.get("chassis", "")
        mac = mac if len(mac) == 17 and mac.count(":") == 5 else src
        self.neighbor["mac"] = mac
        self.neighbor.setdefault("port_mac", src)
        self.host(mac)
        self.add_name(mac, info.get("name"), "lldp")
        self.add_ip(mac, info.get("ip"), "lldp")
        if set(info.get("capabilities", [])) & {"bridge", "switch", "router", "access point", "repeater"}:
            self.bridge_seen = True

    def mark_main_lan(self):
        """The cable leads to the reporting LAN, which must not be analysed: forget all of it."""
        if self.main_lan:
            return
        self.main_lan = self.dirty = self.urgent = True
        self.hosts, self.neighbor, self.dhcp_server = {}, {}, {}

    # -------------------------------------------------------- frames

    def feed(self, frame, now):
        """Returns the decoded frame (dict) so the agent can react to it, or None."""
        if self.main_lan:
            return None
        eth = pk.parse_ethernet(frame)
        if not eth or eth["src"] == self.own_mac:
            return None
        src = eth["src"]
        if src in (self.uplink.get("mac"), self.uplink.get("gateway_mac")):
            self.mark_main_lan()
            return None
        if not pk.is_unicast(src):
            return None
        kind, p = eth["type"], eth["payload"]
        handler = {0x0806: self._arp, 0x0800: self._ipv4, 0x86DD: self._ipv6}.get(kind)
        try:
            if kind == 0x88CC:
                self.set_neighbor(src, pk.parse_lldp(p))
            elif kind < 0x600:
                self._llc(src, eth["dst"], p)
            else:
                self.host(src)
                if eth["vlan"]:
                    self.add_fact(src, "vlan", eth["vlan"])
                if handler:
                    handler(eth, p)
        except (struct.error, IndexError, ValueError):
            pass
        ms = int((now - self.started) * 1000)
        if self.hosts and self.first_mac_ms is None:
            self.first_mac_ms = ms
        if self.first_ip_ms is None and any(":" not in ip for h in self.hosts.values() for ip in h.ips):
            self.first_ip_ms = ms
        return eth

    def _llc(self, src, dst, p):
        plain, cisco = dst == "01:80:c2:00:00:00" and p[:3] == b"\x42\x42\x03", dst == "01:00:0c:cc:cc:cd"
        if plain or cisco:
            if not self.bridge_seen:
                self.dirty = self.urgent = self.bridge_seen = True
            info = pk.parse_bpdu(p[3:] if plain else p[8:])
            if info and pk.is_unicast(info["chassis"]):
                self.set_neighbor(src, info)
        elif dst == "01:00:0c:cc:cc:cc" and p[:8] == b"\xaa\xaa\x03\x00\x00\x0c\x20\x00":
            self.set_neighbor(src, pk.parse_cdp(p[8:]))
        elif src not in self.hosts:
            self.host(src)

    def _arp(self, eth, p):
        eth["arp"] = arp = pk.parse_arp(p)
        if not arp:
            return
        self.add_ip(arp["sha"], arp["spa"], "arp")
        if arp["op"] == 1 and arp["tpa"] != arp["spa"] and arp["tpa"] not in self.our_ips:
            if arp["spa"] == "0.0.0.0":
                self.add_ip(arp["sha"], arp["tpa"], "arp")  # address probe: about to use it
            elif self.asked_gateway is None:
                self.asked_gateway = arp["tpa"]
                self.add_fact(arp["sha"], "looks_for", arp["tpa"])

    def _ipv4(self, eth, p):
        eth["ip"] = ip = pk.parse_ipv4(p)
        if not ip:
            return
        src = eth["src"]
        self.add_ttl(src, ip["ttl"])
        if IPv4Address(ip["src"]).is_private and not self.host(src).ips.get(ip["src"]) and not self.is_network():
            self.add_ip(src, ip["src"], "traffic")
        if ip["proto"] == 17:
            self._udp(eth, pk.parse_udp(ip["payload"]))

    def add_ttl(self, mac, ttl):
        if ttl > 1:
            start = next(t for t in (64, 128, 255) if ttl <= t)
            if start != 255 and "initial_ttl" not in self.host(mac).facts:
                self.add_fact(mac, "initial_ttl", start)

    def _ipv6(self, eth, p):
        eth["ip"] = ip = pk.parse_ipv6(p)
        if not ip:
            return
        self.add_ip(eth["src"], ip["src"], "ipv6")
        if ip["proto"] == 58 and ip["payload"]:
            if ip["payload"][0] == 134:
                self.router_seen = True
                self.add_fact(eth["src"], "ipv6_router", True)
        elif ip["proto"] == 17:
            self._udp(eth, pk.parse_udp(ip["payload"]))

    def _udp(self, eth, udp):
        if not udp:
            return
        eth["udp"], src, data = udp, eth["src"], udp["payload"]
        ports = {udp["sport"], udp["dport"]}
        if ports <= {67, 68}:
            eth["dhcp"] = d = pk.parse_dhcp(data)
            if d:
                self._dhcp(src, d)
        elif 5353 in ports or 5355 in ports:
            self._mdns(src, data)
        elif udp["dport"] == 5678 and udp["sport"] == 5678 and len(data) > 8:
            self.set_neighbor(src, pk.parse_mndp(data))
        elif udp["sport"] == 29808:
            self._tplink(src, pk.parse_tplink(data))
        elif udp["dport"] == 137:
            self.add_name(src, pk.parse_nbns_name(data) if len(data) > 2 and data[2] & 0x78 else None, "netbios")
        elif udp["dport"] == 1900:
            self._ssdp(src, data)

    def _dhcp(self, src, d):
        if d["op"] == 1:
            mac = d["mac"] if pk.is_unicast(d["mac"]) else src
            self.add_name(mac, d["hostname"], "dhcp")
            self.add_fact(mac, "dhcp_vendor_class", d["vendor_class"])
            self.add_fact(mac, "dhcp_fingerprint", d["fingerprint"])
            asked = d["requested"] or d["ciaddr"]
            if asked and self.leased.get(mac) != asked:
                self.add_ip(mac, asked, "dhcp request")
        elif d["op"] == 2 and d["server"] not in self.our_ips:
            info = {"mac": src, **{k: d[k] for k in ("server", "mask", "router", "dns", "domain") if d[k]}}
            if self.dhcp_server.get("server") != info.get("server"):
                self.dhcp_server, self.dirty, self.urgent = info, True, True
            self.add_ip(src, d["server"], "dhcp server")

    def _tplink(self, src, info):
        if not info:
            return
        known = self.neighbor.get("mac")
        if known is None:
            self.set_neighbor(src, info)
        elif known == info["chassis"]:
            self.set_neighbor(src, {**info, **self.neighbor})
        else:       # the answer comes by broadcast, so a second switch further away answers as well
            self.bridge_seen = True
            self.add_name(info["chassis"], info.get("name"), "lldp")
            self.add_ip(info["chassis"], info.get("ip"), "lldp")
        self.add_fact(info["chassis"], "switch", {k: v for k, v in info.items() if k in ("model", "ports", "hardware", "version")})

    def _ssdp(self, src, data):
        for line in data.decode("utf-8", "replace").splitlines():
            key, _, value = line.partition(":")
            if key.strip().lower() == "server":
                self.add_fact(src, "upnp_server", pk.clean(value))

    def _mdns(self, src, data):
        if len(data) < 12 or not data[2] & 0x80:
            return
        _, records = pk.parse_dns(data)
        found = []
        for name, kind, value in records:
            if kind in ("A", "AAAA"):
                self.add_name(src, name.removesuffix(".local"), "mdns")
                if kind == "A" and not self.is_network():
                    self.add_ip(src, value, "mdns")
            elif kind == "PTR" and "._" in name and name.startswith("_"):
                if name.startswith("_services._dns-sd"):
                    found.append(value.removesuffix(".local"))
                else:
                    found.append(value.removesuffix(".local"))
            elif kind == "TXT":
                keep = [t for t in value if t.split("=")[0].lower() in
                        ("md", "model", "ty", "fn", "am", "usb_mdl", "usb_mfg", "product", "manufacturer",
                         "osxvers", "vendor", "version", "name", "deviceid", "os", "nm")]
                if keep:
                    details = dict(self.host(src).facts.get("mdns_details", {}))
                    details[name.removesuffix(".local")] = keep
                    if len(details) <= 20:
                        self.add_fact(src, "mdns_details", details)
        self.add_services(src, found)

    # -------------------------------------------------------- conclusions

    def settle(self):
        """Called some seconds after the start. A router needs up to about 4 seconds to answer, and until
        then two devices on the cable prove nothing."""
        if not self.settled:
            self.settled = True
            if self.behind_unmanaged():
                self.dirty = self.urgent = True

    def _same_as_neighbor(self):
        """MikroTik and others announce the MAC of each port, so one router would look like a new device on
        every port. The host that uses the announced address is the device itself."""
        ip = self.neighbor.get("ip")
        return next((h for h in self.hosts.values() if ip and h.mac != self.neighbor.get("mac")
                     and h.ips.get(ip) in ("arp", "dhcp server")), None)

    def behind_unmanaged(self):
        """The devices that can only be seen together through an unmanaged switch or a hub, which never
        shows itself. Empty when a switch or a router explains what is seen."""
        if not self.settled or self.dhcp_server or self.bridge_seen or self.router_seen:
            return []
        separate = []
        for mac in sorted(self.hosts):
            number = int(mac.replace(":", ""), 16)
            # Made-up addresses belong to virtual machines and containers, neighbouring ones to one device.
            if not int(mac[:2], 16) & 2 and not (separate and number - int(separate[-1].replace(":", ""), 16) < 16):
                separate.append(mac)
        return separate if len(separate) > 1 else []

    def is_network(self):
        """More than one device is reachable through the cable."""
        return bool(self.dhcp_server or self.bridge_seen or self.router_seen or len(self.hosts) > 2
                    or self.behind_unmanaged())

    def primary(self):
        """The device at the other end of the cable, as well as it can be told."""
        if same := self._same_as_neighbor():
            return same
        if self.neighbor.get("mac") in self.hosts and self.bridge_seen:
            return self.hosts[self.neighbor["mac"]]
        if self.dhcp_server.get("mac") in self.hosts:
            return self.hosts[self.dhcp_server["mac"]]
        if self.neighbor.get("mac") in self.hosts:
            return self.hosts[self.neighbor["mac"]]
        # A device often shows several addresses; prefer the one that identified itself.
        return max(self.hosts.values(), key=lambda h: (bool(h.names), any(":" not in i for i in h.ips), bool(h.ips)),
                   default=None)

    def kind(self):
        if self.main_lan:
            return "main_lan"
        if not self.hosts:
            return "waiting"
        return "network" if self.is_network() else "device"

    def export(self, vendor):
        unmanaged = [] if self.main_lan else self.behind_unmanaged()
        primary = None if unmanaged else self.primary()
        others = [h.export(vendor) for h in self.hosts.values() if h is not primary
                  and not (h.mac == self.neighbor.get("mac") and self._same_as_neighbor())]
        neighbor = {**self.neighbor, "mac": primary.mac} if primary and self._same_as_neighbor() else self.neighbor
        return {"kind": self.kind(), "primary": primary.export(vendor) if primary else None, "others": others,
                "unmanaged": unmanaged,
                "neighbor": neighbor, "dhcp_server": self.dhcp_server, "swept": self.swept,
                "first_mac_ms": self.first_mac_ms, "first_ip_ms": self.first_ip_ms}
