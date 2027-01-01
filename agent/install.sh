#!/bin/sh
# Installs the agent on a Raspberry Pi over SSH, or removes it: agent/install.sh HOST [remove]
exec python3 "$(dirname "$0")/install.py" "$@"
