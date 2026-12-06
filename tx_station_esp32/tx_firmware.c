/*
 * ESP32-WROOM-32 + Ebyte E22-900M30S (SX1262)
 *
 * Library: RadioLib v8.0.0+ | Serial Monitor: 115200 baud
 * WARNING: NEVER transmit without a 50-ohm antenna or dummy load connected!
 */

#include <SPI.h>
#include <RadioLib.h>

#if defined(RADIOLIB_VERSION_MAJOR) && (RADIOLIB_VERSION_MAJOR < 8)
  #error "Please update RadioLib to v8.0.0+ in Arduino Library Manager."
#endif

// ============================================================================
// USER-ADJUSTABLE PARAMETERS
// ============================================================================
// SX1262 Stage-1 power (-9 to +20 dBm). Built-in E22 PA adds ~+10 to +11 dB:
//   0 dBm -> ~10-11 dBm (~10 mW)   [SAFE starting value]
//  17 dBm -> ~27-28 dBm (~0.63 W)
//  18 dBm -> ~28.5-29 dBm (~0.75 W) [~35.15 dBm EIRP w/ 7.5 dBi ant & ~1 dB loss]
//  20 dBm -> ~30 dBm (1.0 W max)   [Do NOT exceed +20 dBm]
constexpr int8_t   SX1262_TX_POWER_DBM = 0;

constexpr uint32_t CARRIER_FREQ_HZ     = 866300000UL;  // 866.3 MHz
constexpr uint32_t CW_ON_TIME_MS       = 3950UL;       // <= 4000 ms WPC max
constexpr uint32_t CW_OFF_TIME_MS      = 110UL;        // >= 100 ms WPC min
constexpr uint32_t TXEN_SETTLE_MS      = 3UL;          // >= 2 ms per E22 Rev 1.5 Table 1

static_assert(SX1262_TX_POWER_DBM >= -9 && SX1262_TX_POWER_DBM <= 20,
              "Keep SX1262_TX_POWER_DBM between -9 and +20 dBm.");

// ============================================================================
// PIN DEFINITIONS (ESP32-WROOM-32 Hardware VSPI)
// ============================================================================
constexpr uint8_t PIN_SCK  = 18;  // -> E22 Pin 18 (SCK)
constexpr uint8_t PIN_MISO = 19;  // -> E22 Pin 16 (MISO)
constexpr uint8_t PIN_MOSI = 23;  // -> E22 Pin 17 (MOSI)
constexpr uint8_t PIN_NSS  = 5;   // -> E22 Pin 19 (NSS)
constexpr uint8_t PIN_NRST = 27;  // -> E22 Pin 15 (NRST)
constexpr uint8_t PIN_BUSY = 32;  // -> E22 Pin 14 (BUSY)
constexpr uint8_t PIN_TXEN = 25;  // -> E22 Pin 7  (TXEN) + 10k pull-down to GND
// E22 Pin 6 (RXEN) -> hard-tied to GND
// E22 Pin 8 (DIO2) & Pin 13 (DIO1) -> No Connection (Float)

// Minimal wrapper: getDeviceErrors()/clearDeviceErrors() are protected in SX126x.h
class E22_SX1262 : public SX1262 {
  public:
    E22_SX1262(Module* mod) : SX1262(mod) {}
    uint16_t readDeviceErrors()  { return getDeviceErrors(); }
    int16_t  resetDeviceErrors() { return clearDeviceErrors(); }
};

E22_SX1262 radio(new Module(PIN_NSS, RADIOLIB_NC, PIN_NRST, PIN_BUSY));
uint32_t cycleCount = 0;

void printErrors(uint16_t err) {
  Serial.printf("0x%04X [", err);
  if (err == 0) {
    Serial.print(F("NONE"));
  } else {
    bool first = true;
    auto flag = [&](uint16_t mask, const char* name) {
      if (err & mask) {
        if (!first) Serial.print('|');
        Serial.print(name);
        first = false;
      }
    };
    flag(1U << 0, "RC64K");
    flag(1U << 1, "RC13M");
    flag(1U << 2, "PLL_CAL");
    flag(1U << 3, "ADC");
    flag(1U << 4, "IMG");
    flag(1U << 5, "XOSC_START");
    flag(1U << 6, "PLL_LOCK");
    flag(1U << 8, "PA_RAMP");
  }
  Serial.print(']');
}

void haltOnFault(const char* step, int16_t code) {
  digitalWrite(PIN_TXEN, LOW);
  Serial.printf("\n[FATAL] %s failed (code %d) | Errors: ", step, code);
  printErrors(radio.readDeviceErrors());
  Serial.println();
  while (true) { delay(1000); }
}

void setup() {
  pinMode(PIN_TXEN, OUTPUT);
  digitalWrite(PIN_TXEN, LOW);  // Keep PA OFF at boot

  Serial.begin(115200);
  delay(500);
  Serial.println(F("\n=== E22-900M30S 866.3 MHz CW Auto-Transmitter ==="));

  SPI.begin(PIN_SCK, PIN_MISO, PIN_MOSI, PIN_NSS);

  // Configure hardware BEFORE begin():
  radio.tcxoVoltage     = RadioLibTCXOVoltage_t::Voltage2V2;  // E22 Rev 1.5 p. 8: 2.2 V TCXO
  radio.useRegulatorLDO = true;                               // Linear LDO (no internal DC-DC spurs)

  ConfigLoRa_t config;
  config.frequency = CARRIER_FREQ_HZ;
  config.power     = SX1262_TX_POWER_DBM;

  int16_t state = radio.begin(config);
  if (state != RADIOLIB_ERR_NONE) haltOnFault("radio.begin()", state);

  state = radio.setDio2AsRfSwitch(false);
  if (state != RADIOLIB_ERR_NONE) haltOnFault("setDio2AsRfSwitch()", state);

  state = radio.setStandbyXOSC(true);  // Keep 32 MHz TCXO warm during 110 ms OFF gap
  if (state != RADIOLIB_ERR_NONE) haltOnFault("setStandbyXOSC()", state);

  radio.standby();
  radio.resetDeviceErrors();           // Clear expected cold-POR XOSC_START_ERR

  Serial.printf("[READY] %.3f MHz | SX1262 Pwr: %+d dBm | %lu ms ON / %lu ms OFF | LDO=ON\n\n",
                CARRIER_FREQ_HZ / 1e6, SX1262_TX_POWER_DBM,
                (unsigned long)CW_ON_TIME_MS, (unsigned long)CW_OFF_TIME_MS);
}

void loop() {
  cycleCount++;

  // 1. Enable external PA & wait >= 2 ms (E22 Rev 1.5 Table 1), then start CW
  digitalWrite(PIN_TXEN, HIGH);
  delay(TXEN_SETTLE_MS);

  int16_t txState = radio.transmitDirect();
  uint32_t onStartMs = millis();

  Serial.printf("[#%lu] TX: ON  | Pwr: %+d dBm | Code: %d\n",
                (unsigned long)cycleCount, SX1262_TX_POWER_DBM, txState);

  // Hold CW ON with zero SPI activity during transmission
  while ((millis() - onStartMs) < CW_ON_TIME_MS) {
    delay(1);
  }

  // 2. Stop SX1262 RF FIRST, then disable external PA (prevents hot-switching)
  int16_t offState = radio.standby();  // Automatically uses STANDBY_XOSC
  uint32_t offStartMs = millis();

  delayMicroseconds(500);
  digitalWrite(PIN_TXEN, LOW);

  // 3. Read SX1262 error flags safely in Standby while RF is silent
  uint16_t err = radio.readDeviceErrors();
  Serial.printf("[#%lu] TX: OFF | Pwr: %+d dBm | Code: %d | Errors: ",
                (unsigned long)cycleCount, SX1262_TX_POWER_DBM, offState);
  printErrors(err);
  Serial.println();

  if (err != 0) {
    radio.resetDeviceErrors();
  }

  while ((millis() - offStartMs) < CW_OFF_TIME_MS) {
    delay(1);
  }
}