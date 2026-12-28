# ImpresRehab

Read, diagnose and repair the data inside Motorola IMPRES two-way radio batteries, using a small ESP32 board and a web page it serves itself.

Some "dead" IMPRES packs have good cells but a damaged record in their memory chip, and the charger refuses them. ImpresRehab finds that damage, backs the battery up, and repairs it. In our first case, one flipped bit was the only fault found: the charger did not recognize the pack before the repair, and started reconditioning it afterwards.

![Battery bay showing a pack that needs repair](docs/screenshots/needs-repair.png)

*Screenshots use published sample data, some with simulated damage.*

## Quick install

1. Download the **full** file for your chip from the [latest release](https://github.com/SteelMistGrey/impresrehab/releases/latest). There is one each for ESP32, ESP32-S2, S3, C3 and C6. Only the C3 has been tested on hardware, on a Seeed Studio XIAO and a SuperMini board.

   > **Ni-MH packs need newer firmware than 1.1.2.** Release 1.1.2 may not see them at all. Until the next release, [build it yourself](docs/HOWTO.md#10-build-it-yourself). That also adds the chemistry label and a changeable network name.
2. Write it to the board at address `0x0`, from your [browser](https://espressif.github.io/esptool-js/) or with esptool:
   ```sh
   esptool write-flash 0x0 impresrehab-1.1.2-esp32c3-full.bin
   ```
3. Join the hotspot **`ImpresRehab-Setup`** (no password) and pick your Wi-Fi on the page that opens.
4. Open **http://impres-console.local**.

The [how-to](docs/HOWTO.md) covers each step, plus the wiring.

## What it does

- Reads, logs and backs up each battery when you insert it
- Shows chemistry, health, capacity, voltage, cycles, age, faults and a plain verdict
- Repairs damaged records, clears end-of-service marks and error counters, and restores backups
- Keeps a history and notes for every battery, with a CSV export
- Backs up before every write, verifies it, and puts the original back if anything is wrong

## Start here

1. **[Build and use it](docs/HOWTO.md)**: parts, wiring, flashing, Wi-Fi setup, and how to work through a pile of packs
2. **[Project notes](docs/NOTES.md)**: how the batteries store data, what we learned, and what is still unknown
3. **[Backlog](docs/BACKLOG.md)**: ideas not built yet
4. **[Credits and licences](CREDITS.md)**

## Safety

**This changes data, not cells.** It cannot fix worn or over-discharged cells, and it does not charge anything.

- Do not charge a lithium pack that is swollen, leaking, damaged or deeply discharged. It can catch fire.
- Resets and repairs are blocked when the chip reads under 6 V. Only restoring a backup is allowed there. This is a safeguard, not proof that a pack above 6 V is safe.
- Measure B+ with a multimeter. The voltage on the page is measured at the chip and can be wrong on a dead pack.
- Stay with a repaired pack during its first charge, on a surface that will not burn.
- Do not rely on a repaired pack for emergency or safety work until a genuine IMPRES charger has measured it. Modified packs should not be used where an intrinsically safe battery is required.
- The page has no login. Anyone on your network can use it, so keep it on a network you trust.

## Status

| Feature | Tested on |
|---|---|
| ESP32-C3 firmware | Seeed Studio XIAO ESP32C3 and an ESP32-C3 SuperMini |
| ESP32, S2, S3 and C6 firmware | Builds, **not yet run on a board** |
| Reading, logging and backups | 19 real batteries, seven models from the XPR, APX and XTS series: [the list](docs/NOTES.md#packs-we-have-read) |
| Decoding | Four published dumps with matching radio reports, plus a check of the Python and browser versions against each other |
| NiMH and NiCd packs | Read four real NNTN4435B (Ni-MH), and cleared the error counters on one. NiCd: simulated data only |
| Repair checksums, including one flipped bit | One real NNTN8128B, then accepted by its charger |
| Repair wiped header values (PMNN4489A only) | One real PMNN4489A: written and verified. Not yet tried in a charger |
| Clear end-of-service mark | Three real NNTN8128B, one over USB and two from the page |
| Clear error counters | Eight real batteries, six models, Li-ion and Ni-MH |
| Restore from the page | One real NNTN8128B, from a backup stored on the console |
| Fix lifetime counters | One real NNTN8128B: written to both chips and verified |
| Prepare for recalibration | Two real NNTN8128B: an IMPRES charger measured one again, but not the other. **Experimental** |
| Spare voltage input test (`impres.py vad`) | One real NNTN8128B: setting restored, nothing else changed |
| Fix cycle counts | Saved data only, not yet on a battery |

## Licence

[MIT](LICENSE). Made by [SteelMistGrey](https://github.com/SteelMistGrey), with code written by Claude (Anthropic). Not affiliated with or endorsed by Motorola Solutions. MOTOROLA, IMPRES and MOTOTRBO are trademarks of their owners.
