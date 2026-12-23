# Privacy and security

## Where the data is

- `data/jackfield.db` on your Mac holds what was found and what you typed in. It is not encrypted. `.gitignore` keeps it out of commits.
- `/var/lib/jackfield` on the Pi holds a log of recent plug-ins.
- API keys and router passwords are in the macOS Keychain, under the name `jackfield`.
- Saved network files, PDFs and SVGs contain names and addresses. Think before you share them.

## What leaves your Mac

Nothing, unless you use an AI. There is no telemetry and no update check.

An AI request goes only to the provider chosen in Setup:

| Request | Contains |
|---|---|
| Guess about a device | What was recorded about it, including addresses and names, what you wrote about it, the AI context, and the names, rooms and vendors of the other devices |
| Question about the network | The whole map with names, notes, addresses and cables, the AI context, and the talk so far |

Guesses for new devices are automatic by default; switch that off in Setup. With a model on your own computer, nothing leaves it.
What devices say about themselves is passed on as data and marked as such, but a model can still be misled. The AI cannot change anything.

## What the agent sends into a cable

Standard discovery questions, a DHCP request, connections to about 30 common ports, and a DHCP answer to a single device that finds no other server.
In a network whose router gave the Pi an address, one ARP question for each address, at most 254. It never tries passwords and does not test for weaknesses.
Company networks may still notice it, so ask before you plug in where you are not at home.

## The dashboard

It listens on 127.0.0.1 only and refuses requests from other websites. It has no sign-in: anyone who uses your Mac account can open it.

## The agent

It runs as root with the few rights it needs for the network, in a systemd service that limits it. It opens no port; the Mac reaches it through SSH as your user.

## Report a problem

Please report a security problem privately, with **Report a vulnerability** on the repository's Security page, and leave real addresses out of public issues.
