# Tích hợp gateway với server IoT qua HTTP

## Luồng dữ liệu

```text
WB26 + STM32 hoặc Ra-01SH + STM32
              ↕ LoRa LMv2
        WB26 + chương trình gateway trên PC
              ↕ Hàng đợi SQLite + HTTP JSON
        Server IoT ↔ Dashboard hoặc ứng dụng
```

Trên máy thử, `Node1_GateWays\Chay_Gateway.cmd` mở gateway và server HTTP tại `127.0.0.1:8765`. Đây là cấu hình đã dùng để kiểm tra truyền nhận hai chiều và lưu đệm khi server gián đoạn. Khi có server đích triển khai hợp đồng dưới đây, chạy riêng `python Node1_GateWays/app/bridge.py --port COM10 --server https://iot.example.test --gateway-id gateway-1` từ thư mục gốc rồi thay tên miền ví dụ bằng địa chỉ thật. HTTP/REST là giao diện triển khai của prototype. Hệ thống MQTT có thể dùng một dịch vụ tích hợp để đọc sự kiện HTTP, ánh xạ sang topic và gửi lệnh qua API.

## Hợp đồng gateway với server

| Phương thức và đường dẫn | Dữ liệu và quy ước |
|---|---|
| `POST /api/v1/events` | Nhận sự kiện có `event_id`, `gateway_id`, `type`, `timestamp`, `data`. Dùng `event_id` duy nhất để lưu một lần ngay cả khi gateway gửi lại. |
| `POST /api/v1/commands/claim` | Gateway gửi `gateway_id` và `limit`. Server trả đối tượng `commands` chứa mảng lệnh thuộc gateway đó. |
| `POST /api/v1/commands/{id}/result` | Gateway trả kết quả của ID đã nhận. Server chấp nhận báo lại cùng kết quả và gắn với đúng gateway. |
| `POST /api/v1/commands` | Ứng dụng gửi `node_id`, `command`, `value` khi cần, và `request_id` duy nhất để gửi lại yêu cầu an toàn. Server cấp ID lệnh. |
| `GET /api/v1/commands/{id}` | Xem trạng thái và kết quả thực thi. |
| `GET /api/v1/nodes`, `GET /api/v1/topology`, `GET /api/v1/events?limit=50` | Xem bản đo gần nhất, topology và sự kiện. |

Ví dụ gửi yêu cầu đo trên node 3 qua PowerShell.

```powershell
$body = @{ node_id = 3; command = 'SAMPLE'; request_id = [guid]::NewGuid().ToString('N') }
$response = Invoke-RestMethod -Uri 'http://127.0.0.1:8765/api/v1/commands' -Method Post `
  -ContentType 'application/json' -Body ($body | ConvertTo-Json)
Invoke-RestMethod -Uri "http://127.0.0.1:8765/api/v1/commands/$($response.id)"
```

Lệnh `SAMPLE` hoàn tất khi gateway nhận ACK xác thực và đối chiếu được bản đo mới. `delivery_unknown` nghĩa là gateway dừng khi chưa lưu được kết quả, nên ứng dụng cần đọc lại trạng thái node trước khi quyết định gửi yêu cầu mới. Khi triển khai trên mạng dùng chung, server cần TLS và phân quyền giữa gateway, ứng dụng đọc và ứng dụng điều khiển. Bản server đi kèm chỉ lắng nghe trên máy thử.

Định dạng gói trên LoRa nằm trong [đặc tả LMv2](Protocol.md). Chi tiết trường HTTP và quy tắc đối chiếu căn cứ theo `server.py` và `cloud_sync.py` của bộ nguồn bàn giao.
