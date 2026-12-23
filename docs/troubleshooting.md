# Troubleshooting

**"Pi offline".** Click on it to see the reason.

| Reason | What to do |
|---|---|
| Host is down, timed out | The Pi is off or not on the Wi-Fi. The dashboard connects by itself when it is back |
| The Pi refused the sign-in | Set up the key with `ssh-copy-id` |
| This Pi is new to your Mac | Sign in once with `ssh` in Terminal and confirm its key |
| The agent is not installed | Install it in Setup |

**The installer says that the connection runs over the Ethernet port.** Connect the Pi by Wi-Fi and use its Wi-Fi address.

**A device shows a MAC address but no IP address.** It may have a fixed address and send nothing by itself. Restart the device with the
cable in, or type the address in.

**The card says that this is the main network.** The cable leads to the network the Pi's Wi-Fi is on. The analyzer does not look at that one.

**The same router appears twice.** It has a MAC address for each port. Open one entry and choose **This is a port of another device**.

**A device behind a router has no address.** It was off when the Pi asked, or it is on another network. Plug the Pi in again while it is on, or see [MikroTik lists](mikrotik.md).

**"Save as PDF" finds no browser.** Install Chrome, Edge or Brave, or use **Save as SVG**.

**"Claude Code was not found on this Mac."** Install Claude Code and sign in, or choose another provider in Setup.

**What the agent is doing.** On the Pi: `sudo journalctl -u jackfield-agent -n 50`.
