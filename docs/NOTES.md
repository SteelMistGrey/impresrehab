# Project notes

What we learned while reviving a pile of XPR-series batteries in December 2026. Items marked **(ours)** we saw ourselves. The rest comes from the projects in [CREDITS](../CREDITS.md).

## Inside the battery

Two Dallas 1-Wire chips share the data contact:

| Chip | Family code | Holds |
|---|---|---|
| DS2433, 512-byte memory | `A3` (standard parts use `23`) | Model, dates, cycles, learned capacity, history |
| DS2438, 64-byte monitor | `A6` (standard parts use `26`) | Voltage, current, temperature, clock, charge counters |

They only store and measure. There is no program in them, so the rules for refusing a pack are in the charger.

The memory chip runs off the data line, so it can answer when the pack is flat. The monitor needs power, and may take it from the Enable contact: one pack measured 0.5 V at B+ while its chip reported 2.17 V. **(ours)**

## Memory layout

- **Header**, `0x000` to `0x01F`: all 32 bytes add up to `0x41` (low byte).
- **Copy:** monitor bytes 24 to 49 match memory bytes 1 to 26.
- **Rated capacity:** byte 8, times 25 mAh.
- **Address table:** byte `0x041` holds the count. Two-byte addresses follow from `0x042`.
- **Records:** the first byte is the length, and all bytes including the last add up to `0x5A` (low byte).

| Table entry | Record |
|---|---|
| 70 | Dates |
| 72 | Chemistry and reconditioning voltages |
| 74 | Charger status (no checksum) |
| 76 | Last charger |
| 78 | Cycles |
| 80 | Reconditioning and learned capacity |
| 82 | Reconditioning weights |
| 84, 86 | Charge added, charge remaining histograms |
| 88 | End of service |
| 90 | Non-IMPRES cycles, with a copy of the lifetime counters |
| 92 | Error counters |
| 94 | Discharge curve |
| 96 | Part number |
| 98 | Self-discharge |
| 100 | Calibration limits |
| 102 | Charge recovery |

**Encoded numbers.** Some dates and counts are rotated by an amount taken from the chip's serial number, with `0xD8` added. That is why those records cannot be copied between batteries. A stored zero means "never written" and must not be decoded: it comes out as 65320. **(ours)**

**Capacity** in mAh is `count × 1000 ÷ (2048 × sense resistor)`. The resistor value is in the monitor at bytes 56 and 57, and differs between packs.

## Case notes (ours)

**The one-bit battery.** An NNTN8128B at 7.46 V that its charger did not recognize. The chemistry record failed its checksum by 8. A second NNTN8128B had the same record with `79` where this one had `71`: one bit. The checksum byte itself matched the good one. Writing that byte back fixed the record. The charger then showed lithium ion and began reconditioning, with the end-of-service mark still set.

Recalculating the checksum instead would have made the wrong value look valid. That is why the repair prefers a known-good record from the same model, and only for a one-bit difference in records that do not vary between packs.

**Never calibrated.** An NNTN8128B from 2021 at 8.23 V showed 25% health and 65320 reconditions. Both were our decoding mistake: the fields were zero.

**Impossible discharge total.** An 83% healthy NNTN8128B claimed 24,242 Ah out against 50.7 Ah in, with the counter at `FFFF`. A charger had copied the bad value into the memory chip. It looks harmless.

**Truly dead.** An NNTN8128B with 0.5 V at B+ and a clock that stopped years ago. Useful only for testing writes.

## Lessons from the build (ours)

- Test the signal, not just the idle level. A 4.7 Ω pull-up looked fine at rest.
- With a 100 Ω resistor in the data wire, the board saw a clean low while the battery contact stayed high.
- Browsers open spare connections that send nothing. The stock ESP32 web server waits 5 seconds on each, so we close idle ones after a quarter second.
- `.local` lookups stalled for 5 to 10 seconds from Linux. Announcing the name every 30 seconds helped, but the IP address is still more dependable.

## Still unknown

- Whether every failed checksum makes a charger refuse a pack. We have one case.
- Whether chargers accept a pack after "Prepare for recalibration". The monitor's clock and lifetime counters are not reset by it.
- The meaning of table entries 68 and 110, and parts of the status record.
- Whether XTS-series IMPRES packs use the same layout.

**Healthy dumps from more models would help most.** Each gives a known-good record for repairing its siblings. Dumps contain the battery's serial number, so consider that before sharing one.
