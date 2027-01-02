# Vận hành Phone Crawler trên Windows

**Jobs Viettel** · [Hướng dẫn V2 và cách quay lại V1](viettel-v2.md). Giao diện mặc định V2 cho job mới. Tài liệu về cookie và Laravel chỉ áp dụng cho V1. Kho số Viettel dùng V2 độc lập. Viettel dùng page_size=45, ngưỡng tách 30 số, số luồng tùy chọn.

## Chạy cả Phone Crawler bằng một lệnh

Tại thư mục gốc Portfolio, chạy `npm run crawler`. Từ bất kỳ thư mục PowerShell nào trên máy hiện tại, dùng `npm --prefix "D:/CODE/Portfolio" run crawler`.

Mở [Jobs](http://127.0.0.1:3000/projects/phone-crawler/jobs). Giữ terminal mở. Lệnh dùng lại dịch vụ đã chạy, khởi động phần còn thiếu và không tự chạy job. Tạm dừng job trước khi nhấn Ctrl+C. Backend dùng 127.0.0.1:9000, không tự tải lại. API và WebSocket đã có trong Portfolio/.env.

Máy mới cần cài thư viện Python theo requirements.txt ở crawl-phone-number và chạy `npm ci` ở Portfolio một lần. Ưu tiên Python trong .venv của backend, sau đó dùng python trên PATH. Mặc định Portfolio/.env.development tìm ../crawl-phone-number cạnh Portfolio. Nếu hai repo khác ổ, tạo Portfolio/.env.development.local với dòng ví dụ `CRAWLER_BACKEND_DIR="E:/My Projects/crawl-phone-number"`. Thay đường dẫn Portfolio trong lệnh theo máy mới. Dùng `npm run dev` khi chỉ cần frontend.


## Chạy riêng từng dịch vụ

Thử mở [Kho số](http://127.0.0.1:3000/projects/phone-crawler/inventory) và [API kho](http://127.0.0.1:9000/api/inventory). Chỉ khởi động phần chưa chạy. Máy mới xem [cài đặt](../README.md#phone-crawler-trên-máy-mới) trước. Thay đường dẫn trong lệnh bằng vị trí repo trên máy đang dùng hoặc mở terminal tại gốc repo và bỏ dòng Set-Location.

**PowerShell 1 · Backend**

Lệnh `python app.py` cũng chỉ nghe trên `127.0.0.1:9000`, có tự tải lại khi sửa mã. Giữ giới hạn máy cục bộ trong khi chưa có SSO. Dùng lệnh dưới đây để chạy ổn định khi quét dài.

```powershell
Set-Location -LiteralPath 'D:\CODE\crawl-phone-number'
python -m uvicorn app:app --host 127.0.0.1 --port 9000
```

Nếu đã cài thư viện trong .venv thì thay python bằng `.\.venv\Scripts\python.exe`. Với Viettel, nếu thiếu trình duyệt, chạy `python -m playwright install chromium` trong cùng môi trường.

**PowerShell 2 · Giao diện**

```powershell
Set-Location -LiteralPath 'D:\CODE\Portfolio'
npm run dev -- --host 127.0.0.1 --strictPort
```

Giữ hai terminal mở. Bản local tạm bỏ Admin Token, có thể thao tác trực tiếp trong Kho số, Jobs và Settings. Phiên Viettel và token Vietnamobile vẫn cần theo yêu cầu của nhà mạng. Chỉ chạy API trên 127.0.0.1 và không công khai dịch vụ khi chưa xác thực người dùng.

## Cập nhật kho định kỳ

1. Vào [Kho số](http://127.0.0.1:3000/projects/phone-crawler/inventory), ghi nhận mốc thời gian và số lượng trên thẻ. Chọn **Cập nhật dữ liệu**. Nếu chưa có thẻ, dùng **Chọn kho cần cập nhật**.
2. Chọn đúng nhà mạng và loại thuê bao. VNPT dùng kết nối trực tiếp. Viettel dùng V2 với 45 số mỗi trang. Vietnamobile cần token nhà mạng. Khi dùng proxy, lưu và kiểm tra trong Settings trước.
3. Chọn 1–50 luồng. Có thể bắt đầu với 1 luồng. Nhấn **Bắt đầu cập nhật** để quét toàn bộ phạm vi. Mỗi lần chỉ cập nhật một kho. Không cần tạo job. Không có lịch chạy tự động.
4. Theo dõi số mẫu chờ, số đã nhận và lỗi. Có thể đóng tab và quay lại khi backend còn chạy. Tránh để máy ngủ. Nếu cần hủy, chọn **Dừng cập nhật** trước giai đoạn đối chiếu. Lượt dừng, lỗi hoặc trống giữ nguyên kho trước, lần sau phải chạy từ đầu.
5. Xác nhận thành công bằng mốc mới trong **Lịch sử cập nhật**. Chọn **Tải CSV** để lấy toàn bộ kho hoặc chọn nhóm có số liệu để tải riêng. Nhập cột phone dưới dạng văn bản để giữ số 0 đầu. Số không còn thấy chưa chắc đã bán.
6. Để tra một số, nhập 9–11 chữ số rồi chọn **Tra cứu**. Kết quả phản ánh lần cập nhật thành công gần nhất.

## Crawl riêng và xử lý sự cố

- [Jobs](http://127.0.0.1:3000/projects/phone-crawler/jobs) tạo CSV độc lập. Chọn nhà mạng, nhập điều kiện rồi chạy. Dùng Pause và Resume cho phần đang dở, Retry cho mẫu lỗi. [Explorer](http://127.0.0.1:3000/projects/phone-crawler/explorer) dùng để lọc CSV. Các thao tác này không sửa kho.
- Giao diện không mở được thì kiểm tra terminal 2. Giao diện mở nhưng không tải dữ liệu thì kiểm tra API và terminal 1. Nếu API hoạt động, kiểm tra hai biến VITE và khởi động lại giao diện.
- HTTP 407 cần kiểm tra tài khoản proxy. HTTP 419 cần phiên mới. HTTP 429 cần dừng và chờ. Khi quá trình cập nhật lỗi, sửa nguyên nhân trước khi chạy lại.
- Trước khi tắt máy, chờ cập nhật xong hoặc dừng, tạm dừng job đang chạy rồi nhấn Ctrl+C ở mỗi terminal. Khi chuyển máy, sau khi dừng backend, sao chép inventory.db cùng file WAL nếu có. Sao lưu riêng jobs.db, data/, logs/ và config.json để giữ lịch sử job và cấu hình. Không dựa vào Git để chuyển kho.

## Hàng đợi thử lại của Jobs

Khi truy vấn một mẫu lỗi, job đưa mẫu đó xuống cuối hàng đợi FIFO. Ví dụ A, B, C chuyển thành B, C, A khi A lỗi. Không chờ theo thời gian. Nếu không còn mẫu nào khác đang chờ, lượt tiếp theo có thể bắt đầu ngay. Thứ tự lấy việc không đảm bảo thứ tự trả kết quả giữa nhiều luồng.

- Mỗi mẫu có một lần xử lý đầu và tối đa 5 lượt tự thử lại. Một lượt có thể gồm nhiều request HTTP. Chỉ khi cả 6 lượt đều lỗi, mẫu mới thành failed. Lỗi dừng cả job như hết phiên vẫn theo luồng xử lý riêng.
- Cột queue.retry_count trong jobs.db ghi số lượt đã xếp lại. Mẫu chờ thử lại vẫn thuộc pending, không tăng tổng mẫu. Tạm dừng và khởi động lại giữ bộ đếm. Xem trạng thái và lượt thử hiện tại trong Jobs → Chi tiết → Lịch sử lỗi.
- Dữ liệu cũ giữ nguyên, không tự chạy lại job đã kết thúc. Bấm Thử lại mẫu lỗi để mở một chu kỳ mới cho các mẫu failed, đặt lại bộ đếm của riêng chúng. Kho số dùng hàng đợi độc lập và không áp dụng quy tắc này.

## Chẩn đoán phiên Viettel V1

Nếu Chromium tải trang xong nhưng không tạo được phiên, xem mã HTTP và dòng lỗi cuối trong Jobs. Đóng trình duyệt chỉ là bước dọn tài nguyên. Dòng báo phiên đã lưu mới xác nhận backend đã lưu phiên.

- Với lỗi HTTP của trang chính, backend dừng trước khi chờ cookie. HTTP 403 là yêu cầu bị từ chối, 407 là xác thực proxy thất bại, 429 là giới hạn tần suất. Kiểm tra quyền sử dụng, cấu hình proxy hoặc đợi theo phản hồi dịch vụ.
- Với HTTP 200, trang có thể vẫn thiếu cookie bắt buộc. Lỗi SESSION liệt kê tên cookie còn thiếu sau thời gian chờ mà không ghi giá trị. Nếu thiếu CSRF, không lưu phiên rỗng. Kiểm tra truy cập trang chính thức trong trình duyệt và liên hệ nhà cung cấp khi cần.
- Đây là bước tạo phiên trước khi chạy job. Cơ chế thử lại mẫu trong queue không áp dụng cho bước này. Không kết luận lỗi proxy chỉ từ việc trang đã tải nhưng thiếu cookie.

HTTP 200 của lần tải đầu có thể chỉ chứa trang JavaScript trung gian. Khi chẩn đoán, đối chiếu loại nội dung, dấu hiệu trang trung gian và tên cookie đã nhận. Nếu trang tải xong mà vẫn thiếu laravel_session, bước tạo phiên chưa hoàn tất.

Khi kiểm tra phiên Viettel, đọc chuỗi HTTP của trang chính gồm cả chuyển trang do JavaScript. Trang Kho SIM có thể hiển thị đầy đủ khi điều kiện phiên Laravel của crawler chưa đạt. Đối chiếu với tài liệu tích hợp do Viettel cung cấp trước khi thay đổi điều kiện xác thực.
