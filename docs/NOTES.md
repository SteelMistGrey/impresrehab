# Project notes

What we learned while reviving a pile of XPR, APX and XTS series batteries in December 2026. Items marked **(ours)** we saw ourselves. The rest comes from the projects in [CREDITS](../CREDITS.md).

## Inside the battery

Two Dallas 1-Wire chips share the data contact:

| Chip | Family code | Holds |
|---|---|---|
| DS2433, 512-byte memory | `A3` (standard parts use `23`) | Model, dates, cycles, learned capacity, history |
| DS2438, 64-byte monitor | `A6` (standard parts use `26`) | Voltage, current, temperature, clock, charge counters |

They only store and measure. There is no program in them, so the rules for refusing a pack are in the charger.

The memory chip runs off the data line, so it can answer when the pack is flat. The monitor needs power, and may take it from the Enable contact: one pack measured 0.5 V at B+ while its chip reported 2.17 V. **(ours)**

**Packs that load the data line.** None of our NNTN4435B (Ni-MH) packs showed up with a plain 4.7 kΩ pull-up, though Li-ion packs did. The line rose slowly, hovered near the switching level for about 15 µs, and the chips repeated their presence pulse without stopping. The pack we measured had 7.4 V and clean contacts, so neither a flat pack nor dirt was the cause.

The firmware now drives the line high for a moment each time it lets go: 2 µs when reading a bit, 8 µs after a reset or a written bit. It reads each bit about 10 µs after the bit starts (`packwire.h`, `packwire.cpp`). On that pack, 12 full reads in a row were identical and 25 of 25 searches found both chips. Li-ion packs still read and write normally: we have checked packs from the XPR, APX and XTS series. **(ours)**

**Spare voltage input.** The monitor can measure a second input, VAD, instead of the pack. Bit 3 of its first byte chooses: `1` for the pack, `0` for VAD, and it is kept without power. If VAD went to the point between the cells, it would show each cell's voltage. Two of our three PMNN4489A packs came to us already set to VAD, and read 8.29 V and 8.35 V there, about the full pack voltage. So on that model it is probably not the midpoint. We ran `impres.py vad` on one NNTN8128B: the pack read 8.06 V and VAD a steady 0.11 V, so it is not the midpoint there either. Other models are untested. **(ours)**

## Packs we have read

All 20 use the same two chips and the memory layout below. **(ours)**

| Model | Series | Chemistry | Rated in the chip | Packs | Health |
|---|---|---|---|---|---|
| PMNN4069A | XPR 6000 | Li-ion | 1,400 mAh | 3 | 70 to 91% |
| PMNN4489A | XPR 7000 | Li-ion | 2,850 mAh | 3 | 91 to 100% |
| PMNN4489B | XPR 7000 | Li-ion | 2,850 mAh | 2 | 100% |
| NNTN8128B | APX | Li-ion | 1,900 mAh | 5 | 38 to 77% |
| NTN9862D | XTS 3000, 3500, 5000 | Li-ion | 2,750 mAh | 1 | 59% |
| NNTN7335A | XTS 1500, 2500 | Li-ion | 2,700 mAh | 1 | 24% |
| NNTN4435B | XTS 3000, 3500, 5000 | Ni-MH | 1,800 mAh | 5 | 10 to 63% |

The series come from Motorola and dealer listings. The rest was read from the packs, with health as of the latest reading.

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

**Reset, then not recalibrated.** An NNTN8128B from 2021 showed 25% health and 65,320 reconditions. Both were our decoding mistake: the fields were zero. We first took it for a factory-fresh pack, which was wrong. Its first backup shows 736 mAh (39% of rated), 22 reconditions and an end-of-service mark, and "Prepare for recalibration" had cleared them. Later charger sessions did not calibrate it. The pack was already full, and its lifetime charge and discharge totals never moved, so no full discharge and recharge took place.

**Impossible discharge total.** An 83% healthy NNTN8128B claimed 24,242 Ah out against 50.7 Ah in, with the counter at `FFFF`. A charger had copied the bad value into the memory chip. It looks harmless. "Fix lifetime counters" replaced it with an estimate in both chips, and the write verified.

An NNTN7335A has the opposite fault: 40,731 Ah in against 192 Ah out, with the charge counter at `FFFF`. We have not corrected that one.

**Wiped header values.** A 99% healthy PMNN4489A failed its header checksum. Bytes `0x1B` to `0x1E` were `FF`, the checksum was `05`, and `0x20` was `FF`. Our other two PMNN4489A and both PMNN4489B packs have `07 44 0B B8`, `A6` and `4C` there. The roman885-85 project has dumps with the same `05`, one of them written by a charger that rebuilt a blank chip's header from the monitor's copy. That copy does not include these bytes, which would explain the loss. Recalculating the checksum alone gives `B8` and hides the damage, so the repair now puts all six bytes back. We ran it on this pack: the write verified and the header passes its check. We have not recorded a charger visit since.

**A clock 78 years old.** A 91% healthy PMNN4489A from 2016 had a clock at 28,600 days. Clearing its highest bit gives 3,745, about right for its age. The charger had stored its own dates from the wrong clock, so everything still agreed. Correcting only the clock would put the last charge far in the future, so we left it. The pack has since had another charge on an IMPRES charger, which added one to its count, so the wrong clock did not stop it from being accepted.

**A recalibrated pack.** An NNTN8128B at 59% was put through "Prepare for recalibration", then onto an IMPRES charger. The charger accepted it and stored a new capacity: 1,153 mAh, against 1,117 before. The first figure had been about right, and the reset gained nothing. It is a way to measure again, not a repair.

The charger then showed 65,321 reconditions. We had stored plain zeros, and a charger reads a plain zero in an encoded count as 65,320, then adds one. The reset did get a charger to calibrate this pack, so we left it as it is and added "Fix cycle counts" for afterwards. We have not seen what a factory-fresh pack stores there.

**A flat Ni-MH pack with a lost clock.** An NNTN4435B from 2010 read 4.64 V and 10% health. Its clock said 238 days, far behind its own last charger visit, so the monitor had lost power and started again. The stored charge level cannot be trusted on a pack like this. The console marks it Flat and blocks writes.

**A Ni-MH pack near 0 V.** An NNTN4435B from 2010 read 0 V at first and about 3 V later. The monitor's clock had restarted from zero, its current reading was stuck at full scale, and its temperature reading climbed from 27 to 127 °C, the highest it can show. We think the monitor was running on the reader's own weak supply, which makes those readings meaningless, but we did not measure the pack to check. The memory chip still read the same all 23 times.

**Truly dead.** An NNTN8128B with 0.5 V at B+ and a clock that stopped years ago. Useful only for testing writes.

## Lessons from the build (ours)

- Test the signal, not just the idle level. A 4.7 Ω pull-up looked fine at rest. A wrong resistor stopped our second reader too: measure each one before fitting it.
- A pack that does not appear is not always flat or dirty. `impres.py pulse` shows what the line does, and that is how we found the Ni-MH problem.
- An ESP32-C3 SuperMini that started in download mode, because BOOT was held as it was plugged in, runs nothing until it is restarted.
- With a 100 Ω resistor in the data wire, the board saw a clean low while the battery contact stayed high.
- Browsers open spare connections that send nothing. The stock ESP32 web server waits 5 seconds on each, so we close idle ones after a quarter second.
- `.local` lookups stalled for 5 to 10 seconds from Linux. Announcing the name every 30 seconds helped, but the IP address is still more dependable.

## Firmware and Wi-Fi setup (ours)

| Flash address | Contents | Full file | Update file |
|---|---|---|---|
| `0x0` | Bootloader | written | kept |
| `0x8000` | Partition table | written | kept |
| `0x9000` | Settings, including Wi-Fi | cleared | kept |
| `0xE000` | Boot selection | written | kept |
| `0x10000` | ImpresRehab | written | written |
| `0x290000` | Battery logs and backups | kept | kept |

- The bootloader sits at `0x1000` on the original ESP32 and the S2. The full files allow for that, so they always go to `0x0`.
- The data pin is GPIO6, except on the original ESP32, where GPIO6 runs the flash chip. That one uses GPIO4.
- The hotspot answers every name lookup with its own address, so phones find the setup page by themselves.
- Requests arriving through the hotspot reach only the setup page. The battery controls are not available there.
- New Wi-Fi details are saved only after they connect, so a mistake cannot lose working ones.
- The board has one radio, so the hotspot moves to the router's channel while connecting. Phones may drop off at that moment.

## Still unknown

- Whether every failed checksum makes a charger refuse a pack. We have one case.
- Whether "Prepare for recalibration" works on every model. We have one case. The monitor's clock and lifetime counters are not reset by it.
- How many cells a nickel pack has. We found no cell count in the data, so the console assumes six, which makes 6 V equal to 1.0 V per cell. Our NNTN4435B packs are labelled 7.2 V, which fits six cells.
- What header bytes `0x1B` to `0x1E` mean.
- The meaning of table entries 68 and 110, and parts of the status record.
- Whether other XTS and APX models use the same layout. The four we have read do.
- Why lifetime charge is often far above lifetime discharge. Ni-MH packs showed 1.4 to 6 times as much in as out, and one NTN9862D 1,588 Ah in against 72 Ah out. Do not use these totals to judge wear.

**Healthy dumps from more models would help most.** Each gives a known-good record for repairing its siblings. Dumps contain the battery's serial number, so consider that before sharing one.
