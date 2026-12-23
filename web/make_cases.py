"""Build cross-check cases for web/test_core.js. Usage: make_cases.py OUT.json [folder of *_2433.bin dumps]"""
import glob, json, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from impres import HERE, decode, diagnose, parse
items = [(f, *parse(open(f).read())) for f in sorted(glob.glob(str(HERE / "dumps/*.txt")))]
for g in re.split(r"### Battery \d+:", (HERE / "testdata/reference_dumps.md").read_text())[1:]:
    _, m38, m33, _ = re.findall(r"^- (.+)$", g, re.M)
    rom, mem = map(bytes.fromhex, m33.split(" / "))
    raw = bytes.fromhex(m38.split(" / ")[1])
    items.append(("ref " + rom.hex(), rom, mem, b"".join(raw[i * 9:i * 9 + 8] for i in range(8))))
# These files have no chip ID, so borrow one from the reference data
for f in sorted(glob.glob((sys.argv[2] if len(sys.argv) > 2 else "/nonexistent") + "/**/*2433*.bin", recursive=True)):
    m = pathlib.Path(re.sub("2433(?!.*2433)", "2438", f))
    items.append((f, rom, open(f, "rb").read(), m.read_bytes() if m.exists() else None))
out = [dict(name=n, rom=r.hex().upper(), mem=m.hex().upper(), mon=(o.hex().upper() if o else None),
            dec=decode(r, m, o), bad=sum(s == "BAD" for s, _ in diagnose(r, m, o))) for n, r, m, o in items if m]
json.dump(out, open(sys.argv[1], "w"), default=str)
