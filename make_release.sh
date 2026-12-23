#!/bin/sh
# Build the ready-to-flash files for each chip in dist/.
# Needs arduino-cli, the esp32 core and the OneWire library (see docs/HOWTO.md).
# Usage: ./make_release.sh [chip ...]   e.g. ./make_release.sh esp32c3
set -e
cd "$(dirname "$0")"
V=$(sed -n 's/^#define VERSION "\(.*\)"/\1/p' firmware/impres_bridge/console.h)
B=${BUILD_DIR:-build}
CHIPS=${*:-esp32 esp32s2 esp32s3 esp32c3 esp32c6}
DATA=$(arduino-cli config get directories.data)
LIB=""; [ -d libraries/OneWire ] && LIB="--library libraries/OneWire"
python3 web/build.py
mkdir -p "$B" dist
rm -f dist/impresrehab-*.bin dist/SHA256SUMS.txt
MAP="-ffile-prefix-map=$DATA=arduino"  # keep this computer's folder names out of the published files
for c in $CHIPS; do
  # DIO is the flash mode every board supports; these chips also talk over their own USB port
  O="FlashMode=dio"; [ "$c" = esp32 ] || O="$O,CDCOnBoot=cdc"
  ( arduino-cli compile --jobs 4 -b "esp32:esp32:$c:$O" $LIB --build-path "$B/$c" \
      --build-property "compiler.cpp.extra_flags=$MAP" --build-property "compiler.c.extra_flags=$MAP" \
      firmware/impres_bridge > "$B/$c.log" 2>&1 && echo ok > "$B/$c.ok" || rm -f "$B/$c.ok" ) &
done
wait
for c in $CHIPS; do
  [ -f "$B/$c.ok" ] || { echo "$c did not build:"; grep -m5 error "$B/$c.log"; exit 1; }
  rm "$B/$c.ok"; echo "$c: $(grep -m1 'Sketch uses' "$B/$c.log")"
done
python3 - "$B" "$DATA" "$V" $CHIPS <<'PY'
import glob, pathlib, sys
b, data, v, *chips = sys.argv[1:]
boot0 = pathlib.Path(sorted(glob.glob(data + "/packages/esp32/hardware/esp32/*/tools/partitions/boot_app0.bin"))[-1]).read_bytes()
for c in chips:
    part = lambda n: pathlib.Path(b, c, "impres_bridge.ino" + n).read_bytes()
    app, full = part(".bin"), bytearray()
    for at, d in ((0x1000 if c in ("esp32", "esp32s2") else 0, part(".bootloader.bin")), (0x8000, part(".partitions.bin")), (0xE000, boot0), (0x10000, app)):
        assert len(full) <= at
        full += b"\xff" * (at - len(full)) + d
    assert len(full) < 0x290000  # stops short of the stored battery logs
    for bad in (b"/home/", b"/Users/", b"/mnt/"):
        assert bad not in full, "the file contains a private folder name"
    pathlib.Path(f"dist/impresrehab-{v}-{c}-full.bin").write_bytes(full)
    pathlib.Path(f"dist/impresrehab-{v}-{c}-update.bin").write_bytes(app)
PY
cd dist && sha256sum impresrehab-*.bin > SHA256SUMS.txt && cat SHA256SUMS.txt
