# Kết quả kiểm thử phần cứng

Các tệp theo ngày ghi lại những lượt thử với gateway WB26 + PC và các node STM32. Xem cách chuẩn bị thiết bị và đối chiếu bản đo mới trong [kịch bản kiểm thử phần cứng](../Node1_GateWays/docs/Kich_ban_demo.md).

## Kết quả theo ngày

| Ngày | Ca thử | Kết quả | Bằng chứng |
|---|---|---|---|
| 23/12/2026 | Cùng lệnh `SAMPLE` cho hai node | Node 2 và Node 3 đều trả `ACK` mã 0. Nhiệt độ chip lần lượt là **26,73 °C** và **31,15 °C**. | [Kết quả](2026-12-23/Ket_qua_SAMPLE_2_node.json) · [Log RF](2026-12-23/RF_SAMPLE_2_node.jsonl) |
| 23/12/2026 | Mesh hai chặng qua relay | Gói **588** đi theo tuyến **Node 3 → Node 2 → Gateway 1**. Gateway ghi `hops=2` và nhiệt độ chip **30,86 °C**. | [Đối chiếu gói 588](2026-12-23/Log_goi_588.txt) · [Kết quả](2026-12-23/Ket_qua_Mesh_2_chang.json) · [Log RF](2026-12-23/RF_Mesh_2_chang.jsonl) |
| 15/12/2026 | Đo RF và phục hồi HTTP cục bộ | Phiên RF một chặng ghi **369/369 gói** trong khoảng **3 giờ 07 phút**, có truyền lại. Bài thử HTTP ghi nhận dữ liệu đồng bộ sau khi mở lại server. | [Tóm tắt RF](2026-12-15/summary.json) · [CSV](2026-12-15/packets.csv) · [Log HTTP](2026-12-15/Gateway_HTTP_15-12-2026.jsonl) |
| 15/12/2026 | Kiểm tra công cụ đo RF | Đối chiếu mỗi node một lượt gửi và một lượt nhận hợp lệ. | [Kết quả](2026-12-15/Kiem_tra_cong_cu_do/Kiem_tra_cong_cu_do_15-12-2026.json) · [RSSI/SNR](2026-12-15/Kiem_tra_cong_cu_do/RSSI_SNR.csv) |
| 11/12/2026 | Thử relay trước lần chạy lại | Log ghi các sự kiện của bài thử tuyến hai chặng qua Node 2. | [Log tuyến](2026-12-11/Mesh_2_chang_11-12-2026.jsonl) |
| 23/11/2026 | Đọc nhiệt độ qua hai WB26 | Thu **27 mẫu hợp lệ**. Nhiệt độ chip từ **27,74 đến 28,01 °C**, chu kỳ lấy mẫu **5 giây**. | [Kết quả](2026-11-23/Ket_qua_kiem_thu_nhiet_do.txt) · [CSV](2026-11-23/Du_lieu_nhiet_do_kiem_thu.csv) · [Biểu đồ](2026-11-23/Ket_qua_chay_thu_Task2_27_mau.png) |

![Ảnh giao diện chạy thật ngày 23/11/2026](2026-11-23/Anh_giao_dien_chay_thu_154754.png)

Khi trình bày, mở kết quả `SAMPLE` trước để chỉ hai node cùng hiểu một lệnh. Sau đó mở log gói 588. `src=3` là node tạo dữ liệu, `tx=2` là node phát ở chặng cuối và `dst=1` là gateway. Lượt đó đối chiếu log UART của Node 3 với khung RF tại gateway vì COM12 của Node 2 chưa xuất hiện.

Trong bản công khai, một số DevEUI được thay bằng mã dạng `[DevEUI-N]` và đường dẫn cục bộ được rút gọn. Số đo, số gói và thông tin các chặng được giữ theo log đã ghi.
