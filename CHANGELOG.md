# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/). Before 1.0, minor versions may include breaking changes.

## [Unreleased]

### Added

- Direct connection: the Mac itself can take the place of the Raspberry Pi and identify what is connected to its own Ethernet port or USB-Ethernet adapter. Chosen and set up in Setup.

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
