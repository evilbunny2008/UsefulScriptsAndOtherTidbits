#!../tuya-venv/bin/python3
"""
Get Tuya local keys by logging in with the Smart Life app's QR code,
the same way Home Assistant's Tuya integration does. No developer account
or IoT Core subscription needed, and no Home Assistant.

The first run asks for your User Code and a QR scan, then saves the login
session to tuya_session.json. Later runs reuse that session (the SDK
refreshes the token automatically and the new one is saved back), so no
scan is needed unless the session stops working or you pass --relogin.

Setup (once, in your venv):
  pip install tuya-device-sharing-sdk qrcode

Usage:
  python tuya_keys.py            # reuse saved session, QR login only if needed
  python tuya_keys.py --relogin  # force a fresh QR login

First run:
1. It asks for your User Code:
   Smart Life app -> Me -> Settings (gear, top right) -> Account and Security -> User Code
2. It prints a QR code in the terminal. Scan it with the Smart Life app
   (Me -> scan icon, top right) and confirm the login.
3. It lists every device with its id and local_key, and saves them to tuya_keys.json.

tuya_session.json holds a login token for your Tuya account: it is written
with owner-only permissions; keep it out of git.
"""
import json
import os
import sys
import time
from pathlib import Path

import qrcode
from tuya_sharing import LoginControl, Manager, SharingTokenListener

# Public client id/schema used by Home Assistant's Tuya integration
CLIENT_ID = "HA_3y9q4ak7g4ephrvke"
SCHEMA = "haauthorize"
OUT_FILE = Path(__file__).with_name("tuya_keys.json")
SESSION_FILE = Path(__file__).with_name("tuya_session.json")
TOKEN_FIELDS = ("t", "uid", "expire_time", "access_token", "refresh_token")


def save_session(session):
    """Write the session file readable by the owner only."""
    tmp = SESSION_FILE.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(session, f, indent=2)
    os.replace(tmp, SESSION_FILE)


def load_session():
    try:
        s = json.loads(SESSION_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    needed = ("user_code", "terminal_id", "endpoint", "token")
    if not all(s.get(k) for k in needed):
        return None
    return s


class SaveTokenListener(SharingTokenListener):
    """Called by the SDK whenever it refreshes the access token."""

    def __init__(self, session):
        self.session = session

    def update_token(self, token_info):
        self.session["token"] = {k: token_info[k] for k in TOKEN_FIELDS}
        save_session(self.session)


def qr_login():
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

    session = {
        "user_code": user_code,
        "terminal_id": info["terminal_id"],
        "endpoint": info["endpoint"],
        "token": {k: info[k] for k in TOKEN_FIELDS},
    }
    save_session(session)
    print(f"Login saved to {SESSION_FILE} - future runs won't need the QR code.")
    return session


def make_manager(session):
    return Manager(
        CLIENT_ID,
        session["user_code"],
        session["terminal_id"],
        session["endpoint"],
        dict(session["token"]),
        SaveTokenListener(session),
    )


def session_works(manager):
    """Cheap authenticated call; refreshes the token first if it has expired."""
    try:
        r = manager.customer_api.get("/v1.0/m/life/users/homes")
    except Exception:
        return False
    return bool(r.get("success"))


def main():
    relogin = "--relogin" in sys.argv[1:]

    session = None if relogin else load_session()
    manager = None
    if session:
        manager = make_manager(session)
        if session_works(manager):
            print("Using saved login.")
        else:
            print("Saved login no longer works - QR login needed.")
            manager = None

    if manager is None:
        manager = make_manager(qr_login())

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
