# Demo và kết quả đã ghi

Các tệp theo ngày ghi lại những lần đã chạy trên phần cứng. Bạn có thể mở bảng kết quả và ảnh trực tiếp trên GitHub.

## Mở lại trên dashboard

Trên Windows có Python 3.10 trở lên, chạy [Xem_Demo.cmd](../Xem_Demo.cmd) từ thư mục gốc. Trình duyệt sẽ mở [dashboard xem lại](http://127.0.0.1:8770/) với ba mẫu nhiệt độ, ba phản hồi ACK và tuyến gói 588. Chế độ này chỉ đọc JSON/JSONL đã ghi, không mở cổng COM. Nhấn Ctrl+C để đóng server.

![Dashboard xem lại dữ liệu RF ngày 23/12/2026](2026-12-23/Dashboard_xem_lai_23-12-2026.png)

## Kết quả theo ngày

| Ngày | Ca demo | Kết quả | Bằng chứng |
|---|---|---|---|
| 23/12/2026 | Cùng lệnh `SAMPLE` cho hai node | Node 2 và Node 3 đều trả `ACK` mã 0. Nhiệt độ chip lần lượt là **26,73 °C** và **31,15 °C**. | [Kết quả](2026-12-23/Ket_qua_SAMPLE_2_node.json) · [Log RF](2026-12-23/RF_SAMPLE_2_node.jsonl) |
| 23/12/2026 | Mesh hai chặng qua relay | Gói **588** đi theo tuyến **Node 3 → Node 2 → Gateway 1**. Gateway ghi `hops=2` và nhiệt độ chip **30,86 °C**. | [Đối chiếu gói 588](2026-12-23/Log_goi_588.txt) · [Kết quả](2026-12-23/Ket_qua_Mesh_2_chang.json) · [Log RF](2026-12-23/RF_Mesh_2_chang.jsonl) |
| 15/12/2026 | Đo RF và phục hồi HTTP cục bộ | Phiên RF một chặng ghi **369/369 gói** trong khoảng **3 giờ 07 phút**, có truyền lại. Bài thử HTTP ghi nhận dữ liệu đồng bộ sau khi mở lại server. | [Tóm tắt RF](2026-12-15/summary.json) · [CSV](2026-12-15/packets.csv) · [Log HTTP](2026-12-15/Gateway_HTTP_15-12-2026.jsonl) |
| 11/12/2026 | Thử relay trước lần chạy lại | Log ghi các sự kiện của bài thử tuyến hai chặng qua Node 2. | [Log tuyến](2026-12-11/Mesh_2_chang_11-12-2026.jsonl) |
| 23/11/2026 | Đọc nhiệt độ qua hai WB26 | Thu **27 mẫu hợp lệ**. Nhiệt độ chip từ **27,74 đến 28,01 °C**, chu kỳ lấy mẫu **5 giây**. | [Kết quả](2026-11-23/Ket_qua_kiem_thu_nhiet_do.txt) · [CSV](2026-11-23/Du_lieu_nhiet_do_kiem_thu.csv) · [Biểu đồ](2026-11-23/Ket_qua_chay_thu_Task2_27_mau.png) |

![Ảnh giao diện chạy thật ngày 23/11/2026](2026-11-23/Anh_giao_dien_chay_thu_154754.png)

Khi trình bày, mở kết quả `SAMPLE` trước để chỉ hai node cùng hiểu một lệnh. Sau đó mở log gói 588. `src=3` là node tạo dữ liệu, `tx=2` là node phát ở chặng cuối và `dst=1` là gateway. Lượt đó đối chiếu log UART của Node 3 với khung RF tại gateway vì COM12 của Node 2 chưa xuất hiện.

Trong bản công khai, một số DevEUI được thay bằng mã dạng `[DevEUI-N]` và đường dẫn cục bộ được rút gọn. Số đo, số gói và thông tin các chặng được giữ theo log đã ghi.

## Kiểm tra phần mềm bằng máy tính

Từ thư mục gốc, cài thư viện và tạo cấu hình cục bộ. Hai bộ kiểm thử chạy **43 bài kiểm thử phần mềm** bằng dữ liệu thử hoặc mô phỏng, không cần cổng COM.

```powershell
python -m pip install -r Node1_GateWays/requirements.txt
python tools/provision.py

Push-Location Node1_GateWays
python -m unittest discover -s tests
python -m unittest discover -s lmv2/tests
Pop-Location
```

Kết quả mô phỏng năm node và ba chặng nằm trong [báo cáo mô phỏng](../Node1_GateWays/Task6/Mo_phong_5_node_3_chang.json).
