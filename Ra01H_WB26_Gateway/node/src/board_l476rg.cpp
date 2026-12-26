#include <Arduino.h>
#include <SPI.h>
#include <RadioLib.h>
#include "stm32l4xx_ll_adc.h"
#include "air_transport.h"
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
extern "C" {
#include "app/board.h"
}

namespace {
#ifndef RA01H_USB_BENCH
#ifdef RA01H_SX1262
SX1262 radio = new Module(D10, D2, D4, PA9);
#else
SX1276 radio = new Module(D10, D2, D4, RADIOLIB_NC);
#endif
volatile bool rf_received = false;
bool radio_ready = false;
void packet_received() { rf_received = true; }
#endif
RNG_HandleTypeDef rng = {};
bool rng_ready = false;
uint32_t rng_failures = 0;
radio_packet_t packets[8];
unsigned packet_head = 0, packet_tail = 0;
char input_line[720];
size_t input_length = 0;
bool input_dropping = false;
char commands[4][128];
unsigned command_head = 0, command_tail = 0;
char identity[32];

bool packet_push(const uint8_t *data, size_t length) {
    const unsigned next = (packet_head + 1) % 8;
    if (!length || length > MESH_MTU || next == packet_tail) {
        ++board_uart_overflow;
        return false;
    }
    memcpy(packets[packet_head].raw, data, length);
    packets[packet_head].len = (uint16_t)length;
    packet_head = next;
    return true;
}

#ifdef RA01H_USB_BENCH
int hex_value(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return -1;
}
void bench_receive(const char *line) {
    const size_t length = strlen(line);
    if (!length || length % 2 || length > MESH_MTU * 2) {
        ++radio_parse_errors;
        return;
    }
    uint8_t raw[MESH_MTU];
    for (size_t i = 0; i < length; i += 2) {
        const int high = hex_value(line[i]), low = hex_value(line[i + 1]);
        if (high < 0 || low < 0) { ++radio_parse_errors; return; }
        raw[i / 2] = (uint8_t)((high << 4) | low);
    }
    (void)packet_push(raw, length / 2);
}
#endif

void complete_line() {
    input_line[input_length] = 0;
#ifdef RA01H_USB_BENCH
    if (!strncmp(input_line, "MESH_RX ", 8)) {
        bench_receive(input_line + 8);
        return;
    }
#endif
    if (input_length && input_length < sizeof commands[0]) {
        const unsigned next = (command_head + 1) % 4;
        if (next != command_tail) {
            memcpy(commands[command_head], input_line, input_length + 1);
            command_head = next;
        } else ++board_uart_overflow;
    }
}

void serial_poll() {
    while (Serial.available()) {
        const char c = (char)Serial.read();
        if (c == '\r' || c == '\n') {
            if (input_length && !input_dropping) complete_line();
            input_length = 0;
            input_dropping = false;
        } else if (!input_dropping) {
            if (input_length + 1 < sizeof input_line) input_line[input_length++] = c;
            else { input_length = 0; input_dropping = true; ++board_uart_overflow; }
        }
    }
}

#ifndef RA01H_USB_BENCH
int start_listening() {
    rf_received = false;
    const int rc = radio.startReceive();
    if (rc != RADIOLIB_ERR_NONE) board_log("RF_RX_START_ERROR status=%d", rc);
    return rc;
}

uint8_t spi_version() {
    pinMode(D10, OUTPUT);
    digitalWrite(D10, HIGH);
    pinMode(D4, OUTPUT);
    digitalWrite(D4, LOW);
    delay(2);
    digitalWrite(D4, HIGH);
    delay(10);
    SPI.begin();
    SPI.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));
    digitalWrite(D10, LOW);
    SPI.transfer(0x42);
    const uint8_t value = SPI.transfer(0);
    digitalWrite(D10, HIGH);
    SPI.endTransaction();
    return value;
}

#ifdef RA01H_SX1262
void sx126x_version() {
    char version[17] = {};
    SPI.beginTransaction(SPISettings(1000000, MSBFIRST, SPI_MODE0));
    digitalWrite(D10, LOW);
    SPI.transfer(0x1D);
    SPI.transfer(0x03);
    SPI.transfer(0x20);
    SPI.transfer(0);
    for (unsigned i = 0; i < 16; ++i) {
        const char value = (char)SPI.transfer(0);
        version[i] = (value >= 32 && value <= 126) ? value : '.';
    }
    digitalWrite(D10, HIGH);
    SPI.endTransaction();
    board_log("SPI_DIAG sx126x_reg0320=%s; chip string does not identify module band", version);
}
#endif
#endif
}

extern "C" {
uint32_t board_uart_errors = 0, board_uart_overflow = 0, radio_parse_errors = 0;

int mx_system_init(void) { return SYSTEM_OK; }

void board_log(const char *format, ...) {
    char line[900];
    va_list args;
    va_start(args, format);
    vsnprintf(line, sizeof line, format, args);
    va_end(args);
    Serial.println(line);
}

void board_init(void) {
    Serial.begin(115200);
    delay(350);
    analogReadResolution(12);
    snprintf(identity, sizeof identity, "%08lX%08lX%08lX",
             (unsigned long)HAL_GetUIDw0(), (unsigned long)HAL_GetUIDw1(),
             (unsigned long)HAL_GetUIDw2());
    /* NUCLEO-L476RG's standard Arduino clock config already enables PLLSAI1
     * Q at 48MHz for CLK48. RNG and USB share that clock selection. */
    __HAL_RCC_RNG_CONFIG(RCC_RNGCLKSOURCE_PLLSAI1);
    __HAL_RCC_RNG_CLK_ENABLE();
    rng.Instance = RNG;
    rng_ready = HAL_RCCEx_GetPeriphCLKFreq(RCC_PERIPHCLK_RNG) == 48000000 &&
                HAL_RNG_Init(&rng) == HAL_OK;
#ifdef RA01H_USB_BENCH
    board_log("BOOT L476RG LMv2 NODE3 USB_BENCH serial=115200 RF_DISABLED");
    board_log("BENCH raw LMv2: TX=MESH_TX <HEX>; RX=MESH_RX <HEX>; no RF evidence");
#else
#ifdef RA01H_SX1262
    board_log("BOOT L476RG LMv2 NODE3 SX1262_API serial=115200");
#else
    board_log("BOOT L476RG LMv2 NODE3 SX1276 serial=115200");
#endif
#endif
    board_log("RNG ready=%u clock_hz=%lu; no software nonce fallback",
              (unsigned)rng_ready,
              (unsigned long)HAL_RCCEx_GetPeriphCLKFreq(RCC_PERIPHCLK_RNG));
    board_log("LOCAL HELP STATUS SELFTEST SAMPLE JOIN ROUTES NEIGHBORS");
}

uint64_t board_random(void) {
    uint32_t high = 0, low = 0;
    if (!rng_ready || HAL_RNG_GenerateRandomNumber(&rng, &high) != HAL_OK ||
        HAL_RNG_GenerateRandomNumber(&rng, &low) != HAL_OK) {
        ++rng_failures;
        return 0;
    }
    return ((uint64_t)high << 32) | low;
}

int board_sensor(sensor_sample_t *sample) {
    if (!sample) return -1;
    memset(sample, 0, sizeof *sample);
    uint32_t temp = 0, ref = 0;
    for (unsigned i = 0; i < 16; ++i) {
        ref += analogRead(AVREF);
        temp += analogRead(ATEMP);
    }
    ref = (ref + 8) / 16;
    temp = (temp + 8) / 16;
    sample->raw_temp = (uint16_t)temp;
    sample->raw_vref = (uint16_t)ref;
    if (!ref || !temp || ref >= 4095 || temp >= 4095 ||
        *TEMPSENSOR_CAL2_ADDR <= *TEMPSENSOR_CAL1_ADDR) return -2;
    const uint32_t vdda = __LL_ADC_CALC_VREFANALOG_VOLTAGE(ref, LL_ADC_RESOLUTION_12B);
    sample->vdda_mv = (uint16_t)vdda;
    const int64_t normalized = (int64_t)temp * vdda / TEMPSENSOR_CAL_VREFANALOG;
    const int64_t centi = (normalized - *TEMPSENSOR_CAL1_ADDR) *
        (TEMPSENSOR_CAL2_TEMP - TEMPSENSOR_CAL1_TEMP) * 100 /
        (*TEMPSENSOR_CAL2_ADDR - *TEMPSENSOR_CAL1_ADDR) + TEMPSENSOR_CAL1_TEMP * 100;
    sample->temperature_centi = (int32_t)centi;
    sample->valid = vdda >= 2700 && vdda <= 3600 && centi >= -4000 && centi <= 12500;
    return sample->valid ? 0 : -3;
}

int board_servo(uint16_t pulse) { (void)pulse; return -1; }
uint16_t board_servo_current(void) { return 0; }
void board_service(void) { serial_poll(); }
void board_hardware_status(void) {
    board_log("HARDWARE board=L476RG servo_enabled=0 sensor=MCU_DIE rng_ready=%u rng_errors=%lu",
              (unsigned)rng_ready, (unsigned long)rng_failures);
}

int board_command(char *out, size_t capacity) {
    serial_poll();
    if (!out || !capacity || command_tail == command_head) return 0;
    snprintf(out, capacity, "%s", commands[command_tail]);
    command_tail = (command_tail + 1) % 4;
    return 1;
}

int radio_init(void) {
#ifdef RA01H_USB_BENCH
    board_log("RADIO USB_BENCH transport=STLINK_UART RF=OFF");
    return 0;
#else
    radio_ready = false;
#ifdef RA01H_SX1262
    board_log("RF_PINS NSS=D10/PB6 DIO1=D2/PA10 RESET=D4/PB5 BUSY=PA9/CN10-21; RF switch uses internal DIO2");
    (void)spi_version();
    sx126x_version();
    // Ai-Thinker's Ra-01SH uses internal DIO2 switching. Leave RXEN and TXEN open.
    int rc = radio.begin(RA01H_FREQUENCY_MHZ, RA01H_BANDWIDTH_KHZ, RA01H_SF,
                         RA01H_CODING_RATE, RA01H_SYNC_WORD,
                         RA01H_POWER_DBM, RA01H_PREAMBLE, RA01H_TCXO_VOLTS, true);
    if (!rc) rc = radio.setDio2AsRfSwitch(true);
    // RadioLib's logical sync 0x12 + control 0x40 becomes SX126x register 0x1420.
    if (!rc) rc = radio.setSyncWord(RA01H_SYNC_WORD, RA01H_SYNC_CONTROL);
    board_log("AIR_CODEC WB26 broadcast; sync=0x%02X control=0x%02X",
              (unsigned)RA01H_SYNC_WORD, (unsigned)RA01H_SYNC_CONTROL);
#else
    board_log("RF_PINS NSS=D10/PB6 DIO0=D2/PA10 RESET=D4/PB5 SCK=D13/PA5 MISO=D12/PA6 MOSI=D11/PA7");
    const uint8_t version = spi_version();
    board_log("SPI_DIAG reg42=0x%02X expected=0x12 (SX1276)", version);
    int rc = radio.begin(RA01H_FREQUENCY_MHZ, RA01H_BANDWIDTH_KHZ, RA01H_SF,
                         RA01H_CODING_RATE, RA01H_SYNC_WORD,
                         RA01H_POWER_DBM, RA01H_PREAMBLE);
    board_log("AIR_CODEC identity for raw LoRa peers");
#endif
    if (!rc) rc = radio.explicitHeader();
    if (!rc) rc = radio.setCRC(true);
    board_log("RF_INIT status=%d freq_khz=%lu sf=%u bw_khz=%u cr=4/%u sw=0x%02X preamble=%u crc=1 explicit=1",
              rc, (unsigned long)(RA01H_FREQUENCY_MHZ * 1000), (unsigned)RA01H_SF,
              (unsigned)RA01H_BANDWIDTH_KHZ, (unsigned)RA01H_CODING_RATE,
              (unsigned)RA01H_SYNC_WORD, (unsigned)RA01H_PREAMBLE);
    if (rc) return rc;
    radio.setPacketReceivedAction(packet_received);
    rc = start_listening();
    radio_ready = rc == 0;
    return rc;
#endif
}

void radio_poll(void) {
    serial_poll();
#ifndef RA01H_USB_BENCH
    if (!radio_ready || !rf_received) return;
    rf_received = false;
    uint8_t rf[255], mesh[MESH_MTU];
    const size_t length = radio.getPacketLength();
    if (!length || length > sizeof rf) {
        ++radio_parse_errors;
        (void)start_listening();
        return;
    }
    const int rc = radio.readData(rf, length);
    if (!rc) {
        size_t mesh_length = sizeof mesh;
        if (air_decode(rf, length, mesh, &mesh_length) && mesh_length <= MESH_MTU) {
            (void)packet_push(mesh, mesh_length);
            board_log("RF_RX bytes=%u mesh_bytes=%u rssi_x10=%d snr_x10=%d",
                      (unsigned)length, (unsigned)mesh_length,
                      (int)(radio.getRSSI() * 10), (int)(radio.getSNR() * 10));
        } else { ++radio_parse_errors; board_log("AIR_DECODE_DROP bytes=%u", (unsigned)length); }
    } else { ++radio_parse_errors; board_log("RF_RX_ERROR status=%d", rc); }
    (void)start_listening();
#endif
}

int radio_get(radio_packet_t *packet) {
    if (!packet || packet_tail == packet_head) return 0;
    *packet = packets[packet_tail];
    packet_tail = (packet_tail + 1) % 8;
    return 1;
}

int radio_send(const uint8_t *raw, size_t length) {
    if (!raw || !length || length > MESH_MTU) return -1;
#ifdef RA01H_USB_BENCH
    static const char hex[] = "0123456789ABCDEF";
    char line[8 + MESH_MTU * 2 + 1];
    memcpy(line, "MESH_TX ", 8);
    for (size_t i = 0; i < length; ++i) {
        line[8 + i * 2] = hex[raw[i] >> 4];
        line[9 + i * 2] = hex[raw[i] & 15];
    }
    line[8 + length * 2] = 0;
    Serial.println(line);
    return 0;
#else
    if (!radio_ready) return -2;
    uint8_t rf[255];
    size_t rf_length = sizeof rf;
    if (!air_encode(raw, length, rf, &rf_length) || !rf_length || rf_length > sizeof rf)
        return -3;
    /* Preserve any completed RX packet before entering half-duplex TX. */
    radio_poll();
    radio.clearPacketReceivedAction();
    const int rc = radio.transmit(rf, rf_length);
    radio.setPacketReceivedAction(packet_received);
    const int rx_rc = start_listening();
    return rc ? rc : rx_rc;
#endif
}

int radio_sleep(int enabled) {
#ifdef RA01H_USB_BENCH
    board_log("BENCH_RADIO_SLEEP enabled=%d RF=OFF", enabled);
    return 0;
#else
    if (!radio_ready) return -1;
    if (enabled) { rf_received = false; return radio.sleep(); }
    return start_listening();
#endif
}

const char *radio_eui(void) { return identity; }
}
