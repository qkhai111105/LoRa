# Node 2 · STM32C562 + WB26

Firmware trong [firmware/](firmware/) chạy trên NUCLEO‑C562RE, đọc nhiệt độ chip và giao tiếp UART với WB26. Node dùng ID 2 và cấu hình relay để chuyển tiếp gói LoRa từ Node 3 đến gateway.

## Build và nạp

Cài CMake 3.30 trở lên, Ninja và GNU Arm GCC 14.3.1. Đưa các công cụ vào `PATH`, rồi chạy hai lệnh từ thư mục gốc repo.

```powershell
python tools/provision.py
& .\Node2\Build.ps1
```

Script build cấu hình relay ở 922 MHz và xuất `build/STM32C562_Node2_Relay_WB26.hex` trong thư mục này. Nạp tệp HEX bằng STM32CubeProgrammer qua ST‑LINK của NUCLEO‑C562RE.

[Hướng dẫn build và nạp](../Huong_dan_build_va_nap.md) · [Sơ đồ đấu nối](../Bao_cao/Huong_dan_ky_thuat_module_LoRa_WB25_WB26_Ra01SH.pdf)
