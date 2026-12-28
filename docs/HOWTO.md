# Build and use ImpresRehab

## 1. Parts

- An ESP32 board with at least 4 MB of flash. We use a Seeed Studio XIAO ESP32C3 with its antenna attached, and an ESP32-C3 SuperMini. [Other boards](#other-esp32-boards) should work but are untested
- One 4.7 kΩ and one 5.6 kΩ resistor
- Something to hold the battery, such as an old charger base for your radio series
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

### Other ESP32 boards

The wiring is the same, but the DATA wire and its 4.7 kΩ resistor go to the pin for your chip:

| Chip | Data pin | Tested |
|---|---|---|
| ESP32-C3 | GPIO6 (marked D4 on the XIAO) | Yes, on the XIAO and the SuperMini |
| ESP32 (original) | GPIO4 | No |
| ESP32-S2, S3, C6 | GPIO6 | No |

- Go by the **GPIO number**, not the D number, which differs between boards. The Tools tab shows the pin in use.
- Check that your board brings that pin out and doesn't use it for something else, such as a camera, screen or LED.
- Use the board's **3.3 V** pin for the resistors, never 5 V.

### Wiring rules

- **B+ must never touch the board.** It carries up to about 8.4 V, and the pins tolerate 3.3 V.
- **Find the contacts with a meter first.** The order (−), DATA, ENABLE, B+ is from one XPR-series base. Others may differ.
- **Check the resistor values.** We lost an hour to a 4.7 Ω resistor in place of 4.7 kΩ. It holds the line so firmly that no battery can answer. A wrong resistor caught us on a second board too, so measure each one before fitting it.
- Power the XIAO from USB only. Do not connect its 5V pin to the charger while USB is plugged in.

## 3. Put the firmware on the board

You don't need to compile anything. Download the **full** file for your chip from the [latest release](https://github.com/SteelMistGrey/impresrehab/releases/latest). It replaces whatever is on the board.

| Chip | File |
|---|---|
| ESP32-C3, including the XIAO ESP32C3 | `impresrehab-1.1.2-esp32c3-full.bin` |
| ESP32 (original), such as ESP32-WROOM-32 boards | `impresrehab-1.1.2-esp32-full.bin` |
| ESP32-S2 | `impresrehab-1.1.2-esp32s2-full.bin` |
| ESP32-S3 | `impresrehab-1.1.2-esp32s3-full.bin` |
| ESP32-C6 | `impresrehab-1.1.2-esp32c6-full.bin` |

Not sure which chip you have? It is printed on the metal cover, and `esptool chip-id` shows it. The wrong file will not start, but it does no harm: flash the right one.

Take any battery out and plug the board into your computer with a USB **data** cable. Then use one of these:

**In a browser** (Chrome or Edge on a computer)

1. Open Espressif's [esptool-js](https://espressif.github.io/esptool-js/) page.
2. Under *Program*, press **Connect** and pick the board. The XIAO often shows as "USB JTAG/serial debug unit".
3. Set the flash address to **`0x0`**, choose the downloaded file, and press **Program**.
4. When it finishes, unplug the board and plug it back in.

**With esptool**

```sh
pip install esptool
esptool write-flash 0x0 impresrehab-1.1.2-esp32c3-full.bin
```

Add `--port` and the port name if it isn't found, such as `--port COM5` or `--port /dev/ttyACM0`. Versions of esptool before 5 use `esptool.py` and `write_flash`.

**If the board isn't found,** hold its BOOT button (**B** on the XIAO) while plugging in the USB cable, then let go and try again. If the board seems dead after that, unplug it and plug it back in **without** holding BOOT.

You can check the download against `SHA256SUMS.txt` from the same release.

## 4. Connect it to your Wi-Fi

1. On a phone or computer, join the hotspot **`ImpresRehab-Setup`**. It has no password, and appears within about 15 seconds of power-up.
2. A setup page should open by itself. If it doesn't, go to **http://192.168.4.1**. Stay connected if your phone warns that there is no internet.
3. Pick your network, type its password, and press **Connect**.
4. When it says *Connected*, rejoin your normal Wi-Fi and open **http://impres-console.local**, or the address shown on the page.

![Wi-Fi setup page](screenshots/wifi-setup.png)

- **2.4 GHz only.** The board cannot see 5 GHz networks, or join ones that need a user name.
- **The page may close while connecting,** because the hotspot changes channel to match your router. If the hotspot is gone a minute later, it worked.
- **A wrong password is not saved.** The hotspot stays open so you can try again.
- **To change the name,** open **Tools**, then **Name on your network**. This is useful if you have more than one reader. The board keeps the name through updates, but writing the full file again clears it. If you forget it, connect USB and send `net` at 115,200 baud: the reply shows the name. `host NAME` sets a new one.
- **To change Wi-Fi later,** hold the BOOT button (**B** on the XIAO) for 3 seconds while the board is running. The hotspot also opens by itself if the saved network can't be found for 90 seconds after power-up.
- **Set it up somewhere you trust.** The hotspot is open, so while you use the setup page someone nearby could pick up the Wi-Fi password you type, or change the settings themselves. It closes once the board is connected. Your Wi-Fi password is stored on the board unencrypted.

## 5. Update later

Download the **update** file for your chip and write it to **`0x10000`** instead. This keeps your Wi-Fi settings, battery logs and backups:

```sh
esptool write-flash 0x10000 impresrehab-1.1.2-esp32c3-update.bin
```

Writing the full file again keeps the logs and backups but clears the Wi-Fi settings and the name. **Don't choose "erase flash"** in any tool unless you want to lose every stored backup.

## 6. Using the page

**Battery bay.** Insert a battery and wait a few seconds. It is read, logged and backed up automatically. The chemistry (Li-ion, Ni-MH or Ni-Cd) is shown under the model name. **Chemistry unknown** means that record could not be read.

![A serviceable battery](screenshots/bay-serviceable.png)

| Verdict | Meaning | What to do |
|---|---|---|
| Serviceable | No faults in the stored data | Use it |
| Needs repair | A record is damaged | Best candidate: see below |
| Needs calibration | Capacity was never measured | Full cycle on an IMPRES charger |
| Marked end of service | Marked by a charger, capacity still 60% or more | Usually still usable |
| Worn out | Under 60% of rated capacity | Real wear. No repair will help |
| Over-discharged | Li-ion under 6 V | Cells may be damaged |
| Do not charge | Li-ion under 4 V | Retire it, or fit new cells |
| Flat | NiMH or NiCd under 6 V | Charge it on an IMPRES charger that supports nickel packs, then read it again |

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
| Fix cycle counts | After a recalibration, corrects counts that a charger started from 65,320 instead of zero |
| Fix lifetime counters | Replaces an impossible total with an estimate. Writes to both chips |

**Below 6 V at the chip, all resets and repairs are blocked,** on the page and in the firmware. The same applies if the voltage cannot be read. You can still save backups, and restore one stored on the console.

![Resets blocked on an over-discharged pack](screenshots/do-not-charge.png)

Every write shows the exact bytes first:

![Confirming a one-byte repair](screenshots/repair-confirm.png)

**All batteries** lists every pack seen, with a CSV download.

![All batteries](screenshots/all-batteries.png)

**Tools** checks the wiring, shows the board's status, and changes its name on your network.

![Tools](screenshots/tools.png)

It also works on a phone:

<img src="screenshots/phone.png" alt="Phone layout" width="300">

## 7. Working through a pile of dead packs

1. **Look.** Recycle anything swollen, leaking or damaged.
2. **Measure B+ to (−)** and add it as a note.

   | B+ | Li-ion (two cells) | NiMH or NiCd (six cells) |
   |---|---|---|
   | 6 V or more | Cells are alive. Worth reading | Fine |
   | 4 to 6 V | Over-discharged. Be careful | Flat. Charge it |
   | Under 4 V | Most likely ruined. Do not charge | Very flat. Charge it, and expect a bad cell if it stays under 6 V |
   | Near 0 V | Flat, or the protection circuit has shut off | Fully flat, or a broken connection |

   The label or part number tells you the type. If you aren't sure, use the Li-ion column. The console does the same when it cannot read the chemistry. **The nickel advice assumes six cells.** That fits the four Ni-MH packs we have read, which are labelled 7.2 V. We have not yet charged one by this advice.

3. **Read it** on the page. A chip in a dead pack may be running from the reader's own 3.3 V, so trust the meter.
4. **"Needs repair" with 6 V or more is the best case.** Download the backup, then use Repair checksums. If the box shows a change to the value itself, it found the flipped bit. If it changes only the checksum, compare the record with a healthy pack of the same model first.
5. **Change one thing at a time,** then try a genuine IMPRES charger. An end-of-service mark did not stop our pack from being accepted.
6. **Let the charger recondition it.** This measures the real capacity and can take many hours. Stay nearby. The light should be **steady orange or yellow** while it runs. If it is red instead, take the battery out and put it back within 5 seconds, during the first 2½ minutes. Don't do that once it is orange, because it cancels the reconditioning. Wait for steady green.
7. **Read it again** and compare.

## 8. When nothing happens

| Tools check says | Try |
|---|---|
| Healthy, but no battery is answering | Reseat it, clean the contacts, try a known-good IMPRES pack. If only Ni-MH packs are missed, the firmware is too old: release 1.1.2 and earlier may not see them |
| Pull-up is missing | The 4.7 kΩ from 3V3 to D4 |
| Stuck low | A short to ground |
| Cannot be pulled low | Unplug USB at once. Look for a short to 3V3 or B+, or a resistor that is far too small |

If `impres-console.local`, or the name you gave the board, is slow or not found, use the IP address. `python3 impres.py pulse` shows how the data line reacts.

## 9. Command line tools

The same firmware answers over USB. These need Python 3, `pip install pyserial` and a copy of this project:

```sh
python3 impres.py read                     # save a dump and decode it
python3 impres.py diagnose dumps/FILE.txt  # list faults
python3 impres.py wifi                     # set the Wi-Fi without the hotspot
python3 impres.py vad                      # what is the monitor's spare input wired to?
python3 watch.py                           # log batteries one after another
python3 impres_write.py restore FILE.txt   # write a backup to the same battery
```

`vad` needs firmware built from this version of the project. It changes one setting in the monitor chip for a few seconds, then puts it back. The chip keeps that setting without power, so **leave the battery in place until it finishes.** If it is interrupted, run `python3 impres.py vad-restore` with the dump file it saved first. It refuses packs under 6 V.

Downloads from the page use the same format as `dumps/`. Both `dumps/` and `backups/` are ignored by git, because they contain battery serial numbers.

## 10. Build it yourself

You need [arduino-cli](https://arduino.github.io/arduino-cli/) and Python 3. Built and tested with ESP32 core 3.3.8 and OneWire 2.3.8.

```sh
git clone https://github.com/SteelMistGrey/impresrehab.git
cd impresrehab
arduino-cli core install esp32:esp32 --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli lib install OneWire
arduino-cli compile -u -p /dev/ttyACM0 -b esp32:esp32:XIAO_ESP32C3 firmware/impres_bridge
```

`./make_release.sh` builds the ready-to-flash files for every chip into `dist/`. Add a chip name, such as `esp32c3`, to build just that one.

## 11. Changing the page

```sh
python3 web/build.py         # rebuild firmware/impres_bridge/page.h, then flash again
python3 web/mock.py          # preview at http://127.0.0.1:8765/?bay=4 with sample batteries
python3 test_impres.py
python3 web/make_cases.py /tmp/cases.json && node web/test_core.js /tmp/cases.json
```
