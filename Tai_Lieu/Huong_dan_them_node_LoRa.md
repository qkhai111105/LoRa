# Thêm node LoRa vào gateway WB26

Gateway 1 có thể quản lý thêm node cùng dòng radio bằng lệnh `SAMPLE` đang dùng trên dashboard. Mỗi node mới cần **firmware LMv2 phù hợp với bo mạch, ID riêng và cấu hình mạng lấy từ gateway đang chạy**.

| Phần cứng của node mới | Mã nguồn dùng lại | Ví dụ trong hướng dẫn |
|---|---|---|
| NUCLEO‑C562RE + WB26 | [Firmware Node2](../Node2/) và giao tiếp UART | Node 4 |
| NUCLEO‑L476RG + Ra‑01SH | [Firmware Node3](../Node3/) và giao tiếp SPI | Node 5 |

Nếu dùng cùng radio với một MCU khác, dùng sơ đồ chân và driver theo board mới, rồi giữ nguyên giao thức LMv2. Với WB26, lệnh AT điều khiển radio từ MCU. Lệnh `SAMPLE` trên dashboard là lệnh LMv2 do firmware STM32 xử lý. [Sơ đồ đấu nối](../Bao_cao/Huong_dan_ky_thuat_module_LoRa_WB25_WB26_Ra01SH.pdf) · [Đặc tả LMv2](../Node1_GateWays/docs/Protocol.md)

## 1. Chuẩn bị mạng và chọn ID

1. Mở repo đang dùng với gateway. Nếu làm trên một bản clone mới, chuyển tệp cấu hình riêng `Node1_GateWays/app/lmv2/host/provisioning.json` từ gateway đang vận hành sang bản clone trước khi cấp phát. Cấp node mới từ tệp này để dùng cùng khóa mạng với các node đang chạy. Giữ tệp cấu hình và các tệp firmware đã build ở máy cục bộ.
2. Chọn một ID còn trống trong **4, 5, 6**. Gateway hiện dùng ID 1, node WB26 relay dùng ID 2 và node Ra‑01SH dùng ID 3. Cấu hình mẫu đã cho phép các ID từ 1 đến 6. Nếu từng chỉnh cấu hình, kiểm tra ID mới có trong danh sách `allowed_ids` của gateway.
3. Giữ cấu hình đang chạy của mạng. Bộ demo sử dụng Network ID **9729** (`0x2601`), **922 MHz**, **SF7**, **BW 125 kHz**. Cấu hình build bên dưới dùng vai trò `end` để kiểm tra node mới truyền trực tiếp tới gateway trước.

Chạy từng lệnh trong PowerShell từ thư mục gốc repo. Nạp tệp sau khi build thành công. Cài Python, công cụ build và STM32CubeProgrammer theo [hướng dẫn build và nạp](../Huong_dan_build_va_nap.md).

## 2. Thêm Node 4 dùng WB26 + NUCLEO‑C562RE

Đấu WB26 theo pin UART của Node 2. Tạo cấu hình cho **Node 4** và build vào thư mục riêng.

```powershell
python tools/provision.py --id 4 --role end

cmake -S Node2/firmware -B Node2/build/node4 -G Ninja `
  '-DCMAKE_BUILD_TYPE=debug_GCC_NUCLEO-C562RE' `
  '-DTOOLCHAIN_FILE=GCC.14.3.1.cmake' '-DLORA_ENABLE_SERVO=OFF' `
  '-DLORA_PROFILE=node4_end' '-DLORA_RF_FREQUENCY_HZ=922000000'
cmake --build Node2/build/node4
arm-none-eabi-objcopy -O ihex Node2/build/node4/STM32C562_Lierda_WB2.elf Node2/build/node4/STM32C562_Node4_WB26.hex
```

Nạp `Node2/build/node4/STM32C562_Node4_WB26.hex` bằng STM32CubeProgrammer qua ST‑LINK của **board mới**. Script mặc định `Node2/Build.ps1` tạo bản relay mang ID 2. Khi thêm Node 4, dùng lệnh build chỉ định `node4_end` ở trên.

## 3. Thêm Node 5 dùng Ra‑01SH + NUCLEO‑L476RG

Đấu radio theo cấu hình SPI của [Node 3](../Node3/README.md). Công cụ cấp phát tạo tệp ID 5 trong thư mục hồ sơ C562. Tệp này chỉ chứa ID, vai trò và khóa, nên có thể chép sang hồ sơ L476. Tạo cấu hình PlatformIO riêng để build Node 5 và tiếp tục dùng `Node3/Build.ps1` cho Node 3.

```powershell
python tools/provision.py --id 5 --role end
Copy-Item ./Node2/firmware/app/profiles/node5_end.h ./Node3/include/profiles/node5_end.h
New-Item -ItemType Directory -Path ./Node3/build -Force | Out-Null

$pioConfig = Get-Content -Raw ./Node3/platformio.ini
$pioConfig.Replace('nucleo_l476rg_sx1262','node5_ra01sh').Replace('profiles/node3_end.h','profiles/node5_end.h') |
  Set-Content ./Node3/build/node5.ini -Encoding ascii
$node5Config = (Resolve-Path ./Node3/build/node5.ini).Path
platformio run --project-dir ./Node3 --project-conf $node5Config -e node5_ra01sh
Copy-Item ./Node3/.pio/build/node5_ra01sh/firmware.elf ./Node3/build/STM32L476_Node5_Ra01SH.elf
```

Nạp `Node3/build/STM32L476_Node5_Ra01SH.elf` qua ST‑LINK của **board mới**. Nếu chọn một ID khác, dùng cùng ID trong lệnh cấp phát, tên tệp hồ sơ và lệnh build. Khi thêm chỉ một node, thực hiện một trong hai ví dụ trên.

## 4. Xác nhận node đã vào mạng

1. Khởi động lại gateway để nạp cấu hình vừa cấp. Chạy `.\Node1_GateWays\Chay_Gateway.cmd --port COM10` và thay `COM10` bằng cổng WB26 thực tế.
2. Đặt node mới trong tầm thu trực tiếp của gateway và cấp nguồn. Mở cổng log ST‑LINK của node ở **115200 baud**. Kiểm tra `MESH_INIT` ghi đúng ID mới và `RADIO_READY ok=1`. Khi đăng ký thành công, log có `JOINED id=4` hoặc `JOINED id=5`.
3. Trên [dashboard](http://127.0.0.1:8765/), chọn ID mới và gửi `SAMPLE`. Ca kiểm thử đạt khi thấy **ACK 0** và **mẫu nhiệt độ mới** của đúng ID. Gửi lại `SAMPLE` cho Node 2 và Node 3 để kiểm tra chúng vẫn trả dữ liệu.

| Hiện tượng | Kiểm tra trước |
|---|---|
| Log ghi sai ID | Kiểm tra đúng tệp nạp và tham số chọn hồ sơ trong lệnh build. |
| `RADIO_READY ok=0` | Kiểm tra nguồn, dây UART của WB26 hoặc dây SPI, BUSY và DIO1 của Ra‑01SH theo sơ đồ board. |
| Radio sẵn sàng nhưng chưa có `JOINED` | Đối chiếu tần số, Network ID, `allowed_ids` và cấu hình mạng đã cấp cho node với gateway. |
| Đã `JOINED` nhưng `SAMPLE` chưa có số đo | Kiểm tra ACK, thời gian và ID gói trên dashboard. Thử ở tuyến trực tiếp trước khi kiểm tra qua relay. |

Bằng chứng phần cứng trong repo ghi nhận Node 2 và Node 3. Node 4 và Node 5 là ví dụ cấp phát và build để bạn kiểm thử khi có board mới. [Kết quả phần cứng](../Ket_qua_phan_cung/README.md)
