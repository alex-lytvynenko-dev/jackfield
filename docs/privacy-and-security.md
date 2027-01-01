# Privacy and security

## Where the data is

- `data/jackfield.db` on your Mac holds what was found and what you typed in. It is not encrypted. `.gitignore` keeps it out of commits.
- `/var/lib/jackfield` on the Pi, or `data/this-mac` on the Mac, holds a log of recent plug-ins.
- `data/backups` holds the daily copies of the database, also not encrypted.
- A paired phone or computer keeps a copy of the network it had open, in its browser.
- API keys and router passwords are in the macOS Keychain under the name `jackfield`, or in the Credential Manager of Windows, where they begin with `jackfield/`.
- On Windows the data folder has the permissions of the folder that Jackfield is in. Keep it in your user folder, so that other users of the PC cannot read it.
- Saved network files, PDFs and SVGs contain names and addresses. Think before you share them.

## What leaves your Mac

Nothing, unless you use an AI or [pair other devices](phones-and-computers.md). There is no telemetry and no update check. **Set up this Mac** downloads the public list of vendors from GitHub once and sends
nothing about you or your devices.

Paired devices get the data through Tailscale, which encrypts it between your devices. The name of the Mac in Tailscale is entered in a public register of certificates when you turn sharing on.

An AI request goes only to the provider chosen in Setup:

| Request | Contains |
|---|---|
| Guess about a device | What was recorded about it, including addresses and names, what you wrote about it, your notes for the AI, and the names, rooms and vendors of the other devices |
| Question about the network | The whole map with names, notes, addresses and cables, your notes for the AI, and the talk so far |

Guesses for new devices are automatic by default; switch that off in Setup. With a model on your own computer, nothing leaves it.
What devices say about themselves is passed on as data and marked as such, but a model can still be misled. The AI cannot change anything.

## What the agent sends into a cable

Standard discovery questions, a DHCP request, connections to about 30 common ports, and a DHCP answer to a single device that finds no other server.
In a network whose router gave the analyzer an address, one ARP question for each address, at most 254. It never tries passwords and does not test for weaknesses.
Company networks may still notice it, so ask before you plug in where you are not at home.

## The dashboard

It listens on 127.0.0.1 only and refuses requests from other websites. On the Mac it has no sign-in: anyone who uses your Mac account can open it.

With sharing on, other devices reach it through Tailscale on a second port, also on 127.0.0.1. They have to be in your Tailscale network and be paired by a code that works once, for ten minutes and five attempts.
They cannot open Setup, keys or router passwords. Remove a lost phone in Setup and in Tailscale.

## The agent

On a Raspberry Pi it runs as root with the few rights it needs for the network, in a systemd service that limits it. It opens no port; the Mac reaches it through SSH as your user.

On a Mac it runs as your user. The service `jackfield.port` runs as root: `/Library/PrivilegedHelperTools/jackfield.port`, a short Python script that only root can change.
It switches the network service of an Ethernet port off and on and passes on the frames of that port. It refuses Wi-Fi, it refuses a port that is the
Mac's only connection, and it answers only programs of the account that set it up. Such a program could read what is on the cable, so remove the service if you no longer use it.

## Report a problem

Please report a security problem privately, with **Report a vulnerability** on the repository's Security page, and leave real addresses out of public issues.
