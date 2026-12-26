# Hệ thống LoRa Mesh LMv2

Bộ demo gồm **một gateway WB26 + PC và hai node STM32**. Gateway hiển thị nhiệt độ bên trong chip STM32 và gửi lệnh `SAMPLE` đến từng node. Hai node dùng firmware riêng cho từng bo mạch và trao đổi dữ liệu qua LoRa Private bằng giao thức LMv2.

## Mã nguồn theo thiết bị

| Thiết bị | Thư mục | Chương trình hoặc tệp nạp |
|---|---|---|
| **Gateway 1** · WB26 + PC | [Node1_GateWays](Node1_GateWays/) | [Chay_Gateway.cmd](Node1_GateWays/Chay_Gateway.cmd) mở chương trình gateway và dashboard trên PC. |
| **Node 2** · NUCLEO‑C562RE + WB26, chuyển tiếp | [Node2](Node2/) | [Build.ps1](Node2/Build.ps1) tạo `STM32C562_Node2_Relay_WB26.hex`. |
| **Node 3** · NUCLEO‑L476RG + Ra‑01SH, đo nhiệt độ | [Node3](Node3/) | [Build.ps1](Node3/Build.ps1) tạo `STM32L476_Node3_Ra01SH.elf`. |

## Chạy trên phần cứng

1. Đấu nối và gắn anten. Cài công cụ build, sau đó chạy `python tools/provision.py` một lần để gateway và hai node dùng chung cấu hình mạng. [Hướng dẫn đấu nối](Bao_cao/Huong_dan_ky_thuat_module_LoRa_WB25_WB26_Ra01SH.pdf) · [Hướng dẫn build và nạp](Huong_dan_build_va_nap.md)
2. Build riêng từng node và nạp đúng tệp trong thư mục `build/` của node đó qua ST‑LINK. Giữ các tệp nạp và cấu hình mạng trên máy.
3. Cắm WB26 gateway vào PC rồi chạy `.\Node1_GateWays\Chay_Gateway.cmd --port COM10` trong PowerShell. Thay `COM10` bằng cổng thực tế. Chọn từng node và gửi `SAMPLE` để kiểm tra ACK và số đo mới. [Dashboard cục bộ](http://127.0.0.1:8765/) · [Kịch bản kiểm thử](Node1_GateWays/docs/Kich_ban_demo.md)

Để thêm node dùng cùng loại radio, xem cách cấp ID, build firmware riêng và xác nhận bằng `SAMPLE`. [Hướng dẫn thêm node LoRa](Tai_Lieu/Huong_dan_them_node_LoRa.md)

## Kết quả kiểm thử

Ngày 23/12/2026, cả hai node trả ACK và nhiệt độ khi nhận `SAMPLE`. Trong lượt kiểm thử relay, gói **588** đi qua hai chặng theo tuyến **Node 3 → Node 2 → Gateway 1**. [Kết quả SAMPLE](Ket_qua_phan_cung/2026-12-23/Ket_qua_SAMPLE_2_node.json) · [Log gói 588](Ket_qua_phan_cung/2026-12-23/Log_goi_588.txt) · [Ma trận nghiệm thu](Node1_GateWays/docs/Ma_tran_nghiem_thu.md)

## Báo cáo và tài liệu

- Báo cáo hệ thống, sơ đồ đấu nối và hướng dẫn lệnh AT WB26. [Bao_cao](Bao_cao/) · [PDF lệnh AT WB26](Bao_cao/Huong_dan_lenh_AT_WB26.pdf)
- Tên tài liệu, phiên bản và đường dẫn nguồn từ hãng phần cứng và thư viện. [Tai_Lieu](Tai_Lieu/)
- Định dạng gói và cơ chế gửi lệnh, nhận ACK và chuyển tiếp. [Đặc tả LMv2](Node1_GateWays/docs/Protocol.md)
