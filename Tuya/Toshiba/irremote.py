#!/usr/bin/env python3
"""
Local control for a Tuya IR blaster (e.g. UR01) via tinytuya.

Usage:
  python irremote.py learn ac_on     # press the button on your real remote within 15 s
  python irremote.py send ac_on      # replay it
  python irremote.py list            # show saved buttons
  python irremote.py delete ac_on
  python irremote.py status          # check the connection to the blaster

Add --debug to any command to see what tinytuya is doing.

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
    if "your_" in DEVICE_ID or "your_" in LOCAL_KEY:
        sys.exit("Edit DEVICE_ID, DEVICE_IP, LOCAL_KEY and VERSION at the top of this script first.")
    print(f"Connecting to {DEVICE_IP} (protocol {VERSION})...", flush=True)
    d = tinytuya.Device(DEVICE_ID, DEVICE_IP, LOCAL_KEY, version=VERSION)
    d.set_socketTimeout(3)
    d.set_socketRetryLimit(1)
    r = d.status()
    if r and "Error" in r:
        print(f"Blaster error: {r['Error']}")
        sys.exit("Run: python irremote.py status   for what to check")
    ir = IRRemoteControlDevice(DEVICE_ID, DEVICE_IP, LOCAL_KEY, version=VERSION)
    if not ir.control_type:
        sys.exit("Couldn't talk to the blaster. Run: python irremote.py status")
    return ir


def status():
    d = tinytuya.Device(DEVICE_ID, DEVICE_IP, LOCAL_KEY, version=VERSION)
    d.set_socketTimeout(5)
    print(f"Connecting to {DEVICE_IP} (protocol {VERSION})...", flush=True)
    r = d.status()
    print(r)
    if not r or "Error" in r:
        print("\nNo valid reply. Check, in order:")
        print("  - the IP: python -m tinytuya scan  (it may have changed)")
        print("  - VERSION: try 3.3, 3.4 and 3.5")
        print("  - the Smart Life app is closed on every phone (it can hold the connection)")
        print("  - LOCAL_KEY: re-run the wizard if the blaster was re-paired")
    else:
        print("\nConnection OK.")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    if "--debug" in sys.argv:
        sys.argv.remove("--debug")
        tinytuya.set_debug(True)
    cmd = sys.argv[1]
    codes = load_codes()

    if cmd == "status":
        status()
        return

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
        print(f"Point your remote at the top of the blaster and press '{name}' now (20 s)...", flush=True)
        code = ir.receive_button(timeout=20)
        if not code:
            print("Nothing received. Try again, 5-10 cm from the top of the blaster.")
            sys.exit(1)
        if not isinstance(code, str):
            print(f"The blaster replied with an error instead of a code: {code}")
            print("Run: python irremote.py status")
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
