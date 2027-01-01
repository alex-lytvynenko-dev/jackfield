"""A MikroTik that only knows the encrypted API, as it comes from the factory: without a certificate.
python3 tests/fake_mikrotik.py [PORT] runs one to try the dashboard with."""
import socketserver
import ssl
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "center"))
from jackfield.routers import Api, sentence        # noqa: E402

LISTS = {
    "/interface/print": [{"name": "WAN", "default-name": "ether1", "mac-address": "4C:5E:0C:10:20:41"}, {"name": "ether2", "default-name": "ether2", "mac-address": "4C:5E:0C:10:20:42"},
                         {"name": "ether5", "default-name": "ether5", "mac-address": "4C:5E:0C:10:20:45"}, {"name": "bridge1", "mac-address": "4C:5E:0C:10:20:42"}],
    "/ip/address/print": [{"address": "10.20.30.49/28", "interface": "bridge1"}, {"address": "192.168.1.70/24", "interface": "WAN"}],
    "/ip/dhcp-server/lease/print": [
        {"address": "10.20.30.53", "active-address": "10.20.30.53", "mac-address": "C0:74:AD:00:20:07", "host-name": "HT", "status": "bound", "disabled": "false"},
        {"address": "10.20.30.54", "mac-address": "00:1B:21:00:00:54", "comment": "laptop", "status": "waiting", "disabled": "false"},
        {"address": "10.20.30.61", "active-address": "10.20.30.61", "mac-address": "D8:3A:DD:00:40:01", "host-name": "pi", "status": "bound"}],
    "/ip/arp/print": [{"address": "10.20.30.55", "mac-address": "00:1B:21:00:00:55", "interface": "bridge1", "complete": "true"},
                      {"address": "10.20.30.56", "interface": "bridge1", "complete": "false"}, {"address": "192.168.1.1", "mac-address": "00:1D:AA:00:30:01", "interface": "WAN", "complete": "true"}],
    "/interface/bridge/host/print": [{"mac-address": "00:1B:21:00:00:55", "on-interface": "ether5"}, {"mac-address": "4C:5E:0C:10:20:45", "on-interface": "ether5", "local": "true"}],
}


class Router(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True

    def __init__(self, port=0, password="secret"):
        self.password, self.asked = password, []
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.tls.maximum_version = ssl.TLSVersion.TLSv1_2
        self.tls.set_ciphers("ADH:@SECLEVEL=0")
        with tempfile.TemporaryDirectory() as folder:
            file = str(Path(folder, "dh"))
            subprocess.run(["openssl", "dhparam", "-dsaparam", "-out", file, "1024"], check=True, capture_output=True)
            self.tls.load_dh_params(file)
        super().__init__(("127.0.0.1", port), Session)

    def handle_error(self, request, client_address):
        pass


class Session(socketserver.BaseRequestHandler):
    def handle(self):
        with self.server.tls.wrap_socket(self.request, server_side=True) as s:
            api, signed_in = Api(s), False
            while True:
                words = []
                while word := api._word():
                    words.append(word)
                self.server.asked.append(words[0])
                if words[0] == "/login":
                    signed_in = words[1:] == ["=name=jackfield", f"=password={self.server.password}"]
                    s.sendall((b"" if signed_in else sentence("!trap", "=message=invalid user name or password (6)")) + sentence("!done"))
                elif signed_in and words[0] in LISTS:
                    s.sendall(b"".join(sentence("!re", *(f"={k}={v}" for k, v in row.items())) for row in LISTS[words[0]]) + sentence("!done"))
                else:
                    s.sendall(sentence("!trap", "=message=no such command prefix") + sentence("!done"))


if __name__ == "__main__":
    Router(int(sys.argv[1]) if len(sys.argv) > 1 else 8729).serve_forever()
