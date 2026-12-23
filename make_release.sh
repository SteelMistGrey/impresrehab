#!/bin/sh
# Build the ready-to-flash files in dist/. Needs arduino-cli, the esp32 core and the OneWire library (see docs/HOWTO.md).
set -e
cd "$(dirname "$0")"
V=$(sed -n 's/^#define VERSION "\(.*\)"/\1/p' firmware/impres_bridge/console.h)
B=${BUILD_DIR:-build}
DATA=$(arduino-cli config get directories.data)
LIB=""; [ -d libraries/OneWire ] && LIB="--library libraries/OneWire"
python3 web/build.py
# Keep this computer's folder names out of the published file
MAP="-ffile-prefix-map=$DATA=arduino"
arduino-cli compile -b esp32:esp32:XIAO_ESP32C3 $LIB --build-path "$B" \
  --build-property "compiler.cpp.extra_flags=$MAP" --build-property "compiler.c.extra_flags=$MAP" firmware/impres_bridge
mkdir -p dist
rm -f dist/impresrehab-*.bin dist/SHA256SUMS.txt
python3 - "$B" "$DATA" "$V" <<'PY'
import glob, pathlib, sys
b, data, v = sys.argv[1:]
part = lambda n: pathlib.Path(b, "impres_bridge.ino" + n).read_bytes()
boot0 = pathlib.Path(sorted(glob.glob(data + "/packages/esp32/hardware/esp32/*/tools/partitions/boot_app0.bin"))[-1]).read_bytes()
app, full = part(".bin"), bytearray()
for at, d in ((0, part(".bootloader.bin")), (0x8000, part(".partitions.bin")), (0xE000, boot0), (0x10000, app)):
    assert len(full) <= at
    full += b"\xff" * (at - len(full)) + d
assert len(full) < 0x290000  # stops short of the stored battery logs
for bad in (b"/home/", b"/Users/", b"/mnt/"):
    assert bad not in full, "the file contains a private folder name"
pathlib.Path(f"dist/impresrehab-{v}-full.bin").write_bytes(full)
pathlib.Path(f"dist/impresrehab-{v}-update.bin").write_bytes(app)
PY
cd dist && sha256sum impresrehab-*.bin > SHA256SUMS.txt && cat SHA256SUMS.txt
