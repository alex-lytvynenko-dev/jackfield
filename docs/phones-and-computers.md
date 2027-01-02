# Phones and other computers

> New: this has been tested with a stand-in for Tailscale, not yet with a real phone.

Jackfield can be used from a phone, a tablet or another computer. There is one set of data, and it stays on the Mac. What one device changes
appears on all others at once.

## What you need

[Tailscale](https://tailscale.com/download), a private network between your own devices, on the Mac and on each device you want to add, signed in to
the same account. Its Personal plan is free for non-commercial use. Jackfield works without it, but then only on the Mac.

## Turn it on

1. On the Mac, open **Setup** and go to **Phones and other computers**.
2. Look at the name that is shown. Tailscale gets an HTTPS certificate for it, and such names are listed in a public register. If it says something about you, rename the Mac in Tailscale first.
3. Press **Turn on sharing**. The first time, Tailscale may ask for your permission: open the link, allow it, and press the button again.
4. Press **Add a phone or computer** and scan the picture with the phone's camera, or open the address on the other device and type the code. A code works once, for ten minutes.

To have Jackfield among your apps, add the page to the Home Screen from the browser's share or main menu. If the new icon asks for a code, get another one on the Mac.

## What a paired device can do

It can view and change networks, devices, ports and the map, ask the AI, and start and stop the analyzer. Setup, API keys, router passwords and the
installation of the analyzer are for the Mac only.

Each device opens networks for itself and has its own language. New plug-ins are saved in the network that is open on the Mac. To save them in another
one, open it on any device and choose **Save them here instead**.

If two devices change the same field, the last change counts.

## When the Mac is asleep

The other device shows its last copy of the network it had open, with the time of that copy, and changes nothing. It continues by itself when the Mac is
back. Jackfield has to be running on the Mac; the [Mac app](getting-started.md#the-mac-app) can start it at login.

## Remove a device

Press **Remove** next to it in **Setup**. It loses access at once, and deletes its copy the next time it reaches the Mac. **Turn off sharing** closes the way in for
all devices and keeps the list.

## Backups

Once a day Jackfield saves a copy of all networks in its data folder and keeps the last 14. Under **Daily copies** in Setup, **Bring back** adds a network
as it was on that day next to the others. Nothing is replaced. Setup also shows where the folder is.
