#!/usr/bin/env python3
"""Read batteries one after another: insert, wait for the result line, swap.
Saves each raw dump. Survives ESP32 unplugging. Usage: watch.py [port] [minutes]"""
import datetime, sys, time
import serial
from impres import HERE, decode, diagnose, parse

port = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0"
end = time.time() + 60 * float(sys.argv[2] if len(sys.argv) > 2 else 60)
last, current = None, None  # current: ROM lines of the battery already recorded
FIELDS = ("part", "manufactured", "voltage_v", "charge_pct", "health_pct",
          "potential_mah", "rated_mah", "impres_charge_cycles", "temperature_c")


def report(state):
    global last
    if state != last:
        print(time.strftime("%H:%M:%S"), state, flush=True)
        last = state


def ask(s, cmd):
    s.reset_input_buffer()
    s.write(cmd.encode() + b"\n")
    out, limit = [], time.time() + 10
    while time.time() < limit:
        l = s.readline().decode("ascii", "replace").strip()
        if l == "END":
            return out
        if l:
            out.append(l)
    return ["ERR no complete reply from ESP32"]


def record(lines):
    text = "\n".join(lines) + "\n"
    rom, mem, mon = parse(text)
    name = rom[1:7][::-1].hex().upper() if rom else "no-eeprom"
    path = HERE / "dumps" / f"{name}_{datetime.datetime.now():%Y%m%d-%H%M%S}.txt"
    path.parent.mkdir(exist_ok=True)
    path.write_text(text)
    r = decode(rom, mem, mon)
    missing = [n for n, v in (("EEPROM", mem), ("MONITOR", mon)) if not v]
    report(f"READ {name} " + " ".join(f"{k}={r[k]}" for k in FIELDS if k in r)
           + (f" MISSING={missing}" if missing else "")
           + (f" WARNINGS={r['warnings']}" if r["warnings"] else ""))
    for sev, msg in diagnose(rom, mem, mon):
        print(f"         {sev} {msg}", flush=True)


while time.time() < end:
    try:
        with serial.Serial(port, 115200, timeout=1, write_timeout=2) as s:
            time.sleep(2)
            while time.time() < end:
                lines = ask(s, "scan")
                roms = sorted(l for l in lines if l.startswith("ROM "))
                if any("no complete reply" in l for l in lines) or not any(l.startswith(("ROM ", "ERR ")) for l in lines):
                    continue  # garbled USB reply says nothing about the battery
                if not roms:
                    current = None
                    report(" | ".join(lines))
                elif roms != current:
                    time.sleep(1)  # let the contacts settle
                    lines = ask(s, "dump")
                    roms = sorted(l for l in lines if l.startswith("ROM "))
                    if any(l.startswith(("EEPROM ", "MONITOR ")) for l in lines):
                        record(lines)
                        current = roms
                    else:
                        report("chip found but not readable: " + " | ".join(lines))
                time.sleep(0.4)
    except (OSError, serial.SerialException):
        report("ESP32 not connected, waiting for it")
        time.sleep(1)
print("time limit reached")
