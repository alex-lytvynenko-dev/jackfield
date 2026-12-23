"""Building and parsing of the raw frames the agent needs. Standard library only."""
import re
import socket
import struct
from ipaddress import IPv4Address, IPv6Address

BROADCAST = "ff:ff:ff:ff:ff:ff"
DHCP_MAGIC = b"\x63\x82\x53\x63"


def mac_bytes(mac):
    return bytes.fromhex(mac.replace(":", ""))


def mac_str(raw):
    return ":".join(f"{b:02x}" for b in raw)


def is_unicast(mac):
    return not int(mac[:2], 16) & 1 and mac != "00:00:00:00:00:00"


def link_local_v6(mac):
    b = bytearray(mac_bytes(mac))
    b[0] ^= 2
    return str(IPv6Address(b"\xfe\x80" + b"\0" * 6 + bytes(b[:3]) + b"\xff\xfe" + bytes(b[3:])))


def clean(raw, limit=200):
    """Text from a device: decode and drop control characters."""
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", "replace")
    return "".join(c for c in raw if c.isprintable()).strip()[:limit]


def checksum(data):
    if len(data) % 2:
        data += b"\0"
    total = sum(struct.unpack(f"!{len(data) // 2}H", data))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return ~total & 0xFFFF


# ---------------------------------------------------------------- builders

def ethernet(dst, src, ethertype, payload):
    return (mac_bytes(dst) + mac_bytes(src) + struct.pack("!H", ethertype) + payload).ljust(60, b"\0")


def arp(op, src_mac, src_ip, dst_mac, dst_ip, eth_dst=BROADCAST):
    body = struct.pack("!HHBBH", 1, 0x0800, 6, 4, op)
    body += mac_bytes(src_mac) + IPv4Address(src_ip).packed
    body += mac_bytes(dst_mac) + IPv4Address(dst_ip).packed
    return ethernet(eth_dst, src_mac, 0x0806, body)


def arp_probe(src_mac, target_ip):
    """RFC 5227 probe: sender address 0.0.0.0, so no ARP cache is changed."""
    return arp(1, src_mac, "0.0.0.0", "00:00:00:00:00:00", target_ip)


def udp4(src_mac, dst_mac, src_ip, dst_ip, sport, dport, payload, ttl=64):
    src, dst = IPv4Address(src_ip).packed, IPv4Address(dst_ip).packed
    length = 8 + len(payload)
    udp = struct.pack("!HHHH", sport, dport, length, 0) + payload
    csum = checksum(src + dst + struct.pack("!BBH", 0, 17, length) + udp) or 0xFFFF
    udp = udp[:6] + struct.pack("!H", csum) + udp[8:]
    head = struct.pack("!BBHHHBBH", 0x45, 0, 20 + length, 0, 0, ttl, 17, 0) + src + dst
    head = head[:10] + struct.pack("!H", checksum(head)) + head[12:]
    return ethernet(dst_mac, src_mac, 0x0800, head + udp)


def _ipv6(src_mac, dst_mac, src_ip, dst_ip, proto, payload, csum_at, hops=255):
    src, dst = IPv6Address(src_ip).packed, IPv6Address(dst_ip).packed
    csum = checksum(src + dst + struct.pack("!IHBB", len(payload), 0, 0, proto) + payload) or 0xFFFF
    payload = payload[:csum_at] + struct.pack("!H", csum) + payload[csum_at + 2:]
    head = struct.pack("!IHBB", 0x60000000, len(payload), proto, hops) + src + dst
    return ethernet(dst_mac, src_mac, 0x86DD, head + payload)


def ping6_all_nodes(src_mac):
    body = struct.pack("!BBHHH", 128, 0, 0, 0x5250, 1) + b"jackfield"
    return _ipv6(src_mac, "33:33:00:00:00:01", link_local_v6(src_mac), "ff02::1", 58, body, 2)


def router_solicit(src_mac):
    body = struct.pack("!BBHI", 133, 0, 0, 0) + b"\x01\x01" + mac_bytes(src_mac)
    return _ipv6(src_mac, "33:33:00:00:00:02", link_local_v6(src_mac), "ff02::2", 58, body, 2)


def neighbor_advert(src_mac, dst_mac, dst_ip):
    """Answers a neighbour solicitation for our own link-local address."""
    own = link_local_v6(src_mac)
    body = struct.pack("!BBHI", 136, 0, 0, 0x60000000) + IPv6Address(own).packed + b"\x02\x01" + mac_bytes(src_mac)
    return _ipv6(src_mac, dst_mac, own, dst_ip, 58, body, 2)


def mdns_query6(src_mac, names):
    query = dns_query(names)
    udp = struct.pack("!HHHH", 5353, 5353, 8 + len(query), 0) + query
    return _ipv6(src_mac, "33:33:00:00:00:fb", link_local_v6(src_mac), "ff02::fb", 17, udp, 6)


def mdns_query4(src_mac, src_ip, names):
    return udp4(src_mac, "01:00:5e:00:00:fb", src_ip, "224.0.0.251", 5353, 5353, dns_query(names), 255)


def dns_query(names):
    out = struct.pack("!HHHHHH", 0, 0, len(names), 0, 0, 0)
    for name in names:
        out += b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0"
        out += struct.pack("!HH", 12, 0x8001)  # PTR, unicast answer welcome
    return out


def nbstat_query():
    name = b"CK" + b"A" * 30
    return struct.pack("!HHHHHH", 0x5250, 0, 1, 0, 0, 0) + b"\x20" + name + b"\0" + struct.pack("!HH", 0x21, 1)


def dhcp(op, xid, client_mac, options, yiaddr="0.0.0.0", siaddr="0.0.0.0", ciaddr="0.0.0.0", flags=0x8000):
    body = struct.pack("!BBBBIHH", op, 1, 6, 0, xid, 0, flags)
    body += IPv4Address(ciaddr).packed + IPv4Address(yiaddr).packed + IPv4Address(siaddr).packed + b"\0" * 4
    body += mac_bytes(client_mac).ljust(16, b"\0") + b"\0" * 192 + DHCP_MAGIC
    for code, value in options:
        body += bytes([code, len(value)]) + value
    return (body + b"\xff").ljust(300, b"\0")


def dhcp_client_frame(src_mac, xid, kind, requested=None, server=None):
    options = [(53, bytes([kind])), (55, bytes([1, 3, 6, 12, 15, 42]))]
    if requested:
        options.append((50, IPv4Address(requested).packed))
    if server:
        options.append((54, IPv4Address(server).packed))
    return udp4(src_mac, BROADCAST, "0.0.0.0", "255.255.255.255", 68, 67, dhcp(1, xid, src_mac, options))


# ---------------------------------------------------------------- parsers

def parse_ethernet(frame):
    if len(frame) < 14:
        return None
    ethertype, offset = struct.unpack_from("!H", frame, 12)[0], 14
    vlan = None
    while ethertype in (0x8100, 0x88A8) and len(frame) >= offset + 4:
        tci, ethertype = struct.unpack_from("!HH", frame, offset)
        vlan, offset = tci & 0xFFF, offset + 4
    return {"dst": mac_str(frame[:6]), "src": mac_str(frame[6:12]), "type": ethertype,
            "vlan": vlan, "payload": frame[offset:]}


def parse_arp(p):
    if len(p) < 28 or p[:6] != b"\0\1\x08\0\x06\x04":
        return None
    return {"op": struct.unpack_from("!H", p, 6)[0], "sha": mac_str(p[8:14]), "spa": str(IPv4Address(p[14:18])),
            "tha": mac_str(p[18:24]), "tpa": str(IPv4Address(p[24:28]))}


def parse_ipv4(p):
    if len(p) < 20 or p[0] >> 4 != 4:
        return None
    ihl, total = (p[0] & 15) * 4, struct.unpack_from("!H", p, 2)[0]
    if ihl < 20 or struct.unpack_from("!H", p, 6)[0] & 0x1FFF:
        return None
    return {"src": str(IPv4Address(p[12:16])), "dst": str(IPv4Address(p[16:20])), "ttl": p[8],
            "proto": p[9], "payload": p[ihl:max(total, ihl)]}


def parse_ipv6(p):
    if len(p) < 40 or p[0] >> 4 != 6:
        return None
    proto, length, body = p[6], struct.unpack_from("!H", p, 4)[0], p[40:]
    body = body[:length]
    if proto == 0 and len(body) >= 8:  # hop-by-hop header, used by MLD
        proto, body = body[0], body[8 + body[1] * 8:]
    return {"src": str(IPv6Address(p[8:24])), "dst": str(IPv6Address(p[24:40])), "ttl": p[7],
            "proto": proto, "payload": body}


def parse_udp(p):
    if len(p) < 8:
        return None
    sport, dport, length = struct.unpack_from("!HHH", p)
    return {"sport": sport, "dport": dport, "payload": p[8:max(length, 8)]}


def parse_dhcp(p):
    if len(p) < 240 or p[236:240] != DHCP_MAGIC or p[2] != 6:
        return None
    options, i = {}, 240
    while i + 1 < len(p) and p[i] != 255:
        if p[i] == 0:
            i += 1
            continue
        value = p[i + 2:i + 2 + p[i + 1]]
        options[p[i]] = options.get(p[i], b"") + value
        i += 2 + p[i + 1]

    def ip(code):
        value = options.get(code, b"")
        return str(IPv4Address(value[:4])) if len(value) >= 4 else None

    zero = "0.0.0.0"
    addr = lambda at: (lambda s: None if s == zero else s)(str(IPv4Address(p[at:at + 4])))
    fqdn = options.get(81, b"")[3:]
    return {"op": p[0], "xid": struct.unpack_from("!I", p, 4)[0], "ciaddr": addr(12), "yiaddr": addr(16),
            "giaddr": addr(24), "mac": mac_str(p[28:34]), "kind": options.get(53, b"\0")[0] if options.get(53) else 0,
            "hostname": clean(options.get(12, b"") or fqdn.strip(b"\0")), "vendor_class": clean(options.get(60, b"")),
            "fingerprint": ",".join(map(str, options.get(55, b""))), "requested": ip(50), "server": ip(54),
            "mask": ip(1), "router": ip(3), "dns": ip(6), "domain": clean(options.get(15, b""))}


def _dns_name(p, i):
    parts, end, hops = [], None, 0
    while i < len(p):
        n = p[i]
        if n & 0xC0 == 0xC0:
            if i + 1 >= len(p) or hops > 20:
                raise ValueError("bad name")
            end = end or i + 2
            i, hops = (n & 0x3F) << 8 | p[i + 1], hops + 1
            continue
        i += 1
        if n == 0:
            return ".".join(parts), end or i
        parts.append(clean(p[i:i + n]))
        i += n
        if len(parts) > 40:
            break
    raise ValueError("bad name")


def parse_dns(p):
    """Returns (questions, records); a record is (name, type, value)."""
    questions, records = [], []
    try:
        _, _, qd, an, ns, ar = struct.unpack_from("!HHHHHH", p)
        i = 12
        for _ in range(min(qd, 60)):
            name, i = _dns_name(p, i)
            questions.append((name, struct.unpack_from("!H", p, i)[0]))
            i += 4
        for _ in range(min(an + ns + ar, 200)):
            name, i = _dns_name(p, i)
            kind, _, _, size = struct.unpack_from("!HHIH", p, i)
            i += 10
            data = p[i:i + size]
            if kind == 12:
                records.append((name, "PTR", _dns_name(p, i)[0]))
            elif kind == 33 and size > 6:
                records.append((name, "SRV", (_dns_name(p, i + 6)[0], struct.unpack_from("!H", data, 4)[0])))
            elif kind == 1 and size == 4:
                records.append((name, "A", str(IPv4Address(data))))
            elif kind == 28 and size == 16:
                records.append((name, "AAAA", str(IPv6Address(data))))
            elif kind == 16:
                texts, j = [], 0
                while j < len(data):
                    texts.append(clean(data[j + 1:j + 1 + data[j]]))
                    j += 1 + data[j]
                records.append((name, "TXT", [t for t in texts if t]))
            i += size
    except (struct.error, ValueError, IndexError):
        pass  # keep what was read before the damaged part
    return questions, records


CAPABILITIES = ["other", "repeater", "bridge", "access point", "router", "phone", "cable modem", "station"]


def _mgmt_ip(value):
    if len(value) >= 6 and value[1] == 1 and value[0] == 5:
        return str(IPv4Address(value[2:6]))
    return None


def parse_lldp(p):
    out, i = {"protocol": "LLDP"}, 0
    while i + 2 <= len(p):
        head = struct.unpack_from("!H", p, i)[0]
        kind, size = head >> 9, head & 0x1FF
        value, i = p[i + 2:i + 2 + size], i + 2 + size
        if kind == 0:
            break
        if kind == 1 and size > 1:
            out["chassis"] = mac_str(value[1:7]) if value[0] == 4 and size == 7 else clean(value[1:])
        elif kind == 2 and size > 1:
            out["port"] = mac_str(value[1:7]) if value[0] == 3 and size == 7 else clean(value[1:])
        elif kind == 4:
            out["port_description"] = clean(value)
        elif kind == 5:
            out["name"] = clean(value)
        elif kind == 6:
            out["description"] = clean(value, 400)
        elif kind == 7 and size >= 4:
            enabled = struct.unpack_from("!H", value, 2)[0]
            out["capabilities"] = [c for n, c in enumerate(CAPABILITIES) if enabled >> n & 1]
        elif kind == 8:
            out["ip"] = _mgmt_ip(value) or out.get("ip")
    return {k: v for k, v in out.items() if v}


def parse_bpdu(p):
    """Spanning tree: the sending switch and its port. p starts at the protocol id."""
    if len(p) < 27 or p[:2] != b"\0\0" or p[3] not in (0, 2):
        return {}
    return {"protocol": "STP", "chassis": mac_str(p[19:25]), "port": str(struct.unpack_from("!H", p, 25)[0] & 0xFFF)}


def parse_cdp(p):
    """p starts at the CDP version byte."""
    out, i = {"protocol": "CDP"}, 4
    names = {1: "name", 3: "port", 5: "description", 6: "model"}
    while i + 4 <= len(p):
        kind, size = struct.unpack_from("!HH", p, i)
        if size < 4:
            break
        value = p[i + 4:i + size]
        if kind in names:
            out[names[kind]] = clean(value, 400)
        elif kind == 2 and len(value) >= 13 and value[4:9] == b"\x01\x01\xcc\x00\x04":
            out["ip"] = str(IPv4Address(value[9:13]))
        elif kind == 4 and len(value) == 4:
            bits = struct.unpack("!I", value)[0]
            table = {1: "router", 2: "bridge", 8: "switch", 16: "host", 128: "phone"}
            out["capabilities"] = [n for b, n in table.items() if bits & b]
        i += size
    return {k: v for k, v in out.items() if v}


def parse_mndp(p):
    """MikroTik neighbour discovery, UDP 5678."""
    out, i = {"protocol": "MNDP"}, 4
    names = {5: "name", 7: "version", 8: "platform", 11: "serial", 12: "model", 16: "port"}
    while i + 4 <= len(p):
        kind, size = struct.unpack_from("!HH", p, i)
        value, i = p[i + 4:i + 4 + size], i + 4 + size
        if kind == 1 and size == 6:
            out["chassis"] = mac_str(value)
        elif kind == 17 and size == 4:
            out["ip"] = str(IPv4Address(value))
        elif kind in names:
            out[names[kind]] = clean(value)
    return {k: v for k, v in out.items() if v}


# TP-Link Easy Smart switches (TL-SG105E, TL-SG108E and relatives) answer a discovery broadcast, without a login.
# TP-Link does not document it. The format and this scrambling table are known from github.com/pklaus/smrt (GPLv3+).
_TPLINK = bytes.fromhex(
    "bf9be3ca63a24f683112bea41e4cbd831734566acf7d7ea9c41cac3abc84a003247890a80ce7742c29616cd52ac62094"
    "da6bf770cc0e42445be0ceeb2182cbb20186c74ef97b079149d0d1644a7348760816f393406005573c71e9981fdb8fae"
    "e899f59efe46aa4b4dd7d33b4785d69d97062e515e88a6d2042bf11ddfb0433fba898128f8ff370f3eb7de69ecc57f36"
    "b3c2e5b9255aedb8199cad1abbdc02e100f032fbd4fda711c1cdb115b5f652e22665a3b6f25c140b5f0de610797c6dc3"
    "752762ef54388ba12fc93387fa0a13962d6f1b188e505553ea8ad8395d419a8d7a228c80ee58590992ab9535663d7245"
    "d9af67e423b4fcc8c0a59fddf46e7730")


def tplink_scramble(data):
    s, j, out = bytearray(_TPLINK), 0, bytearray(data)
    for k in range(len(out)):
        i = (k + 1) % 256
        j = (j + s[i]) % 256
        s[i], s[j] = s[j], s[i]
        out[k] ^= s[(s[i] + s[j]) % 256]
    return bytes(out)


def tplink_discovery(src_mac, src_ip, sequence):
    """Operation 0, "who is there". It reads only; changes need other operations and a login."""
    head = struct.pack("!BB6s6sHIHHHHI", 1, 0, b"\0" * 6, mac_bytes(src_mac), sequence, 0, 36, 0, 0, 0, 0)
    return udp4(src_mac, BROADCAST, src_ip, "255.255.255.255", 29809, 29808, tplink_scramble(head + b"\xff\xff\0\0"))


def parse_tplink(data):
    p = tplink_scramble(data)
    if len(p) < 36 or p[0] != 1 or p[1] != 2 or p[-4:] != b"\xff\xff\0\0":
        return {}
    out, i = {"protocol": "TP-Link Easy Smart", "capabilities": ["switch"]}, 32
    names = {1: "model", 2: "name", 7: "version", 8: "hardware"}
    while i + 4 <= len(p) - 4:
        kind, size = struct.unpack_from("!HH", p, i)
        value, i = p[i + 4:i + 4 + size], i + 4 + size
        if kind in names:
            out[names[kind]] = clean(value.split(b"\0")[0])
        elif kind == 3 and size == 6:
            out["chassis"] = mac_str(value)
        elif kind == 4 and size == 4 and any(value):
            out["ip"] = str(IPv4Address(value))
        elif kind == 10 and size == 1:
            out["ports"] = value[0]
    return {k: v for k, v in out.items() if v} if out.get("chassis") else {}


def parse_nbns_name(p):
    """The NetBIOS name a Windows or Samba host registers or answers with."""
    if len(p) < 46 or p[12] != 0x20:
        return None
    raw = p[13:45]
    if any(not 65 <= b <= 80 for b in raw):
        return None
    name = bytes((raw[n] - 65) << 4 | raw[n + 1] - 65 for n in range(0, 32, 2))
    return clean(name[:15]) if name[15] in (0, 0x20) and name[0] != ord("*") else None


def parse_nbstat(p):
    """Names in the answer to nbstat_query()."""
    names = []
    if len(p) > 57:
        for n in range(p[56]):
            entry = p[57 + n * 18:75 + n * 18]
            if len(entry) == 18:
                name = clean(entry[:15])
                if name and entry[15] in (0, 0x20) and name not in names:
                    names.append(name)
    return names


def certificate_names(der):
    """Common names in a certificate, without verifying it (issuer first, subject last)."""
    names, i = [], 0
    while (i := der.find(b"\x06\x03\x55\x04\x03", i)) >= 0:
        size = der[i + 6] if i + 6 < len(der) else 0
        names.append(clean(der[i + 7:i + 7 + size]))
        i += 7
    return [n for n in names if n]


def html_title(body):
    m = re.search(rb"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    return clean(re.sub(rb"\s+", b" ", m.group(1))) if m else ""
