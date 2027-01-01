#!/usr/bin/env python3
"""Stands in for Tailscale's command. Its state is the JSON file named in FAKE_TAILSCALE."""
import json
import os
import sys
import time

FILE = os.environ["FAKE_TAILSCALE"]
with open(FILE) as f:
    state = json.load(f)
arguments = sys.argv[1:]
state.setdefault("calls", []).append(arguments)
with open(FILE, "w") as f:
    json.dump(state, f)
if arguments == ["status", "--json"]:
    print(json.dumps({"BackendState": "Running" if state["name"] else "NeedsLogin", "Self": {"DNSName": f"{state['name']}."}}))
elif arguments == ["serve", "status", "--json"]:
    print(json.dumps({"Web": {f"{state['name']}:8790": {"Handlers": {"/": {"Proxy": state["target"]}}}}} if state.get("target") else {}))
elif state.get("ask"):          # the owner has to allow HTTPS first: it prints a link and waits
    print("Serve is not enabled on your tailnet.\nTo enable, visit:\n\n         https://login.tailscale.com/f/serve?node=abc\n", flush=True)
    time.sleep(60)
else:
    state["target"] = None if arguments[-1] == "off" else arguments[-1]
    with open(FILE, "w") as f:
        json.dump(state, f)
