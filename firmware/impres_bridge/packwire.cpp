// The timed parts of PackWire. They run from RAM, which needs a file of its own on the original ESP32.
#include "packwire.h"

uint8_t IRAM_ATTR PackWire::reset() {
  gpio_set_drive_capability((gpio_num_t)pin, GPIO_DRIVE_CAP_1);
  release();
  if (!waitHigh(300)) return 0;  // held low: a short, or still busy
  low();
  wait(500);
  noInterrupts();
  high();
  wait(8);
  release();
  wait(62);
  bool answered = !level();
  interrupts();
  uint32_t start = now();
  waitHigh(300);
  boost(8);  // a clean end to the presence pulse, so the chips don't take it for another reset
  while (now() - start < 410 * MHZ) {}
  if (!level() && waitHigh(300)) boost(8);
  return answered;
}

bool IRAM_ATTR PackWire::waitHigh(uint32_t us) {
  uint32_t t = now();
  while (!level()) if (now() - t > us * MHZ) return false;
  return true;
}

void IRAM_ATTR PackWire::writeBit(uint8_t v) {
  noInterrupts();
  low();
  wait(v ? 6 : 62);
  high();
  wait(8);
  release();
  interrupts();
  wait(v ? 58 : 4);
}

uint8_t IRAM_ATTR PackWire::readBit() {
  noInterrupts();
  low();
  wait(3);
  high();
  wait(2);
  release();
  wait(5);
  uint8_t v = level();
  interrupts();
  wait(50);
  boost(6);
  wait(4);
  return v;
}
