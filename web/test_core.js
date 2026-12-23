// node web/test_core.js cases.json : compare with impres.py output and check the repair planner
const C = require('./core.js'), assert = require('assert');
const cases = JSON.parse(require('fs').readFileSync(process.argv[2]));
const count = {};
for (const [raw, ok] of [[0, 0], [216, 0], [586, 0], [587, 1], [840, 1], [1023, 1], [1024, 0], [65535, 0]]) {
  const m = new Uint8Array(64); m.set([raw & 255, raw >> 8], 3);
  assert.strictEqual(!C.blocked(m), !!ok, 'voltage limit at ' + raw);
}
assert(C.blocked(null));
{ // wiped header values and wrong clocks, simulated on a published healthy pack
  const c = cases.find(x => x.name.startsWith('ref') && x.dec.part === 'PMNN4489A'), [rom, mem, mon] = [c.rom, c.mem, c.mon].map(C.unhex);
  const has = (m, o, sev, code) => C.diagnose(rom, m, o).some(x => x.sev === sev && x.code === code);
  const edit = o => { const m = mem.slice(); for (const [i, v] of Object.entries(o)) m[i] = v; return m; };
  const gone = {27: 255, 28: 255, 29: 255, 30: 255};
  assert(!has(mem, mon, 'BAD', 'wiped'));
  for (const o of [{31: 5, 32: 255}, {31: 0xB8, 32: 255}, {31: 5}, {0: 255, 31: 5, 32: 255}]) {
    const m = edit({...gone, ...o});
    assert(has(m, mon, 'BAD', 'wiped'));
    assert.deepStrictEqual(C.plan('repair', m, mon), mem);
  }
  const other = edit({...gone, 31: 5, 2: mem[2] + 1, 3: mem[3] - 1});  // another variant, valid in itself: never fill in values
  assert(!has(other, mon, 'BAD', 'wiped'));
  assert(C.plan('repair', other, mon).slice(27, 31).every(x => x === 255));
  assert.deepStrictEqual(C.plan('repair', edit({27: 255, 31: 5}), mon).slice(27, 31), edit({27: 255}).slice(27, 31));
  const at = days => { const o = mon.slice(), t = Math.round(days * 86400); o.set([t & 255, t >>> 8 & 255, t >>> 16 & 255, t >>> 24], 8); return o; };
  const last = c.dec.last_charge_day, realNow = Date.now;
  assert(last > 200);
  assert(!C.diagnose(rom, mem, mon).some(x => x.code === 'clock'));
  Date.now = () => Date.parse(c.dec.manufactured) + 100 * 864e5;  // pretend the pack is 100 days old
  assert(has(mem, at(last + 1), 'NOTE', 'clock') && !has(mem, at(last + 1), 'BAD', 'clock'));
  assert(has(mem, at(last + 24855), 'BAD', 'clock') && !has(mem, at(last + 24855), 'NOTE', 'clock'));
  Date.now = realNow;
  const fixSum = (m, at) => { const n = m[at]; m[at + n - 1] = 0; m[at + n - 1] = 0x5A - m.slice(at, at + n).reduce((a, b) => a + b, 0) & 255; };
  // voltage rules by chemistry, on simulated packs
  const chemAt = C.locate(mem, 72).at;
  for (const [chem, volts, want, bad] of [[3, 7.5, 'Serviceable', 0], [3, 5.5, 'Over-discharged', 1], [3, 3, 'Do not charge', 1],
    [2, 7.5, 'Serviceable', 0], [2, 5.5, 'Flat', 0], [2, 3, 'Flat', 0], [1, 6.1, 'Serviceable', 0], [1, 5.5, 'Flat', 0], [1, 0.5, 'Flat', 0],
    [4, 7.5, 'Serviceable', 0], [4, 5.5, 'Over-discharged', 1], [4, 3, 'Do not charge', 1]]) {
    const pack = mem.slice(), o = mon.slice(), n = Math.round((volts - .135) * 100);
    pack[chemAt + 1] = chem; fixSum(pack, chemAt); o[3] = n & 255; o[4] = n >> 8;
    const f = C.diagnose(rom, pack, o);
    assert.strictEqual(C.verdict(C.decode(rom, pack, o), f)[1], want, `chemistry ${chem} at ${volts} V`);
    assert.strictEqual(f.some(x => x.sev === 'BAD'), !!bad);
    assert.strictEqual(!!C.blocked(o, pack), volts < 6);
    assert.strictEqual(/Charge it first/.test(C.blocked(o, pack)), volts < 6 && chem < 3);
  }
  { const pack = mem.slice(), o = mon.slice(); pack[chemAt + 5] ^= 1; o[3] = 44; o[4] = 1;  // damaged chemistry record at 3 V: strict rules
    assert.strictEqual(C.verdict(C.decode(rom, pack, o), C.diagnose(rom, pack, o))[1], 'Do not charge'); }
  // a charger's first count after a recalibration, as seen on a real pack: plain zero, read as 65320, plus 1
  const raw = v => { const x = (v + 0xD8) & 0xFFFF, k = rom[1] & 15; return (x << k | x >>> (16 - k)) & 0xFFFF; };
  const m = C.plan('recal', mem, mon, rom), rec = C.locate(m, 80).at;
  assert(!has(m, mon, 'NOTE', 'wrapped') && !C.changes(m, C.plan('counts', m, mon, rom)).length);
  m[rec + 1] = raw(65322) >> 8; m[rec + 2] = raw(65322) & 255; m[rec + 6] = 90; fixSum(m, rec);
  assert(has(m, mon, 'NOTE', 'wrapped'));
  assert.strictEqual(C.decode(rom, m, mon).recondition_cycles, 2);  // shown correctly even before the fix
  const f = C.plan('counts', m, mon, rom);
  assert.strictEqual(C.decode(rom, f, mon).recondition_cycles, 2);
  assert(C.changes(m, f).every(x => x.at >= rec + 1 && x.at + x.to.length <= rec + 3 || x.at === rec + m[rec] - 1));
  assert(!C.changes(mem, C.plan('counts', mem, mon, rom)).length);
  console.log('header, clock, voltage and count checks pass');
}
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
    try { out = C.plan(op, mem, mon, rom); } catch (e) { k = op + ' refused'; }
    count[k] = (count[k] || 0) + 1;
    if (!out) continue;
    assert.strictEqual(out.length, 512);
    const t = mem.slice();
    for (const x of C.changes(mem, out)) t.set(x.to, x.at);
    assert.deepStrictEqual(t, out);
    assert(C.badRecords(out).length <= C.badRecords(mem).length, c.name + ' ' + op + ' damaged a record');
    if (op === 'eos') assert.strictEqual(C.endOfService(out), null);
    if (op === 'repair') assert(!C.diagnose(rom, out, mon).some(x => ['header', 'records'].includes(x.code)), c.name + ' repair incomplete');
    if (op === 'counts') assert(!C.diagnose(rom, out, mon).some(x => x.code === 'wrapped'), c.name + ' counts not fixed');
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
