# Node 1 · Gateway WB26 + PC

Gateway ID **1** chạy Python trên PC. WB26 dùng UART 9600 baud để gửi và nhận khung LoRa. Chương trình điều phối Node 2 và Node 3, lưu sự kiện và phục vụ dashboard cục bộ.

| Chế độ | Cách chạy từ thư mục gốc |
|---|---|
| **Có phần cứng** | Chạy `Chay_Demo.cmd --port COM10`. Đổi COM10 theo cổng WB26 thực tế. |
| **Xem dữ liệu đã ghi** | Chạy `Xem_Demo.cmd`. Dashboard dùng tệp JSON và JSONL ngày 23/12/2026, hiển thị nhiệt độ, ACK và tuyến hai chặng. |

`launch.py` mở chương trình gateway và web server. Hai chế độ dùng chung bảng node, liên kết Mesh, biểu đồ nhiệt độ và lịch sử ACK. Khi chạy thật, biểu đồ cập nhật tối đa sáu mẫu gần nhất và giữ form gửi lệnh. Lõi giao thức LMv2 ở `lmv2/host`. Xem [hướng dẫn cài đặt](../Huong_dan_build_va_nap.md) và [kết quả demo](../demo/README.md).
