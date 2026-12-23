# Getting started

## Prepare the Raspberry Pi

1. Connect the Pi to your network by Wi-Fi. The agent takes over the Ethernet port, so the Pi must be reachable without it. The installer refuses to go on when it is not.
2. Set up signing in with a key: `ssh-copy-id user@raspberrypi.local`.
3. Sign in once in Terminal with `ssh user@raspberrypi.local`, so that your Mac knows the Pi's key.
4. `sudo` must work without a password: `sudo -n true` prints nothing when it does.

A name from your `~/.ssh/config` works everywhere an SSH host is asked for. The Pi may be anywhere your Mac can reach by SSH.

## Install

```bash
./jackfield
```

This starts the control center and opens http://localhost:8790. It runs until you press Ctrl+C. In **Setup**, enter the SSH host and
press **Install or update the agent**. The same from the command line:

```bash
agent/install.sh user@raspberrypi.local
```

The agent goes to `/opt/jackfield` on the Pi and runs as the service `jackfield-agent`. It starts again after a reboot.

| Option | Meaning |
|---|---|
| `--demo` | An invented network and a simulated Pi. Nothing is saved |
| `--port N` | Another port than 8790 |
| `--data DIR` | Another folder than `data/` for what is saved |
| `--no-browser` | Don't open the dashboard |

## The first cable

Plug a device into the Pi's Ethernet port. The card at the top shows the MAC address and vendor at once, and the IP address, name and
services as they become known. Pull the cable and the analyzer goes idle. If the Mac is off or asleep, the findings wait on the Pi.

Click on the device to give it a name, a room and notes. Then connect its port to the device it is wired to.

## Start and stop

**Stop analyzer** in the top card stops the service and gives the Ethernet port back to the Pi until **Start analyzer** or the next reboot.

## Several Pis

Install the agent on each one. The dashboard listens to one at a time, the one named in Setup.

## Update

```bash
git pull
```

Start the control center again and press **Install or update the agent** in Setup. Saved networks are kept.

## Remove

Press **Remove it** in Setup, or run `agent/install.sh user@raspberrypi.local remove`. The Ethernet port is back in normal use. The log of
recent plug-ins stays in `/var/lib/jackfield` on the Pi until you delete it. On the Mac, delete the folder, which also holds your data.
