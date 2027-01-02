<p align="center">
  <img src="docs/images/hero.svg" alt="Jackfield: a compass rose with an Ethernet port at its centre, its lines leading to a router, a camera, a server and a laptop. Knows what you plugged in. Network mapper for Raspberry Pi and Mac." width="100%">
</p>

# Jackfield

**Plug a cable in, see what is at the other end, and get a map of your network.** Your Mac or Linux PC
itself, or a Raspberry Pi, identifies whatever you connect to its Ethernet port. A dashboard on your computer shows it at once, keeps it, and draws the map.

![The map of an invented home network: two internet routers, a main router, switches and the devices behind them](docs/images/map.png)

- **Answers at once.** IP address, MAC address, vendor, host name, link speed and open services appear while you still hold the cable.
- **Draws the map.** Devices, ports, cables with their colors, WAN and LAN addresses, and routers that stand in for each other. Export it as PDF or SVG.
- **With or without a Raspberry Pi.** Carry a Pi to the device, or connect the device to your Mac or Linux PC by cable. Switch between the two in Setup.
- **Never touches your main network.** The Ethernet port is kept apart from everything else on the Pi or the Mac. If the cable leads to the Wi-Fi's own network, it stops and forgets what it saw.
- **On your phone and other computers too.** Pair them by QR code. The data stays on the Mac, and the connection is private and encrypted, through [Tailscale](https://tailscale.com).
- **Optional AI.** It guesses what a device is, gives an opinion about the whole network and answers questions. Use a Claude subscription, an Anthropic API key, or any OpenAI-compatible address such as a model on your own computer.
- **Your data stays with you.** Everything is saved in one file on the Mac. Jackfield has no account and no telemetry, and it asks before anything goes to an AI.
- **On macOS, Windows and Linux.** On Windows with a Raspberry Pi only, for now; on a Mac or Linux also with the computer's own Ethernet port.
- **Nothing to install besides Python.** Both programs use the standard library only.
- **English and Ukrainian.**

## Try it without any hardware

```bash
git clone https://github.com/alex-lytvynenko-dev/jackfield.git
cd jackfield
./jackfield --demo
```

On Windows, run `.\jackfield.cmd --demo`. The demo opens an invented home network with a simulated Pi. Nothing is saved.

## What you need

- A Mac, a PC with Windows 11, or a PC with Linux. Where these pages say "the Mac", the same is true for the PC unless they say otherwise.
- On Windows: Python 3.9 or later from [python.org](https://www.python.org/downloads/) and Windows' OpenSSH Client. [Getting started](docs/getting-started.md#windows) has the steps.
- On Linux: Python 3.9 or later; 3.11 or later and systemd to use the PC's own port. Tested with Ubuntu 24.04 in a virtual machine with a simulated cable, not yet on a real computer. [Getting started](docs/getting-started.md#linux) has the steps.
- On a Mac: Python 3.9 or later. The one from Apple's Command Line Tools (`xcode-select --install`) is enough, except for [reading the lists of a MikroTik](docs/mikrotik.md), which needs Python 3.10 or later from [python.org](https://www.python.org/downloads/) or Homebrew.
- One of these to connect the devices to:
  - **The Mac itself** (not yet a PC with Windows), with an Ethernet port or a USB-Ethernet adapter, Wi-Fi for its own connection, and an administrator password once. A Mac needs Apple's Command Line Tools.
  - **A Raspberry Pi** with an Ethernet port and Raspberry Pi OS 12 (Bookworm) or later, connected by **Wi-Fi**, with SSH access by key and `sudo` without a password.
- Chrome, Edge or Brave for "Save as PDF" only.

## Install

On a Mac with macOS 13 or later, `mac/build.sh` makes the app Jackfield and puts it into the folder Applications of your account. It has a window of its own, can
open at login and waits in the menu bar. Without it, `./jackfield` in Terminal does the same in the browser, for as long as Terminal is open.

On Linux, without a Raspberry Pi:

```bash
sudo apt install git python3 libsecret-tools      # on Ubuntu and Debian
git clone https://github.com/alex-lytvynenko-dev/jackfield.git
cd jackfield
./jackfield
```

1. The dashboard opens at http://localhost:8790. Choose **This PC** and press **Set up this PC** in Setup. Linux asks for an administrator password, once. Without a desktop, run `sudo agent/install-linux.sh` instead.
2. Connect a device to the PC's Ethernet port. The PC needs Wi-Fi or a second port for its own connection.
3. To start Jackfield from the menu of applications from now on, run `linux/menu.sh`.

With the Mac itself:

1. Open the app, or start the control center with `./jackfield` and go to http://localhost:8790.
2. In **Setup**, choose **this Mac, directly** and press **Set up this Mac**.
3. Connect a device to the Mac's Ethernet port.

With a Raspberry Pi:

1. Check that `ssh user@raspberrypi.local` signs in without asking for a password.
2. Open the app, or start the control center with `./jackfield`.
3. In **Setup**, enter the Pi's SSH host and press **Install or update the agent**.
4. Plug a device into the Pi.

[Getting started](docs/getting-started.md) has the details, updates and removal.

## Documentation

| Document | Contents |
|---|---|
| [Getting started](docs/getting-started.md) | This Mac or a Pi: install, first cable, update, remove |
| [Using the dashboard](docs/using-the-dashboard.md) | Networks, devices, ports, addresses, switches, uplink groups, map, AI |
| [Phones and other computers](docs/phones-and-computers.md) | Pair a device, what it can do, when the Mac is asleep, backups |
| [How it works](docs/how-it-works.md) | Isolation of the port, identification, address lending, transport, storage |
| [MikroTik lists](docs/mikrotik.md) | Fill in addresses from the router's DHCP leases, with a read-only user |
| [Privacy and security](docs/privacy-and-security.md) | What is recorded, what the AI gets, what the agent sends into a cable |
| [Troubleshooting](docs/troubleshooting.md) | No Ethernet port, the Pi is offline, no address, the wrong device |
| [Development](docs/development.md) | Code layout, tests, translations |
| [Changelog](CHANGELOG.md) | What changed |

## New and not yet tried for real

These parts pass their tests, but so far only with stand-ins. If one fails for you, please [open an issue](https://github.com/alex-lytvynenko-dev/jackfield/issues).

- **Phones and other computers:** not yet tried with a real phone or a real Tailscale network.
- **Linux:** tried in a virtual machine with Ubuntu 24.04 and a simulated cable, not on a real computer.
- **Windows:** tried with Windows' Python and SSH under Wine, not on a real PC.

## Limits

- One device at a time: it identifies what is on its cable. It does not scan a network from afar.
- An unmanaged switch or a hub never says that it is there. It is assumed when several devices answer through one cable; behind a router, add it by hand.
- A device with a fixed address that sends nothing and answers nothing may show only its MAC address.
- On Windows, the PC's own Ethernet port cannot be used yet.
- On Linux, the PC's own Ethernet port needs systemd. Other distributions than Ubuntu have not been tried.

**Use it only on networks and devices that are yours or that you may examine.**

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
