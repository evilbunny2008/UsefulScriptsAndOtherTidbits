#!../tuya-venv/bin/python3
"""
Convert a SmartIR climate code file (Broadlink format) into codes.json for irremote.py.

Usage:
  python smartir_to_tuya.py 1285.json            # writes/merges into codes.json
  python smartir_to_tuya.py 1285.json out.json

Button names are flattened from SmartIR's structure, e.g.
  off, cool_auto_24, heat_high_22, dry_auto_25 ...
(mode_fan_temperature; files with swing support add the swing mode too)
"""
import base64
import json
import sys
from pathlib import Path

from tinytuya.Contrib import IRRemoteControlDevice

# Broadlink stores each pulse in ticks of 269/8192 ms (~32.84 us)
TICK_US = 269 / 8192 * 1000


def broadlink_to_pulses(b64):
    data = base64.b64decode(b64)
    if data[0] != 0x26:
        raise ValueError("not a Broadlink IR code (RF codes can't be converted this way)")
    length = data[2] | (data[3] << 8)
    payload = data[4:4 + length]
    pulses = []
    i = 0
    while i < len(payload):
        v = payload[i]
        i += 1
        if v == 0:
            if i + 1 >= len(payload):
                break
            v = (payload[i] << 8) | payload[i + 1]
            i += 2
        pulses.append(round(v * TICK_US))
    # Broadlink codes end with a long gap marker (0x0d05); drop trailing huge gaps
    while pulses and pulses[-1] > 60000:
        pulses.pop()
    # Tuya stores each pulse as 16 bits; clamp long inter-frame gaps
    return [min(p, 65535) for p in pulses]


def flatten(node, prefix=""):
    if isinstance(node, str):
        yield prefix, node
    elif isinstance(node, dict):
        for k, v in node.items():
            name = f"{prefix}_{k}" if prefix else str(k)
            yield from flatten(v, name)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    src = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).with_name("codes.json")

    spec = json.loads(src.read_text())
    if spec.get("commandsEncoding", "Base64").lower() != "base64":
        sys.exit(f"Unsupported encoding: {spec.get('commandsEncoding')} (need a Broadlink file)")

    codes = json.loads(out.read_text()) if out.exists() else {}
    n = 0
    for name, b64 in flatten(spec["commands"]):
        name = name.replace(" ", "").lower()
        try:
            pulses = broadlink_to_pulses(b64)
            tuya = IRRemoteControlDevice.pulses_to_base64(pulses)
        except Exception as e:
            print(f"skip {name}: {e}")
            continue
        codes[name] = tuya
        n += 1

    out.write_text(json.dumps(codes, indent=2))
    print(f"{spec.get('manufacturer')} {spec.get('supportedModels')}: wrote {n} codes to {out}")
    print("modes:", spec.get("operationModes"), "fan:", spec.get("fanModes"),
          "temps:", spec.get("minTemperature"), "-", spec.get("maxTemperature"))


if __name__ == "__main__":
    main()
