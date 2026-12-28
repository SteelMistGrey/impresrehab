# Backlog

Ideas that are **not built yet**. Nothing here has been tested.

## Charge and storage control

**Goal:** let the ESP32 bring a pack to a chosen charge level and hold it there, for long-term storage or standby.

- Charge to a chosen level, then stop
- Hold that level by topping up when it drifts down
- Discharge a full pack to its storage level through a resistor, with a fan
- Show progress on the page, and log every run

### Target levels

| Use | Li-ion target | Rough resting voltage, two cells |
|---|---|---|
| Long-term storage | 40 to 60% | 7.4 to 7.7 V |
| Ready to use, longer life than 100% | 80% | about 8.0 V |

The target should be adjustable. Nickel packs need their own rules: they lose charge faster and need a cycle now and then.

"Hold" should mean stop, let it drift, and top up below a lower limit, such as 45% back to 50%. Lithium packs should not be kept on a constant trickle.

### Design notes

**A MOSFET is a switch, not a regulator.** Pulsing one from a power supply still sends full current and voltage into the pack on every pulse. Current and voltage limits must come from a circuit made for it. Options:

| Option | How it works | For | Against |
|---|---|---|---|
| A. Switch an existing charger | MOSFET in the charger's B+ line. The charger regulates, the ESP32 cuts it off at the target | Simple | The charger may see a fault or start again. It also uses the data line, so the two must take turns |
| B. Own charger chip | A charger chip for two lithium cells, set by the ESP32 over I2C | Real control of current and voltage | More hardware. Lithium only |

**Discharge** is the simplest part: a MOSFET and a power resistor from B+ to (−).

- Example: 10 Ω draws about 0.8 A and makes about 7 W of heat at 8.4 V. Use a resistor rated for 25 W or more on a heatsink, with the fan.
- A 2,300 mAh pack would take roughly 1.5 hours to go from 100% to 50%.
- Use a MOSFET that turns on fully at 3.3 V or less, with a resistor holding its gate off while the board starts.

**Measuring charge:** the battery's monitor chip counts charge in and out, so the page already has a level. It drifts and depends on the last measured capacity, so check it against resting voltage.

### Safety needed before any of this is used

- Limits that work **without** the ESP32: over-voltage and under-voltage cutoff, a fuse at the battery, and a thermal cutoff on the resistor
- Everything switches off if the ESP32 restarts, hangs, or stops reading the battery
- A time limit on every charge and discharge
- No charging of lithium packs under 6 V, outside 0 to 45 °C, with damaged records, or with unknown chemistry
- Discharge stops well above 6 V
- **A password on the web page.** It has none today, which is not acceptable once it can control charging
- B+ still never touches an ESP32 pin. Voltage sensing goes through a divider or a separate chip

### Suggested order

1. **Advice only:** set a target, and have the page say whether to charge or discharge. No new hardware
2. **Discharge to storage level**, with the resistor and fan
3. **Charge cutoff** using an existing charger (option A)
4. **Full charge control** with a charger chip (option B)

A genuine IMPRES charger is still needed to measure capacity.

### Open questions

- Does an IMPRES charger tolerate being cut off partway, or does it record an error in the battery?
- Can the ESP32 and the charger share the data line, or does it need a switch too?
- How far off is the charge level after several partial cycles?

## Slow equalizing charge for nickel packs

**Goal:** even out the cells in a NiMH or NiCd pack that has lost capacity through imbalance.

- Charge at about a tenth of the rated capacity per hour, for 14 to 16 hours. Full cells turn the extra charge into a little heat while the weaker ones catch up
- **Nickel only.** Refuse if the chemistry reads as Li-ion or cannot be read
- Needs a real current limit, so it depends on the charge control above. Option B's lithium charger chip will not do this job
- Stop on time, on temperature, or if the battery stops answering. The time and heat limits must also work without the ESP32
- Do it occasionally, not on every charge
- Some NiMH cells tolerate long slow charging poorly, so check the cell maker's limits first
- Compare the measured capacity before and after to see whether it helped

We have read five real nickel packs, all NNTN4435B (Ni-MH), at 10 to 63% health, but not charged one.

### Not planned: balancing Li-ion packs

The same current passes through both cells, and the contacts give no access to the point between them, so they cannot be balanced from outside. The cases are sonically welded, so adding a balance wire is not practical. Raising the voltage to force it could overcharge a cell and cause a fire.
