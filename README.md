<p align="center">
  <img src="docs/images/hero.svg" alt="Jackfield: a compass rose with an Ethernet port at its centre, its lines leading to a router, a camera, a server and a laptop. Knows what you plugged in. Network mapper for Linux, Mac and Windows." width="100%">
</p>

# Jackfield

**Plug a cable in, see what is at the other end, and get a map of your network.** Your Mac or Linux PC
itself, or a Raspberry Pi, identifies whatever you connect to its Ethernet port. A dashboard on your computer shows it at once, keeps it, and draws the map.

![The map of an invented home network: two internet routers, a main router, switches and the devices behind them](docs/images/map.png)

- **Answers at once.** IP address, MAC address, vendor, host name, link speed and open services appear while you still hold the cable.
- **Draws the map.** Devices, ports, cables with their colors, WAN and LAN addresses, and routers that stand in for each other. Export it as PDF or SVG.
- **With or without a Raspberry Pi.** Carry a Pi to the device, or connect the device to your Mac or Linux PC by cable. Switch between the two in Setup.
- **Never touches your main network.** The Ethernet port is kept apart from everything else on the Pi or the computer. If the cable leads to the Wi-Fi's own network, it stops and forgets what it saw.
- **On your phone and other computers too.** Pair them by QR code. The data stays on your computer, and the connection is private and encrypted, through [Tailscale](https://tailscale.com).
- **Optional AI.** It guesses what a device is, gives an opinion about the whole network and answers questions. Use a Claude subscription, an Anthropic API key, or any OpenAI-compatible address such as a model on your own computer.
- **Your data stays with you.** Everything is saved in one file on your computer. Jackfield has no account and no telemetry, and it asks before anything goes to an AI.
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

- A computer: a Mac, a PC with Linux, or a PC with Windows 11. The section for your system below says what it needs.
- Something to plug your devices into:
  - **The computer's own Ethernet port** or a USB-Ethernet adapter, on a Mac or Linux. The computer needs Wi-Fi or a second port for its own connection, and you need its administrator password once.
  - Or **a Raspberry Pi** with an Ethernet port and Raspberry Pi OS 12 (Bookworm) or later, connected by Wi-Fi. On Windows this is the only way for now.
- Chrome, Chromium, Edge or Brave, for "Save as PDF" only.

## Install on Linux

For Ubuntu 24.04, Debian 12 and later. Ubuntu 22.04 and systems based on it have a Python that is too old for the PC's own port; with a Raspberry Pi they work.

```bash
sudo apt install git python3 libsecret-tools
git clone https://github.com/alex-lytvynenko-dev/jackfield.git
cd jackfield
linux/menu.sh
```

1. Open **Jackfield** from the menu of applications. It runs in the background and opens http://localhost:8790. Without a desktop, run `./jackfield`.
2. Choose **This PC**. In **Setup**, press **Set up this PC** and enter your administrator password. Without a desktop, run `sudo agent/install-linux.sh` instead.
3. Connect a device to the PC's Ethernet port.

In **Setup** you can also let Jackfield start when you log in, and quit it. [More about Linux](docs/getting-started.md#linux)

## Install on a Mac

For macOS 13 and later.

```bash
xcode-select --install      # Apple's Command Line Tools, if they are missing
git clone https://github.com/alex-lytvynenko-dev/jackfield.git
cd jackfield
mac/build.sh
```

1. Open the app **Jackfield** from Spotlight or Launchpad. It has a window of its own, waits in the menu bar and can open at login. `./jackfield` in Terminal does the same in the browser.
2. Choose **This Mac**. In **Setup**, press **Set up this Mac** and enter your administrator password.
3. Connect a device to the Mac's Ethernet port.

[More about the Mac app](docs/getting-started.md#the-mac-app)

## Install on Windows

For Windows 11, with a Raspberry Pi.

1. Install Python 3.9 or later from [python.org](https://www.python.org/downloads/). Windows' OpenSSH Client is needed as well and is usually there.
2. Get Jackfield with `git clone https://github.com/alex-lytvynenko-dev/jackfield.git`, or [download the ZIP file](https://github.com/alex-lytvynenko-dev/jackfield/archive/refs/heads/main.zip) and extract it.
3. Double-click `jackfield.cmd`. It opens http://localhost:8790 and runs until you close its window.
4. Go on with the Raspberry Pi below. [More about Windows](docs/getting-started.md#windows)

## With a Raspberry Pi

1. Check that `ssh user@raspberrypi.local` signs in with a key, without asking for a password, and that `sudo` on the Pi asks for none either. [How to prepare the Pi](docs/getting-started.md#prepare-the-raspberry-pi)
2. Start Jackfield and choose **A Raspberry Pi**.
3. In **Setup**, enter the Pi's SSH host and press **Install or update the agent**.
4. Plug a device into the Pi.

[Getting started](docs/getting-started.md) has the details, updates and removal.

## Documentation

| Document | Contents |
|---|---|
| [Getting started](docs/getting-started.md) | Linux, Mac, Windows or a Pi: install, first cable, update, remove |
| [Using the dashboard](docs/using-the-dashboard.md) | Networks, devices, ports, addresses, switches, uplink groups, map, AI |
| [Phones and other computers](docs/phones-and-computers.md) | Pair a device, what it can do, when the computer is asleep, backups |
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
- **Windows:** tried with Windows' Python and SSH under Wine, and by automated tests on Windows, not by hand on a real PC.

## Limits

- One device at a time: it identifies what is on its cable. It does not scan a network from afar.
- An unmanaged switch or a hub never says that it is there. It is assumed when several devices answer through one cable; behind a router, add it by hand.
- A device with a fixed address that sends nothing and answers nothing may show only its MAC address.
- On Windows, the PC's own Ethernet port cannot be used yet.
- [Reading the lists of a MikroTik](docs/mikrotik.md) needs Python 3.10 or later, so on a Mac not the one from Apple.
- On Linux, the PC's own Ethernet port needs systemd and Python 3.11 or later. Other distributions than Ubuntu have not been tried.

**Use it only on networks and devices that are yours or that you may examine.**

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
