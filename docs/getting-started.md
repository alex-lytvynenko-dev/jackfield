# Getting started

Devices are connected either to this Mac or to a Raspberry Pi. On Windows, start with [Windows](#windows), on Linux with [Linux](#linux). Everything else is the same, and you can switch between the two in **Setup** at any time.

## Windows

Jackfield runs on Windows 11 with a Raspberry Pi as the analyzer. The PC's own Ethernet port cannot be used yet.

1. Install Python 3.9 or later from [python.org](https://www.python.org/downloads/).
2. Check that `ssh` works in Terminal. If it is not found, add **OpenSSH Client** in Settings, System, Optional features.
3. Get Jackfield with Git, or download the ZIP file from GitHub and extract it.
4. Give the Pi your SSH key, in PowerShell. The first line makes a key and is not needed if you have one; press Enter when it asks for a passphrase:

   ```powershell
   ssh-keygen -t ed25519
   type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh user@raspberrypi.local "mkdir -p -m 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
   ```

5. Check that `ssh user@raspberrypi.local` signs in without a password.
6. Double-click `jackfield.cmd`, or run `.\jackfield.cmd` in Terminal. It opens http://localhost:8790 and runs until you close its window.
7. In **Setup**, enter the Pi's SSH host and press **Install or update the agent**.

On the rest of this page, `.\jackfield.cmd` takes the place of `./jackfield`, and `py agent\install.py` that of `agent/install.sh`.
API keys and router passwords are in the Credential Manager, where they begin with `jackfield/`.

## Linux

Jackfield runs on a PC with Linux, with a Raspberry Pi or the PC's own Ethernet port. It was tested with Ubuntu 24.04 in a virtual machine with a simulated cable, not yet on a real computer. Debian 12 and later should work as well. Ubuntu 22.04 and systems based on it, such as Linux Mint 21, have a Python older than 3.11, which is too old for the PC's own port. With a Raspberry Pi they work.

1. Install what may be missing: `sudo apt install git openssh-client libsecret-tools`. The last one lets Jackfield keep passwords in the keyring of the desktop.
2. Get Jackfield: `git clone https://github.com/alex-lytvynenko-dev/jackfield.git`.
3. In its folder, run `linux/menu.sh` once. Then open **Jackfield** from the menu of applications. It runs in the background and opens http://localhost:8790. Without a desktop, run `./jackfield`, which runs until you press Ctrl+C.
4. In **Setup**, choose where your devices are plugged in:
   - **this PC, directly**: press **Set up this PC**. Linux asks for an administrator password, once. The PC needs Wi-Fi or a second port for its own connection.
   - **a Raspberry Pi**: [prepare it](#prepare-the-raspberry-pi), enter its SSH host and press **Install or update the agent**.

To start Jackfield at login, tick **Start Jackfield when you log in to the PC** in Setup. **Quit Jackfield** in Setup ends it. It runs as the service
`jackfield` of your account; its log is in `journalctl --user -u jackfield`. `./jackfield --background` does the same as the menu.

Without a desktop that can ask for the password, run `sudo agent/install-linux.sh` instead of pressing **Set up this PC**.

While the analyzer runs, no other program of the PC sees the port; it is not even in the list of network connections. It comes back by itself when
you press **Stop analyzer**, when the control center ends, and after a crash.

Without a keyring, for example on a server, passwords and keys are in `~/.config/jackfield/secrets.json`, which only your account can read. Setup says so when that is the case.

For [phones and other computers](phones-and-computers.md), Tailscale on Linux has to accept commands from your account: `sudo tailscale set --operator=$USER`.

## The Mac app

```bash
mac/build.sh
```

This makes the app on your Mac from the files in this folder and puts it into `~/Applications`. It needs macOS 13 or later and Apple's Command Line Tools
(`xcode-select --install`). Then open **Jackfield** from Spotlight or Launchpad.

- **Setup**, **The app** or the symbol in the menu bar: open Jackfield at login. It then starts without a window.
- Closing the window leaves Jackfield running in the menu bar, so that plug-ins are saved and paired phones can use it. **Quit Jackfield** ends it.
- The app uses the same data as `./jackfield`. If that runs already, the app shows it instead of starting a second one.

On the rest of this page, opening the app takes the place of `./jackfield`.

## Use this Mac

1. The Mac needs Wi-Fi or a second port for its own connection, an Ethernet port or a USB-Ethernet adapter, and Apple's Command Line Tools (`xcode-select --install`).
2. Start the control center with `./jackfield`. It opens http://localhost:8790.
3. In **Setup**, choose **this Mac, directly** and press **Set up this Mac**. macOS asks for an administrator password. This is needed once.
4. Connect a device to the Ethernet port.

**Automatic** takes the port with a cable in it when the analyzer starts. With several adapters, choose one.

While the analyzer runs, macOS does not use that port: its network service is switched off. It is switched on again when you press **Stop analyzer**,
end the control center or choose a Raspberry Pi. After a crash or a power cut the small service that was set up does it.

The same from the command line: `sudo agent/install-mac.sh`, on Linux `sudo agent/install-linux.sh`.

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

This starts the control center and opens http://localhost:8790. It runs until you press Ctrl+C. In **Setup**, choose **a Raspberry Pi**, enter the SSH host and
press **Install or update the agent**. The same from the command line:

```bash
agent/install.sh user@raspberrypi.local
```

The agent goes to `/opt/jackfield` on the Pi and runs as the service `jackfield-agent`. It starts again after a reboot.

| Option | Meaning |
|---|---|
| `--demo` | An invented network and a simulated Pi. Nothing is saved |
| `--port N` | Another port than 8790 |
| `--data DIR` | Another folder for what is saved, see [where the data is](privacy-and-security.md#where-the-data-is) |
| `--until-closed` | End when the standard input closes. The Mac app uses this |
| `--no-browser` | Don't open the dashboard |
| `--background` | On Linux: run without the terminal, see [Linux](#linux) |

## The first cable

Plug a device into the Ethernet port of the Pi or the Mac. The card at the top shows the MAC address and vendor at once, and the IP address, name and
services as they become known. Pull the cable and the analyzer goes idle. If the Mac is off or asleep, the findings of a Pi wait there.

Click on the device to give it a name, a room and notes. Then connect its port to the device it is wired to.

## Start and stop

**Stop analyzer**, the button beside the status at the bottom left, stops the service and gives the Ethernet port back to the Pi until **Start analyzer** or the next reboot. On this Mac
it gives the port back to macOS until **Start analyzer** or the next start of the control center.

## Several Pis

Install the agent on each one. The dashboard listens to one at a time, the one named in Setup.

## Update

```bash
git pull
```

For the Mac app, run `mac/build.sh` again. Start the control center again (on Linux: **Quit Jackfield** in Setup, then open it from the menu) and press **Install or update the agent** in Setup, or **Set up this Mac again**. Saved networks are kept.

## Remove

This Mac: press **Remove it** in Setup, or run `sudo agent/install-mac.sh "$(id -u)" remove`, on Linux `sudo agent/install-linux.sh "$(id -u)" remove`. `linux/menu.sh remove` takes
Jackfield out of the menu and ends the start at login.

A Raspberry Pi: press **Remove it** in Setup, or run `agent/install.sh user@raspberrypi.local remove`. The Ethernet port is back in normal use. The log of
recent plug-ins stays in `/var/lib/jackfield` on the Pi until you delete it. On the Mac, delete
the folder of the program and `~/Applications/Jackfield.app`. Your data stays in `~/Library/Application Support/Jackfield`, on Windows in `Jackfield` in your user folder, on Linux in `~/.local/share/jackfield`, until you delete that as well.
