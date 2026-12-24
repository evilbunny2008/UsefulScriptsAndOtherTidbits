#!../../tuya-venv/bin/python3
"""
tuya_fan.py - local (cloud-free) control of Tuya / Grid Connect fans for Node-RED.

Reads device IDs, local keys and IPs from tuya_keys.json, so any number of
fans work without code changes - add a new fan by re-running tuya_keys.py.

Usage:
    tuya_fan.py list                      # devices found in the keys file
    tuya_fan.py <fan> status              # current state (raw DPS + named values)
    tuya_fan.py <fan> on | off | toggle
    tuya_fan.py <fan> speed <n>
    tuya_fan.py <fan> oscillate on|off
    tuya_fan.py <fan> mode <value>        # e.g. normal / nature / sleep (as the fan reports it)
    tuya_fan.py <fan> timer <value>
    tuya_fan.py <fan> dps <dp> <value>    # raw write, for anything not mapped
    tuya_fan.py all <command> [value]     # same command to every fan

<fan> matches the device name (case-insensitive, partial match ok) or device ID.

Options:
    --keys PATH     keys file (default: $TUYA_KEYS or ../tuya_keys.json relative to this script)
    --overrides PATH  optional per-device name/ip/version overrides, keyed by device id
                    (default: $TUYA_OVERRIDES or tuya_overrides.json next to this script)
    --only-fans     with 'list'/'all': restrict to devices that look like fans
    --timeout S     socket timeout in seconds (default 5)
    --compact       print JSON on one line instead of indented

Output is JSON on stdout (indented by default), e.g.
    {"ok": true, "fan": "Bedroom Fan", "state": {"power": true, "speed": 3, ...}, "dps": {...}}
Exit code is 0 on success, 1 on error, so Node-RED's exec node can branch on it.

Requires: pip install tinytuya
"""

import argparse
import json
import os
import sys

try:
    import tinytuya
except ImportError:
    print(json.dumps({"ok": False, "error": "tinytuya not installed: pip install tinytuya"}))
    sys.exit(1)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_KEYS = os.environ.get("TUYA_KEYS", os.path.join(SCRIPT_DIR, "..", "tuya_keys.json"))
DEFAULT_OVERRIDES = os.environ.get("TUYA_OVERRIDES",
                                   os.path.join(SCRIPT_DIR, "tuya_overrides.json"))

# Fallback DP numbers used when the keys file has no 'mapping' for a device.
# Typical for Tuya fan MCUs; check against `status` output and adjust if needed.
DEFAULT_DPS = {
    "power": "1",
    "mode": "2",
    "speed": "3",
    "oscillate": "5",
    "timer": "22",
}

# Tuya standard function codes -> our names (used when 'mapping' is present).
CODE_ALIASES = {
    "power": ["switch", "fan_switch", "switch_fan"],
    "speed": ["fan_speed", "fan_speed_enum", "fan_speed_percent", "speed"],
    "oscillate": ["switch_horizontal", "fan_horizontal", "oscillation", "shake", "swing"],
    "mode": ["mode", "fan_mode"],
    "timer": ["countdown", "countdown_set", "fan_countdown"],
}


INDENT = None if "--compact" in sys.argv[1:] else 2


def out(obj, code=0):
    print(json.dumps(obj, default=str, indent=INDENT))
    sys.exit(code)


def fail(msg, **extra):
    out({"ok": False, "error": msg, **extra}, 1)


# ---------------------------------------------------------------- keys file --

def _norm_device(d):
    """Accept tinytuya wizard format and common variants."""
    dev_id = d.get("id") or d.get("dev_id") or d.get("device_id") or d.get("gwId")
    key = d.get("key") or d.get("local_key") or d.get("localKey")
    if not dev_id or not key:
        return None
    return {
        "name": d.get("name") or dev_id,
        "id": dev_id,
        "key": key,
        "ip": d.get("ip") or d.get("address") or "",
        "version": str(d.get("version") or d.get("ver") or "") or None,
        "category": d.get("category", ""),
        "product_name": d.get("product_name", ""),
        "mapping": d.get("mapping") or {},
    }


def load_devices(path, overrides_path):
    try:
        with open(path) as f:
            data = json.load(f)
    except FileNotFoundError:
        fail(f"keys file not found: {path}")
    except json.JSONDecodeError as e:
        fail(f"keys file is not valid JSON: {e}")

    if isinstance(data, dict):
        # {"devices": [...]} or {"<id>": {...}, ...}
        if isinstance(data.get("devices"), list):
            raw = data["devices"]
        else:
            raw = [dict(v, id=v.get("id", k)) for k, v in data.items() if isinstance(v, dict)]
    elif isinstance(data, list):
        raw = data
    else:
        fail("unrecognised keys file layout")

    devices = [d for d in (_norm_device(x) for x in raw if isinstance(x, dict)) if d]
    if not devices:
        fail("no devices with id + key found in keys file", path=path)

    # Local overrides survive re-running tuya_keys.py:
    # {"<device id>": {"name": "Bedroom Fan", "ip": "192.168.1.50", "version": "3.5"}}
    if os.path.exists(overrides_path):
        try:
            with open(overrides_path) as f:
                overrides = json.load(f)
        except json.JSONDecodeError as e:
            fail(f"overrides file is not valid JSON: {e}", path=overrides_path)
        for d in devices:
            o = overrides.get(d["id"]) or {}
            for k in ("name", "ip"):
                if o.get(k):
                    d[k] = o[k]
            if o.get("version"):
                d["version"] = str(o["version"])
    return devices


def looks_like_fan(d):
    text = f"{d['name']} {d['category']} {d['product_name']}".lower()
    return d["category"] in ("fs", "fsd", "fskg") or "fan" in text


def find_devices(devices, selector, only_fans=False):
    pool = [d for d in devices if looks_like_fan(d)] if only_fans else devices
    if selector.lower() == "all":
        return pool
    by_id = [d for d in pool if d["id"] == selector]
    if by_id:
        return by_id
    exact = [d for d in pool if selector.lower() == d["name"].lower()]
    if len(exact) == 1:
        return exact
    if len(exact) > 1:
        fail(f"several devices are named '{selector}' - give them names in the overrides "
             f"file or use the device id", ids=[d["id"] for d in exact])
    partial = [d for d in pool if selector.lower() in d["name"].lower()]
    if len(partial) == 1:
        return partial
    if len(partial) > 1:
        fail(f"'{selector}' matches several devices", matches=[d["name"] for d in partial])
    fail(f"no device matching '{selector}'", available=[d["name"] for d in pool])


# ----------------------------------------------------------------- DP logic --

def dp_map(dev):
    """Work out which DP number is which, from mapping if available."""
    dps = dict(DEFAULT_DPS)
    types = {}
    mapping = dev.get("mapping") or {}
    for dp, info in mapping.items():
        code = (info or {}).get("code", "")
        for name, codes in CODE_ALIASES.items():
            if code in codes:
                dps[name] = str(dp)
                types[name] = info
    return dps, types


def coerce(name, value, types):
    """Convert a CLI string to what the fan expects for that DP."""
    info = types.get(name) or {}
    t = (info.get("type") or "").lower()
    v = str(value).strip()

    if name in ("power", "oscillate") or t == "boolean":
        if v.lower() in ("on", "true", "1", "yes"):
            return True
        if v.lower() in ("off", "false", "0", "no"):
            return False
        fail(f"{name} needs on/off, got '{value}'")

    if t == "enum":
        return v  # enum DPs take strings, e.g. "1".."9" or "sleep"
    if t in ("integer", "value") or (not t and name in ("speed", "timer")):
        try:
            return int(v)
        except ValueError:
            return v
    return v


def raw_value(v):
    """Best-effort parse for the generic 'dps' command."""
    s = str(v)
    if s.lower() in ("true", "on"):
        return True
    if s.lower() in ("false", "off"):
        return False
    try:
        return int(s)
    except ValueError:
        return s


# ----------------------------------------------------------------- device ---

def connect(dev, timeout):
    ip = dev["ip"] or "Auto"  # Auto = UDP discovery, slower but works if IP changed
    d = tinytuya.Device(dev["id"], address=ip, local_key=dev["key"],
                        version=float(dev["version"]) if dev["version"] else 3.3,
                        connection_timeout=timeout)
    d.set_socketTimeout(timeout)
    d.set_socketRetryLimit(2)
    if not dev["version"]:
        # unknown protocol version: probe the common ones
        for ver in (3.3, 3.4, 3.5, 3.1):
            d.set_version(ver)
            st = d.status()
            if st and "dps" in st:
                return d, st
        return d, None
    return d, None


def named_state(dps_now, dps, types):
    state = {}
    for name, dp in dps.items():
        if dp in dps_now:
            state[name] = dps_now[dp]
    return state


def run_one(dev, cmd, args, timeout):
    d, first_status = connect(dev, timeout)
    dps, types = dp_map(dev)

    def status():
        st = d.status()
        if not st or "dps" not in st:
            raise RuntimeError((st or {}).get("Error", "no response from device"))
        return {str(k): v for k, v in st["dps"].items()}

    if cmd == "status":
        now = {str(k): v for k, v in first_status["dps"].items()} if first_status else status()
        return {"state": named_state(now, dps, types), "dps": now, "dp_map": dps}

    if cmd in ("on", "off"):
        d.set_value(dps["power"], cmd == "on")
    elif cmd == "toggle":
        now = status()
        d.set_value(dps["power"], not bool(now.get(dps["power"])))
    elif cmd in ("speed", "oscillate", "mode", "timer"):
        if not args:
            raise ValueError(f"{cmd} needs a value")
        value = coerce(cmd, args[0], types)
        # turning speed up on an 'off' fan: switch it on first
        if cmd == "speed":
            d.set_value(dps["power"], True)
        d.set_value(dps[cmd], value)
    elif cmd == "dps":
        if len(args) < 2:
            raise ValueError("dps needs <dp> <value>")
        d.set_value(str(args[0]), raw_value(args[1]))
    else:
        raise ValueError(f"unknown command '{cmd}'")

    now = status()
    return {"state": named_state(now, dps, types), "dps": now}


# ------------------------------------------------------------------- main ---

def main():
    p = argparse.ArgumentParser(add_help=True, description="Local control of Tuya fans")
    p.add_argument("--keys", default=DEFAULT_KEYS)
    p.add_argument("--overrides", default=DEFAULT_OVERRIDES)
    p.add_argument("--only-fans", action="store_true")
    p.add_argument("--timeout", type=float, default=5.0)
    p.add_argument("--compact", action="store_true")  # read early by out()
    p.add_argument("words", nargs="+")
    a = p.parse_args()

    # Node-RED exec often passes msg.payload as one string: "bedroom speed 3"
    words = a.words if len(a.words) > 1 else a.words[0].split()

    devices = load_devices(a.keys, a.overrides)

    if words[0] == "list":
        pool = [d for d in devices if looks_like_fan(d)] if a.only_fans else devices
        out({"ok": True, "devices": [
            {"name": d["name"], "id": d["id"], "ip": d["ip"], "version": d["version"],
             "category": d["category"], "fan": looks_like_fan(d)} for d in pool]})

    if len(words) < 2:
        fail("usage: tuya_fan.py <fan|all> <command> [value]")

    selector, cmd, args = words[0], words[1].lower(), words[2:]
    targets = find_devices(devices, selector, only_fans=a.only_fans or selector.lower() == "all")

    results, ok = [], True
    for dev in targets:
        try:
            r = run_one(dev, cmd, args, a.timeout)
            results.append({"ok": True, "fan": dev["name"], "id": dev["id"], **r})
        except Exception as e:  # report per-fan, keep going for 'all'
            ok = False
            results.append({"ok": False, "fan": dev["name"], "id": dev["id"], "error": str(e)})

    if len(results) == 1:
        out(results[0], 0 if ok else 1)
    out({"ok": ok, "results": results}, 0 if ok else 1)


if __name__ == "__main__":
    main()
