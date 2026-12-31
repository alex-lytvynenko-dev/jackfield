# MikroTik lists

Optional. With a read-only login, the dashboard reads the DHCP leases and the ARP table of a MikroTik whenever the analyzer is plugged into one of
its LAN ports, and fills in addresses by MAC address. This includes devices that are switched off and still have a lease. Unknown entries can be
assigned to a device in the router's panel.

1. Open the panel of the MikroTik and then **With the password of the router**. It shows the commands that make a read-only user and switch on the service `api-ssl`.
2. Enter that user and its password.
3. Plug the analyzer into a LAN port of the router.

The Mac signs in itself. The password stays in its Keychain, and the agent only passes the encrypted connection on to the device on its
cable. Only `print` commands are sent: the router is never changed.

A MikroTik without a certificate offers encryption without proof of who is at the other end. That is accepted here because the other end is the device on the analyzer's own cable.

This needs Python 3.10 or later on the Mac, built with OpenSSL, such as the one from python.org or Homebrew.
