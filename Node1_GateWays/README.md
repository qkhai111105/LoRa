# Node 1 · Gateway WB26 + PC

Gateway ID **1** chạy Python trên PC và giao tiếp với WB26 qua UART 9600 baud. Gateway điều phối Node 2 và Node 3, lưu sự kiện và phục vụ dashboard cục bộ.

Sau khi cài thư viện và cấp cấu hình mạng, chạy từ thư mục gốc repo. Đổi `COM10` theo cổng WB26 thực tế.

```powershell
.\Node1_GateWays\Chay_Gateway.cmd --port COM10
```

[Chay_Gateway.cmd](Chay_Gateway.cmd) khởi động cả ứng dụng. Thư mục [app](app/) chứa các phần PC cần để chạy cùng nhau.

| Thành phần | Vai trò |
|---|---|
| `launch.py` | Khởi động tiến trình gateway và web server. |
| `bridge.py`, `radio_adapter.py`, `wb26.py`, `lmv2/host/` | Trao đổi qua cổng COM, giải mã LMv2, quản lý node và nhận phản hồi. |
| `cloud_sync.py`, `server.py`, `dashboard.html` | Lưu và đồng bộ dữ liệu, phục vụ API và giao diện gửi lệnh. |

Dashboard hiển thị tối đa sáu mẫu nhiệt độ hợp lệ gần nhất, liên kết Mesh và lịch sử ACK. [Hướng dẫn cài đặt](../Huong_dan_build_va_nap.md) · [Kết quả phần cứng](../Ket_qua_phan_cung/README.md)
