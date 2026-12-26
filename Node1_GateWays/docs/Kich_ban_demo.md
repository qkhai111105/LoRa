# Kịch bản trình diễn LoRa Mesh

## 1. Chuẩn bị và khởi động

Clone toàn bộ repo. Tạo cấu hình và nạp hai firmware theo [hướng dẫn build và nạp](../../Huong_dan_build_va_nap.md). [Mục demo](../../demo/README.md) chứa kết quả đã ghi để xem trên GitHub. Cắm anten vào các radio trước khi chạy. Đóng Hercules hoặc ứng dụng terminal đang mở COM10. Nếu đang đo 24 giờ thì dừng phép đo theo cách ghi trong hướng dẫn và chờ cổng COM được nhả trước khi đổi bài thử.

| Vai trò | Thiết bị và cổng trên máy thử |
|---|---|
| Gateway 1 | WB26 + PC, COM10 ở 9600 baud |
| Node 2 và relay | STM32C562RE + WB26. COM12 ở 115200 baud cho log STM32 |
| Node 3 | STM32L476RG + Ra‑01SH. COM19 ở 115200 baud cho log STM32 |

Bấm [Chay_Demo.cmd](../../Chay_Demo.cmd) từ thư mục gốc gói bàn giao hoặc mở [Chay_Platform.cmd](../Chay_Platform.cmd). Dashboard mặc định ở [localhost cổng 8765](http://127.0.0.1:8765/). Chờ cả hai node đăng ký và có bản đo mới. Khi thay cổng USB, kiểm tra Device Manager và chạy `python launch.py --port COMx` tại thư mục `Node1_GateWays`.

Luồng gửi số đo như sau.

```text
STM32 đọc nhiệt độ chip → radio node → LoRa RF → WB26 gateway
  → PC giải mã và xác thực LMv2 → hàng đợi SQLite → HTTP server → dashboard
```

Luồng điều khiển đi từ dashboard đến server, gateway và radio của node. Sau khi thực thi, node gửi ACK trở lại gateway rồi dashboard hiển thị kết quả. Khi chạy cấu hình thường, số hop có thể là 1 nếu gateway nhận trực tiếp.

Biểu đồ dùng chung bố cục với chế độ xem lại. Khi chạy thật, dashboard tự cập nhật tối đa sáu mẫu hợp lệ gần nhất, kèm số gói, thời gian và số chặng nhận được.

## 2. Demo tập lệnh chung

| Bước | Thao tác | Tiêu chí quan sát |
|---|---|---|
| 1 | Chọn Node 2, gửi `SAMPLE`. | Lịch sử có ACK và bản đo mới của Node 2. |
| 2 | Giữ `SAMPLE`, đổi mục tiêu sang Node 3. | Cùng thao tác trên dashboard, ACK và bản đo đổi sang Node 3. |
| 3 | Gửi `STATUS` cho từng node. | ACK đúng node, trạng thái và dữ liệu mới hiện khi nhận đủ. Có thể phải chờ lâu hơn thời gian nhận ACK. |
| 4 | Gửi `INTERVAL` cho Node 2 với giá trị `65000`. | ACK thành công, chu kỳ cấu hình là 65 giây. Có thể quan sát thêm hai bản đo định kỳ để đối chiếu. |

Có thể xem trực tiếp API tại [nodes](http://127.0.0.1:8765/api/v1/nodes) và [topology](http://127.0.0.1:8765/api/v1/topology). Kết quả mới nhất của ca kiểm thử chung nằm ở [kết quả SAMPLE ngày 23/12](../../demo/2026-12-23/Ket_qua_SAMPLE_2_node.json).

## 3. Demo lưu đệm khi server tạm dừng

Dừng bản chạy một cửa sổ bằng `Ctrl+C` trước khi tách server và gateway. Mở hai PowerShell ở thư mục `Node1_GateWays` và chạy lần lượt các lệnh bên dưới. Dữ liệu demo dùng thư mục riêng `data/demo_outage`.

```powershell
# Cửa sổ 1
python server.py --port 8765 --db data/demo_outage/server.sqlite3
```

```powershell
# Cửa sổ 2
python bridge.py --port COM10 --server http://127.0.0.1:8765 --db data/demo_outage/gateway.sqlite3 --log-dir data/demo_outage/logs
```

1. Đợi gateway nhận số đo của cả hai node và ghi lại số gói gần nhất.
2. Nhấn `Ctrl+C` ở **cửa sổ 1**. Giữ gateway và cả hai node chạy trong lúc server dừng. Chờ ít nhất hai chu kỳ gửi hoặc gửi `SAMPLE` qua cổng log STM32 của từng node ở 115200 baud, kết thúc dòng bằng CRLF.
3. Chạy lại lệnh mở server ở cửa sổ 1 và tải lại dashboard. Kiểm tra gói mới tại [lịch sử sự kiện](http://127.0.0.1:8765/api/v1/events?limit=50). So sánh `timestamp` với `received_at` và kiểm tra mỗi `event_id` xuất hiện một lần.
4. Dừng gateway rồi dừng server. Ghi kết luận là phục hồi sau khi tiến trình HTTP server cục bộ dừng và chạy lại.

## 4. Trình diễn tuyến Mesh hai chặng

Mở [log RF ngày 11/12](../../demo/2026-12-11/Mesh_2_chang_11-12-2026.jsonl). Tìm gói `DATA` số 739 từ Node 3. Log nguồn và relay dùng cùng số gói. Gateway nhận gói có chặng phát cuối là Relay 2 và thống kê tuyến là hai hop. Bài thử cấu hình tuyến chỉ định và loại gói nhận trực tiếp từ Node 3 tại gateway để chứng minh đường chuyển tiếp.

```text
Node 3 (Ra‑01SH) ── hop 1 ──▶ Node 2 (WB26 relay) ── hop 2 ──▶ Gateway 1
```

Trong bài thử mất relay, gateway loại gói đi thẳng số 740. Sau khi phục hồi vai trò relay, gateway mới chấp nhận bản chuyển tiếp của gói đó. Dùng log này khi demo trên bàn. Để tái hiện tuyến trong môi trường thực, bố trí đường RF sao cho Node 3 chỉ tới được Relay 2, rồi xác nhận `hops=2` cùng dấu vết gói trên hai cổng log.

## 5. Chạy đo RF riêng

Dừng mọi chương trình đang dùng COM10, COM12 hoặc COM19 rồi mở PowerShell tại thư mục `Node1_GateWays`. Chọn một thư mục kết quả mới cho mỗi ca.

```powershell
python bench/measure_rf.py --output Task6/ca_do_moi --observe-seconds 125 --samples-per-node 2
```

Để chạy ca 24 giờ, chọn `--observe-seconds 86400 --samples-per-node 0`. Giữ nguồn USB và đường truyền ổn định trong ca đo. Các bước đánh giá còn thiếu và số đo tham chiếu nằm trong [ma trận nghiệm thu](Ma_tran_nghiem_thu.md) và [báo cáo đo](../Task6/Bao_cao_do.txt).

## Kiểm chứng lại ngày 23/12/2026

Xem [kết quả SAMPLE trên hai node](../../demo/2026-12-23/Ket_qua_SAMPLE_2_node.json) và [log gói 588](../../demo/2026-12-23/Log_goi_588.txt). Lượt này gateway nhận DATA có src=3, tx=2 và hops=2. COM12 chưa xuất hiện, nên đối chiếu Node 3 qua COM19 và khung RF tại gateway. Tuyến thử được xóa sau khi kết thúc.
