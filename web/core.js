// Battery decoding, diagnosis and repair planning. Mirrors impres.py; runs in the browser and in node.
// Decoding derived from rick51231/node-dmr-lib (MIT, see CREDITS.md).
const Core = (() => {
  const CHEM = {1: 'NiCd', 2: 'NiMH', 3: 'Li-ion'};
  const BLOCKS = {68: 'vector 68', 70: 'dates', 72: 'chemistry', 76: 'host id', 78: 'cycles', 80: 'recondition',
    82: 'recondition weights', 84: 'charge histogram', 86: 'remaining histogram', 88: 'end of service',
    90: 'non-IMPRES cycles', 92: 'error tracking', 94: 'discharge curve', 96: 'part number',
    98: 'self-discharge', 100: 'calibration', 102: 'charge recovery'};
  // Fixed per-model records seen intact on real batteries, used to undo a flipped bit.
  const KNOWN = {NNTN8128B: {72: '0C03050515790112C00000E0'}, PMNN4069A: {72: '0C03050515750112C0023CA6'},
    NNTN8560A: {72: '0C03050515750112C00000E4'}};
  // First 33 bytes (header, and the first byte of the model section) of healthy packs, by model.
  const HEADS = {PMNN4489A: '8D7A01010000C75372049B3DFFFF2BC0680A72FF0187FBFFFFAF2007440BB8A64C'};
  const DAY = 86400000;
  const be = (b, o) => b[o] << 8 | b[o + 1], le = (b, o) => b[o] | b[o + 1] << 8;
  const s16 = v => v > 32767 ? v - 65536 : v;
  const sum = a => a.reduce((x, y) => x + y, 0);
  const round = (v, d) => Math.round(v * 10 ** d) / 10 ** d;
  const pct = v => Math.round(v - 1e-9);  // halves round down
  const unhex = h => Uint8Array.from((h || '').match(/../g) || [], x => parseInt(x, 16));
  const hex = b => Array.from(b, x => x.toString(16).padStart(2, '0')).join('').toUpperCase();
  const serial = rom => hex(rom.slice(1, 7).reverse());

  function ror(v, n, bits) {
    n %= bits;
    return ((v >>> n) | (v << (bits - n))) & (2 ** bits - 1);
  }
  const decInt = (v, bits, k) => v === 0 ? 0 : (ror(v, k & 15, bits) - 0xD8) & (2 ** bits - 1);
  const encInt = (v, k) => ror((v + 0xD8) & 0xFFFF, (16 - (k & 15)) % 16, 16);
  // Counts that a charger started from a plain zero. It reads that as 65320 and adds to it.
  const COUNTS = [[78, 1], [78, 3], [78, 7], [80, 1]], WRAP = 65320;
  function wrapped(mem, rom) {
    return COUNTS.map(([v, o]) => { const b = block(mem, v); return b && b.length > o + 2 ? {v, o, n: decInt(be(b, o), 16, rom[1]) - WRAP} : null; }).filter(x => x && x.n > 0);
  }
  function decDate(v, k1, k2) {
    v = ror(v, Math.max(1, (k2 >> 4) ^ (k1 & 15)), 16) + 10048;
    const y = (v >> 9) + 1980, m = v >> 5 & 15, d = v & 31, t = new Date(Date.UTC(y, m - 1, d));
    return t.getUTCMonth() === m - 1 && t.getUTCDate() === d && m ? t.toISOString().slice(0, 10) : null;
  }

  // {at, len, data, ok} or null when the record does not exist; {bad:true} for an unusable pointer.
  function locate(mem, vector) {
    const count = mem[65];
    if (count === 0xFF || vector > 2 * count + 65) return null;
    const at = be(mem, vector);
    if (at === 0xFFFF) return null;
    const len = mem[at];
    if (at >= 512 || len < 1 || len > 32 || at + len > 512) return {bad: true};
    const data = mem.slice(at, at + len);
    return {at, len, data, ok: (sum(data) & 255) === 0x5A};
  }
  function block(mem, vector) {
    const b = locate(mem, vector);
    return b && b.ok ? b.data : null;
  }
  const hist = b => Array.from({length: 10}, (_, i) => be(b, 1 + i * 2));
  const blank = b => !b.slice(1, -1).some(x => x);

  function decode(rom, mem, mon) {
    const r = {}, w = [];
    let b, chem, cts, self = [5, .3];
    if (mem) {
      r.serial = serial(rom);
      const k1 = rom[1], k2 = rom[6], page0 = mem.slice(1, 27);
      if (sum(page0) & 255 || new Set(page0).size === 1) w.push('EEPROM page 0 checksum mismatch');
      else r.rated_mah = 25 * mem[8];
      if (b = block(mem, 96)) r.part = String.fromCharCode(...b.slice(1, -1)).replace(/^\0+|\0+$/g, '');
      if (b = block(mem, 70)) { r.manufactured = decDate(be(b, 1), k1, k2); r.first_use_day = decInt(be(b, 3), 16, k1); }
      if (b = block(mem, 72)) { chem = b[1]; r.chemistry = CHEM[chem] || `unknown (${chem})`; }
      if ((b = block(mem, 78)) && !blank(b)) r.last_charge_day = decInt(be(b, 5), 16, k1);
      if (b = block(mem, 80)) {
        if (blank(b)) cts = 0;
        else {
          r.recondition_cycles = decInt(be(b, 1), 16, k1);
          if (r.recondition_cycles >= WRAP) r.recondition_cycles -= WRAP;
          r.last_recondition_day = decInt(be(b, 3), 16, k1);
          cts = decInt(b[6], 8, k1);
        }
      }
      if (b = block(mem, 84)) {
        const h = r.charge_added_histogram = hist(b), rest = sum(h.slice(1));
        r.impres_charge_cycles = rest + (h[0] >= rest ? h[0] - rest : h[0]);
      }
      if (b = block(mem, 86)) r.charge_remaining_histogram = hist(b);
      if (b = block(mem, 90)) r.non_impres_cycles = be(b, 7);
      b = block(mem, 98);
      self = b ? [b[1] / 10, b[2] / 10] : {3: [1, .1], 2: [7, .5]}[chem] || self;
    }
    if (mon) {
      const rs = le(mon, 56) / 100000, etm = (le(mon, 8) + le(mon, 10) * 65536), lastDay = le(mon, 50);
      const last = lastDay * 1440 + mon[52] * 60 + mon[53];
      r.voltage_v = round(le(mon, 3) / 100 + 0.135, 2);
      r.temperature_c = round(s16(le(mon, 1)) / 256, 1);
      r.clock_days = round(etm / 86400, 1);
      if (rs < .001 || rs > .5) w.push(`implausible sense resistor ${rs} ohm; capacity not computed`);
      else {
        r.current_ma = round(s16(le(mon, 5)) * 1000 / (4096 * rs), 1);
        let left = r.charge_counter_mah = Math.trunc(1000 * mon[12] / (2048 * rs));
        r.lifetime_charged_ah = round(le(mon, 60) / (64 * rs), 1);
        r.lifetime_discharged_ah = round(le(mon, 62) / (64 * rs), 1);
        if (cts !== undefined) {
          const pot = r.potential_mah = Math.trunc(1000 * cts / (2048 * rs));
          if (r.rated_mah) r.health_pct = Math.min(100, pct(100 * pot / r.rated_mah));
          if (r.last_charge_day !== undefined) {
            const since = etm / 60 - (r.last_charge_day === lastDay ? last : r.last_charge_day * 1440), d = since / 1440;
            if (since > 0) left = Math.max(0, Math.trunc(left - (d <= 1 ? d * self[0] : self[0] + (d - 1) * self[1]) / 100 * pot));
          }
        }
        r.remaining_mah = left;
        if (r.rated_mah) r.charge_pct = Math.min(100, pct(100 * left / r.rated_mah));
      }
      if (lastDay !== 0xFFFF && etm / 60 < last - 1440)
        w.push('monitor clock is behind its last charger visit: it probably lost power, so the charge level is unreliable');
    }
    r.uncalibrated = cts === 0;
    r.warnings = w;
    return r;
  }

  function endOfService(mem) {
    const b = mem && block(mem, 88);
    return b && b.length === 15 && b.slice(1, 13).some(x => x) ? {cycles: be(b, 1), day: be(b, 11), threshold: b[13]} : null;
  }
  // The known-good header, if this pack lost the values at 0x1B-0x1E that the monitor has no copy of.
  // Everything the monitor does have a copy of must match that model exactly.
  function wipedHead(mem, part) {
    const good = unhex(HEADS[part]);
    return good.length === 33 && mem.slice(1, 27).every((x, i) => x === good[1 + i]) && mem.slice(27, 31).every(x => x === 255) ? good : null;
  }
  const nickel = mem => { const b = mem && block(mem, 72); return !!b && (b[1] === 1 || b[1] === 2); };
  const badRecords = mem => Object.keys(BLOCKS).filter(v => { const b = locate(mem, +v); return b && !b.ok; });

  function diagnose(rom, mem, mon) {
    const out = [], add = (sev, code, text) => out.push({sev, code, text}), r = decode(rom, mem, mon);
    if (!mem) add('BAD', 'nomem', 'Memory chip not read');
    else if (mem.every(x => x === 255)) add('BAD', 'blank', 'Memory chip is blank (all FF)');
    else {
      if ((sum(mem.slice(0, 32)) & 255) !== 0x41) add('BAD', 'header', 'Memory header checksum is wrong');
      if (wipedHead(mem, r.part)) add('BAD', 'wiped', 'Header values are missing (0x1B to 0x1E). A charger may have only partly rebuilt the header');
      const bad = badRecords(mem);
      if (bad.length) add('BAD', 'records', 'Damaged records: ' + bad.map(v => BLOCKS[v]).join(', '));
      if (mem.slice(0x18A).every(x => x === 255)) add('BAD', 'tail', 'Learned-data area is erased; a charger cannot calibrate it');
      if (!r.part) add('BAD', 'model', 'No part number record');
      if (r.uncalibrated) add('NOTE', 'uncal', 'Never calibrated: capacity is unknown until a full cycle on an IMPRES charger');
      if (wrapped(mem, rom).length) add('NOTE', 'wrapped', 'Some cycle counts are about 65,320 too high. This happens after a recalibration and is only a statistic');
      const e = endOfService(mem);
      if (e) add('NOTE', 'eos', `End of service recorded on day ${e.day} (capacity threshold ${e.threshold}%)`);
      const t = block(mem, 92);
      if (t) {
        const n = ['clock', 'page 0', 'volt/temp', 'charge', 'discharge'].map((k, i) => t[1 + i] ? `${k} ${t[1 + i]}` : '').filter(Boolean);
        if (n.length) add('NOTE', 'errors', 'Error counters: ' + n.join(', '));
      }
    }
    if (!mon) add('BAD', 'nomon', 'Monitor chip not read (no power, or faulty)');
    else {
      if (mem && mon.slice(24, 50).some((x, i) => x !== mem[1 + i])) add('BAD', 'mirror', 'Calibration copy in the monitor does not match the memory chip');
      const cca = le(mon, 60), dca = le(mon, 62), v = r.voltage_v;
      if (cca === 0xFFFF || dca === 0xFFFF) add('NOTE', 'counter', 'A lifetime counter is maxed out. This is only a statistic; charging does not depend on it');
      else if (dca > 1.5 * cca + 50) add('NOTE', 'counter', 'Discharge counter is far above charge counter. This is only a statistic');
      if ((mon[0] & 3) !== 3) add('BAD', 'gauge', 'The monitor\'s current measurement is switched off');
      // Two Li-ion cells or six nickel cells in series, so 6 V is 3.0 or 1.0 V per cell.
      // A chemistry we cannot read gets the stricter Li-ion rules.
      const as = r.chemistry === 'Li-ion' ? '' : ' Chemistry unknown, so treated as Li-ion';
      if (nickel(mem)) {
        if (v < 6) add('NOTE', 'flat', `${v} V at the chip is flat for a ${r.chemistry} pack. If it stays under 6 V after a full charge, it probably has a bad cell`);
      } else if (v < 4) add('BAD', 'dead', `${v} V at the chip is under 2.0 V per cell: do not charge. Measure B+ with a meter.${as}`);
      else if (v < 6) add('BAD', 'low', `${v} V is over-discharged.${as}`);
      const age = r.manufactured ? (Date.now() - Date.parse(r.manufactured)) / DAY : NaN, idle = r.clock_days - r.last_charge_day;
      if (r.clock_days > age * 1.1 + 60) {
        // A charger that stored its own dates from this clock has accepted it.
        if (r.last_charge_day > 0 && idle >= -1 && idle <= age) add('NOTE', 'clock', 'Monitor clock is older than the battery itself, but the charger\'s dates agree with it. Best left alone');
        else add('BAD', 'clock', 'Monitor clock is older than the battery itself');
      }
    }
    if (r.health_pct < 60 && !r.uncalibrated) add('NOTE', 'worn', `Low stored capacity: ${r.health_pct}% of rated`);
    return out;
  }

  function verdict(r, finds) {
    const has = (...c) => finds.some(f => c.includes(f.code));
    if (has('nomem')) return ['critical', 'Unreadable', 'The memory chip did not answer.'];
    if (has('dead')) return ['critical', 'Do not charge', 'Cell voltage is too low to recharge safely. Retire it or fit new cells.'];
    if (has('low')) return ['serious', 'Over-discharged', 'Cells may be damaged. Clearing records will not fix this.'];
    if (has('flat')) return ['warning', 'Flat', 'Charge it on an IMPRES charger that supports nickel packs, then read it again.'];
    if (finds.some(f => f.sev === 'BAD')) return ['warning', 'Needs repair', 'Some stored records are damaged or inconsistent.'];
    if (has('uncal')) return ['warning', 'Needs calibration', 'No faults found, but its capacity was never measured. Run a full supervised cycle on an IMPRES charger.'];
    if (has('worn')) return ['serious', 'Worn out', 'Holds under 60% of its rated capacity.'];
    if (has('eos')) return ['warning', 'Marked end of service', 'The mark is set, but stored capacity is still usable.'];
    return ['good', 'Serviceable', 'No faults found in the stored data.'];
  }

  const checksum = (b, want) => { b[b.length - 1] = 0; b[b.length - 1] = (want - sum(b)) & 255; return b; };
  function put(mem, vector, fn) {
    const b = locate(mem, vector);
    if (!b || !b.ok) throw Error(`The ${BLOCKS[vector]} record is missing or damaged`);
    mem.set(checksum(fn(b.data.slice()), 0x5A), b.at);
  }
  const zero = b => b.fill(0, 1);
  const zeroEos = b => { if (b.length !== 15) throw Error('Unexpected end-of-service record size'); const t = b[13]; b.fill(0, 1); b[13] = t; return b; };

  // Each returns a new 512-byte image; throws when it cannot be done safely.
  const OPS = {
    eos: {title: 'Clear end-of-service mark', run(m) { put(m, 88, zeroEos); }},
    errors: {title: 'Clear error counters', run(m) { put(m, 92, zero); }},
    repair: {title: 'Repair checksums', run(m, mon) {
      if (m.every(x => x === 255)) throw Error('The chip is blank; restore a backup instead');
      const copy = mon && mon.slice(24, 50);
      const page0 = m.slice(1, 27), sane = a => !(sum(a) & 255) && new Set(a).size > 1;
      if (!sane(page0)) {
        if (!copy || !sane(copy)) throw Error('Header data is damaged and the monitor has no good copy');
        m.set(copy, 1);
      }
      const head = wipedHead(m, decode(new Uint8Array(8), m, null).part);
      if (head) for (const i of [0, 27, 28, 29, 30, 32]) if (m[i] === 255) m[i] = head[i];
      m.set(checksum(m.slice(0, 32), 0x41), 0);
      const all = Object.keys(BLOCKS).map(v => locate(m, +v)).filter(b => b && !b.bad);
      for (const v of badRecords(m)) {
        const b = locate(m, +v);
        const good = unhex((KNOWN[decode(new Uint8Array(8), m, null).part] || {})[v]);
        // Same model, exactly one bit different: that bit is the damage, so restore it.
        if (!b.bad && good.length === b.len && b.data.reduce((n, x, i) => n + (x ^ good[i]).toString(2).replace(/0/g, '').length, 0) === 1) {
          m.set(good, b.at);
          continue;
        }
        if (b.bad || b.len < 3 || all.some(o => o.at > b.at && o.at < b.at + b.len)) throw Error(`The ${BLOCKS[v]} record is too damaged to repair`);
        m.set(checksum(b.data, 0x5A), b.at);
      }
    }},
    recal: {title: 'Prepare for recalibration', run(m) {
      if ((sum(m.slice(0, 32)) & 255) !== 0x41 || badRecords(m).length) throw Error('Repair the damaged records first');
      for (const v of [78, 80, 84, 92]) put(m, v, zero);
      put(m, 88, zeroEos);
    }},
    counts: {title: 'Fix cycle counts', run(m, mon, rom) {
      for (const {v, o, n} of wrapped(m, rom)) put(m, v, d => { const x = encInt(n, rom[1]); d[o] = x >> 8; d[o + 1] = x & 255; return d; });
    }},
  };
  // Why resets and repairs are blocked, or ''. The firmware enforces the same limit.
  function blocked(mon, mem) {
    if (!mon) return 'Blocked: the voltage could not be read';
    const raw = le(mon, 3);
    return raw >= 587 && raw <= 1023 ? '' : 'Blocked: needs at least 6 V at the chip. ' + (nickel(mem) ? 'Charge it first, then try again' : 'This pack may be unsafe to charge');
  }
  function plan(op, mem, mon, rom) {
    const m = mem.slice();
    OPS[op].run(m, mon, rom);
    return m;
  }
  // Replaces an impossible lifetime counter with an estimate from the believable one.
  // Units are 1/64 V-hour steps; the charge gauge (ICA) counts 32 times finer.
  function counterFix(mem, mon) {
    if (!mem || !mon) throw Error('Both chips must be readable');
    if (blocked(mon, mem)) throw Error(blocked(mon, mem));
    let cca = le(mon, 60), dca = le(mon, 62);
    const was = [cca, dca], left = Math.round(mon[12] / 32), off = (mon[0] & 3) !== 3;
    if (cca === 0xFFFF && dca === 0xFFFF) cca = dca = 0;
    else if (cca === 0xFFFF) cca = Math.min(0xFFFE, dca + left);
    else if (dca === 0xFFFF || dca > 1.5 * cca + 50) dca = Math.max(0, cca - left);
    else if (!off) throw Error('Both counters look believable');
    const image = mem.slice(), b = locate(image, 90);
    if (b && b.ok && b.len >= 8) put(image, 90, d => {  // the charger's copy of the same counters
      if (be(d, 3) === was[0]) { d[3] = cca >> 8; d[4] = cca & 255; }
      if (be(d, 5) === was[1]) { d[5] = dca >> 8; d[6] = dca & 255; }
      return d;
    });
    return {was, cca, dca, image};
  }
  function changes(a, b) {
    const out = [];
    for (let i = 0; i < 512; i++) if (a[i] !== b[i]) {
      const l = out[out.length - 1];
      if (l && l.at + l.from.length === i) { l.from.push(a[i]); l.to.push(b[i]); }
      else out.push({at: i, from: [a[i]], to: [b[i]]});
    }
    return out;
  }

  // Same text format as the dumps/ folder, so files work with impres.py too.
  const toText = s => (s.mem ? `EEPROM ${s.e} ${s.mem}\n` : '') + (s.mon ? `MONITOR ${s.m} ${s.mon}\n` : '');
  function fromText(t) {
    const s = {};
    for (const l of t.split(/\r?\n/)) {
      const p = l.trim().split(/\s+/);
      if (p.length !== 3 || !/^[0-9a-f]+$/i.test(p[1] + p[2])) continue;
      if (p[0] === 'EEPROM' && p[1].length === 16 && p[2].length === 1024) { s.e = p[1].toUpperCase(); s.mem = p[2].toUpperCase(); }
      if (p[0] === 'MONITOR' && p[1].length === 16 && p[2].length === 128) { s.m = p[1].toUpperCase(); s.mon = p[2].toUpperCase(); }
    }
    return s;
  }
  return {BLOCKS, OPS, unhex, hex, serial, locate, decode, diagnose, verdict, endOfService, plan, blocked, counterFix, changes, toText, fromText, badRecords};
})();
if (typeof module !== 'undefined') module.exports = Core;
