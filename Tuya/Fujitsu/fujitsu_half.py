#!/usr/bin/env python3
"""
Generate 0.5 C Fujitsu AC codes from existing whole-degree codes in codes.json.

Fujitsu remotes send the full AC state (16 bytes). The set temperature lives in
byte 8 in 0.25 C units, so a half-degree code is the whole-degree code with the
temperature field changed and the checksum recalculated.

Usage:
  python fujitsu_half.py                  # add NAME_XX.5 for every NAME_XX code (e.g. cool_auto_24.5)
  python fujitsu_half.py show cool_auto_24        # decode a code and print its state
  python fujitsu_half.py make cool_auto_24 23.5   # make one code -> saved as cool_auto_23.5

Works on codes learned from your own remote or converted from SmartIR.
Whether the AC actually honours half-degrees depends on the indoor unit;
test one before relying on it (the unit's display or app shows the setpoint).
"""
import json
import re
import sys
from pathlib import Path

from tinytuya.Contrib import IRRemoteControlDevice as IR

CODES_FILE = Path(__file__).with_name("codes.json")
MIN_T, MAX_T = 16.0, 30.0

# Reference timings (us), from IRremoteESP8266's Fujitsu implementation
HDR_MARK, HDR_SPACE, BIT_MARK, ONE_SPACE, ZERO_SPACE = 3324, 1574, 448, 1182, 390


# ---------- pulses <-> bytes ----------

def pulses_to_bytes(pulses):
    # find header: a long mark followed by a medium space
    start = next((i for i in range(0, len(pulses) - 1, 2)
                  if pulses[i] > 2500 and 1100 < pulses[i + 1] < 2200), None)
    if start is None:
        raise ValueError("no Fujitsu header found - code may be corrupted")
    bits = []
    i = start + 2
    while i + 1 < len(pulses):
        space = pulses[i + 1]
        if space > 3000:          # end of frame
            break
        bits.append(1 if space > 785 else 0)
        i += 2
    nbytes = len(bits) // 8
    data = bytearray()
    for b in range(nbytes):
        v = 0
        for k in range(8):        # LSB first
            v |= bits[b * 8 + k] << k
        data.append(v)
    return start, bytes(data)


def bytes_to_pulses(data, lead=()):
    p = list(lead) + [HDR_MARK, HDR_SPACE]
    for byte in data:
        for k in range(8):
            p += [BIT_MARK, ONE_SPACE if (byte >> k) & 1 else ZERO_SPACE]
    p += [BIT_MARK, 8100]
    return p


# ---------- Fujitsu state ----------

def checksum(state):
    if len(state) == 16:
        return (0 - sum(state[7:15])) & 0xFF
    if len(state) == 15:                     # ARDB1 / ARJW2 style
        return (0x9B - sum(state[:14])) & 0xFF
    raise ValueError(f"not a Fujitsu long (state) code: {len(state)} bytes")


def get_temp(state):
    t = state[8] >> 2
    if state[7] == 0x31:                     # ARREW4E style: 0.5 C units from 8 C
        return t / 2 + 8
    return t / 4 + MIN_T


def set_temp(state, temp):
    s = bytearray(state)
    if s[7] == 0x31:
        field = int(round((temp - 8) * 2))
    else:
        field = int(round((temp - MIN_T) * 4))
    s[8] = (s[8] & 0x03) | (field << 2)
    s[-1] = checksum(s)
    return bytes(s)


def decode(b64):
    pulses = IR.base64_to_pulses(b64)
    start, state = pulses_to_bytes(pulses)
    if len(state) not in (15, 16):
        raise ValueError(f"{len(state)}-byte code: a short command (off, swing, etc.), no temperature")
    if state[0] != 0x14 or state[1] != 0x63:
        raise ValueError("doesn't look like a Fujitsu code")
    if state[-1] != checksum(state):
        raise ValueError("checksum mismatch - code may be corrupted")
    return pulses[:start], state


def make(b64, temp):
    lead, state = decode(b64)
    return IR.pulses_to_base64(bytes_to_pulses(set_temp(state, temp), lead))


# ---------- CLI ----------

def fmt(t):
    return str(int(t)) if t == int(t) else str(t)


def main():
    codes = json.loads(CODES_FILE.read_text())
    args = sys.argv[1:]

    if args[:1] == ["show"]:
        _, s = decode(codes[args[1]])
        print(" ".join(f"{b:02X}" for b in s))
        print(f"temp {get_temp(s)} C, mode {s[9] & 7}, fan {s[10] & 7}, power-on bit {s[8] & 1}")
        return

    if args[:1] == ["make"]:
        name, temp = args[1], float(args[2])
        new = re.sub(r"_\d+(\.\d+)?$", "", name) + "_" + fmt(temp)
        codes[new] = make(codes[name], temp)
        CODES_FILE.write_text(json.dumps(codes, indent=2))
        print(f"Saved '{new}'.")
        return

    if args:
        print(__doc__)
        sys.exit(1)

    added = skipped = 0
    for name in list(codes):
        m = re.fullmatch(r"(.*)_(\d+)", name)
        if not m:
            continue
        base, t = m.group(1), int(m.group(2))
        target = t + 0.5
        new = f"{base}_{fmt(target)}"
        if target > MAX_T or new in codes:
            continue
        try:
            codes[new] = make(codes[name], target)
            added += 1
        except Exception as e:
            skipped += 1
            print(f"skip {name}: {e}")
    CODES_FILE.write_text(json.dumps(codes, indent=2))
    print(f"Added {added} half-degree codes ({skipped} skipped).")


if __name__ == "__main__":
    main()
