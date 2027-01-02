# How it works

```
device ──Ethernet── Raspberry Pi ──Wi-Fi, SSH── Mac
                    agent                       control center, dashboard, saved data

device ──Ethernet── Mac
                    agent, control center, dashboard, saved data
```

The agent is the same program in both places. Only the way it gets hold of the port differs.

## The Ethernet port is isolated

**On a Raspberry Pi** the agent moves the port into a network namespace of its own. Wi-Fi, Docker and the rest of the Pi cannot see it, and nothing is
routed or bridged. When the agent stops, the kernel gives the port back.

**On a PC with Linux** it is the same as on a Pi, except that the agent runs only while the control center is connected to it. systemd starts it for that connection, and when it ends, Linux gives the port back.

**On a Mac** there are no namespaces. Instead, macOS stops using the port: its network service is switched off, so the Mac takes neither an address nor its internet
connection from the cable. The port gets no address in macOS at all. The agent works with raw frames and speaks the little TCP and UDP it needs by itself
(`wire.py`), so an address range that is also in use on the Wi-Fi does no harm.

Raw frames need administrator rights. Only one small file has them, `macport.py`, which **Set up this Mac** installs as a system service. It lends the frames of one Ethernet
port to the agent, only for your account, and switches the network service on again as soon as the agent ends. The agent itself runs as an ordinary program.


If the cable leads to the network the Wi-Fi is on, the agent recognizes the router or the Wi-Fi address of the Pi or the Mac, stops, and forgets what it saw.

## Identification

1. The link change arrives as a kernel event, so there is no polling delay.
2. The agent listens to all frames: ARP, DHCP, IPv6, mDNS, LLDP, CDP, MikroTik discovery, SSDP and NetBIOS. The first one gives the MAC address, and with it the vendor.
3. It sends a few standard questions, so that quiet devices answer.
4. It checks about 30 common ports of the device at the other end and reads banners and page titles. It never signs in.

The vendor comes from the IEEE register that Raspberry Pi OS ships with systemd. For a Mac, setting it up downloads the same file. No vendor list is part of this project.

## Lending an address

A single device that asks for an address and gets none would stay silent. After 3 seconds without another DHCP server or a second
device, the agent gives it the address it asks for, which is its usual one, or else 10.77.77.10. A lent address is marked and never shown as the device's own.

## Switches and hubs

A managed switch says what it is by LLDP, CDP, MikroTik discovery or spanning tree. TP-Link Easy Smart models answer a read-only discovery
question. An unmanaged switch or hub is assumed when two or more separate devices answer through one cable and nothing else explains it.

## Transport

On the Mac itself, the control center starts the agent and reads its output. With a Raspberry Pi, the Mac opens an SSH connection to the Pi and reads events from it. The agent opens no port on the network. Each event has a
number, and the Mac asks for those it does not have yet, so nothing is lost or stored twice while one side is away.

## Phones and other computers

Tailscale's Serve function gives the Mac an HTTPS address inside the owner's private network and passes requests to a second port, 127.0.0.1:8792, which is
open only while sharing is on. Everything that arrives there counts as foreign, whatever its headers say, and needs the cookie of a paired device. The database holds only a hash of
it. A paired device reaches a fixed list of functions (`ALLOWED` in `sharing.py`). Its browser keeps the page and the last state for the time when the Mac does not answer.

## Storage

`jackfield.db` in the data folder on the Mac, an SQLite file, holds networks, devices, map and history. The dashboard shows and edits it without the Pi. The Pi
keeps only a log of its recent plug-ins.
