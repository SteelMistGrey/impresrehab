// node web/test_core.js cases.json : compare with impres.py output and check the repair planner
const C = require('./core.js'), assert = require('assert');
const cases = JSON.parse(require('fs').readFileSync(process.argv[2]));
const count = {};
for (const [raw, ok] of [[0, 0], [216, 0], [586, 0], [587, 1], [840, 1], [1023, 1], [1024, 0], [65535, 0]]) {
  const m = new Uint8Array(64); m.set([raw & 255, raw >> 8], 3);
  assert.strictEqual(!C.blocked(m), !!ok, 'voltage limit at ' + raw);
}
assert(C.blocked(null));
for (const c of cases) {
  const [rom, mem, mon] = [C.unhex(c.rom), C.unhex(c.mem), c.mon ? C.unhex(c.mon) : null];
  const r = C.decode(rom, mem, mon);
  for (const [k, v] of Object.entries(c.dec)) if (!k.startsWith('_') && k !== 'warnings')
    typeof v === 'number' ? assert(Math.abs(r[k] - v) <= (Number.isInteger(v) ? 1 : .101), `${c.name} ${k}: js ${r[k]} py ${v}`)
      : assert.deepStrictEqual(r[k] ?? null, v, `${c.name} ${k}`);
  assert.strictEqual(r.warnings.length > 0, c.dec.warnings.filter(w => !/checksum mismatch, values|bad block/.test(w)).length > 0, c.name + ' warnings');
  const f = C.diagnose(rom, mem, mon);
  assert.strictEqual(f.filter(x => x.sev === 'BAD').length, c.bad, `${c.name} BAD count: ${JSON.stringify(f)}`);
  C.verdict(r, f);
  for (const op of Object.keys(C.OPS)) {
    let out, k = op + ' ok';
    try { out = C.plan(op, mem, mon); } catch (e) { k = op + ' refused'; }
    count[k] = (count[k] || 0) + 1;
    if (!out) continue;
    assert.strictEqual(out.length, 512);
    const t = mem.slice();
    for (const x of C.changes(mem, out)) t.set(x.to, x.at);
    assert.deepStrictEqual(t, out);
    assert(C.badRecords(out).length <= C.badRecords(mem).length, c.name + ' ' + op + ' damaged a record');
    if (op === 'eos') assert.strictEqual(C.endOfService(out), null);
    if (op === 'repair') assert(!C.diagnose(rom, out, mon).some(x => ['header', 'records'].includes(x.code)), c.name + ' repair incomplete');
    if (op === 'recal') { const d = C.decode(rom, out, mon); assert(d.uncalibrated); assert.strictEqual(d.part, r.part); assert.strictEqual(d.manufactured, r.manufactured); }
  }
  let fix; try { fix = mon && C.counterFix(mem, mon); } catch { fix = null; }
  count['counter ' + (fix ? 'ok' : 'refused')] = (count['counter ' + (fix ? 'ok' : 'refused')] || 0) + 1;
  if (fix) {
    const m2 = mon.slice(); m2.set([fix.cca & 255, fix.cca >> 8, fix.dca & 255, fix.dca >> 8], 60);
    assert(!C.diagnose(rom, fix.image, m2).some(x => x.code === 'counter'), c.name + ' counter not fixed');
    assert(C.badRecords(fix.image).length === C.badRecords(mem).length);
    const b = C.locate(mem, 90);
    assert(C.changes(mem, fix.image).every(x => x.at >= b.at + 3 && x.at < b.at + b.len), c.name + ' touched other data');
    assert.throws(() => { m2[0] |= 3; C.counterFix(fix.image, m2); });
  }
  const s = C.fromText(C.toText({e: c.rom, mem: c.mem, m: c.rom, mon: c.mon}));
  assert.strictEqual(s.mem, c.mem);
}
console.log(cases.length, 'cases match impres.py', count);
