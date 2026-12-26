# Tài liệu tham khảo

Danh mục ghi nguồn và phần đã dùng trong hệ thống LoRa Mesh. Xem cách áp dụng các lệnh AT trên bàn thử trong [hướng dẫn WB26 của dự án](../Bao_cao/Huong_dan_lenh_AT_WB26.pdf).

Để thêm một board WB26 hoặc Ra‑01SH vào mạng đang chạy, xem [hướng dẫn thêm node LoRa](Huong_dan_them_node_LoRa.md).

Các bản tài liệu thư viện tải từ kho phát hành chính thức được lưu cùng giấy phép. [Mở thư mục Thu_Vien](Thu_Vien/)

## Lierda WB26 và WB25

Tài liệu tham chiếu WB26 trên bìa ghi `L-LRNWB26-84DN4-A01 Rev 1.0`. Bản sử dụng trong dự án được đối chiếu với các tài liệu do người dùng cung cấp trong bộ ZIP của hãng.

| Tên tài liệu | Mục đã dùng |
| --- | --- |
| WB26‑84DN4‑A01 Hardware Design Manual, Rev. 1.0 | Trang PDF 10–11 cho sơ đồ và bảng mô tả chân UART, nguồn và GND. |
| WB26‑84DN4‑A01 AT Commands, Rev. 1.0 | Trang PDF 10 cho UART và trang PDF 62–66 cho lệnh LoRa Private. |
| WB26‑84DN4‑A01 Product User Manual, Rev. 1.0 | Mục 3.2, trang PDF 24–25 cho chế độ LoRa Private. |
| WB26‑84DN4‑A01 Communication Distance Test Report, Rev. 1.0 | Tài liệu tham chiếu về kết quả đo khoảng cách của hãng. |
| WB25‑84DN4‑A01 Hardware Design Manual, Rev. 1.0 | Tham chiếu khảo sát phần cứng WB25 và UART. |

Trang bản quyền của các manual yêu cầu Lierda cấp phép bằng văn bản để sao chép hoặc phân phối. Đối chiếu bản thuộc ZIP Lierda hoặc liên hệ hãng theo đúng tên và phiên bản trong bảng. [Lierda WB26](https://www.lierda.com/iot-module/70) · [Lierda WB25](https://en.lierda.com/product/module/detail/26) · [Liên hệ Lierda](https://en.lierda.com/contact)

## Ai‑Thinker và STMicroelectronics

- **Ra‑01SH Specification V1.1** dùng để xác nhận dải 803–930 MHz và sơ đồ chân SPI, BUSY, DIO1, RESET. [Trang sản phẩm](https://docs.ai-thinker.com/Ra-01SH/) · [Datasheet chính hãng](https://aithinker-static.oss-cn-shenzhen.aliyuncs.com/docs/Public%20Document%20Center/LoRa/lora/Specification/Ra-01SH%20Specification-20200818.pdf#page=11)
- **ST UM3615** dùng để tra bảng 17, đầu nối CN10 của NUCLEO‑C562RE. **ST UM1724** dùng để tra bảng 32, đầu nối của NUCLEO‑L476RG. [UM3615](https://www.st.com/resource/en/user_manual/um3615-stm32c5-nucleo64-board-mb2213-stmicroelectronics.pdf#page=31) · [UM1724](https://www.st.com/resource/en/user_manual/um1724-stm32-nucleo64-boards-mb1136-stmicroelectronics.pdf#page=62)
- **ST UM2237** hướng dẫn nạp và xác minh firmware bằng STM32CubeProgrammer qua ST‑LINK. [UM2237](https://www.st.com/resource/en/user_manual/dm00403500-stm32cubeprogrammer-stmicroelectronics.pdf)

Mở hoặc tải các PDF gốc qua nguồn trên. PDF Ra‑01SH có thông báo giữ quyền tác giả. Điều khoản ST giới hạn việc sao chép và đăng lại tài liệu trên trang hãng. [Thông báo của Ai‑Thinker, trang 2](https://aithinker-static.oss-cn-shenzhen.aliyuncs.com/docs/Public%20Document%20Center/LoRa/lora/Specification/Ra-01SH%20Specification-20200818.pdf#page=2) · [Điều khoản ST](https://www.st.com/content/st_com/en/about/terms-of-use.html)

## Thư viện và giao thức

- **STM32CubeC5 HAL/CMSIS** hỗ trợ node C562. [STM32CubeC5](https://github.com/STMicroelectronics/STM32CubeC5)
- **PlatformIO STM32 19.3.0 và RadioLib 7.6.0** hỗ trợ build và giao tiếp SPI trên node Ra‑01SH. [Cấu hình build của Node 3](../Node3/platformio.ini) · [PlatformIO STM32](https://github.com/platformio/platform-ststm32/releases/tag/v19.3.0) · [RadioLib](https://github.com/jgromes/RadioLib/releases/tag/7.6.0)
- **pySerial** cung cấp API cổng COM cho gateway. [Tài liệu API](https://pyserial.readthedocs.io/en/latest/pyserial_api.html)
- **LoRa Alliance TS001‑1.0.4** là tài liệu để đối chiếu LoRaWAN. Bàn thử RF dùng LoRa Private với giao thức LMv2 của dự án. LoRa Alliance quy định điều kiện phân phối đặc tả trong chính sách IPR. [Tải PDF từ LoRa Alliance](https://lora-alliance.org/wp-content/uploads/2021/11/LoRaWAN-Link-Layer-Specification-v1.0.4.pdf) · [Chính sách IPR của LoRa Alliance](https://lora-alliance.org/wp-content/uploads/2021/08/LoRa-Alliance-IPR-Policy-Final-Approved-by-Board-July-15-2021.pdf#page=10) · [Đặc tả LMv2](../Node1_GateWays/docs/Protocol.md)
