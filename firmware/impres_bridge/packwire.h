// 1-Wire for battery packs, with a short high pulse each time the line is let go.
//
// Some packs load the data line so much that a 4.7k pull-up raises it slowly. On an NNTN4435B (Ni-MH)
// it hovered near the switching level for about 15 us, and the chips then repeated their presence
// pulse without end. Driving the line high for a few microseconds fixes that. The pin is set to its
// second-weakest drive (about 10 mA), because a chip may pull low while it is on.
// Same calls as the OneWire library, which is still used for crc8.
#pragma once
#include <Arduino.h>
#include <driver/gpio.h>
#include <esp_cpu.h>
#include <hal/gpio_ll.h>

class PackWire {
 public:
  explicit PackWire(uint8_t p) : pin(p) {}

  // Returns 1 if a chip answered.
  uint8_t reset();

  // power: keep the line high afterwards, to feed a chip that is programming itself. End with depower().
  void write(uint8_t v, uint8_t power = 0) {
    for (uint8_t i = 0; i < 8; i++) writeBit(v >> i & 1);
    if (power) high();
  }
  void depower() { release(); }

  uint8_t read() {
    uint8_t v = 0;
    for (uint8_t i = 0; i < 8; i++) v |= readBit() << i;
    return v;
  }
  void write_bytes(const uint8_t *p, uint16_t n) { while (n--) write(*p++); }
  void read_bytes(uint8_t *p, uint16_t n) { while (n--) *p++ = read(); }
  void select(const uint8_t *rom) { write(0x55); write_bytes(rom, 8); }

  void reset_search() { memset(found, 0, 8); lastFork = 0; done = false; }

  // Finds the next chip. The caller checks the CRC.
  bool search(uint8_t *rom) {
    if (done || !reset()) { reset_search(); return false; }
    write(0xF0);
    uint8_t fork = 0;
    for (uint8_t i = 1; i <= 64; i++) {
      uint8_t &b = found[(i - 1) / 8], mask = 1 << ((i - 1) & 7);
      uint8_t one = readBit(), zero = readBit(), dir = one;
      if (one && zero) { reset_search(); return false; }  // nobody left answering
      if (one == zero) {
        dir = i < lastFork ? (b & mask) != 0 : i == lastFork;
        if (!dir) fork = i;
      }
      if (dir) b |= mask; else b &= ~mask;
      writeBit(dir);
    }
    lastFork = fork;
    done = !fork;
    if (!found[0]) { reset_search(); return false; }
    memcpy(rom, found, 8);
    return true;
  }

 private:
  static constexpr uint32_t MHZ = F_CPU / 1000000;
  uint8_t pin, found[8] = {0}, lastFork = 0;
  bool done = false;

  static inline __attribute__((always_inline)) uint32_t now() { return esp_cpu_get_cycle_count(); }
  static inline __attribute__((always_inline)) void wait(uint32_t us) { uint32_t t = now(); while (now() - t < us * MHZ) {} }
  inline __attribute__((always_inline)) gpio_dev_t *hw() { return GPIO_LL_GET_HW(0); }
  inline __attribute__((always_inline)) void low() { gpio_ll_set_level(hw(), (gpio_num_t)pin, 0); gpio_ll_output_enable(hw(), (gpio_num_t)pin); }
  inline __attribute__((always_inline)) void high() { gpio_ll_set_level(hw(), (gpio_num_t)pin, 1); gpio_ll_output_enable(hw(), (gpio_num_t)pin); }
  inline __attribute__((always_inline)) void release() { gpio_ll_output_disable(hw(), (gpio_num_t)pin); }
  inline __attribute__((always_inline)) bool level() { return gpio_ll_get_level(hw(), (gpio_num_t)pin); }
  inline __attribute__((always_inline)) void boost(uint32_t us) { if (level()) { high(); wait(us); release(); } }
  bool waitHigh(uint32_t us);

  void writeBit(uint8_t v);
  uint8_t readBit();
};
