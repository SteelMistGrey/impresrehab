#!/usr/bin/env python3
"""Read and decode Motorola IMPRES batteries through the ESP32 bridge.

  impres.py scan [--port /dev/ttyUSB0]
  impres.py pins [--port /dev/ttyUSB0]     wiring check
  impres.py pulse [--port /dev/ttyUSB0]    show how the data line reacts to a reset
  impres.py wifi [--port /dev/ttyUSB0]     set the web console's Wi-Fi (asks for the password)
  impres.py read [--port /dev/ttyUSB0]     saves the raw dump, then decodes it
  impres.py vad [--port /dev/ttyUSB0]      measure the monitor's spare input, then put its setting back
  impres.py vad-restore dumps/FILE.txt     put that setting back if the test was interrupted
  impres.py decode dumps/FILE.txt
  impres.py diagnose dumps/FILE.txt        list faults that could make a charger or radio reject it

Data layout derived from rick51231/node-dmr-lib and rick51231/motorola-battery-reader (MIT, see CREDITS.md).
"""
import argparse, datetime, glob, pathlib, sys, time

HERE = pathlib.Path(__file__).resolve().parent
CHEM = {1: "NiCd", 2: "NiMH", 3: "Li-ion"}
u16be = lambda b, o: int.from_bytes(b[o:o + 2], "big")
u16le = lambda b, o: int.from_bytes(b[o:o + 2], "little")


def ror(v, n, bits):
    n %= bits
    return ((v >> n) | (v << (bits - n))) & ((1 << bits) - 1)


def dec_int(v, bits, key1):
    if v == 0:
        return 0  # never written: stored as plain zero, not encoded
    return (ror(v, key1 & 15, bits) - 0xD8) & ((1 << bits) - 1)


def dec_date(v, key1, key2):
    # The reference rotates at least once, so key 0 behaves as 1.
    v = ror(v, max(1, (key2 >> 4) ^ (key1 & 15)), 16) + 10048
    try:
        return datetime.date((v >> 9) + 1980, v >> 5 & 15, v & 31)
    except ValueError:
        return None


def histogram(b):
    return [u16be(b, 1 + i * 2) for i in range(10)]


def block(mem, vector, warn, name):
    """Return a checksummed block via the vector table, or None."""
    count = mem[65]
    if count == 0xFF or vector > 2 * count + 65:
        return None
    a = u16be(mem, vector)
    if a == 0xFFFF:
        return None
    if a >= 512 or not 1 <= mem[a] <= 32 or a + mem[a] > 512:
        warn.append(f"{name}: bad block pointer")
        return None
    b = mem[a:a + mem[a]]
    if sum(b) & 0xFF != 0x5A:
        warn.append(f"{name}: checksum mismatch, values ignored")
        return None
    return b


def decode(rom, mem, mon):
    r, warn = {}, []
    if rom:
        r["serial"] = rom[1:7][::-1].hex().upper()
    chem = None
    if mem:
        key1, key2 = rom[1], rom[6]
        if sum(mem[1:27]) & 0xFF or len(set(mem[1:27])) == 1:
            warn.append("EEPROM page 0 checksum mismatch")
        else:
            r["rated_mah"] = 25 * mem[8]
        if b := block(mem, 96, warn, "part number"):
            r["part"] = b[1:-1].decode("ascii", "replace").strip("\0")
        if b := block(mem, 70, warn, "dates"):
            r["manufactured"] = dec_date(u16be(b, 1), key1, key2)
            r["first_use_day"] = dec_int(u16be(b, 3), 16, key1)
        if b := block(mem, 72, warn, "chemistry"):
            chem = b[1]
            r["chemistry"] = CHEM.get(chem, f"unknown ({chem})")
        if (b := block(mem, 78, warn, "cycles")) and any(b[1:-1]):  # all zero = reset, not encoded
            r["last_charge_day"] = dec_int(u16be(b, 5), 16, key1)
        if (b := block(mem, 80, warn, "recondition")) and not any(b[1:-1]):
            r["_cts"] = 0
        elif b:
            r["recondition_cycles"] = dec_int(u16be(b, 1), 16, key1)
            if r["recondition_cycles"] >= 65320:  # a charger started from a plain zero
                r["recondition_cycles"] -= 65320
            r["last_recondition_day"] = dec_int(u16be(b, 3), 16, key1)
            r["_cts"] = dec_int(b[6], 8, key1)
        if b := block(mem, 84, warn, "charge histogram"):
            r["charge_added_histogram"] = h = histogram(b)
            rest = sum(h[1:])
            r["impres_charge_cycles"] = rest + (h[0] - rest if h[0] >= rest else h[0])
        if b := block(mem, 86, warn, "remaining histogram"):
            r["charge_remaining_histogram"] = histogram(b)
        if b := block(mem, 90, warn, "non-IMPRES cycles"):
            r["non_impres_cycles"] = u16be(b, 7)
        b = block(mem, 98, warn, "self-discharge")
        r["_selfdis"] = (b[1] / 10, b[2] / 10) if b else {3: (1, .1), 2: (7, .5)}.get(chem, (5, .3))
    if mon:
        rs = u16le(mon, 56) / 100000
        r["voltage_v"] = round(u16le(mon, 3) / 100 + 0.135, 2)
        r["temperature_c"] = round(int.from_bytes(mon[1:3], "little", signed=True) / 256, 1)
        r["_ica"] = mon[12]
        etm = int.from_bytes(mon[8:12], "little")
        r["clock_days"] = round(etm / 86400, 1)
        last_day = u16le(mon, 50)
        last = last_day * 1440 + mon[52] * 60 + mon[53]
        if not 0.001 <= rs <= 0.5:
            warn.append(f"implausible sense resistor {rs} ohm; capacity not computed")
        else:
            r["current_ma"] = round(int.from_bytes(mon[5:7], "little", signed=True) * 1000 / (4096 * rs), 1)
            r["charge_counter_mah"] = remaining = int(1000 * mon[12] / (2048 * rs))
            r["lifetime_charged_ah"] = round(u16le(mon, 60) / (64 * rs), 1)
            r["lifetime_discharged_ah"] = round(u16le(mon, 62) / (64 * rs), 1)
            rated = r.get("rated_mah")
            if "_cts" in r:
                r["potential_mah"] = pot = int(1000 * r["_cts"] / (2048 * rs))
                if rated:
                    r["health_pct"] = min(100, round(100 * pot / rated))
                lc = r.get("last_charge_day")
                if lc is not None:
                    since = etm / 60 - (last if lc == last_day else lc * 1440)
                    first, daily = r["_selfdis"]
                    if since > 0:
                        d = since / 1440
                        loss = (d * first if d <= 1 else first + (d - 1) * daily) / 100 * pot
                        remaining = max(0, int(remaining - loss))
            r["remaining_mah"] = remaining
            if rated:
                r["charge_pct"] = min(100, round(100 * remaining / rated))
        if last_day != 0xFFFF and etm / 60 < last - 1440:
            warn.append("battery clock is behind its last charger visit: the monitor chip "
                        "probably lost power, so charge_pct is unreliable")
    r["warnings"] = warn
    return r


BLOCKS = {68: "vector 68", 70: "dates", 72: "chemistry", 76: "host id", 78: "cycles", 80: "recondition",
          82: "recondition weights", 84: "charge histogram", 86: "remaining histogram",
          88: "end of service", 90: "non-IMPRES cycles", 92: "error tracking", 94: "discharge curve",
          96: "part number", 98: "self-discharge", 100: "calibration", 102: "charge recovery"}


# First 33 bytes of healthy packs, by model (same table as web/core.js)
HEADS = {"PMNN4489A": bytes.fromhex("8D7A01010000C75372049B3DFFFF2BC0680A72FF0187FBFFFFAF2007440BB8A64C")}


def diagnose(rom, mem, mon):
    """Return [(severity, text)]. Rules from roman885-85/moto_battery_reader plus the block layout."""
    out = []
    add = lambda sev, text: out.append((sev, text))
    r = decode(rom, mem, mon)
    if not mem:
        add("BAD", "memory chip not read")
    elif set(mem) == {0xFF}:
        add("BAD", "memory chip is blank (all FF)")
    else:
        if sum(mem[:32]) & 0xFF != 0x41:
            add("BAD", "memory header checksum is wrong")
        good = HEADS.get(r.get("part"))
        if good and mem[1:27] == good[1:27] and mem[27:31] == b"\xff" * 4:
            add("BAD", "header values are missing (0x1B to 0x1E)")
        bad = []
        for v, name in BLOCKS.items():
            w = []
            if block(mem, v, w, name) is None and w:
                bad.append(name)
        if bad:
            add("BAD", "damaged records: " + ", ".join(bad))
        if set(mem[0x18A:]) == {0xFF}:
            add("BAD", "learned-data area is erased; a charger cannot calibrate it")
        if "part" not in r:
            add("BAD", "no part number record")
        if r.get("_cts") == 0:
            add("NOTE", "never calibrated (stored capacity is 0)")
        counts = [(block(mem, v, [], ""), o) for v, o in ((78, 1), (78, 3), (78, 7), (80, 1))]
        if any(b and len(b) > o + 2 and dec_int(u16be(b, o), 16, rom[1]) > 65320 for b, o in counts):
            add("NOTE", "some cycle counts are about 65320 too high, from a recalibration (statistic only)")
        e = block(mem, 88, [], "")
        if e and any(e[1:13]):
            add("NOTE", f"END OF SERVICE recorded: cycles={u16be(e, 1)} day={u16be(e, 11)} threshold={e[13]}%")
        t = block(mem, 92, [], "")
        if t and any(t[1:6]):
            add("NOTE", "error counters: " + ", ".join(
                f"{n}={x}" for n, x in zip(("clock", "page0", "volt/temp", "charge", "discharge"), t[1:6]) if x))
    if not mon:
        add("BAD", "monitor chip not read (no power, or faulty)")
    else:
        if mem and mon[24:50] != mem[1:27]:
            add("BAD", "calibration copy in the monitor does not match the memory chip")
        cca, dca = u16le(mon, 60), u16le(mon, 62)
        if cca == 0xFFFF or dca == 0xFFFF:
            add("NOTE", "lifetime charge or discharge counter is maxed out (statistic only)")
        elif dca > 1.5 * cca + 50:
            add("NOTE", "discharge counter is far above charge counter (statistic only)")
        if mon[0] & 3 != 3:
            add("BAD", "the monitor's current measurement is switched off")
        v = r["voltage_v"]
        # Two Li-ion or six nickel cells in series; an unreadable chemistry gets the stricter Li-ion rules
        if r.get("chemistry") in ("NiCd", "NiMH"):
            if v < 6.0:
                add("NOTE", f"{v} V is flat for a nickel pack: charge it, then read it again")
        elif v < 4.0:
            add("BAD", f"{v} V is under 2.0 V per cell: cells may be unsafe to recharge")
        elif v < 6.0:
            add("BAD", f"{v} V is over-discharged")
        if r.get("manufactured"):
            age = (datetime.date.today() - r["manufactured"]).days
            if r["clock_days"] > age * 1.1 + 60:
                lc = r.get("last_charge_day") or 0
                if lc > 0 and -1 <= r["clock_days"] - lc <= age:
                    add("NOTE", "monitor clock is older than the battery itself, but the charger's dates agree with it")
                else:
                    add("BAD", "monitor clock is older than the battery itself")
    if r.get("health_pct", 100) < 60 and r.get("_cts"):
        add("NOTE", f"low stored capacity: {r['health_pct']}% of rated")
    return out


def parse(text):
    rom = mem = mon = None
    for line in text.splitlines():
        p = line.split()
        if len(p) == 3 and p[0] in ("EEPROM", "MONITOR"):
            chip, data = bytes.fromhex(p[1]), bytes.fromhex(p[2])
            if len(chip) != 8 or len(data) != (512 if p[0] == "EEPROM" else 64):
                raise ValueError(f"truncated {p[0]} line")
            if p[0] == "EEPROM":
                rom, mem = chip, data
            else:
                mon = data
    return rom, mem, mon


def show(text):
    rom, mem, mon = parse(text)
    if not (mem or mon):
        sys.exit("No chip data to decode.")
    if not mem:
        print("! EEPROM not read: no health, history or part number")
    if not mon:
        print("! Monitor chip not read: no voltage or charge level")
    r = decode(rom, mem, mon)
    for w in r.pop("warnings"):
        print("!", w)
    for k, v in r.items():
        if not k.startswith("_"):
            print(f"{k:27} {v}")


def talk(port, cmd):
    import serial
    if not port:
        ports = glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*")
        if len(ports) != 1:
            sys.exit(f"Specify --port (found: {ports or 'none'})")
        port = ports[0]
    with serial.Serial(port, 115200, timeout=1) as s:
        time.sleep(2)  # opening the port may reset the board
        s.reset_input_buffer()
        s.write(cmd.encode() + b"\n")
        out, end = [], time.time() + 15
        while time.time() < end:
            line = s.readline().decode("ascii", "replace").strip()
            if line == "END":
                return "\n".join(out)
            if line:
                out.append(line)
    sys.exit("No complete reply from the ESP32. Got:\n" + "\n".join(out))


def save(text):
    rom = parse(text)[0]
    name = rom[1:7][::-1].hex().upper() if rom else "no-eeprom"
    path = HERE / "dumps" / f"{name}_{datetime.datetime.now():%Y%m%d-%H%M%S}.txt"
    path.parent.mkdir(exist_ok=True)
    path.write_text(text + "\n")
    print("saved", path)
    return path


def judge_vad(pack, vad):
    """Say what the spare input seems to be wired to. Both are lists of readings in volts."""
    p, v = sum(pack) / len(pack), sum(vad) / len(vad)
    if max(vad) - min(vad) > 0.1:
        return "drifting: probably not connected"
    if v < 0.5:
        return "near 0 V: not connected, or tied to (-)"
    if 0.4 <= v / p <= 0.6:
        return (f"about half the pack: could be the point between the cells. If so, lower half {v:.2f} V, "
                f"upper half {p - v:.2f} V. Confirm on other packs: a resistor divider looks the same")
    if v / p > 0.9:
        return "about the full pack voltage: not the point between the cells"
    return "no clear match"


def monitor_setting(text):
    """Return (monitor ROM in hex, 1 if it measures the pack or 0 for the spare input)."""
    for line in text.splitlines():
        p = line.split()
        if len(p) == 3 and p[0] == "MONITOR":
            return p[1], bytes.fromhex(p[2])[0] >> 3 & 1
    sys.exit("No monitor chip data. Nothing was changed.")


def vad_restore(port, path):
    rom, pack = monitor_setting(pathlib.Path(path).read_text())
    if "RESTORED" not in talk(port, f"vadset {rom} {pack}").splitlines():
        sys.exit("NOT RESTORED: is the same battery connected?")
    print("Restored and verified.")


def vad(port):
    before = talk(port, "dump")
    monitor_setting(before)
    path = save(before)
    undo = f"Put the same battery back and run: impres.py vad-restore '{path}'"
    print("Leave the battery in place until this finishes.")
    try:
        text = talk(port, "vad")
    except BaseException:
        print("INTERRUPTED: the setting may not have been put back.", undo)
        raise
    print(text)
    lines = text.splitlines()
    if "impres_bridge:" in text:
        sys.exit("The board's firmware is too old for this test. Nothing was changed.")
    if any(l.startswith("WAS ") for l in lines) and "RESTORED" not in lines and "nothing was changed" not in text:
        sys.exit("NOT RESTORED. " + undo)
    got = {p[0]: [int(x) / 100 for x in p[1:]] for p in map(str.split, lines)
           if p and p[0] in ("PACK", "VAD") and len(p) == 6 and all(x.isdigit() for x in p[1:])}
    if len(got) != 2:
        sys.exit("The test did not get both readings.")
    print("Spare input:", judge_vad(got["PACK"], got["VAD"]))


def wifi(port):
    import getpass
    ssid = input("Wi-Fi name (2.4 GHz): ").strip()
    password = getpass.getpass("Password (hidden): ")
    if not 8 <= len(password.encode()) <= 63 or not 1 <= len(ssid.encode()) <= 32:
        sys.exit("A Wi-Fi password must be 8 to 63 characters.")
    if "SAVED" not in talk(port, f"wifi {ssid.encode().hex()} {password.encode().hex()}"):
        sys.exit("The console did not accept the settings.")
    print("Saved on the ESP32. Connecting", end="", flush=True)
    for _ in range(12):
        print(".", end="", flush=True)
        time.sleep(2)
        if "status=3 " in (net := talk(port, "net")):
            ip = net.split("ip=")[1].split()[0]
            host = net.split("host=")[1].split()[0]
            print(f"\nConnected. Open http://{host} or http://{ip}")
            return
    print("\nNot connected yet. Check the password, attach the antenna, or move it closer to the router (2.4 GHz only).")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["wifi", "scan", "pulse", "pins", "read", "vad", "vad-restore", "decode", "diagnose"])
    ap.add_argument("file", nargs="?")
    ap.add_argument("--port")
    a = ap.parse_args()
    if a.action in ("decode", "diagnose"):
        if not a.file:
            ap.error(f"{a.action} needs a dump file")
        text = pathlib.Path(a.file).read_text()
        if a.action == "decode":
            return show(text)
        for sev, msg in diagnose(*parse(text)) or [("OK", "no faults found")]:
            print(f"{sev:5} {msg}")
        return
    if a.action == "vad":
        return vad(a.port)
    if a.action == "vad-restore":
        return vad_restore(a.port, a.file or ap.error("vad-restore needs the dump saved by the test"))
    if a.action == "wifi":
        return wifi(a.port)
    text = talk(a.port, "dump" if a.action == "read" else a.action)
    print("\n".join(l for l in text.splitlines() if not l.startswith(("EEPROM", "MONITOR"))))
    if a.action == "read":
        rom, mem, mon = parse(text)
        if mem or mon:
            save(text)
        show(text)


if __name__ == "__main__":
    main()
