<p align="center">
  <img src="docs/images/hero.svg" alt="Jackfield: a compass rose with an Ethernet port at its centre, its lines leading to a router, a camera, a server and a laptop. Knows what you plugged in. Network mapper for Raspberry Pi and Mac." width="100%">
</p>

# Jackfield

**Plug a cable in, see what is at the other end, and get a map of your network.** A Raspberry Pi identifies whatever you
connect to its Ethernet port. A dashboard on your Mac shows it at once, keeps it, and draws the map.

![The map of an invented home network: two internet routers, a main router, switches and the devices behind them](docs/images/map.png)

- **Answers at once.** IP address, MAC address, vendor, host name, link speed and open services appear while you still hold the cable.
- **Draws the map.** Devices, ports, cables with their colors, WAN and LAN addresses, and routers that stand in for each other. Export it as PDF or SVG.
- **Never touches your main network.** The Pi reports over Wi-Fi and keeps its Ethernet port apart from everything else. If the cable leads to the Wi-Fi's own network, it stops and forgets what it saw.
- **Optional AI.** It guesses what a device is, gives an opinion about the whole network and answers questions. Use a Claude subscription, an Anthropic API key, or any OpenAI-compatible address such as a model on your own computer.
- **Your data stays with you.** Everything is saved in one file on the Mac. There is no account and no telemetry.
- **Nothing to install besides Python.** Both programs use the standard library only.
- **English and Ukrainian.**

## Try it without a Raspberry Pi

```bash
git clone https://github.com/alex-lytvynenko-dev/jackfield.git
cd jackfield
./jackfield --demo
```

The demo opens an invented home network with a simulated Pi. Nothing is saved.

## What you need

- A Mac with Python 3.9 or later. The one from Apple's Command Line Tools (`xcode-select --install`) is enough, except for [reading the lists of a MikroTik](docs/mikrotik.md), which needs Python 3.10 or later from [python.org](https://www.python.org/downloads/) or Homebrew.
- A Raspberry Pi with an Ethernet port and Raspberry Pi OS 12 (Bookworm) or later, connected by **Wi-Fi**. The analyzer takes over the Ethernet port.
- SSH access to the Pi with a key, and `sudo` without a password.
- Chrome, Edge or Brave for "Save as PDF" only.

## Install

1. Check that `ssh user@raspberrypi.local` signs in without asking for a password.
2. Start the control center with `./jackfield`. It opens http://localhost:8790.
3. In **Setup**, enter the Pi's SSH host and press **Install or update the agent**.
4. Plug a device into the Pi.

[Getting started](docs/getting-started.md) has the details, updates and removal.

## Documentation

| Document | Contents |
|---|---|
| [Getting started](docs/getting-started.md) | Install, first cable, update, remove, several Pis |
| [Using the dashboard](docs/using-the-dashboard.md) | Networks, devices, ports, addresses, switches, uplink groups, map, AI |
| [How it works](docs/how-it-works.md) | Isolation of the port, identification, address lending, transport, storage |
| [MikroTik lists](docs/mikrotik.md) | Fill in addresses from the router's DHCP leases, with a read-only user |
| [Privacy and security](docs/privacy-and-security.md) | What is recorded, what the AI gets, what the agent sends into a cable |
| [Troubleshooting](docs/troubleshooting.md) | The Pi is offline, no address, the wrong device |
| [Development](docs/development.md) | Code layout, tests, translations |
| [Changelog](CHANGELOG.md) | What changed |

## Limits

- One device at a time: it identifies what is on its cable. It does not scan a network from afar.
- An unmanaged switch or a hub never says that it is there. It is assumed when several devices answer through one cable; behind a router, add it by hand.
- A device with a fixed address that sends nothing and answers nothing may show only its MAC address.
- The control center runs on macOS only, because it keeps passwords in the Keychain.

**Use it only on networks and devices that are yours or that you may examine.**

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
