# Vận hành Phone Crawler trên Windows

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
2. Chọn đúng nhà mạng và loại thuê bao. VNPT dùng kết nối trực tiếp. Viettel tự lấy phiên. Vietnamobile cần token nhà mạng. Khi dùng proxy, lưu và kiểm tra trong Settings trước.
3. Bắt đầu với 1 luồng. Nhấn **Bắt đầu cập nhật** để quét toàn bộ phạm vi. Mỗi lần chỉ cập nhật một kho. Không cần tạo job. Không có lịch chạy tự động.
4. Theo dõi số mẫu chờ, số đã nhận và lỗi. Có thể đóng tab và quay lại khi backend còn chạy. Tránh để máy ngủ. Nếu cần hủy, chọn **Dừng cập nhật** trước giai đoạn đối chiếu. Lượt dừng, lỗi hoặc trống giữ nguyên kho trước, lần sau phải chạy từ đầu.
5. Xác nhận thành công bằng mốc mới trong **Lịch sử cập nhật**. Chọn **Tải CSV** để lấy toàn bộ kho hoặc chọn nhóm có số liệu để tải riêng. Nhập cột phone dưới dạng văn bản để giữ số 0 đầu. Số không còn thấy chưa chắc đã bán.
6. Để tra một số, nhập 9–11 chữ số rồi chọn **Tra cứu**. Kết quả phản ánh lần cập nhật thành công gần nhất.

## Crawl riêng và xử lý sự cố

- [Jobs](http://127.0.0.1:3000/projects/phone-crawler/jobs) tạo CSV độc lập. Chọn nhà mạng, nhập điều kiện rồi chạy. Dùng Pause và Resume cho phần đang dở, Retry cho mẫu lỗi. [Explorer](http://127.0.0.1:3000/projects/phone-crawler/explorer) dùng để lọc CSV. Các thao tác này không sửa kho.
- Giao diện không mở được thì kiểm tra terminal 2. Giao diện mở nhưng không tải dữ liệu thì kiểm tra API và terminal 1. Nếu API hoạt động, kiểm tra hai biến VITE và khởi động lại giao diện.
- HTTP 407 cần kiểm tra tài khoản proxy. HTTP 419 cần phiên mới. HTTP 429 cần dừng và chờ. Khi quá trình cập nhật lỗi, sửa nguyên nhân trước khi chạy lại.
- Trước khi tắt máy, chờ cập nhật xong hoặc dừng, tạm dừng job đang chạy rồi nhấn Ctrl+C ở mỗi terminal. Khi chuyển máy, sau khi dừng backend, sao chép inventory.db cùng file WAL nếu có. Sao lưu riêng jobs.db, data/, logs/ và config.json để giữ lịch sử job và cấu hình. Không dựa vào Git để chuyển kho.
