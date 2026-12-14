#!/usr/bin/env python3
"""
Local control for a Tuya IR blaster (e.g. UR01) via tinytuya.

Usage:
  python irremote.py learn ac_on     # press the button on your real remote within 15 s
  python irremote.py send ac_on      # replay it
  python irremote.py list            # show saved buttons
  python irremote.py delete ac_on

Codes are stored in codes.json next to this script.
"""
import json
import sys
from pathlib import Path

import tinytuya
from tinytuya.Contrib import IRRemoteControlDevice

# ---- fill these in from devices.json (written by `python -m tinytuya wizard`) ----
DEVICE_ID = "DEVICE_ID"
DEVICE_IP = "192.168.1.50"      # or "Auto" to have tinytuya find it on the LAN
LOCAL_KEY = "LOCAL_KEY"
VERSION   = 3.3                 # use the "version" value from devices.json (3.3, 3.4 or 3.5)
# ----------------------------------------------------------------------------------

CODES_FILE = Path(__file__).with_name("codes.json")


def load_codes():
    if CODES_FILE.exists():
        return json.loads(CODES_FILE.read_text())
    return {}


def save_codes(codes):
    CODES_FILE.write_text(json.dumps(codes, indent=2))


def device():
    return IRRemoteControlDevice(DEVICE_ID, DEVICE_IP, LOCAL_KEY, version=VERSION)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    cmd = sys.argv[1]
    codes = load_codes()

    if cmd == "list":
        for name in sorted(codes):
            print(name)
        return

    if len(sys.argv) < 3:
        print(f"'{cmd}' needs a button name")
        sys.exit(1)
    name = sys.argv[2]

    if cmd == "learn":
        ir = device()
        print(f"Point your remote at the blaster and press '{name}' now (15 s)...")
        code = ir.receive_button(timeout=15)
        if not code:
            print("Nothing received. Try again, closer to the blaster.")
            sys.exit(1)
        codes[name] = code
        save_codes(codes)
        print(f"Saved '{name}'.")

    elif cmd == "send":
        if name not in codes:
            print(f"No code saved for '{name}'. Run: learn {name}")
            sys.exit(1)
        device().send_button(codes[name])
        print(f"Sent '{name}'.")

    elif cmd == "delete":
        codes.pop(name, None)
        save_codes(codes)
        print(f"Deleted '{name}'.")

    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
