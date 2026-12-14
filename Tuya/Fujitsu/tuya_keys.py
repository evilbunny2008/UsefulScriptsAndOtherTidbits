#!/usr/bin/env python3
"""
Get Tuya local keys by logging in with the Smart Life app's QR code,
the same way Home Assistant's Tuya integration does. No developer account
or IoT Core subscription needed, and no Home Assistant.

Setup (once, in your venv):
  pip install tuya-device-sharing-sdk qrcode

Usage:
  python tuya_keys.py

1. It asks for your User Code:
   Smart Life app -> Me -> Settings (gear, top right) -> Account and Security -> User Code
2. It prints a QR code in the terminal. Scan it with the Smart Life app
   (Me -> scan icon, top right) and confirm the login.
3. It lists every device with its id and local_key, and saves them to tuya_keys.json.
"""
import json
import sys
import time
from pathlib import Path

import qrcode
from tuya_sharing import LoginControl, Manager

# Public client id/schema used by Home Assistant's Tuya integration
CLIENT_ID = "HA_<random id>"
SCHEMA = "haauthorize"
OUT_FILE = Path(__file__).with_name("tuya_keys.json")


def main():
    user_code = input("Smart Life User Code: ").strip()
    if not user_code:
        sys.exit("No user code given.")

    login = LoginControl()
    r = login.qr_code(CLIENT_ID, SCHEMA, user_code)
    if not r.get("success"):
        sys.exit(f"Couldn't get a QR code: {r.get('msg') or r}")
    token = r["result"]["qrcode"]

    qr = qrcode.QRCode(border=1)
    qr.add_data(f"tuyaSmart--qrLogin?token={token}")
    qr.print_ascii(invert=True)
    print("Scan this with the Smart Life app (Me -> scan icon), then confirm the login.")
    print("If the QR code is hard to scan, make the terminal font smaller or the window bigger.")

    info = None
    for _ in range(90):                        # wait up to ~3 minutes
        ok, res = login.login_result(token, CLIENT_ID, user_code)
        if ok:
            info = res
            break
        time.sleep(2)
    if not info:
        sys.exit("Timed out waiting for the QR code to be scanned. Run it again.")

    manager = Manager(
        CLIENT_ID,
        user_code,
        info["terminal_id"],
        info["endpoint"],
        {
            "t": info["t"],
            "uid": info["uid"],
            "expire_time": info["expire_time"],
            "access_token": info["access_token"],
            "refresh_token": info["refresh_token"],
        },
    )
    manager.update_device_cache()

    devices = []
    for d in manager.device_map.values():
        devices.append({
            "name": d.name,
            "id": d.id,
            "key": getattr(d, "local_key", ""),
            "product_name": getattr(d, "product_name", ""),
            "category": d.category,
            "online": d.online,
            "node_id": getattr(d, "node_id", ""),
        })

    if not devices:
        sys.exit("Logged in, but no devices were returned for this account.")

    devices.sort(key=lambda x: x["name"].lower())
    width = max(len(x["name"]) for x in devices)
    for x in devices:
        print(f"{x['name']:<{width}}  id={x['id']}  key={x['key']}"
              + ("" if x["online"] else "  (offline)"))
    OUT_FILE.write_text(json.dumps(devices, indent=2))
    print(f"\nSaved to {OUT_FILE}")
    print("Find the LAN IP and protocol version with: python -m tinytuya scan")


if __name__ == "__main__":
    main()
