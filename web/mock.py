"""Serve the console page with sample batteries, for checking the layout without hardware.
Usage: python3 web/build.py && python3 web/mock.py [port]   then open /?bay=0 to /?bay=5, or /?bay=none.
Add &click=CSS_SELECTOR to press a button after loading.

Samples 0-3 are the published dumps in testdata/. Samples 4 and 5 are sample 0 with simulated damage."""
import json, pathlib, re, sys, time, urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
W = pathlib.Path(__file__).resolve().parent
bats = []
for g in re.split(r"### Battery \d+:", (W.parent / "testdata/reference_dumps.md").read_text())[1:]:
    _, m38, m33, _ = re.findall(r"^- (.+)$", g, re.M)
    (m, raw), (e, mem) = m38.split(" / "), m33.split(" / ")
    raw = bytes.fromhex(raw)
    bats.append(dict(e=e, mem=mem, m=m, mon=b"".join(raw[i * 9:i * 9 + 8] for i in range(8)).hex().upper()))
def variant(b, serial, mem=None, mon=None):
    a, o = bytearray.fromhex(b["mem"]), bytearray.fromhex(b["mon"])
    for i, v in (mem or {}).items(): a[i] = v
    for i, v in (mon or {}).items(): o[i] = v
    rom = bytearray.fromhex(b["e"]); rom[2] = serial
    return dict(b, e=rom.hex().upper(), mem=a.hex().upper(), mon=o.hex().upper())
first = bytes.fromhex(bats[0]["mem"])
chem, eos = (first[v] << 8 | first[v + 1] for v in (72, 88))
bats.append(variant(bats[0], 1, {chem + 5: first[chem + 5] ^ 8}, {3: 0xEA, 4: 2}))           # one flipped bit, 7.6 V
bats.append(variant(bats[0], 2, {eos + 2: 12, eos + 14: first[eos + 14] - 12 & 255}, {3: 0xCA, 4: 0, 62: 255, 63: 255}))  # flat cells
for i, b in enumerate(bats): b["id"] = bytes.fromhex(b["e"])[1:7][::-1].hex().upper()
by = {b["id"]: b for b in bats}
cur = {"n": "0", "host": "impres-console"}
def line(e, d, **k): return dict(t=int(time.time()) - 60, e=e, d=d, **k)
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, b, ct="application/json"):
        b = b if isinstance(b, bytes) else b.encode()
        self.send_response(200); self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = dict(urllib.parse.parse_qsl(u.query))
        if u.path == "/":
            cur["n"] = q.get("bay", cur["n"])
            page = (W / "preview.html").read_text()
            if "click" in q:  # press one button after loading, for screenshots
                page += "<script>setTimeout(() => document.querySelector(%s).click(), 1500)</script>" % json.dumps(q["click"]).replace("<", "")
            return self.out(page, "text/html; charset=utf-8")
        if u.path == "/api/state":
            s = dict(rev=1, here=cur["n"].isdigit(), now=int(time.time()), up=4000, rssi=-57, fw="1.2.0", chip="esp32c3", pin=6, ssid="ExampleWiFi", host=cur["host"], ip="192.0.2.5", heap=180000, fs=True, used=60000, total=1441792)
            if s["here"]: s.update(bats[int(cur["n"])])
            return self.out(json.dumps(s))
        if u.path == "/api/snaps": return self.out(json.dumps([dict(n=0, ok=True, t=int(time.time()) - 86400, why="First seen")]))
        if u.path == "/api/snap": return self.out(json.dumps(by[q["id"]]))
        if u.path == "/api/log": return self.out("\n".join(json.dumps(x) for x in (line("inserted", "Both chips read", mon=by[q["id"]]["mon"]), line("backup", "Saved automatically"), line("note", "B+ measured with a meter"))), "text/plain")
        if u.path == "/api/fleet": return self.out("\n".join(json.dumps(dict(b, backups=1, seen=line("inserted", "", mon=b["mon"]))) for b in bats), "text/plain")
        self.send_error(404)
    def do_POST(self):
        body = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()))
        if self.path == "/api/host": cur["host"] = body["name"]
        self.out('{"up":1,"down":1,"driven":0,"answer":1}' if self.path == "/api/line" else "{}")
HTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8765), H).serve_forever()
