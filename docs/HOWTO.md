# Build and use ImpresRehab

## 1. Parts

- Seeed Studio XIAO ESP32C3, with its antenna attached
- One 4.7 kΩ and one 5.6 kΩ resistor
- Something to hold the battery, such as an old XPR-series charger base
- USB data cable, thin wire, and a multimeter

A charger base is used only as a holder. **Disconnect its circuit board from the Data and Enable contacts, and keep its power off.**

## 2. Wiring

![Wiring diagram](wiring.png)

| XIAO | Through | Battery contact |
|---|---|---|
| GND | wire | (−) |
| D4 | wire | DATA |
| 3V3 | 4.7 kΩ | DATA |
| 3V3 | 5.6 kΩ | ENABLE |
| none | | B+ |

- **B+ must never touch the XIAO.** It carries up to about 8.4 V, and the XIAO's pins tolerate 3.3 V.
- **Find the contacts with a meter first.** The order (−), DATA, ENABLE, B+ is from one XPR-series base. Others may differ.
- **Check the resistor values.** We lost an hour to a 4.7 Ω resistor in place of 4.7 kΩ. It holds the line so firmly that no battery can answer.
- Power the XIAO from USB only. Do not connect its 5V pin to the charger while USB is plugged in.

## 3. Install

You need [arduino-cli](https://arduino.github.io/arduino-cli/) and Python 3 with `pyserial`. Commands are for Linux; the port name differs on other systems.

```sh
git clone https://github.com/SteelMistGrey/impresrehab.git
cd impresrehab
pip install pyserial
arduino-cli core install esp32:esp32 --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli lib install OneWire
arduino-cli compile -u -p /dev/ttyACM0 -b esp32:esp32:XIAO_ESP32C3 firmware/impres_bridge
```

This replaces whatever is on the board. Built and tested with ESP32 core 3.3.8 and OneWire 2.3.8.

Now set the Wi-Fi. The password goes to the board over USB and is stored there unencrypted. It is not saved in this folder.

```sh
python3 impres.py wifi
```

Open **http://impres-console.local**, or the IP address the command prints. The board uses 2.4 GHz only.

## 4. Using the page

**Battery bay.** Insert a battery and wait a few seconds. It is read, logged and backed up automatically.

![A serviceable battery](screenshots/bay-serviceable.png)

| Verdict | Meaning | What to do |
|---|---|---|
| Serviceable | No faults in the stored data | Use it |
| Needs repair | A record is damaged | Best candidate: see below |
| Needs calibration | Capacity was never measured | Full cycle on an IMPRES charger |
| Marked end of service | Marked by a charger, capacity still 60% or more | Usually still usable |
| Worn out | Under 60% of rated capacity | Real wear. No repair will help |
| Over-discharged | Under 6 V | Cells may be damaged |
| Do not charge | Under 4 V | Retire it, or fit new cells |

**Actions.** Buttons are greyed out, with the reason, when they do not apply.

| Action | What it changes |
|---|---|
| Read battery | Nothing |
| Save backup | Nothing on the battery |
| Restore from file | Writes back a backup from the same battery |
| Clear end-of-service mark | The mark and its details. A charger can set it again |
| Clear error counters | Clock, charge and discharge error counts |
| Repair checksums | Fixes a single flipped bit, or header values wiped at `0x1B` to `0x1E`, when the right values are known for that model. Otherwise it only makes the record valid, and **the value inside may still be wrong** |
| Prepare for recalibration | For packs with new cells. Clears learned capacity and history. Experimental |
| Fix lifetime counters | Replaces an impossible total with an estimate. Writes to both chips |

**Below 6 V at the chip, all resets and repairs are blocked,** on the page and in the firmware. The same applies if the voltage cannot be read. You can still save backups, and restore one stored on the console.

![Resets blocked on an over-discharged pack](screenshots/do-not-charge.png)

Every write shows the exact bytes first:

![Confirming a one-byte repair](screenshots/repair-confirm.png)

**All batteries** lists every pack seen, with a CSV download.

![All batteries](screenshots/all-batteries.png)

**Tools** checks the wiring and shows the board's status.

![Tools](screenshots/tools.png)

It also works on a phone:

<img src="screenshots/phone.png" alt="Phone layout" width="300">

## 5. Working through a pile of dead packs

1. **Look.** Recycle anything swollen, leaking or damaged.
2. **Measure B+ to (−)** and add it as a note.

   | B+ | Meaning, for two lithium cells in series |
   |---|---|
   | 6 V or more | Cells are alive. Worth reading |
   | 4 to 6 V | Over-discharged. Be careful |
   | Under 4 V | Most likely ruined. Do not charge |
   | Near 0 V | Flat, or the protection circuit has shut off |

3. **Read it** on the page. A chip in a dead pack may be running from the reader's own 3.3 V, so trust the meter.
4. **"Needs repair" with 6 V or more is the best case.** Download the backup, then use Repair checksums. If the box shows a change to the value itself, it found the flipped bit. If it changes only the checksum, compare the record with a healthy pack of the same model first.
5. **Change one thing at a time,** then try a genuine IMPRES charger. An end-of-service mark did not stop our pack from being accepted.
6. **Let the charger recondition it.** This measures the real capacity and can take many hours. Stay nearby.
7. **Read it again** and compare.

## 6. When nothing happens

| Tools check says | Try |
|---|---|
| Healthy, but no battery is answering | Reseat it, clean the contacts, try a known-good IMPRES pack |
| Pull-up is missing | The 4.7 kΩ from 3V3 to D4 |
| Stuck low | A short to ground |
| Cannot be pulled low | Unplug USB at once. Look for a short to 3V3 or B+, or a resistor that is far too small |

If `impres-console.local` is slow or not found, use the IP address. `python3 impres.py pulse` shows how the data line reacts.

## 7. Command line tools

The same firmware answers over USB:

```sh
python3 impres.py read                     # save a dump and decode it
python3 impres.py diagnose dumps/FILE.txt  # list faults
python3 watch.py                           # log batteries one after another
python3 impres_write.py restore FILE.txt   # write a backup to the same battery
```

Downloads from the page use the same format as `dumps/`. Both `dumps/` and `backups/` are ignored by git, because they contain battery serial numbers.

## 8. Changing the page

```sh
python3 web/build.py         # rebuild firmware/impres_bridge/page.h, then flash again
python3 web/mock.py          # preview at http://127.0.0.1:8765/?bay=4 with sample batteries
python3 test_impres.py
python3 web/make_cases.py /tmp/cases.json && node web/test_core.js /tmp/cases.json
```
