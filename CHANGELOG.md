# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/). Before 1.0, minor versions may include breaking changes.

## [Unreleased]

## [0.2.0] - 2027-01-02

### Added

- A Mac app, made with `mac/build.sh`: a window of its own, a symbol in the menu bar, and a start at login. To update it, get the new files and run `mac/build.sh` again.
- A notice when there is a new version. It can be switched off in Setup.
- Direct connection: the Mac itself can take the place of the Raspberry Pi and identify what is connected to its own Ethernet port or USB-Ethernet adapter. Chosen and set up in Setup.
- Phones and other computers: they are paired by QR code and use the data on the Mac through Tailscale. Each opens its own network and has its own language. While the Mac sleeps, they show their last copy.
- The network that receives new plug-ins can be chosen on any device. Opening a network on the Mac still chooses it.
- A new dashboard: a menu at the side, a search for everything that is known of a device, rooms to choose from, the ports of each device as small sockets in the color of their cables, details in tabs beside the list, a history by days, a map that fills the window, and a light and a dark look to choose from. On phones the menu is at the bottom.
- The first start asks whether devices are plugged into this Mac or a Raspberry Pi.
- The map can be zoomed and moved by finger, trackpad and mouse. On a touch screen, hold a device to drag it.
- A daily copy of all networks; the last 14 are kept. Setup brings a network back from one, next to the others.
- Undo after deleting a device, a network or an uplink group, for an hour in Setup.
- Several devices can be added at once, also from a pasted list, and several can be chosen to set their room or type, connect them or delete them.
- The demo has a button that plugs in another device.
- Windows: the control center runs on Windows 11 with a Raspberry Pi as the analyzer. Started with `jackfield.cmd`; passwords are in the Credential Manager. The PC's own Ethernet port is not supported yet.
- Linux: the control center runs on a PC with Linux, with a Raspberry Pi or the PC's own Ethernet port as the analyzer. Passwords are in the keyring of the desktop, or without one in a file for your account only. From the menu of applications it runs in the background, and it can start at login.
- Networks, devices and ports have permanent IDs in the database, as a basis for the exchange between copies. The old file is kept as `jackfield.db.before-sharing`.

### Changed

- The data is in a folder of its own, `~/Library/Application Support/Jackfield` on a Mac. It is copied from `data` at the first start; the old folder stays as it was.
- The AI guesses only after you have agreed to it. Who saved Setup before keeps that choice.
- Without an analyzer the status says "Not set up yet" instead of "Pi offline", and the choice made at the first start is kept at once.

### Not tried for real yet

- Phones and other computers: not with a real phone or a real Tailscale network.
- Linux: only in a virtual machine with a simulated cable.
- Windows: only under Wine and by automated tests, not by hand on a real PC.

## [0.1.0] - 2026-12-23

First public release.

### Added

- Agent for the Raspberry Pi: identifies the device on the Ethernet port by MAC address, vendor, IP address, name and services, with the port isolated from the rest of the Pi. Installed, updated and removed over SSH.
- Dashboard for the Mac with a live card, devices, ports, history and several networks, in English and Ukrainian.
- Network map with ports, cable colors, WAN and LAN addresses, network cards and uplink groups. Export as PDF and SVG.
- Recognition of routers with a MAC address for each port, managed switches and TP-Link Easy Smart switches.
- Optional AI: guesses about devices and advice about the whole network, with a Claude subscription, an Anthropic API key or an OpenAI-compatible address.
- Optional reading of DHCP leases and the ARP table of a MikroTik with a read-only user.
- `--demo`: an invented network with a simulated Pi.

### Known limitations

- The control center runs on macOS only.
- One Pi at a time.
- An unmanaged switch behind a router has to be added by hand.
- There is no installer for the Mac: it is started from its folder.
