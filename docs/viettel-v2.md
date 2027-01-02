# Viettel V2 cho Jobs và Kho số

[Bàn giao Viettel V2 cho agent tiếp theo · 02/01/2027](HANDOFF_VIETTEL_V2.md)

## Chạy trên máy hiện tại hoặc máy mới

Mã nguồn thuộc hai repo. Dùng `git rev-parse --show-toplevel` trong từng repo để xác định thư mục trên máy mới. Vào PowerShell, thay hai đường dẫn sau cho đúng máy. Dùng cùng Python với launcher, ưu tiên .venv của backend.

```powershell
$be = 'D:/CODE/crawl-phone-number'
$fe = 'D:/CODE/Portfolio'
$python = Join-Path $be '.venv/Scripts/python.exe'
if (!(Test-Path $python)) { $python = 'python' }
& $python -m pip install -r "$be/requirements.txt"
& $python -m playwright install chromium
npm --prefix "$fe" ci
```

Nếu hai repo không nằm cạnh nhau, đặt `CRAWLER_BACKEND_DIR="E:/My Projects/crawl-phone-number"` trong Portfolio/.env.development.local. Sau khi cài, chạy `npm --prefix "$fe" run crawler` hoặc `npm run crawler` từ Portfolio. Nếu đã có server cũ, tạm dừng công việc, dừng launcher bằng Ctrl+C rồi chạy lại. Backend lắng nghe 127.0.0.1:9000.

## Chọn phiên bản

1. Mở [Jobs](http://127.0.0.1:3000/projects/phone-crawler/jobs), tạo job, chọn Viettel. Form mặc định V2 · Chromium. Nhập đầu số, ví dụ 034512. Hỗ trợ 3–10 chữ số, bắt đầu bằng 0.
2. Chọn trả trước hoặc trả sau. Chọn No proxy để dùng kết nối trực tiếp hoặc cấu hình proxy trong Settings. Chọn 1–50 luồng cho Jobs Viettel V1, V2 và Kho số Viettel. Không nhập cookie hay CSRF.
3. Giữ chế độ tự động để tách từ 30 số. Nếu muốn kiểm tra cả 10 đầu số con của 03444 bất kể kết quả cha, nhập 03444 và chọn độ dài tối thiểu 6. Độ dài tính cả số 0. Chênh một chữ số cần tối thiểu 11 lần tìm, hai chữ số cần 111 lần. Độ sâu lớn có thể tạo hàng triệu lượt. Nên thử phạm vi nhỏ trước.
4. Bấm bắt đầu. Xem log trong chi tiết job. got là số dòng nhận, saved là số mới lưu, children là số nhánh sinh thêm. Tiến độ tính theo mẫu và tổng mẫu có thể tăng. Tạm dừng rồi tiếp tục dùng lại phiên bản và hàng đợi đã lưu, trình duyệt được tạo lại.
5. Xem CSV trong Data hoặc crawl-phone-number/data/viettel_<job_id>.csv, mỗi dòng gồm số đủ 10 chữ số và thời điểm lưu. Jobs và Kho số độc lập. Kho số chạy V2 trong bộ đệm riêng. Không dùng CSV của một đầu số để thay cả kho.

Chọn V1 · Laravel để dùng [luồng cũ](viettel-flow.md). Job cũ không có trường phiên bản vẫn chạy V1. V1 có thể không nhận được laravel_session trên trang hiện tại. Không tự chuyển job V1 đang dở sang V2. Tạo job riêng sau khi giải quyết job trùng phạm vi còn hoạt động.

## API cục bộ

Ví dụ sau tạo job thật. Chỉ chạy một lần nếu chưa tạo trên giao diện.

```powershell
$body = @{ network='viettel'; viettel_version='v2'; pattern='034512????'; isdn_type=2; no_proxy=$true; threads=2; min_prefix_digits=3 }
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:9000/api/jobs' -ContentType 'application/json' -Body ($body | ConvertTo-Json)
```

API nhận đúng 10 ký tự, các dấu ? chỉ đứng cuối. isdn_type là 2 cho trả trước và 22 cho trả sau. min_prefix_digits từ 3 đến 10, mặc định 3. Bỏ viettel_version khi tạo qua API sẽ dùng V1 để tương thích client cũ. Dùng GET /api/jobs xem trạng thái và POST /api/jobs/{job_id}/pause hoặc /resume để điều khiển. V2 không nhận phiên V1 khi resume. Backend giữ số luồng đã chọn khi thử lại. Có thể chỉnh luồng lúc chạy hoặc tiếp tục job. POST /api/inventory/refresh luôn chọn V2 cho Viettel.

## Cập nhật Kho số

Vào [Kho số](http://127.0.0.1:3000/projects/phone-crawler/inventory), chọn Viettel trả trước hoặc trả sau rồi bấm cập nhật. Chọn kết nối trực tiếp hoặc cấu hình proxy trong Settings. Không gọi auto-session V1. Cập nhật kho không tạo Job và không nhập CSV của Jobs. Mỗi lần cập nhật có hàng đợi, CSV và chỉ mục loại trùng tạm riêng.

API POST /api/inventory/refresh nhận cùng các trường như Jobs. Dùng pattern `0?????????` cho kho toàn mạng. Giữ khóa phạm vi cũ theo loại thuê bao và mẫu, kể cả khi client cũ bỏ trường phiên bản. V2 mở rộng phạm vi gốc theo 03, 08, 09 như V1, mỗi nhóm thành 10 đầu số ba chữ số để dùng form tìm kiếm. Mẫu hẹp tạo phạm vi riêng. GET /api/inventory trả active.threads, tiến độ, lỗi và phiên bản dữ liệu đã công bố. POST /api/inventory/cancel hủy lượt đang quét trước khi công bố.

Kho cũ được giữ nếu hủy, gặp lỗi, còn mẫu chưa xử lý hoặc toàn lượt không thu được số. Sau khi quét xong, chỉ cập nhật đúng phạm vi đã chọn trong một giao dịch. Số không thấy ở lượt này được đánh dấu thiếu, không xóa lịch sử. Đủ hàng đợi không bảo đảm nhà mạng đã trả mọi số.

## Luồng và giới hạn

Mỗi trang yêu cầu 45 số, ngưỡng tách là 30 số. V1 và debug_viettel.py gửi page_size=45. V2 dùng form máy tính của Viettel với Chromium 1440 × 900. Mã trang hiện chọn 45 trên máy tính và 15 trên di động. Nếu trang thay đổi, kiểm tra lại kích thước trang. Kết quả thực tế có thể ít hơn 45. Khi chỉ có một mẫu, chỉ một luồng có việc. V2 dùng chung một Chromium và một phiên cho mỗi lượt quét, mỗi luồng có trang riêng khi có việc. Để tránh các trang gửi dồn, thời điểm bắt đầu hai thao tác tìm hoặc chuyển trang cách nhau tối thiểu 5 giây trong một lượt. Không khởi chạy nhiều lượt để tăng tốc. Khi có RATE_LIMIT, dừng và chờ nhà mạng cấp lại hạn mức. Không có thời gian đặt lại đã xác nhận.

## Cách xử lý kết quả và lỗi

- crawlers/viettel_v2.py mở SIM thường, kiểm tra hai ô thuê bao và đọc JSON từ phản hồi omiSearchSimV2 ứng với thao tác tìm kiếm. Không đọc bảng cũ sau lần tìm rỗng. Chỉ đóng thông báo đã nhận diện về việc không có dữ liệu.
- Kiểm tra HTTP, mã nghiệp vụ, danh sách data, định dạng isdn, đầu số và số trùng. totalItems có thể là 0 ngay cả khi có dữ liệu. Nếu tổng lớn hơn số dòng nhận được, V2 tách tiếp khi có thể.
- Từ 30 số trở lên, hoặc chưa đủ độ sâu tối thiểu, tách thành 10 nhánh theo chữ số tiếp theo. Đủ 10 chữ số thì dừng. V2 lưu cả kết quả cha, khử trùng trong cùng CSV kể cả khi resume. Việc đánh dấu cha hoàn thành và thêm nhánh con nằm trong một giao dịch SQLite. V1 giữ cách lưu ở lá.
- Dưới 30 là ước lượng. Hoàn thành hàng đợi không chứng minh đã thu đủ mọi số. Website có thể thay đổi kết quả giữa hai lượt. Không suy ra số đã bán chỉ vì không thấy ở một lượt tìm.
- Khi Viettel yêu cầu xác minh, giới hạn tần suất, phản hồi sai cấu trúc hoặc trình duyệt hết thời gian, xem lỗi trong Jobs và lịch sử request. Kiểm tra trang, chờ khi bị giới hạn rồi tiếp tục thủ công. Lỗi phiên dừng job. Lỗi thông thường dùng hàng đợi retry tối đa 5 lần. Không khởi chạy nhiều job đồng thời để xử lý giới hạn.
- Nếu thiếu Chromium, chạy lại lệnh cài trình duyệt ở trên. Nếu web đổi giao diện, kiểm tra nhãn SIM thường, ô chọn thuê bao và form tìm kiếm trước khi chạy lại.

## Kiểm thử

Từ backend chạy `python -m unittest discover -s tests`. tests/test_viettel_v2.py dùng SQLite và CSV tạm. Kiểm tra mẫu biên 29, 30, 40, nhánh con rỗng, loại trùng, phản hồi lỗi và tiếp tục sau gián đoạn. Từ Portfolio chạy `npm run build`. Khi thử trực tiếp dùng đầu số nhỏ, đối chiếu CSV và bộ lọc thuê bao, không đồng bộ vào kho.
