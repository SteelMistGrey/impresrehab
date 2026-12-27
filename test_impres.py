"""Compare chip decoding with what the radio reported over the air for the same battery."""
import pathlib, re
import impres
from impres import decode, dec_int, dec_date, judge_vad, u16le

text = (pathlib.Path(__file__).parent / "testdata/reference_dumps.md").read_text()
groups = re.split(r"### Battery \d+:", text)[1:]
assert len(groups) == 4
for n, g in enumerate(groups, 1):
    before, m38, m33, after = re.findall(r"^- (.+)$", g, re.M)
    rom, mem = map(bytes.fromhex, m33.split(" / "))
    raw = bytes.fromhex(m38.split(" / ")[1])
    r = decode(rom, mem, b"".join(raw[i * 9:i * 9 + 8] for i in range(8)))
    ota = bytes.fromhex(after)
    k1, k2, d = ota[4], ota[9], ota[31:]
    hist = lambda o: [u16le(d, o + 2 * i) for i in range(10)]
    exact = {
        "part": ota[11:23].decode().strip("\0"),
        "rated_mah": ota[23] * 25,
        "manufactured": dec_date(u16le(ota, 25), k1, k2),
        "_cts": dec_int(d[3], 8, k1),
        "recondition_cycles": dec_int(u16le(d, 24), 16, k1),
        "last_recondition_day": dec_int(u16le(d, 72), 16, k1),
        "last_charge_day": dec_int(u16le(d, 6), 16, k1),
        "non_impres_cycles": u16le(d, 22),
        "charge_added_histogram": hist(32),
        "charge_remaining_histogram": hist(52),
    }
    for k, v in exact.items():
        assert r[k] == v, (n, k, r[k], v)
    assert abs(r["_ica"] - d[2]) <= 3, (n, r["_ica"], d[2])
    assert abs(r["voltage_v"] - .135 - u16le(d, 28) / 100) < .15, (n, r["voltage_v"], u16le(d, 28))
    assert not r["warnings"], (n, r["warnings"])
    print(n, r["part"], r["manufactured"], f"{r['voltage_v']}V charge={r['charge_pct']}% (radio {d[80]}%) health={r['health_pct']}% cycles={r['impres_charge_cycles']}")

# spare-input test: verdicts, then the conversation with a simulated board
import contextlib, io
for v, want in ((3.7, "about half"), (7.4, "about the full"), (0.02, "near 0"), (2, "no clear")):
    assert want in judge_vad([7.4] * 5, [v] * 5), v
assert "drifting" in judge_vad([7.4] * 5, [3.5, 3.6, 3.7, 3.8, 3.9])


def run_vad(reply):
    out = io.StringIO()
    impres.save = lambda text: "saved.txt"
    impres.talk = lambda port, cmd: "MONITOR A6 0F" if cmd == "dump" else reply
    with contextlib.redirect_stdout(out):
        try:
            impres.vad(None)
        except SystemExit as e:
            return out.getvalue() + str(e)
    return out.getvalue()


both = "WAS PACK\nPACK 740 740 740 740 740\nVAD 370 370 370 370 370\n"
assert "about half" in run_vad(both + "RESTORED")
assert "vad-restore 'saved.txt'" in run_vad(both + "ERR NOT RESTORED")
assert "did not get both" in run_vad("WAS PACK\nPACK 740 740 740 740 740\nERR could not switch the input\nRESTORED")
assert "too old" in run_vad("impres_bridge: scan | dump")
assert "vad-restore" not in run_vad("ERR under 6 V or no valid voltage, nothing was changed")
print("all match")
