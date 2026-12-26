# Build, nạp và khởi động LoRa Mesh

Chạy các lệnh dưới đây bằng PowerShell tại thư mục gốc repo. Bàn thử có ba thiết bị gồm Gateway 1 chạy trên PC với WB26, Node 2 dùng NUCLEO‑C562RE với WB26 và Node 3 dùng NUCLEO‑L476RG với Ra‑01SH. Mỗi radio cần anten phù hợp. [Hướng dẫn đấu nối](Bao_cao/Huong_dan_ky_thuat_module_LoRa_WB25_WB26_Ra01SH.pdf)

## 1. Tạo cấu hình mạng cục bộ

Cài Python 3.10 trở lên. Tạo cấu hình một lần trước khi build hai node để gateway và firmware dùng cùng thông tin mạng.

```powershell
python -m pip install -r Node1_GateWays/app/requirements.txt
python tools/provision.py
```

Giữ riêng các tệp cấp phát được tạo trên máy. Tệp nạp sinh ra từ cấu hình này chứa khóa mạng cục bộ. Khi đổi cấu hình mạng, build lại và nạp lại cả hai node trước khi khởi động gateway.

## 2. Build Node 2 relay trên NUCLEO‑C562RE + WB26

Đưa CMake 3.30 trở lên, Ninja và GNU Arm GCC 14.3.1 của STM32CubeIDE vào `PATH`. Cấu hình bàn thử đặt tần số 922 MHz. Nếu dùng cấu hình RF khác, đồng bộ cả gateway, WB26 node và Ra‑01SH.

```powershell
.\Node2\Build.ps1
```

Nạp `Node2/build/STM32C562_Node2_Relay_WB26.hex` cho NUCLEO‑C562RE.

## 3. Build Node 3 trên NUCLEO‑L476RG + Ra‑01SH

Cài PlatformIO CLI và đưa lệnh `platformio` vào `PATH`. Môi trường `nucleo_l476rg_sx1262` chọn cấu hình cho Ra‑01SH. Trên Windows, đặt repo ở đường dẫn ngắn như `C:\LoRa` để PlatformIO giải nén được các tệp thư viện có tên dài.

```powershell
.\Node3\Build.ps1
```

Nạp `Node3/build/STM32L476_Node3_Ra01SH.elf` cho NUCLEO‑L476RG.

## 4. Nạp firmware và chạy gateway

1. Gắn anten, kiểm tra nguồn và dây tín hiệu. Trong STM32CubeProgrammer, chọn ST‑LINK của từng board và nạp đúng tệp HEX hoặc ELF ở trên. Bật xác minh sau khi nạp.
2. Cắm WB26 gateway vào PC. Dùng Device Manager xác định cổng COM của WB26, rồi đóng Hercules nếu ứng dụng đang giữ cổng.
3. Chạy lệnh dưới đây và thay `COM10` bằng cổng thực tế của WB26 gateway. Hai cổng ST‑LINK VCP của STM32 dùng cho log riêng ở 115200 baud.

   ```powershell
   .\Node1_GateWays\Chay_Gateway.cmd --port COM10
   ```

4. Mở [dashboard cục bộ](http://127.0.0.1:8765/). Khi cả hai node xuất hiện, gửi `SAMPLE` lần lượt đến Node 2 và Node 3. Đối chiếu ACK và bản đo theo [kịch bản kiểm thử phần cứng](Node1_GateWays/docs/Kich_ban_demo.md).

Để xác nhận firmware sau khi nạp, mở cổng log ST‑LINK của từng STM32 ở 115200 baud và gửi `STATUS` kết thúc bằng CRLF. Node 2 trả `id=2 role=1` (relay), Node 3 trả `id=3 role=0` (node đo).

Xem log từ các lượt chạy đã hoàn tất tại [kết quả phần cứng](Ket_qua_phan_cung/README.md).
