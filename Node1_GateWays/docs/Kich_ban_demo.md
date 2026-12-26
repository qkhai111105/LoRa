# Kịch bản kiểm thử LoRa Mesh trên phần cứng

## 1. Chuẩn bị và khởi động

Clone toàn bộ repo. Tạo cấu hình và nạp hai firmware theo [hướng dẫn build và nạp](../../Huong_dan_build_va_nap.md). Cắm anten vào các radio trước khi chạy. Đóng Hercules hoặc ứng dụng terminal đang giữ cổng COM của WB26. Các lượt đo trước được lưu trong [kết quả phần cứng](../../Ket_qua_phan_cung/README.md).

| Vai trò | Thiết bị và cổng trên máy thử |
|---|---|
| Gateway 1 | WB26 + PC, COM10 ở 9600 baud |
| Node 2 và relay | STM32C562RE + WB26. COM12 ở 115200 baud cho log STM32 |
| Node 3 | STM32L476RG + Ra‑01SH. COM19 ở 115200 baud cho log STM32 |

Mở [Chay_Gateway.cmd](../Chay_Gateway.cmd). Dashboard mặc định ở [localhost cổng 8765](http://127.0.0.1:8765/). Chờ cả hai node đăng ký và có bản đo mới. Khi thay cổng USB, kiểm tra Device Manager rồi chạy `.\Node1_GateWays\Chay_Gateway.cmd --port COMx` từ thư mục gốc, với `COMx` là cổng WB26 thực tế.

Luồng gửi số đo như sau.

```text
STM32 đọc nhiệt độ chip → radio node → LoRa RF → WB26 gateway
  → PC giải mã và xác thực LMv2 → hàng đợi SQLite → HTTP server → dashboard
```

Luồng điều khiển đi từ dashboard đến server, gateway và radio của node. Sau khi thực thi, node gửi ACK trở lại gateway rồi dashboard hiển thị kết quả. Khi chạy cấu hình thường, số hop có thể là 1 nếu gateway nhận trực tiếp.

Dashboard tự cập nhật tối đa sáu mẫu hợp lệ gần nhất, kèm số gói, thời gian và số chặng nhận được.

## 2. Kiểm tra tập lệnh chung

| Bước | Thao tác | Tiêu chí quan sát |
|---|---|---|
| 1 | Chọn Node 2, gửi `SAMPLE`. | Lịch sử có ACK và bản đo mới của Node 2. |
| 2 | Giữ `SAMPLE`, đổi mục tiêu sang Node 3. | Cùng thao tác trên dashboard, ACK và bản đo đổi sang Node 3. |
| 3 | Gửi `STATUS` cho từng node. | ACK đúng node, trạng thái và dữ liệu mới hiện khi nhận đủ. Có thể phải chờ lâu hơn thời gian nhận ACK. |
| 4 | Gửi `INTERVAL` cho Node 2 với giá trị `65000`. | ACK thành công, chu kỳ cấu hình là 65 giây. Có thể quan sát thêm hai bản đo định kỳ để đối chiếu. |

Có thể xem trực tiếp API tại [nodes](http://127.0.0.1:8765/api/v1/nodes) và [topology](http://127.0.0.1:8765/api/v1/topology). [Kết quả SAMPLE ngày 23/12](../../Ket_qua_phan_cung/2026-12-23/Ket_qua_SAMPLE_2_node.json)

## 3. Kiểm tra lưu đệm khi server tạm dừng

Dừng bản chạy một cửa sổ bằng `Ctrl+C` trước khi tách server và gateway. Mở hai cửa sổ PowerShell ở thư mục `Node1_GateWays/app` và chạy lần lượt hai lệnh bên dưới. Dữ liệu kiểm thử dùng thư mục riêng `data/demo_outage`.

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

## 4. Kiểm tra tuyến Mesh hai chặng

Trong [log RF ngày 11/12](../../Ket_qua_phan_cung/2026-12-11/Mesh_2_chang_11-12-2026.jsonl), gói `DATA` số 739 xuất phát từ Node 3. Log nguồn và relay dùng cùng số gói. Gateway nhận gói có chặng phát cuối là Relay 2 và thống kê tuyến là hai hop. Bài thử cấu hình tuyến chỉ định và loại gói nhận trực tiếp từ Node 3 tại gateway để chứng minh đường chuyển tiếp.

```text
Node 3 (Ra‑01SH) ── hop 1 ──▶ Node 2 (WB26 relay) ── hop 2 ──▶ Gateway 1
```

Trong bài thử mất relay, gateway loại gói đi thẳng số 740. Sau khi phục hồi vai trò relay, gateway mới chấp nhận bản chuyển tiếp của gói đó. Để tái hiện tuyến trên bàn thử, bố trí đường RF sao cho Node 3 chỉ tới được Relay 2, rồi xác nhận `hops=2` cùng dấu vết gói trên hai cổng log.

## Kiểm chứng lại ngày 23/12/2026

Xem [kết quả SAMPLE trên hai node](../../Ket_qua_phan_cung/2026-12-23/Ket_qua_SAMPLE_2_node.json) và [log gói 588](../../Ket_qua_phan_cung/2026-12-23/Log_goi_588.txt). Lượt này gateway nhận DATA có `src=3`, `tx=2` và `hops=2`. COM12 chưa xuất hiện, nên đối chiếu Node 3 qua COM19 và khung RF tại gateway. Tuyến thử được xóa sau khi kết thúc.
