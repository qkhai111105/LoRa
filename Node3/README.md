# Node 3 · STM32L476 + Ra‑01SH

Firmware chạy trên NUCLEO‑L476RG, đọc nhiệt độ chip và điều khiển radio Ra‑01SH qua SPI. Node dùng ID 3 và gửi dữ liệu về gateway trực tiếp hoặc qua Node 2.

## Build và nạp

Cài PlatformIO CLI và đưa lệnh `platformio` vào `PATH`. Chạy hai lệnh từ thư mục gốc repo.

```powershell
python tools/provision.py
& .\Node3\Build.ps1
```

Script build môi trường `nucleo_l476rg_sx1262` theo [platformio.ini](platformio.ini) và xuất `build/STM32L476_Node3_Ra01SH.elf` trong thư mục này. Nạp tệp ELF bằng STM32CubeProgrammer qua ST‑LINK của NUCLEO‑L476RG.

## Kết nối phần cứng

Radio Ra‑01SH dùng NSS PB6, DIO1 PA10, RESET PB5 và BUSY PA9. Kết nối SPI dùng SCK PA5, MISO PA6 và MOSI PA7. Cấp nguồn 3,3 V và nối chung GND. Công tắc RF dùng DIO2 nội bộ của module. Cấu hình bàn thử dùng 922 MHz, SF7 và BW 125 kHz.

[Hướng dẫn build và nạp](../Huong_dan_build_va_nap.md) · [Sơ đồ đấu nối](../Bao_cao/Huong_dan_ky_thuat_module_LoRa_WB25_WB26_Ra01SH.pdf)
