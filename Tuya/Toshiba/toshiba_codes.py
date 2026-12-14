#!/usr/bin/env python3
"""
Generate Toshiba AC IR codes for a Tuya IR blaster and add them to codes.json
(the file irremote.py uses). No learning or downloaded code files needed.

Toshiba remotes send the whole AC state with every press, in whole degrees,
17-30 C (the protocol has no half-degree steps).

Usage:
  python toshiba_codes.py                  # add all codes (remote "A", the default)
  python toshiba_codes.py --remote-b       # if your unit is set to remote "B"
  python toshiba_codes.py show NAME        # decode a code in codes.json (e.g. one you learned)

Names added:  off, cool_auto_24, heat_low_21, dry_auto_25, auto_high_23, fan_only_med ...
  modes: cool heat dry auto fan_only   (dry is auto fan only; fan_only has no temperature)
  fan:   auto quiet low lowmed med medhigh high   (remote fan levels 1-5 = low..high)
"""
import json
import sys
from pathlib import Path

from tinytuya.Contrib import IRRemoteControlDevice as IR

CODES_FILE = Path(__file__).with_name("codes.json")

# Timings (us), from IRremoteESP8266's Toshiba AC implementation
HDR_MARK, HDR_SPACE, BIT_MARK, ONE_SPACE, ZERO_SPACE, GAP = 4400, 4300, 580, 1600, 490, 7400

MIN_T, MAX_T = 17, 30
MODES = {"auto": 0, "cool": 1, "dry": 2, "heat": 3, "fan_only": 4}
OFF_MODE = 7
FANS = {"auto": 0, "quiet": 1, "low": 2, "lowmed": 3, "med": 4, "medhigh": 5, "high": 6}


def state(mode, fan, temp, remote_b=False):
    b2 = 0x03 | (0x10 if remote_b else 0x00)      # length 3 + remote A/B
    s = [0xF2, 0x0D, b2, (~b2) & 0xFF, 0x01,
         ((temp - MIN_T) & 0x0F) << 4,             # temperature
         (fan << 5) | mode,                        # fan speed + mode
         0x00]
    x = 0
    for v in s:
        x ^= v
    return s + [x]                                 # XOR checksum


def to_pulses(data):
    frame = [HDR_MARK, HDR_SPACE]
    for byte in data:
        for k in range(7, -1, -1):                 # MSB first
            frame += [BIT_MARK, ONE_SPACE if (byte >> k) & 1 else ZERO_SPACE]
    frame += [BIT_MARK, GAP]
    return frame * 2                                # remote sends every frame twice


def encode(data):
    return IR.pulses_to_base64(to_pulses(data))


def decode(b64):
    p = IR.base64_to_pulses(b64)
    frames = []
    for s in (i for i in range(0, len(p) - 1, 2) if p[i] > 3500 and p[i + 1] > 3500):
        bits, k = [], s + 2
        while k + 1 < len(p) and p[k + 1] < 3000:
            bits.append(1 if p[k + 1] > 1000 else 0)
            k += 2
        frames.append([sum(bits[j * 8 + b] << (7 - b) for b in range(8))
                       for j in range(len(bits) // 8)])
    return frames


def describe(s):
    if len(s) < 9 or s[0] != 0xF2 or s[1] != 0x0D:
        return "not a Toshiba AC code"
    mode = s[6] & 7
    fan = s[6] >> 5
    m = {v: k for k, v in MODES.items()}.get(mode, "off" if mode == OFF_MODE else f"mode{mode}")
    f = {v: k for k, v in FANS.items()}.get(fan, f"fan{fan}")
    x = 0
    for v in s[:-1]:
        x ^= v
    return (f"remote {'B' if s[2] & 0xF0 else 'A'}, {m}, fan {f}, {(s[5] >> 4) + MIN_T} C, "
            f"{len(s) * 8}-bit, checksum {'ok' if x == s[-1] else 'BAD'}")


def main():
    args = sys.argv[1:]
    codes = json.loads(CODES_FILE.read_text()) if CODES_FILE.exists() else {}

    if args[:1] == ["show"]:
        for f in decode(codes[args[1]]):
            print(" ".join(f"{b:02X}" for b in f), "->", describe(f))
        return
    if args and args != ["--remote-b"]:
        print(__doc__)
        sys.exit(1)

    rb = "--remote-b" in args
    n = 0
    for mname, mode in MODES.items():
        for fname, fan in FANS.items():
            if mname == "dry" and fname != "auto":
                continue                           # the remote forces auto fan in dry mode
            if mname == "fan_only":                # no setpoint in fan mode: fan_only_high etc.
                codes[f"fan_only_{fname}"] = encode(state(mode, fan, 22, rb))
                n += 1
                continue
            for t in range(MIN_T, MAX_T + 1):
                codes[f"{mname}_{fname}_{t}"] = encode(state(mode, fan, t, rb))
                n += 1
    codes["off"] = encode(state(OFF_MODE, 0, 22, rb))
    n += 1
    CODES_FILE.write_text(json.dumps(codes, indent=2))
    print(f"Added {n} Toshiba codes (remote {'B' if rb else 'A'}) to {CODES_FILE}")


if __name__ == "__main__":
    main()
