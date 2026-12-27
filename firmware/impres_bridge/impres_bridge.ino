// USB bridge for Motorola IMPRES batteries (DS2433 EEPROM + DS2438 monitor).
// Only these modify a battery: "write" (memory chip), the web console's confirmed actions, and
// "vad" / "vadset" (the monitor's input choice, which "vad" puts back).
//   write <16 hex ROM> <hex address> <hex data, within one 32-byte page>
// Commands at 115200 baud, newline terminated: scan | dump | vad | vadset | pulse | pins | net | netscan | wifi | setup
#include <OneWire.h>
#include "packwire.h"

// Battery data contact, 4.7k pull-up to 3V3
#if CONFIG_IDF_TARGET_ESP32
#define DS_PIN 4           // GPIO6 runs the flash chip on the original ESP32
#else
#define DS_PIN 6           // marked D4 on the XIAO ESP32C3
#endif
#define FAM_EEPROM 0x23    // Motorola parts report 0xA3 / 0xA6 (top bit set)
#define FAM_MONITOR 0x26
#define TRIES 3

PackWire ds(DS_PIN);

void hex(const uint8_t *p, size_t n) {
  for (size_t i = 0; i < n; i++) Serial.printf("%02X", p[i]);
}

// Finds chips, prints ROMs. Bit 0 = EEPROM found, bit 1 = monitor found.
int scan(uint8_t *eeprom, uint8_t *monitor) {
  int found = 0;
  pinMode(DS_PIN, INPUT);
  delay(5);
  if (!digitalRead(DS_PIN)) {
    Serial.println("ERR line stuck low: check wiring, pull-up and contact choice");
    return 0;
  }
  if (!ds.reset()) {
    Serial.println("ERR no presence pulse: line is high but no chip answered");
    return 0;
  }
  uint8_t a[8];
  ds.reset_search();
  while (ds.search(a)) {
    bool ok = OneWire::crc8(a, 7) == a[7];
    Serial.print(ok ? "ROM " : "BADROM ");
    hex(a, 8);
    Serial.println();
    if (!ok) continue;
    if ((a[0] & 0x7F) == FAM_EEPROM) { memcpy(eeprom, a, 8); found |= 1; }
    if ((a[0] & 0x7F) == FAM_MONITOR) { memcpy(monitor, a, 8); found |= 2; }
  }
  if (!found) Serial.println("ERR no known battery chip identified");
  return found;
}

bool command(const uint8_t *rom, uint8_t cmd) {
  if (!ds.reset()) return false;
  ds.select(rom);
  ds.write(cmd);
  return true;
}

bool readMonitor(const uint8_t *rom, uint8_t *out) {
  if (!command(rom, 0x44)) return false;  // convert temperature
  delay(15);
  if (!command(rom, 0xB4)) return false;  // convert voltage
  delay(15);
  for (uint8_t page = 0; page < 8; page++) {
    bool ok = false;
    for (int t = 0; t < TRIES && !ok; t++) {
      if (!command(rom, 0xB8)) continue;  // recall page to scratchpad
      ds.write(page);
      if (!command(rom, 0xBE)) continue;  // read scratchpad
      ds.write(page);
      uint8_t b[9];
      ds.read_bytes(b, 9);
      ok = OneWire::crc8(b, 8) == b[8];
      if (ok) memcpy(out + page * 8, b, 8);
    }
    if (!ok) { Serial.printf("ERR monitor page %u failed CRC\n", page); return false; }
  }
  return true;
}

bool readEepromOnce(const uint8_t *rom, uint8_t *out) {
  if (!command(rom, 0xF0)) return false;  // read memory from address 0
  ds.write(0);
  ds.write(0);
  ds.read_bytes(out, 512);
  return true;
}

// This read has no CRC, so require two identical consecutive reads.
bool readEeprom(const uint8_t *rom, uint8_t *out) {
  static uint8_t check[512];
  for (int t = 0; t < TRIES; t++)
    if (readEepromOnce(rom, out) && readEepromOnce(rom, check) && !memcmp(out, check, 512))
      return true;
  Serial.println("ERR EEPROM reads did not agree");
  return false;
}

void dump() {
  static uint8_t mem[512];
  uint8_t eeprom[8], monitor[8], pages[64];
  int found = scan(eeprom, monitor);
  if ((found & 1) && readEeprom(eeprom, mem)) {
    Serial.print("EEPROM "); hex(eeprom, 8); Serial.print(' '); hex(mem, 512); Serial.println();
  }
  if ((found & 2) && readMonitor(monitor, pages)) {
    Serial.print("MONITOR "); hex(monitor, 8); Serial.print(' '); hex(pages, 64); Serial.println();
  }
}

volatile uint32_t edges;
void IRAM_ATTR onEdge() { edges = edges + 1; }

// Sends reset pulses and reports what the line does. A chip shows as a 60-240 us low after release.
void pulse() {
  edges = 0;
  attachInterrupt(digitalPinToInterrupt(DS_PIN), onEdge, FALLING);
  int presence = ds.reset();
  delay(2);
  detachInterrupt(digitalPinToInterrupt(DS_PIN));
  Serial.printf("library reset: falling edges=%lu presence=%d\n", (unsigned long)edges, presence);

  static uint8_t level[600];
  digitalWrite(DS_PIN, HIGH);
  pinMode(DS_PIN, OUTPUT_OPEN_DRAIN);
  digitalWrite(DS_PIN, LOW);
  delayMicroseconds(500);
  int driven = digitalRead(DS_PIN);
  noInterrupts();
  digitalWrite(DS_PIN, HIGH);  // open drain: releases the line
  uint32_t t0 = micros();
  for (int i = 0; i < 600; i++) {
    level[i] = digitalRead(DS_PIN);
    while (micros() - t0 < (uint32_t)i + 1) {}
  }
  interrupts();
  pinMode(DS_PIN, INPUT);
  Serial.printf("manual reset: level while driven low=%d, after release:", driven);
  for (int i = 0, start = 0; i < 600; i++)
    if (i == 599 || level[i + 1] != level[i]) {
      Serial.printf(" %s %d-%dus", level[i] ? "high" : "LOW", start, i + 1);
      start = i + 1;
    }
  Serial.println();
}

// Wiring check. Inputs only, using the weak (~45k) internal resistors:
// up=0 means something holds the pin low; down=1 means an external pull-up is present.
void pins() {
  // Leaves out the pins used by the flash chip, extra memory, USB and the serial port
#if CONFIG_IDF_TARGET_ESP32
  const uint8_t p[] = {4, 13, 14, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33};
#elif CONFIG_IDF_TARGET_ESP32C3
  const uint8_t p[] = {2, 3, 4, 5, 6, 7, 8, 9, 10};
#elif CONFIG_IDF_TARGET_ESP32C6
  const uint8_t p[] = {0, 1, 2, 3, 4, 5, 6, 7, 18, 19, 20, 21, 22, 23};
#else  // S2, S3
  const uint8_t p[] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14};
#endif
  for (uint8_t i = 0; i < sizeof(p); i++) {
    pinMode(p[i], INPUT_PULLUP);   delay(5); int up = digitalRead(p[i]);
    pinMode(p[i], INPUT_PULLDOWN); delay(5); int down = digitalRead(p[i]);
    pinMode(p[i], INPUT);
    Serial.printf("GPIO%u%s up=%d down=%d %s\n", p[i], p[i] == DS_PIN ? " (data)" : "", up, down,
                  up && down ? "PULLED HIGH" : !up && !down ? "HELD LOW" : "floating");
  }
}

int unhex(const String &h, uint8_t *out, int max) {
  int n = h.length() / 2;
  if (h.length() % 2 || n > max) return -1;
  for (int i = 0; i < n; i++) {
    if (!isxdigit(h[2 * i]) || !isxdigit(h[2 * i + 1])) return -1;
    out[i] = strtoul(h.substring(2 * i, 2 * i + 2).c_str(), nullptr, 16);
  }
  return n;
}

// Finds the exact ROM on the bus, so a swapped battery can never be written by mistake.
bool present(const uint8_t *rom) {
  uint8_t a[8];
  ds.reset_search();
  while (ds.search(a))
    if (!memcmp(a, rom, 8)) { ds.reset_search(); return true; }
  return false;
}

// Commits up to one page. Returns nullptr on success, else the reason.
const char *commitEeprom(const uint8_t *rom, unsigned addr, const uint8_t *data, int n) {
  if (n < 1 || addr + n > 512 || (addr & 31) + n > 32) return "bad range";
  if ((rom[0] & 0x7F) != FAM_EEPROM || OneWire::crc8(rom, 7) != rom[7]) return "not an EEPROM ROM";
  if (!present(rom)) return "that battery is not connected";

  if (!command(rom, 0x0F)) return "lost chip";  // write scratchpad
  ds.write(addr & 0xFF);
  ds.write(addr >> 8);
  ds.write_bytes(data, n);

  if (!command(rom, 0xAA)) return "lost chip";  // read scratchpad
  uint8_t head[3], back[32];
  ds.read_bytes(head, 3);
  ds.read_bytes(back, n);
  if (head[0] != (addr & 0xFF) || head[1] != (addr >> 8) || (head[2] & 0xE0) ||
      (head[2] & 0x1F) != ((addr + n - 1) & 31) || memcmp(back, data, n)) {
    ds.reset();
    return "scratchpad mismatch, nothing was committed";
  }
  if (!command(rom, 0x55)) return "lost chip";  // copy to EEPROM
  ds.write(head[0]);
  ds.write(head[1]);
  ds.write(head[2], 1);  // hold the line high to power programming
  delay(10);
  ds.depower();
  ds.reset();
  return nullptr;
}

void writeEeprom(const String &args) {
  int s1 = args.indexOf(' '), s2 = args.indexOf(' ', s1 + 1);
  uint8_t rom[8], data[32];
  if (s1 < 0 || s2 < 0 || unhex(args.substring(0, s1), rom, 8) != 8) { Serial.println("ERR bad arguments"); return; }
  unsigned addr = strtoul(args.substring(s1 + 1, s2).c_str(), nullptr, 16);
  const char *err = commitEeprom(rom, addr, data, unhex(args.substring(s2 + 1), data, 32));
  if (err) Serial.printf("ERR %s\n", err);
  else Serial.println("COMMITTED");
}

bool writeMonitorPage(const uint8_t *rom, uint8_t page, const uint8_t *d) {
  uint8_t b[9];
  if (!command(rom, 0x4E)) return false;  // write scratchpad
  ds.write(page);
  ds.write_bytes(d, 8);
  if (!command(rom, 0xBE)) return false;  // read it back before committing
  ds.write(page);
  ds.read_bytes(b, 9);
  // Page 0 also holds live temperature and voltage, so compare only its settings.
  if (OneWire::crc8(b, 8) != b[8] || (page ? memcmp(b, d, 8) : ((b[0] ^ d[0]) & 0x0F) || b[7] != d[7])) return false;
  if (!command(rom, 0x48)) return false;  // copy to EEPROM
  ds.write(page);
  delay(15);
  return true;
}

#include "console.h"

// The monitor measures one of two inputs: pack voltage (bit set) or its spare input, VAD (bit clear).
// The choice is kept without power, so whoever changes it must put it back.
#define AD_BIT 0x08

// Success means a fresh read shows the wanted input and the other settings unchanged.
bool selectInput(const uint8_t *rom, bool pack) {
  uint8_t cur[64], p0[8];
  if (!present(rom) || !readMonitor(rom, cur)) return false;
  if (!!(cur[0] & AD_BIT) == pack) return true;
  memcpy(p0, cur, 8);
  p0[0] = (cur[0] & 0x07) | (pack ? AD_BIT : 0);
  return writeMonitorPage(rom, 0, p0) && readMonitor(rom, cur) && (cur[0] & 0x0F) == p0[0] && cur[7] == p0[7];
}

// Keeps trying for a few seconds, in case the battery was bumped.
bool restoreInput(const uint8_t *rom, bool pack) {
  for (uint32_t t0 = millis(); millis() - t0 < 5000; delay(200))
    if (selectInput(rom, pack)) return true;
  return false;
}

bool printInput(const uint8_t *rom, bool pack) {
  uint8_t m[64];
  Serial.print(pack ? "PACK" : "VAD");
  for (int i = 0; i < 5; i++) {
    if (!readMonitor(rom, m) || !!(m[0] & AD_BIT) != pack) { Serial.println(" ERR"); return false; }
    Serial.printf(" %d", (m[3] | m[4] << 8) & 0x3FF);  // units of 10 mV
  }
  Serial.println();
  return true;
}

// Measures both inputs, then puts the original choice back.
void vadTest() {
  uint8_t e[8], rom[8], m[64];
  if (!(scan(e, rom) & 2) || !readMonitor(rom, m)) { Serial.println("ERR monitor chip not read, nothing was changed"); return; }
  if (!enoughVoltage(m)) { Serial.println("ERR under 6 V or no valid voltage, nothing was changed"); return; }
  bool was = m[0] & AD_BIT;
  Serial.printf("WAS %s\n", was ? "PACK" : "VAD");
  if (!printInput(rom, was)) { Serial.println("ERR unsteady reading, nothing was changed"); return; }
  if (selectInput(rom, !was)) printInput(rom, !was);
  else Serial.println("ERR could not switch the input");
  Serial.println(restoreInput(rom, was) ? "RESTORED" : "ERR NOT RESTORED");
}

// "vadset <16 hex ROM> <1 pack | 0 VAD>": finishes a restore that was interrupted.
void vadSet(const String &args) {
  uint8_t rom[8];
  if (args.length() != 18 || args[16] != ' ' || (args[17] != '0' && args[17] != '1') || unhex(args.substring(0, 16), rom, 8) != 8 ||
      (rom[0] & 0x7F) != FAM_MONITOR || OneWire::crc8(rom, 7) != rom[7]) { Serial.println("ERR bad arguments"); return; }
  Serial.println(restoreInput(rom, args[17] == '1') ? "RESTORED" : "ERR NOT RESTORED");
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(200);
  consoleSetup();
}

void loop() {
  consoleLoop();
  if (!Serial.available()) { delay(2); return; }
  String c = Serial.readStringUntil('\n');
  c.trim();
  uint8_t a[8], b[8];
  if (c == "scan") scan(a, b);
  else if (c == "dump") dump();
  else if (c == "pulse") pulse();
  else if (c.startsWith("write ")) writeEeprom(c.substring(6));
  else if (c == "vad") vadTest();
  else if (c.startsWith("vadset ")) vadSet(c.substring(7));
  else if (c == "pins") pins();
  else if (c == "net") netStatus();
  else if (c == "netscan") netScan();
  else if (c == "setup") { setupOpen(); Serial.println("SETUP open"); }
  else if (c.startsWith("host ")) netHost(c.substring(5));
  else if (c.startsWith("wifi ")) netSave(c.substring(5));
  else if (c.length()) Serial.println("impres_bridge: scan | dump | vad");
  else return;
  Serial.println("END");
}
