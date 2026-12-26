# Hệ thống LoRa Mesh LMv2

Gateway WB26 + PC thu nhiệt độ chip STM32 và gửi lệnh chung đến hai node. Node 2 (STM32C562 + WB26) có thể chuyển tiếp dữ liệu từ Node 3 (STM32L476 + Ra‑01SH). Hệ thống truyền qua LoRa Private và sử dụng giao thức ứng dụng LMv2 của dự án.

```text
Node 3 · STM32L476 + Ra‑01SH
          ↓ LoRa
Node 2 · STM32C562 + WB26 · relay
          ↓ LoRa
Gateway 1 · WB26 + PC → SQLite → HTTP server → dashboard
```

## Bắt đầu

- **Không có phần cứng.** Mở [mục demo](demo/README.md) để xem ảnh giao diện, kết quả `SAMPLE` trên cả hai node và log gói 588 qua hai chặng.
- **Có phần cứng.** Dùng [hướng dẫn build và nạp](Huong_dan_build_va_nap.md) để tạo cấu hình cục bộ, build hai firmware, nạp qua ST‑LINK rồi chạy [Chay_Demo.cmd](Chay_Demo.cmd).

## Cấu trúc thư mục

| Thư mục | Nội dung |
|---|---|
| [LoRa_Platform_Task4_7](LoRa_Platform_Task4_7/) | Gateway PC, dashboard, server HTTP, cầu nối SQLite, công cụ đo RF và kiểm thử Python |
| [Task3_LoRa_Mesh_29-11-2026](Task3_LoRa_Mesh_29-11-2026/) | Firmware STM32C562 + WB26, lõi LMv2 trên PC, công cụ cấp cấu hình cục bộ và mô phỏng |
| [Ra01H_WB26_Gateway](Ra01H_WB26_Gateway/) | Firmware STM32L476 + Ra‑01SH trong `node/` và chương trình chẩn đoán radio của gateway |
| [Bao_cao](Bao_cao/) | Báo cáo tổng hợp, báo cáo theo task, hướng dẫn kỹ thuật và phiếu bàn giao |
| [Tai_lieu_hang](Tai_lieu_hang/) | Danh mục tài liệu gốc để đối chiếu phần cứng, lệnh AT và thư viện |
| [demo](demo/) | Ảnh, số đo, log và hướng dẫn xem lại theo ngày |

Giữ các thư mục mã nguồn cùng cấp để gateway tìm thấy adapter radio và lõi LMv2. Cấu hình thật và firmware nạp sẵn của mạng phòng thử được lưu riêng. Lệnh cấp cấu hình trong hướng dẫn tạo khóa cục bộ mới cho gateway và hai firmware cùng mạng.

[Đặc tả LMv2](LoRa_Platform_Task4_7/docs/Protocol.md) · [Kịch bản trình diễn trực tiếp](LoRa_Platform_Task4_7/docs/Kich_ban_demo.md) · [Ma trận nghiệm thu](LoRa_Platform_Task4_7/docs/Ma_tran_nghiem_thu.md)
