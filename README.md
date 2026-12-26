# Hệ thống LoRa Mesh LMv2

Bản bàn giao phần cứng gồm gateway WB26 + PC và hai node RF. Gateway chạy ứng dụng Python trên PC để thu nhiệt độ chip STM32 và gửi lệnh. Hai firmware STM32 được build riêng cho đúng bo mạch và dùng cùng giao thức LMv2 qua LoRa Private.

```text
Node 3 · STM32L476 + Ra‑01SH
          ↓ LoRa
Node 2 · STM32C562 + WB26 · relay
          ↓ LoRa
Gateway 1 · WB26 + PC → SQLite → HTTP server → dashboard
```

## Mã nguồn theo thiết bị

| ID và vai trò | Thư mục mã nguồn | Cách chạy hoặc build |
|---|---|---|
| **1 · Gateway WB26 + PC** | [Node1_GateWays](Node1_GateWays/) | [Chay_Gateway.cmd](Node1_GateWays/Chay_Gateway.cmd) chạy gateway và mở dashboard. |
| **2 · Node relay STM32C562RE + WB26** | [Node2](Node2/) | [Build.ps1](Node2/Build.ps1) tạo `build/STM32C562_Node2_Relay_WB26.hex`. |
| **3 · Node đo STM32L476RG + Ra‑01SH** | [Node3](Node3/) | [Build.ps1](Node3/Build.ps1) tạo `build/STM32L476_Node3_Ra01SH.elf`. |

Tạo cấu hình cục bộ một lần để gateway và hai node dùng cùng tham số mạng, sau đó build và nạp đúng tệp cho từng STM32. Tệp nạp gốc của bàn thử chứa khóa mạng. Hai script build sinh tệp nạp từ cấu hình riêng trên máy bạn. [Hướng dẫn build và nạp](Huong_dan_build_va_nap.md)

## Kết quả và tài liệu

- Đối chiếu `SAMPLE` ở cả hai node và tuyến hai chặng của gói 588 bằng dữ liệu RF đã thu. [Kết quả phần cứng](Ket_qua_phan_cung/README.md)
- Xem thông số phần cứng, cách triển khai và lệnh AT đã dùng với WB26. [Báo cáo](Bao_cao/) · [Hướng dẫn lệnh AT](Bao_cao/Huong_dan_lenh_AT_WB26.pdf) · [Tài liệu hãng](Tai_lieu_hang/)
- Xem định dạng gói, cách chạy kiểm thử và phạm vi đã kiểm chứng. [Đặc tả LMv2](Node1_GateWays/docs/Protocol.md) · [Kịch bản kiểm thử phần cứng](Node1_GateWays/docs/Kich_ban_demo.md) · [Ma trận nghiệm thu](Node1_GateWays/docs/Ma_tran_nghiem_thu.md)
