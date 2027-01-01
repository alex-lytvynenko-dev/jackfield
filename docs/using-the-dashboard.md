# Using the dashboard

![The list of devices, with the printer that is plugged in at the top](images/devices.png)

## Finding your way

The menu on the left leads to the devices, the map, the history and Setup. Below it are the questions and notes for the AI, and the status of the
analyzer with the button that stops and starts it. On a phone the same menu is at the bottom of the screen, partly behind **More**.

- **Search** (⌘K) finds a device by name, room, vendor, model, notes, IP or MAC address, in any way of writing it. On the map it also moves to the device.
- The buttons above the list show one room. The small sockets in a row are the ports of the device, filled with the color of the cable in them. Click on one to connect it.
- The details of a device open beside the list: **Overview**, **Ports and addresses**, and what the analyzer **Recorded**.
- What you delete can be taken back with **Undo** right afterwards, or for an hour in Setup under **Recently deleted**. Older states of a network come back from the daily copies in Setup.
- The look follows the system. Light and dark can be chosen at the bottom left, on each device for itself.

## Networks

A network is a named collection of devices with its own map and history. Its devices may sit in different subnets. The menu below the
name Jackfield makes, opens, renames, copies and deletes networks, and saves them to a file or opens them from one. New findings go to the
network that is open when the cable is plugged in.

## Devices and ports

A device that was plugged in before is recognized by its MAC address and updated, not added again.

**Add**, then **Several devices** fills a network faster: type names and press Enter after each, or paste a list from a spreadsheet, a router, another
scanner or the command `arp -a`. The first line of a list may name its columns. IP and MAC addresses are recognized anywhere, and devices whose MAC address is known already are left out. All of them can be connected to one switch at once.

**Select** above the list chooses several devices, to set their room or type, connect them to a switch or delete them. A click with ⌘ or Ctrl held does the same, and Shift takes all in between.

Every device has at least one port, and a port takes one cable. Click on a port, in the list or on the map, to connect it to a port of
another device. Without a choice it takes the next free one. A port has a number, counted from left to right, and may have a label such
as WAN. Give a port the number of another and the two change places.

Many routers and switches have a MAC address for each port. When such a device is plugged in at another port, it is recognized by its name,
address and neighbouring MAC addresses, and the port is added to it. Where the devices give no sign of belonging together, join them
by hand: **This is a port of another device** moves an entry, and **Separate** undoes a wrong match.

## Addresses

An IP address belongs to a port. A device shows the address of its WAN port when that is known, with the others below it.

- Routers have a WAN and a LAN address. Both are filled in when the analyzer finds them. "Dynamic" marks a WAN address that changes, such as that of a 4G router.
- A computer can have several network cards, wired or Wi-Fi. **Add network card** gives each one a label, an IP and a MAC address.
- Every recorded address can be changed. What you type in stays over later connections, and one click goes back to the recorded one.
- When the analyzer gets an address from a router, it asks the router's network (at most 254 addresses) who is there. Known devices get their address by MAC, and the others are listed in the router's panel. Devices that are off do not answer.

## Switches

A managed switch introduces itself, and TP-Link Easy Smart models answer a question about their model and ports. For any other, use
**Add switch** with its number of ports.

## Uplink groups

Two or more internet routers that stand in for each other go into an uplink group with **Add**, then **Uplink group**. The group has one place at the
top, one active router and the others in reserve. **Make active** switches over without redrawing the rest, and each switch is kept with
its time. The WAN port of the next router keeps one address for each router in the group.

## The map

The map runs from the internet down and is drawn by the dashboard itself. Cables never run behind a box and never share a path.

Move the map with one finger, with two fingers on a trackpad, or with the mouse on an empty place. Pinch to zoom, or turn the mouse wheel with Ctrl or ⌘ held.
**Whole map** shows everything. On a touch screen, hold a device for a moment to drag it onto another one; up close a tap also opens single ports and cables.

- Drag a device onto another to connect their next free ports.
- Click on a cable to change its connection or its color.
- **Save as PDF** makes an A4 page with searchable text. It uses Chrome, Edge or Brave. **Save as SVG** needs neither.

## AI

Jackfield asks once whether an AI may guess what new devices are. Until you say yes, it is asked only when you press a button for it. The answer, the provider and the model can be changed in **Setup**.

| Provider | Needs |
|---|---|
| Claude subscription | [Claude Code](https://claude.com/claude-code) on this Mac, signed in |
| Anthropic API key | A key, kept in the Keychain |
| OpenAI-compatible | An address, such as `http://localhost:11434/v1` for Ollama, and a key if it asks for one |

A guess is shown in italics until you enter a name yourself. **Notes for the AI** hold what you know about the whole network, and the notes of a
device what you know about that one; both improve the guess. **Ask the AI** gives an opinion about the whole network and answers
questions. It only advises and never changes anything.

## Language

EN / УКР at the bottom left switches the dashboard and new AI answers.
