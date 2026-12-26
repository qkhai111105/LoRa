# Giao thức và tập lệnh LoRa dùng chung

Platform dùng API HTTP `v1` giữa server và gateway, và khung nhị phân LMv2 giữa gateway và node. Gateway nhận cùng cấu trúc lệnh cho mọi node tương thích. Mỗi node xác thực lệnh và diễn giải cùng mã thao tác, dù radio đi qua UART của WB26 hay SPI của Ra‑01SH.

## Lệnh từ server

Gửi JSON tới `POST /api/v1/commands`. `node_id` là số nguyên trong khoảng 2–15. Gateway chỉ phát lệnh tới node đã được cấp cấu hình và đăng ký. Tên lệnh trong JSON chấp nhận chữ hoa hoặc chữ thường.

| Lệnh | Mã thao tác RF | Giá trị `value` | Chức năng |
|---|---:|---|---|
| `INTERVAL` | `2` | Số nguyên từ 5.000 đến 3.600.000 ms | Cấu hình chu kỳ đo |
| `SAMPLE` | `3` | Bỏ qua hoặc `null` | Yêu cầu node lấy mẫu ngay |
| `STATUS` | `5` | Bỏ qua hoặc `null` | Kiểm tra phản hồi và trạng thái node |

```json
{"node_id": 2, "command": "SAMPLE"}
```

```json
{"node_id": 3, "command": "INTERVAL", "value": 60000}
```

`common.normalize_command(node_id, command, value=None)` kiểm tra kiểu và phạm vi, chuẩn hóa tên và trả `node_id`, `command`, `value`, `code`. Trường `code` là mã thao tác bên trong gói `CONTROL`. Mã loại gói `CONTROL` là `7`. Dùng `common.to_cli(command)` để chuyển yêu cầu đã chuẩn hóa thành đầu vào của gateway hiện tại, chẳng hạn `SAMPLE 2` hoặc `INTERVAL 3 60000`.

Server cấp `id` cho yêu cầu. ID này đi theo trạng thái yêu cầu trên server. Trên LoRa, gateway kiểm tra node online và đối chiếu theo ID node, phiên và số thứ tự gói. Sau khi node xử lý, ACK hợp lệ có trạng thái `0` xác nhận thành công. Với `SAMPLE` và `STATUS`, gateway còn chờ gói dữ liệu hợp lệ của đúng phiên node, nhận sau lúc phát lệnh và có số thứ tự lớn hơn số thứ tự của gói ACK phát từ node. Gói DATA chưa mang ID yêu cầu riêng, vì vậy phép đối chiếu dùng thứ tự gói trong phiên.

`GET /api/v1/topology` trả `fresh` cho mỗi bản trạng thái gateway. `GET /api/v1/nodes` trả `status_fresh` cho trạng thái node đọc từ bản tin này. Sau 25 giây kể từ thời điểm gateway lập bản tin, server trả `online` và `joining` bằng `null` để thể hiện trạng thái chưa biết. Dashboard giữ bản đo cuối đã lưu và chỉ hiện các liên kết từ gateway đang cập nhật.

## Khung nhị phân LMv2

Số nguyên nhiều byte dùng big endian. Tổng chiều dài là `52 + N` byte, với `N` từ 0 đến 190. Giới hạn khung là 242 byte.

| Offset byte | Độ dài | Nội dung |
|---:|---:|---|
| 0 | 2 | Magic `LM` |
| 2 | 1 | Phiên bản vô tuyến `2` |
| 3 | 2 | Network ID, cấu hình bench `0x2601` |
| 5 | 1 | Bộ mã `1`, AES‑128‑CCM với thẻ 8 byte |
| 6 | 2 | ID thiết bị phát chặng hiện tại |
| 8 | 8 | Nonce phiên khởi động của thiết bị phát chặng |
| 16 | 3 | Bộ đếm phát của thiết bị phát chặng |
| 19 | 2 | ID nguồn ban đầu |
| 21 | 2 | ID đích cuối, `0xFFFF` cho quảng bá |
| 23 | 8 | Nonce phiên khởi động của nguồn |
| 31 | 3 | Số thứ tự của gói tại nguồn |
| 34 | 1 | Loại gói |
| 35 | 1 | Cờ ứng dụng `0` hoặc `1` |
| 36 | 1 | TTL từ 1 đến 6 |
| 37 | 1 | Số lượt chuyển tiếp đã thực hiện |
| 38 | 2 | ID chặng kế tiếp hoặc `0xFFFF` |
| 40 | 1 | Lượt gửi `0`, `1` hoặc `2` |
| 41 | 1 | Độ dài payload `N` |
| 42 | `N` | Payload mã hóa trên chặng |
| `42 + N` | 8 | Thẻ xác thực AES‑CCM của chặng |
| `50 + N` | 2 | CRC‑16/CCITT‑FALSE trên khung tới hết thẻ |

Gateway tính số chặng quan sát từ trường lượt chuyển tiếp cộng 1. CRC phát hiện hỏng gói. AES‑CCM xác thực tiêu đề và payload theo khóa mạng. Nonce lớp chặng gồm ID thiết bị phát 2 byte, nonce phiên 8 byte và bộ đếm 3 byte. Các gói ứng dụng từ `JOIN` đến `HEARTBEAT` còn được bảo vệ đầu cuối bằng khóa riêng của node và gateway. Nonce lớp ứng dụng gồm ID nguồn 2 byte, nonce phiên nguồn 8 byte và số thứ tự nguồn 3 byte. Payload ứng dụng tối đa 182 byte sau khi dành chỗ cho thẻ đầu cuối.

| Loại | Mã | Trạng thái trong LMv2 |
|---|---:|---|
| `JOIN`, `CHALLENGE`, `CONFIRM`, `ACCEPT` | 1–4 | Đăng ký phiên, xác thực node, cấp chu kỳ ban đầu |
| `DATA` | 5 | Dữ liệu cảm biến đã xác thực |
| `ACK` | 6 | Trả kết quả lệnh hoặc xác nhận gói dữ liệu |
| `CONTROL` | 7 | Điều khiển và cấu hình node |
| `HEARTBEAT` | 8 | Báo trạng thái và láng giềng |
| `LEAVE` | 9 | Mã dự trữ |
| `HELLO` | 10 | Khám phá láng giềng trực tiếp với TTL bằng 1 |

Cấu hình chu kỳ là thao tác `INTERVAL` trong `CONTROL`. Định tuyến sử dụng chặng kế tiếp, TTL, `HELLO` và học tuyến ngược từ các gói đã xác thực. OTA là hạng mục mở rộng. Phần điều khiển lõi hiện còn mã `4` cho chế độ ngủ và mã `6` cho chọn vai trò, trong khi API server hiện cho phép 3 lệnh ở bảng đầu tài liệu.

### Payload ứng dụng

- `CONTROL` gồm gateway epoch 8 byte, nonce phiên node đích 8 byte, mã thao tác 1 byte và tham số 4 byte.
- `ACK` gồm gateway epoch 8 byte, nonce phiên nguồn được xác nhận 8 byte, số thứ tự gói được xác nhận 3 byte, trạng thái 1 byte và vùng dự trữ 2 byte.
- Payload `DATA` nhiệt độ dài 27 byte. Các trường lần lượt là gateway epoch 8 byte, uptime 4 byte, nhiệt độ bên trong chip theo 1/100 °C có dấu 4 byte, VDDA theo mV 2 byte, vùng dự trữ 2 byte, ADC nhiệt 2 byte, ADC tham chiếu 2 byte, cờ hợp lệ 1 byte, vai trò 1 byte và mã lỗi cảm biến 1 byte.

## Dùng thư viện và thêm module

```python
from common import decode_packet, encode_packet, load_lmv2, normalize_command, to_cli

command = normalize_command(3, "sample")
gateway_line = to_cli(command)


def round_trip(key, message):
    frame = encode_packet(key, message)
    return decode_packet(key, message.net, frame)


Message = load_lmv2().Message
```

`app/common.py` gọi thư viện codec trong thư mục `app/lmv2/host` của gateway. Hàm giải mã kiểm tra độ dài, CRC, phiên bản, Network ID và xác thực AES‑CCM. Khóa thật lấy từ cấu hình cấp phát của mạng tại nơi tích hợp. [Mã nguồn codec](../app/lmv2/host/protocol.py)

WB26 nhận khung LMv2 qua UART dạng hex và tạo lớp bao RF của modem. Adapter Ra‑01SH qua SPI đóng và tách lớp bao đã đo được, gồm `0x68`, địa chỉ quảng bá 8 byte `0xFF`, khung LMv2, rồi `0xFF`. Các phép thử phần cứng dùng 922 MHz, SF7 và BW125 kHz. Adapter mới cần khớp thông số RF và lớp bao của gateway, đồng thời chuyển chính xác khung LMv2 vào lõi node. Sau đó cấp ID riêng, Network ID và khóa trước khi thử `JOIN`, `STATUS`, `SAMPLE` và `INTERVAL`.

API HTTP và định dạng RF có phiên bản riêng. Thay đổi tuỳ chọn ở API nên giữ dạng yêu cầu đang được triển khai. Thay đổi ý nghĩa trường hoặc bố cục RF cần phiên bản khung mới và triển khai đồng bộ ở gateway, node và relay. Codec hiện tại từ chối mã phiên bản RF ngoài LMv2. ID hợp lệ theo dạng khung là 1–15, với danh sách được cấp cấu hình do gateway quản lý.
