# Build, nạp và khởi động LoRa Mesh

Chạy các lệnh dưới đây bằng PowerShell tại thư mục gốc repo. Để kiểm thử trên phần cứng, cần một PC, hai WB26, một Ra‑01SH, một NUCLEO‑C562RE, một NUCLEO‑L476RG và anten phù hợp. Xem [hướng dẫn đấu nối](Bao_cao/Huong_dan_ky_thuat_module_LoRa_WB25_WB26_Ra01SH.pdf).

## 1. Tạo cấu hình mạng cục bộ

Cài Python 3.10 trở lên. Tạo cấu hình một lần trước khi build hai node để gateway và firmware dùng cùng thông tin mạng.

```powershell
python Task3_LoRa_Mesh_29-11-2026/tools/provision.py
python -m pip install -r LoRa_Platform_Task4_7/requirements.txt
```

Giữ riêng các tệp cấp phát được tạo trên máy. Khi đổi cấu hình mạng, build lại và nạp lại cả hai node trước khi khởi động gateway. Bản GitHub chứa mã để tự build firmware theo cấu hình mới.

## 2. Build Node 2 relay trên NUCLEO‑C562RE + WB26

Đưa CMake 3.30 trở lên, Ninja và GNU Arm GCC 14.3.1 của STM32CubeIDE vào `PATH`. Cấu hình bàn thử đặt tần số 922 MHz. Nếu dùng cấu hình RF khác, đồng bộ cả gateway, WB26 node và Ra‑01SH.

```powershell
cmake -S Task3_LoRa_Mesh_29-11-2026/firmware -B Task3_LoRa_Mesh_29-11-2026/firmware/build/node2 -G Ninja `
  -DCMAKE_BUILD_TYPE=debug_GCC_NUCLEO-C562RE `
  -DTOOLCHAIN_FILE=GCC.14.3.1.cmake -DLORA_ENABLE_SERVO=OFF `
  -DLORA_PROFILE=node2_relay -DLORA_RF_FREQUENCY_HZ=922000000
cmake --build Task3_LoRa_Mesh_29-11-2026/firmware/build/node2
arm-none-eabi-objcopy -O ihex `
  Task3_LoRa_Mesh_29-11-2026/firmware/build/node2/STM32C562_Lierda_WB2.elf `
  Task3_LoRa_Mesh_29-11-2026/firmware/build/node2/STM32_C562RE_Node2_Relay_WB26.hex
```

## 3. Build Node 3 trên NUCLEO‑L476RG + Ra‑01SH

Cài PlatformIO CLI hoặc mở thư mục `Ra01H_WB26_Gateway/node` với tiện ích PlatformIO trong VS Code. Môi trường `nucleo_l476rg_sx1262` chọn cấu hình của Ra‑01SH.

```powershell
platformio run --project-dir Ra01H_WB26_Gateway/node -e nucleo_l476rg_sx1262
```

Chọn `Ra01H_WB26_Gateway/node/.pio/build/nucleo_l476rg_sx1262/firmware.elf` để nạp qua STM32CubeProgrammer hoặc gọi lệnh upload của PlatformIO bằng cách thêm `-t upload` vào lệnh trên.

## 4. Nạp và chạy demo

1. Gắn anten, kiểm tra nguồn và dây tín hiệu. Trong STM32CubeProgrammer, chọn ST‑LINK của đúng board và nạp tệp mới build. Bật xác minh sau khi nạp.
2. Cắm WB26 gateway vào PC. Dùng Device Manager xác định cổng COM của WB26, rồi đóng Hercules nếu ứng dụng đang giữ cổng.
3. Chạy lệnh dưới đây và thay `COM10` bằng cổng thực tế của WB26 gateway. Hai cổng ST‑LINK VCP của STM32 dùng cho log riêng ở 115200 baud.

   ```powershell
   python LoRa_Platform_Task4_7/launch.py --port COM10
   ```

4. Mở [dashboard cục bộ](http://127.0.0.1:8765/). Khi cả hai node xuất hiện, gửi `SAMPLE` lần lượt đến Node 2 và Node 3. Đối chiếu ACK và bản đo của đúng node theo [kịch bản demo](LoRa_Platform_Task4_7/docs/Kich_ban_demo.md).

[Danh mục repo và bằng chứng kiểm thử](README.md)
