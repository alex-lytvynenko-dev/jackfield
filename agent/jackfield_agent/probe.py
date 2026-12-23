"""Short, read-only questions to one device: open ports, banners, names. Nothing is logged in to."""
import asyncio
import contextlib
import re
import socket
import ssl

from . import packets as pk

PORTS = {21: "ftp", 22: "ssh", 23: "telnet", 53: "dns", 80: "http", 139: "netbios", 443: "https", 445: "smb",
         515: "printer (lpd)", 548: "afp", 554: "rtsp (camera)", 631: "ipp (printer)", 1400: "sonos", 1883: "mqtt",
         3000: "http", 3389: "remote desktop", 5000: "http", 5001: "https", 5900: "vnc", 6668: "tuya",
         7000: "airplay", 8000: "http", 8006: "proxmox", 8008: "google cast", 8009: "google cast", 8080: "http",
         8123: "home assistant", 8291: "mikrotik winbox", 8729: "mikrotik api", 8443: "https", 9100: "printer (raw)", 9443: "https",
         32400: "plex", 62078: "apple device"}
HTTP_PORTS = {80, 1400, 3000, 5000, 8000, 8008, 8080, 8123}
HTTPS_PORTS = {443, 5001, 8006, 8443, 9443}


async def connect(ns, ip, port, scope, timeout=1.2):
    with ns.inside():
        s = socket.socket(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM)
    s.setblocking(False)
    target = (ip, port, 0, scope) if ":" in ip else (ip, port)
    try:
        await asyncio.wait_for(asyncio.get_running_loop().sock_connect(s, target), timeout)
        return s
    except BaseException:
        s.close()
        raise


async def exchange(ns, ip, port, scope, send=b"", tls=False, limit=16384, timeout=2.5):
    """Returns (received bytes, certificate or None)."""
    s = await connect(ns, ip, port, scope)
    context = None
    if tls:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        with contextlib.suppress(ssl.SSLError, ValueError):
            context.minimum_version = ssl.TLSVersion.TLSv1
            context.set_ciphers("ALL:@SECLEVEL=0")
    writer = None
    data, cert = b"", None
    try:
        async with asyncio.timeout(timeout):
            reader, writer = await asyncio.open_connection(sock=s, ssl=context, server_hostname="" if tls else None)
            if tls:
                cert = writer.get_extra_info("ssl_object").getpeercert(binary_form=True)
            if send:
                writer.write(send)
                await writer.drain()
            while len(data) < limit:
                part = await reader.read(4096)
                if not part:
                    break
                data += part
                if not send:
                    break
    except (OSError, asyncio.TimeoutError, ssl.SSLError):
        pass
    finally:
        if writer:
            writer.transport.abort()
        else:
            s.close()
    return data, cert


def _literal(ip):
    return f"[{ip}]" if ":" in ip else ip


async def http(ns, ip, port, scope, path="/", tls=False):
    ask = (f"GET {path} HTTP/1.1\r\nHost: {_literal(ip)}\r\nUser-Agent: jackfield\r\n"
           "Accept: */*\r\nConnection: close\r\n\r\n").encode()
    data, cert = await exchange(ns, ip, port, scope, ask, tls)
    head, _, body = data.partition(b"\r\n\r\n")
    out = {}
    if m := re.search(rb"^server:\s*(.+?)\r?$", head, re.I | re.M):
        out["server"] = pk.clean(m.group(1))
    if m := re.search(rb"^www-authenticate:.*?realm=\"?([^\"\r\n]+)", head, re.I | re.M):
        out["realm"] = pk.clean(m.group(1))
    if m := re.search(rb"^location:\s*(.+?)\r?$", head, re.I | re.M):
        out["redirect"] = pk.clean(m.group(1))
    if title := pk.html_title(body):
        out["title"] = title
    if cert:
        out["certificate"] = pk.certificate_names(cert)[-2:]
    return out, body


async def udp_ask(ns, ip, port, payload, scope=0, wait=1.0, source_ip=None):
    """Send one datagram and collect the answers of that device."""
    loop, answers = asyncio.get_running_loop(), []
    with ns.inside():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        if source_ip:
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(source_ip))
        s.sendto(payload, (ip, port))
        async with asyncio.timeout(wait):
            while len(answers) < 20:
                answers.append(await loop.sock_recvfrom(s, 4096))
    except (OSError, asyncio.TimeoutError):
        pass
    finally:
        s.close()
    return answers


async def ports(ns, ip, scope):
    async def one(port):
        try:
            (await connect(ns, ip, port, scope)).close()
            return port
        except (OSError, asyncio.TimeoutError):
            return None
    return sorted(p for p in await asyncio.gather(*map(one, PORTS)) if p)


async def upnp(ns, ip, our_ip, session, mac):
    ask = b"M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 1\r\nST: ssdp:all\r\n\r\n"
    answers = await udp_ask(ns, "239.255.255.250", 1900, ask, wait=1.8, source_ip=our_ip)
    seen = set()
    for data, peer in answers:
        m = re.search(rb"^location:\s*http://([\d.]+):(\d+)(/\S*)", data, re.I | re.M)
        # The description is only fetched from the device itself, wherever the answer points.
        if peer[0] != ip or not m or m.group(1).decode() != ip or m.group(0) in seen or len(seen) > 2:
            continue
        seen.add(m.group(0))
        port = int(m.group(2))
        if not 0 < port < 65536:
            continue
        _, body = await http(ns, ip, port, 0, pk.clean(m.group(3)))
        about = {}
        for tag in ("friendlyName", "manufacturer", "modelName", "modelNumber", "modelDescription"):
            if t := re.search(rf"<{tag}>([^<]+)</{tag}>".encode(), body):
                about[tag] = pk.clean(t.group(1))
        if about:
            session.add_name(mac, about.get("friendlyName"), "upnp")
            session.add_fact(mac, "upnp", about)
            return


async def device(ns, session, mac, ip, our_ip, scope, publish):
    """Ask the device at the other end about itself; publish after each group of answers."""
    async def names():
        for data, peer in await udp_ask(ns, ip, 137, pk.nbstat_query()):
            if peer[0] == ip and (found := pk.parse_nbstat(data)):
                session.add_name(mac, found[0], "netbios")

    async def services():
        found = await ports(ns, ip, scope)
        session.add_fact(mac, "open_ports", {str(p): PORTS[p] for p in found})
        publish()
        banners, web = {}, {}

        async def ask(port):
            if port in (21, 22, 23):
                data, _ = await exchange(ns, ip, port, scope, timeout=1.5)
                if text := pk.clean(data):
                    banners[str(port)] = text
            elif port in HTTP_PORTS | HTTPS_PORTS:
                about, _ = await http(ns, ip, port, scope, tls=port in HTTPS_PORTS)
                if about:
                    web[str(port)] = about
        await asyncio.gather(*(ask(p) for p in found), return_exceptions=True)
        session.add_fact(mac, "banners", banners)
        session.add_fact(mac, "web", web)

    jobs = [services()]
    if ":" not in ip:
        jobs += [names(), upnp(ns, ip, our_ip, session, mac)]
    await asyncio.gather(*jobs, return_exceptions=True)
    publish()
