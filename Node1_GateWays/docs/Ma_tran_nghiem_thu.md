# Ma trận nghiệm thu dự án LoRa Mesh

**Ngày đối chiếu 15/12/2026.** Bản prototype đã truyền dữ liệu và lệnh hai chiều bằng RF giữa một gateway WB26 + PC với hai node thật. Node 2 dùng WB26 + STM32C562RE và có vai trò relay. Node 3 dùng Ra‑01SH + STM32L476RG. Một phép thử riêng đã chứng minh chuyển tiếp RF qua hai chặng. Hồ sơ hiện ở mức bàn giao prototype để demo và tiếp tục nghiệm thu theo đề bài.

Đề bài gốc gồm **Task 1 đến Task 7**. Mục số 8 của tài liệu là Task 7. Phần sản phẩm bàn giao và tiêu chí nghiệm thu nằm ở mục 9 và 10. Nội dung được khôi phục từ bản trích xuất ngày 05/11/2026. [Yêu cầu gốc](Yeu_cau_goc_khoi_phuc.txt)

## Đối chiếu theo hạng mục

| Hạng mục | Đầu ra và kết quả | Việc để đạt yêu cầu đầy đủ |
|---|---|---|
| **Task 1 — WB25 và WB26** | Có báo cáo phân tích, bảng so sánh và đối chiếu lệnh AT theo tài liệu có được. Đã cấu hình và trao đổi RF bằng WB26. [Hướng dẫn kỹ thuật radio](../../Bao_cao/Huong_dan_ky_thuat_module_LoRa_WB25_WB26_Ra01SH.pdf) | Chốt đúng biến thể và firmware WB25, xác nhận phản hồi UART, nêu tập AT còn thiếu tài liệu và tiến hành ghép mạng nếu firmware WB25 hỗ trợ cơ chế RF phù hợp. |
| **Task 2 — End Node** | STM32 đo nhiệt độ chip, đóng gói và gửi qua LoRa. Gateway nhận số đo và gửi lệnh `STATUS`, `SAMPLE`, `INTERVAL` về node. Firmware có kiểm tra gói, ACK, retry và trạng thái ngủ/thức. [Kết quả đo nhiệt độ](../../demo/2026-11-23/Ket_qua_kiem_thu_nhiet_do.txt) · [Hướng dẫn build hai firmware](../../Huong_dan_build_va_nap.md) | Đo chu kỳ ngủ/thức, dòng điện và độ ổn định dài hạn trên phần cứng. |
| **Task 3 — Mesh** | LMv2 có ID node/mạng, next-hop, hop count, TTL, đăng ký, heartbeat, xác thực, chống trùng và retry. Bài thử RF đã chuyển tiếp Node 3 → Relay 2 → Gateway 1 và khôi phục sau khi bật lại vai trò relay. Có test mô phỏng năm node và ba chặng. [Báo cáo tổng hợp](../../Bao_cao/Bao_cao_tong_hop_He_thong_LoRa_Mesh_Cap_nhat.pdf) · [Log hai chặng RF](../../demo/2026-12-23/Log_goi_588.txt) | Thử tối thiểu ba chặng và năm node thật. Dùng tuyến thật hoặc cách ly đường RF trực tiếp trong ca đo. Kiểm tra chuyển tuyến thay thế khi tắt một relay nếu có tuyến dự phòng. |
| **Task 4 — Gateway** | Gateway WB26 + PC xác thực và quản lý node, nhận số đo, lưu SQLite, chuyển qua HTTP API đến server, gửi lệnh xuống node và hiển thị dashboard/topology. Lần kiểm thử mới giữ hai bản đo qua lúc dừng server 8,58 giây và đồng bộ đủ sau 0,44 giây kể từ khi server chạy lại. [Hướng dẫn](../Huong_dan.txt) · [Kết quả gateway ngày 15/12](../../demo/2026-12-15/Gateway_HTTP_15-12-2026.jsonl) | Nếu mở rộng ra mạng ngoài phòng thử, triển khai endpoint HTTP(S) và kiểm thử khi ngắt kết nối Internet thật. OTA là hạng mục mở rộng có điều kiện. |
| **Task 5 — Giao thức chung** | Codec LMv2 và mã lệnh ứng dụng dùng chung trên WB26 + UART và Ra‑01SH + SPI. Đặc tả có loại gói, trường dữ liệu, phiên bản, CRC, xác thực và mẫu API. Điều khiển chung là `STATUS`, `SAMPLE`, `INTERVAL`. Bản prototype dùng đăng ký/heartbeat và timeout để xác định node rời mạng. [Protocol Specification](Protocol.md) | Đối chiếu WB25 và các radio mới qua profile RF, lớp khung và driver. `LEAVE` có mã dự trữ. OTA là phần mở rộng. |
| **Task 6 — Kiểm thử** | Có dữ liệu RF thật, CSV, JSONL và biểu đồ. Phép đo ngắn 156 giây nhận 8/8 gói. Có kết quả RSSI/SNR, độ trễ, goodput, thử node khởi động lại, thử hai chặng và gián đoạn server cục bộ. [Báo cáo RF](../Task6/Bao_cao_do.txt) · [Công cụ đo](../bench/measure_rf.py) | Đo liên tục 24 giờ, tăng số node, đo ngoài trời/vật cản, khảo sát anten, đo dòng TX/RX/Sleep và thử cắt nguồn gateway thật. Chỉ chốt từng ca khi có log hoặc bảng đo tương ứng. |
| **Task 7 — Platform dùng chung** | Có mã nguồn driver/adapter, quản lý node và mesh, codec, lớp HTTP/SQLite, dashboard và log. Việc đổi cảm biến nằm ở lớp MCU. Node mới cần ID riêng, cấu hình RF tương thích và trao đổi đúng khung LMv2. [Hướng dẫn tích hợp node](../Huong_dan.txt) · [Hợp đồng HTTP với server](Tich_hop_HTTP_Cloud.md) | Hoàn thành phép tích hợp WB25 và bàn giao cấu hình server triển khai nếu được giao địa chỉ hoặc yêu cầu xác thực riêng. |

## Kiểm tra theo tiêu chí nghiệm thu

| Tiêu chí mục 10 | Trạng thái kiểm chứng |
|---|---|
| Cấu hình và giao tiếp thành công với WB25 và WB26 | **Đạt WB26.** WB25 chưa có phản hồi UART được xác nhận trong các lượt kiểm tra. |
| Chương trình node gửi/nhận ổn định | **Đã demo hai chiều trên hai node thật.** Dữ liệu dài hạn cần ca 24 giờ. |
| Bộ packet protocol dùng chung | **Đã chạy RF** trên WB26 và Ra‑01SH với LMv2. |
| Ít nhất năm node tham gia hệ thống thử nghiệm | **Đã mô phỏng.** Bàn thử hiện có hai node và một gateway. Để có năm node ngoài gateway, cần thêm ba bộ node. |
| Demo truyền dữ liệu qua tối thiểu ba hop Mesh | **Đã mô phỏng ba hop, đã thử RF hai hop.** Thêm ít nhất một radio làm relay thứ hai để thử riêng ba hop. |
| Phát hiện gói trùng và giới hạn vòng lặp | **Đã có cơ chế và test mô phỏng** cho duplicate và TTL. |
| Phát hiện mất node và phục hồi tuyến ở mức prototype | **Đã có cơ chế.** Đã thử RF tắt/bật vai trò Relay 2 với tuyến hai hop chỉ định. Phục hồi bằng tuyến thay thế được kiểm tra trong mô phỏng. |
| Gateway thu thập dữ liệu và chuyển được lên server | **Đã chạy RF kết hợp server HTTP cục bộ**, gồm kiểm thử gián đoạn server và phát lại từ SQLite. |
| Có số liệu RF, latency, packet loss và công suất | **Đã có số liệu RF, độ trễ và mất gói trên bàn.** Mức phát 2 dBm là giá trị cấu hình. Dòng tiêu thụ và công suất thực cần thiết bị đo. |
| Mã nguồn, tài liệu kỹ thuật, hướng dẫn triển khai | **Có** trong bộ bàn giao, kèm hướng dẫn demo và đường dẫn đến firmware. |

## Ca đo phần cứng cần bổ sung

| Mục tiêu | Điều kiện và số liệu cần ghi |
|---|---|
| **WB25** | Có board đúng biến thể và tài liệu firmware tương ứng. Xác nhận nguồn và UART, lưu lệnh truy vấn cùng bản tin trả lời. Sau đó kiểm tra WB25 ở chế độ hoạt động được tài liệu hỗ trợ. |
| **Năm node và ba chặng** | Cấp năm ID node ngoài gateway. Dành hai node làm relay ở hai chặng trung gian. Đối chiếu cùng ID nguồn, phiên khởi động và số gói tại nguồn, hai relay và gateway. Ghi topology trước và sau khi tắt một relay. |
| **Khoảng cách, vật cản, anten** | Cố định cấu hình RF và số gói ở từng điểm. Ghi vị trí/độ cao anten, vật cản, khoảng cách, tỷ lệ giao gói, RSSI/SNR và độ trễ. |
| **Năng lượng** | Đo dòng DC tại nguồn module hoặc node và ghi rõ điểm đo. Tách TX, RX, Sleep và mức điện áp. Ghi thời lượng từng trạng thái, so sánh chu kỳ bình thường với ca có retry, sau đó ước lượng theo dung lượng pin có ích. |
| **Độ bền và nguồn gateway** | Giữ log đủ 86.400 giây, ghi mốc bất thường và số node hoạt động. Làm ca cắt nguồn gateway riêng, đo thời gian từ cấp điện lại tới khi có dữ liệu mới và kiểm tra các bản còn trong hàng đợi. |

## Kết quả chạy lại ngày 15/12/2026

- Node 2 và Node 3 gửi nhiệt độ chip hợp lệ lên server. Hai bản đo ở cuối ca lần lượt là **22,10 °C** và **31,73 °C**. Đây là nhiệt độ trong chip STM32.
- Qua gateway HTTP, `SAMPLE` có ACK sau **4,235 giây** ở Node 2 và **2,287 giây** ở Node 3. `INTERVAL` cho Node 2 được chấp nhận với chu kỳ **65 giây**, ACK sau **3,374 giây**.
- Trong phép thử `STATUS` ngày 11/12, ACK đến trong **2,73–3,35 giây**. Lệnh hoàn tất khi nhận bản đo mới. Hai thời gian hoàn tất là **5,81 giây** và **48,18 giây**. Lần chạy đầu sau khi bật gateway cần chờ node đăng ký và gửi dữ liệu.
- Lần dừng server 8,58 giây diễn ra tại **server cục bộ**. Gateway duy trì liên lạc RF, lưu hai bản đo vào hàng đợi và đồng bộ lại đủ hai bản, đúng một lần cho mỗi `event_id`.
- Lượt chạy ngắn công cụ đo mới đã đối chiếu được hai lượt phát thật, mỗi node một lượt gửi và một lượt nhận hợp lệ. Công cụ ghi tệp tiến độ và lưu báo cáo khi phiên kết thúc. [Kết quả chạy lại công cụ đo](../Task6/Kiem_tra_cong_cu_do_15-12-2026.json)
- Lượt mô phỏng chạy lại có năm node, một gateway và ba chặng. Lượt này cũng định tuyến qua relay thay thế khi relay số 2 bị tắt trong mô hình. [Kết quả mô phỏng](../Task6/Mo_phong_5_node_3_chang.json)

## Phương án gateway và phạm vi ứng dụng

| Phương án | Phần cứng và chi phí tương đối | Phạm vi |
|---|---|---|
| **LoRa Mesh Gateway đã chọn** | Tận dụng WB26, PC và hai node sẵn có. Mở rộng tuyến cần thêm relay và nguồn cấp tại vị trí đặt relay. | Hỗ trợ LMv2 và truyền nhiều chặng qua node trung gian. Gateway phòng thử dùng một radio và HTTP API. |
| **LoRaWAN Gateway tham chiếu** | Cần concentrator SX1302/SX1303, máy chủ hoặc SBC chạy gateway và Network Server. Chi phí tùy concentrator, máy chủ và kết nối. | Hỗ trợ LoRaWAN nhiều kênh. Phương án này ở mức thiết kế tham chiếu trong bộ bàn giao. |

**Nông nghiệp.** Prototype phù hợp để thử thu thập nhiệt độ, độ ẩm đất hoặc mực nước theo chu kỳ. Chọn cảm biến ngoài theo đối tượng đo. Trước khi triển khai phải khảo sát đường truyền theo vị trí, đo pin theo chu kỳ gửi và đánh giá anten/vỏ hộp trong môi trường lắp đặt.

**IoT công nghiệp.** Có thể thử giám sát trạng thái thiết bị và cảnh báo chậm qua gateway. Cần đo mất gói, độ trễ khi nhiều node gửi đồng thời và khả năng truyền qua thiết bị kim loại, tường hoặc tủ điện. Luồng điều khiển cần tiêu chí thời gian phản hồi, xử lý lệnh hết hạn và cơ chế an toàn riêng cho thiết bị sử dụng.
