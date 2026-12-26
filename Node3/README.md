# Node 3 · STM32L476 + Ra‑01SH

Firmware chạy trên NUCLEO‑L476RG, đọc nhiệt độ chip và điều khiển radio Ra‑01SH qua SPI. Bản demo dùng ID 3 và gửi dữ liệu về gateway trực tiếp hoặc qua Node 2.

## Build và nạp

Cài PlatformIO CLI và đưa lệnh `platformio` vào `PATH`. Chạy hai lệnh từ thư mục gốc repo.

```powershell
python tools/provision.py
& .\Node3\Build.ps1
```

Script build môi trường `nucleo_l476rg_sx1262` theo [platformio.ini](platformio.ini) và xuất `build/STM32L476_Node3_Ra01SH.elf` trong thư mục này. Nạp tệp ELF bằng STM32CubeProgrammer qua ST‑LINK của NUCLEO‑L476RG.

[Hướng dẫn build và nạp](../Huong_dan_build_va_nap.md) · [Sơ đồ đấu nối](../Bao_cao/Huong_dan_ky_thuat_module_LoRa_WB25_WB26_Ra01SH.pdf)
