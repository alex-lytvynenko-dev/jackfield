# Development

| Folder | Contents |
|---|---|
| `agent/` | Runs on the Pi or the Mac: port and namespace on Linux (`netif.py`), lending a Linux PC's own port to the control center (`lend.py`), port on macOS (`mac.py`, `wire.py`, and `macport.py`, which runs as root), frames (`packets.py`), questions (`probe.py`), one plug-in (`session.py`), service (`agent.py`), installers |
| `center/jackfield/` | Runs on the Mac: web server (`__main__.py`), storage (`store.py`, `ports.py`, `cables.py`, `uplink.py`), connection to the agent and setting it up (`link.py`), what differs between macOS, Windows and Linux (`system.py`), taking back deletions (`undo.py`), moving the data out of the folder of the program (`move.py`), looking for new versions (`updates.py`), running without a terminal on Linux (`background.py`), AI (`ai.py`), MikroTik (`routers.py`), phones and other computers (`sharing.py`), PDF (`pdf.py`), demo (`demo.py`) |
| `center/jackfield/static/` | The dashboard, plain JavaScript modules without a build step. `map.js` works out the picture, `qr.js` the QR code, and `sw.js` keeps the page on paired devices |
| `mac/`, `linux/` | The Mac app, the entry in the menu of Linux |
| `tests/` | Tests and stand-ins |

Python's standard library only, on both sides. There is nothing to build.

## Tests

```bash
python3 -m unittest discover tests
```

They need neither a Pi nor a network, and run on macOS, Windows and Linux. What a system lacks is skipped there. The map test uses Node.js and the PDF test a Chromium browser; without them these are skipped.

`tests/on_pi.sh user@raspberrypi.local` plays a device, a DHCP client, a router, the main network and a switch on a Pi, in a sandbox without root. It leaves nothing behind.

`sudo python3 tests/mac_net.py` tries the direct connection with real macOS networking and a simulated cable. It touches no real port and leaves nothing behind.

`tests/fake_mikrotik.py` is a stand-in for the router's API.

`tests/fake_tailscale.py` is a stand-in for Tailscale's command.

## Texts and languages

Texts say "Mac", "macOS" and "Keychain". On Windows and Linux, `i18n.js` shows the right words instead, in both languages. Each text in the dashboard goes through `t(...)` or `say(...)` and has its translation in `static/i18n.js`. `tests/test_language.py` fails when one is missing.

## Test data

Use invented devices, names and addresses only, never recordings from a real network.
