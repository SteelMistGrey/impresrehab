#!/usr/bin/env python3
"""Modify the memory chip of ONE named IMPRES battery. Always saves a full backup first.

  impres_write.py test-eos SERIAL       clear the end-of-service record, verify, put it back
  impres_write.py restore BACKUP.txt    write a saved memory image back to the same battery
"""
import argparse, datetime, os, pathlib, sys, time
import serial
from impres import HERE, block, parse, u16be

EOS_VECTOR = 88
EOS_CLEAR = bytes([0x0F] + [0] * 12 + [0x3C, 0x0F])  # as found in a battery with no such mark


def serial_no(rom):
    return rom[1:7][::-1].hex().upper()


def runs(old, new):
    """Changed ranges as (address, data), split at 32-byte pages."""
    out = []
    for page in range(0, 512, 32):
        d = [i for i in range(page, page + 32) if old[i] != new[i]]
        if d:
            out.append((d[0], new[d[0]:d[-1] + 1]))
    return out


class Bridge:
    def __init__(self, port):
        self.s = serial.Serial(port, 115200, timeout=1, write_timeout=2)
        time.sleep(2)

    def ask(self, cmd):
        self.s.reset_input_buffer()
        self.s.write(cmd.encode() + b"\n")
        out, limit = [], time.time() + 10
        while time.time() < limit:
            l = self.s.readline().decode("ascii", "replace").strip()
            if l == "END":
                return out
            if l:
                out.append(l)
        return out + ["ERR incomplete reply"]

    def read(self, want):
        """Read the memory chip, insisting on the wanted serial number."""
        why = ""
        for _ in range(4):
            lines = self.ask("dump")
            try:
                rom, mem, _mon = parse("\n".join(lines))
            except ValueError as e:
                why = str(e)
                continue
            if mem:
                if serial_no(rom) != want:
                    sys.exit(f"STOP: battery {serial_no(rom)} is connected, not {want}. Nothing written.")
                return rom, mem, "\n".join(lines) + "\n"
            why = " | ".join(lines)
            time.sleep(1)
        raise RuntimeError("could not read the memory chip: " + why)

    def apply(self, rom, old, new):
        """Write the differences, then re-read everything. True only if the chip equals new."""
        for addr, data in runs(old, new):
            r = self.ask(f"write {rom.hex()} {addr:x} {data.hex()}")
            print(f"  write 0x{addr:03x} ({len(data)} bytes): {' | '.join(r)}")
        return self.read(serial_no(rom))[1] == new


def restore(b, rom, target):
    for attempt in range(3):
        now = b.read(serial_no(rom))[1]
        if now == target or b.apply(rom, now, target):
            return True
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["test-eos", "restore"])
    ap.add_argument("what")
    ap.add_argument("--port", default="/dev/ttyACM0")
    a = ap.parse_args()
    b = Bridge(a.port)
    if a.action == "restore":
        rom, target, _ = parse(pathlib.Path(a.what).read_text())
        ok = restore(b, rom, target)
        sys.exit(0 if ok and not print("Restored and verified.") else "RESTORE FAILED")

    rom, original, text = b.read(a.what.upper())
    mon = parse(text)[2]
    if not mon or not 587 <= mon[3] | mon[4] << 8 <= 1023:  # same limit as the web console
        sys.exit("STOP: needs a reading of at least 6 V at the chip. Nothing written.")
    path = HERE / "backups" / f"{serial_no(rom)}_{datetime.datetime.now():%Y%m%d-%H%M%S}_before-write.txt"
    path.parent.mkdir(exist_ok=True)
    with open(path, "x") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    assert parse(path.read_text())[1] == original
    print("1. backup saved and checked:", path)

    rec = block(original, EOS_VECTOR, [], "")
    if not rec or len(rec) != 15:
        sys.exit("STOP: no valid end-of-service record. Nothing written.")
    at = u16be(original, EOS_VECTOR)
    changed = original[:at] + EOS_CLEAR + original[at + 15:]
    if changed == original:
        sys.exit("Record is already clear. Nothing written.")
    print(f"2. clearing record at 0x{at:03x}: {rec.hex()} -> {EOS_CLEAR.hex()}")
    ok = False
    try:
        ok = b.apply(rom, original, changed)
        print("3. re-read all 512 bytes:", "record cleared, nothing else changed" if ok else "NOT as expected")
    finally:
        print("4. putting the original data back")
        back = restore(b, rom, original)
        print("5. re-read all 512 bytes:", "identical to the backup" if back else f"NOT RESTORED, run: impres_write.py restore '{path}'")
    sys.exit(0 if ok and back else 1)


if __name__ == "__main__":
    main()
