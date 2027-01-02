# Troubleshooting

**"No Ethernet port".** This Mac is the analyzer, and the card says what is missing.

| Message | What to do |
|---|---|
| No Ethernet port was found | Plug in a USB-Ethernet adapter. It is noticed within a few seconds |
| Not set up yet | Press **Set up this Mac** in Setup |
| No other connection than its Ethernet port | Connect the Mac by Wi-Fi or through a second port first. The analyzer does not take away its only connection |

**The Mac's Ethernet port has no connection although the analyzer is stopped.** Its network service should be on in System Settings, Network. If it is off, switch it on there,
or press **Set up this Mac again**. The log is `/var/log/jackfield.port.log`.

**On Linux, the port is missing from the network settings.** The analyzer has it. Press **Stop analyzer** or end the control center. The log is in `journalctl -u "jackfield-port@*"`.

**The direct connection needs Python 3.11 or newer.** Your Linux comes with an older one, as Ubuntu 22.04 does. Update Linux, or use a Raspberry Pi.

**Linux could not ask for the administrator password.** Run `sudo agent/install-linux.sh` in the folder of Jackfield.

**"Pi offline".** Click on it to see the reason.

| Reason | What to do |
|---|---|
| Host is down, timed out | The Pi is off or not on the Wi-Fi. The dashboard connects by itself when it is back |
| The Pi refused the sign-in | Set up the key with `ssh-copy-id`, or on Windows as in [Getting started](getting-started.md#windows) |
| This Pi is new to your Mac | Sign in once with `ssh` in Terminal and confirm its key |
| The agent is not installed | Install it in Setup |
| The program ssh is missing | On Windows, add **OpenSSH Client** in Settings, System, Optional features, and start Jackfield again. On Linux, install `openssh-client` |

**The installer says that the connection runs over the Ethernet port.** Connect the Pi by Wi-Fi and use its Wi-Fi address.

**A device shows a MAC address but no IP address.** It may have a fixed address and send nothing by itself. Restart the device with the
cable in, or type the address in.

**The card says that this is the main network.** The cable leads to the network the Wi-Fi of the Pi or the Mac is on. The analyzer does not look at that one.

**The same router appears twice.** It has a MAC address for each port. Open one entry and choose **This is a port of another device**.

**A device behind a router has no address.** It was off when the analyzer asked, or it is on another network. Plug the cable in again while it is on, or see [MikroTik lists](mikrotik.md).

**"Save as PDF" finds no browser.** Install Chrome, Edge or Brave, or use **Save as SVG**.

**"Claude Code was not found on this Mac."** Install Claude Code and sign in, or on Windows use its own installer instead of npm's, or choose another provider in Setup.

**What the agent is doing.** On the Pi: `sudo journalctl -u jackfield-agent -n 50`.
