# Hệ thống LoRa Mesh LMv2

Mô hình demo gồm **ba thiết bị có ID riêng**, với một gateway và hai node RF. Gateway chạy ứng dụng Python trên PC để thu nhiệt độ chip STM32 và gửi lệnh. Mỗi node STM32 có mã nguồn và tệp firmware riêng cho đúng bo mạch. Hai firmware cùng dùng giao thức LMv2 để trao đổi dữ liệu qua LoRa Private.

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
| **1 · Gateway WB26 + PC** | [Node1_GateWays](Node1_GateWays/) | [Chay_Demo.cmd](Chay_Demo.cmd) chạy gateway thật. [Xem_Demo.cmd](Xem_Demo.cmd) mở dữ liệu đã ghi. |
| **2 · Node relay STM32C562RE + WB26** | [Node2](Node2/) | [Build.ps1](Node2/Build.ps1) tạo `build/STM32C562_Node2_Relay_WB26.hex`. |
| **3 · Node đo STM32L476RG + Ra‑01SH** | [Node3](Node3/) | [Build.ps1](Node3/Build.ps1) tạo `build/STM32L476_Node3_Ra01SH.elf`. |

Tạo cấu hình cục bộ một lần để gateway và hai node dùng cùng tham số mạng, sau đó build và nạp đúng tệp cho từng STM32. [Hướng dẫn build và nạp](Huong_dan_build_va_nap.md)

## Demo và tài liệu

- Chạy [Xem_Demo.cmd](Xem_Demo.cmd) trên Windows để mở dashboard xem lại ngày 23/12/2026. Xem biểu đồ nhiệt độ của hai node, lịch sử `SAMPLE` và tuyến hai chặng của gói 588 mà không cần cắm thiết bị. [Ảnh dashboard và dữ liệu gốc](demo/README.md)
- Xem thông số phần cứng, cách triển khai và kết quả đo. [Báo cáo](Bao_cao/) · [Tài liệu hãng](Tai_lieu_hang/)
- Xem định dạng gói, các bước thử nghiệm và phạm vi đã kiểm chứng. [Đặc tả LMv2](Node1_GateWays/docs/Protocol.md) · [Kịch bản trình diễn](Node1_GateWays/docs/Kich_ban_demo.md) · [Ma trận nghiệm thu](Node1_GateWays/docs/Ma_tran_nghiem_thu.md)
