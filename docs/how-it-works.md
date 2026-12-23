# How it works

```
device ──Ethernet── Raspberry Pi ──Wi-Fi, SSH── Mac
                    agent                       control center, dashboard, saved data
```

## The Ethernet port is isolated

The agent moves the port into a network namespace of its own. Wi-Fi, Docker and the rest of the Pi cannot see it, and nothing is
routed or bridged. When the agent stops, the kernel gives the port back.

If the cable leads to the network the Pi's Wi-Fi is on, the agent recognizes the router or the Pi's own Wi-Fi address, stops, and forgets what it saw.

## Identification

1. The link change arrives as a kernel event, so there is no polling delay.
2. The agent listens to all frames: ARP, DHCP, IPv6, mDNS, LLDP, CDP, MikroTik discovery, SSDP and NetBIOS. The first one gives the MAC address, and with it the vendor.
3. It sends a few standard questions, so that quiet devices answer.
4. It checks about 30 common ports of the device at the other end and reads banners and page titles. It never signs in.

The vendor comes from the IEEE register that Raspberry Pi OS ships with systemd. No vendor list is part of this project.

## Lending an address

A single device that asks for an address and gets none would stay silent. After 3 seconds without another DHCP server or a second
device, the agent gives it the address it asks for, which is its usual one, or else 10.77.77.10. A lent address is marked and never shown as the device's own.

## Switches and hubs

A managed switch says what it is by LLDP, CDP, MikroTik discovery or spanning tree. TP-Link Easy Smart models answer a read-only discovery
question. An unmanaged switch or hub is assumed when two or more separate devices answer through one cable and nothing else explains it.

## Transport

The Mac opens an SSH connection to the Pi and reads events from it. The agent opens no port on the network. Each event has a
number, and the Mac asks for those it does not have yet, so nothing is lost or stored twice while one side is away.

## Storage

`data/jackfield.db` on the Mac, an SQLite file, holds networks, devices, map and history. The dashboard shows and edits it without the Pi. The Pi
keeps only a log of its recent plug-ins.
