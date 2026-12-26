Ghi chú cho repo GitHub
Xem Huong_dan_build_va_nap.md và demo/README.md ở thư mục gốc.
Các tên tệp HEX và JSON bên dưới là tên trong bộ bàn giao phòng thử.
Bản GitHub tạo firmware từ mã nguồn và dùng cấu hình cục bộ mới.

NODE LMv2 — NUCLEO-L476RG

Node ID 3, network 0x2601, default END role. Existing node3 laboratory keys are
copied unchanged from Task3; the private profile must not be published.
The gateway must provision node3 using the same existing laboratory profile.
Original deliverables are not modified. SOURCE_MANIFEST.json records unchanged
main application / mesh / application crypto / selftest source hashes.

BUILD ONLY (no upload occurs with these commands)
  platformio run -e nucleo_l476rg
  platformio run -e nucleo_l476rg_usb_bench
  platformio run -e nucleo_l476rg_sx1262
Each ELF/BIN is under .pio/build/<environment>/.

1. nucleo_l476rg — actual SX1276 / genuine Ra-01H target
NSS D10/PB6, DIO0 D2/PA10, RESET D4/PB5; default SPI SCK PA5, MISO PA6,
MOSI PA7. 3.3V supply / IO and common GND. Startup prints register0x42
(SX1276 expected0x12), SPI pin map, radio status and hardware RNG status.
Default PHY: 922MHz SF7 BW125kHz CR4/5 private sync0x12, preamble8,
explicit header, radio CRC enabled, power2dBm. These are bench settings;
matching WB26 PHY and proprietary air envelope is not yet established.
Do not use this driver on an SX126x module labelled BUSY/DIO1/RXEN/TXEN.

2. nucleo_l476rg_usb_bench — real MCU, USB/UART transport, NO RF
This environment runs the SAME LMv2 join, cryptography, telemetry and command
application on the actual L476RG. It bypasses both radio driver and air codec.
ST-Link virtual COM: 115200 8N1, CRLF. No startup command is needed.
  MCU -> PC: MESH_TX <UPPERCASE_HEX_RAW_LMV2_FRAME>
  PC -> MCU: MESH_RX <UPPERCASE_HEX_RAW_LMV2_FRAME>\r\n
Other output is diagnostic log text. Packets have no spaces inside HEX.
This checks MCU/protocol integration, not wireless communication or WB26 RF.
Local commands remain available: STATUS, SELFTEST, SAMPLE, JOIN, ROUTES,
NEIGHBORS, ROLE=END|RELAY, INTERVAL=milliseconds.
SELFTEST is an in-memory C mesh simulation; it does not transmit RF.

3. nucleo_l476rg_sx1262 — default target for Ra-01SH with WB26 at 922 MHz
Binds RadioLib's SX1262 driver to the high-band Ra-01SH module used on the bench.
NSS PB6, DIO1 PA10, RESET PB5, BUSY PA9/CN10-21. SPI is unchanged.
The target uses internal DIO2 RF switching as in Ai-Thinker's driver.
Leave RXEN, TXEN, DIO2 and DIO3 open at the module connector.
TCXO setting 0.0 V selects the module crystal. The verified bench profile
uses SF7/BW125/CR4/5 and sync register 0x1420 (RadioLib sync 0x12 and
control bits 0x40).

AIR TRANSPORT SEAM
include/air_transport.h + src/air_transport.cpp implement air_encode/decode.
*output_len is input capacity, then output length on success. Returnfalse on
malformed/unsupported input. The default target encodes and decodes
the measured WB26 broadcast frame: 0x68, eight 0xFF address bytes, the
LMv2 frame, and 0xFF. The Ra-01H target uses an identity codec.
Actual RF buffers allow255bytes; LMv2 packets are limited to242bytes.
USB bench carries rawLMv2 directly and bypasses this RF-only adapter.

BOARD SERVICES / CURRENT LIMITS
Hardware RNG uses standard Arduino L476RG PLLSAI1 CLK48 and fails closed:
no software random fallback, no LMv2 nonce when hardware RNG fails.
Temperature is the internal MCU die sensor via calibrated12bitADC/VREFINT,
16sample average; it is not ambient temperature. Invalid readings are flagged.
Servo is disabled; existing LMv2 actuator opcode returns rejected status.
Hardware radio and command results must be verified on connected equipment.
