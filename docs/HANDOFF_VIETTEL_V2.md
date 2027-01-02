# Bàn giao Viettel V2 · 02/01/2027, 23:19 UTC+7

**Việc tiếp theo** là xác minh kích thước trang trên một lần tìm SIM V2 thật khi Viettel cấp lại hạn mức. Đã kiểm tra mã trang và chọn giao diện desktop. Chưa quan sát được trực tiếp trường kích thước trang trong POST V2 sau bản sửa cuối. Không suy ra giá trị gửi đi chỉ từ số dòng trả về.

## Mở đúng dự án

| Repo | Vị trí trên máy hiện tại | Bản mã đã kiểm tra | PR vào master |
| --- | --- | --- | --- |
| crawl-phone-number | D:/CODE/crawl-phone-number | 89d2817 | [#2](https://github.com/cuong02n/crawl-phone-number/pull/2) |
| Portfolio | D:/CODE/Portfolio | ce22c45 | [#1](https://github.com/cuong02n/Portfolio/pull/1) |

Làm trên nhánh `plan` của cả hai repo. Đọc AGENTS.md, README.md và PROGRESS.md mới nhất của origin/plan ở mỗi repo. Khi đổi máy, xác định lại gốc bằng `git rev-parse --show-toplevel`. Xem [hướng dẫn cài đặt và vận hành](viettel-v2.md) và [tài liệu frontend](https://github.com/cuong02n/Portfolio/blob/plan/docs/phone-crawler.md).

Tại thời điểm bàn giao, API phản hồi, FE trả HTTP 200, cả 4 job đã hoàn thành và không có lượt cập nhật kho đang chạy. Kiểm tra lại trạng thái trước khi khởi động lại. Không cần khởi động lại chỉ để đọc tài liệu.

```powershell
$fe = 'D:/CODE/Portfolio'
$be = 'D:/CODE/crawl-phone-number'
$api = 'http://127.0.0.1:9000/api'
Invoke-RestMethod "$api/jobs" | ForEach-Object { $_ | Select-Object id, network, status }
Invoke-RestMethod "$api/inventory" | Select-Object active, error
```

Nếu dịch vụ chưa chạy, dùng `npm --prefix "$fe" run crawler`. Mở [Jobs](http://127.0.0.1:3000/projects/phone-crawler/jobs) hoặc [Kho số](http://127.0.0.1:3000/projects/phone-crawler/inventory). Backend chỉ bind 127.0.0.1. Launcher không tự nạp lại Python.

## Các quyết định đang áp dụng

- **45 là số kết quả yêu cầu mỗi trang**. V1 và debug_viettel.py dùng VIETTEL_PAGE_SIZE trong core/config.py cho trường page_size. V2 dùng form Chromium 1440 × 900. Mã JS trang đã quan sát chọn desktop 45, mobile 15. Kiểm tra phản hồi quá 45 chỉ là phát hiện bất thường.
- Số luồng tùy chọn 1–50, mặc định 1. Ghi chú cũ về khóa 45 luồng đã hết hiệu lực. V2 dùng chung Chromium, trang riêng theo luồng và giãn thao tác ít nhất 5 giây trong từng lượt quét. Tăng luồng không đồng nghĩa tăng tương ứng số request mỗi giây.
- Ngưỡng tách vẫn là **30**. V2 giữ số cha, khử trùng với các con, tách khi còn ký tự chưa biết và nhận từ 30 số, hoặc tổng báo còn dữ liệu, hoặc chưa đạt min_prefix_digits. Dưới 30 vẫn có thể thiếu. Không coi totalItems=0 là bằng chứng không có số.
- Giao diện tạo job mặc định V2. API tạo job thiếu viettel_version vẫn chọn V1 để tương thích. V1 giữ nguyên luồng Laravel cũ, có thể hết thời gian chờ cookie. V2 chọn đúng một loại thuê bao và đọc phản hồi của thao tác tìm kiếm. Bảng HTML có thể còn kết quả cũ khi tìm rỗng.
- Kho Viettel luôn dùng V2, không tạo job hoặc tự nhập CSV của Jobs. Phạm vi gốc 0????????? được chia theo 03, 08, 09 thành 30 mẫu ba chữ số. Giữ riêng trả trước 2 và trả sau 22. Không công bố khi hủy, có lỗi, chưa hoàn tất hoặc toàn lượt rỗng. Một lượt hoàn tất vẫn có thể thiếu số do nguồn trả thiếu.

## Bằng chứng và giới hạn

- 30 kiểm thử Python đạt. Build Portfolio đạt, có cảnh báo kích thước bundle. Chromium kiểm tra hai form gửi threads=7 qua POST đã chặn cục bộ. API thử trong thư mục tạm giữ 7, resume 9, chỉnh về 5.
- Trước khi chạm hạn mức, kiểm tra trả trước 03444* được 24 số. Hợp 10 nhánh con cũng đúng 24 số. Đã sửa hộp thoại không có dữ liệu chặn lượt sau. Hai mẫu 034512 và 034513 trong một job thử đa luồng thu được tổng cộng 4 số. Đây là quan sát tại thời điểm thử.
- Lần thử Kho số trong DB tạm gặp HTTP 200, errorCode=1, thông báo vượt hạn mức tìm kiếm SIM. Không có thời điểm cấp lại đã xác nhận. Đã kiểm tra công bố và giữ nguyên kho khi lỗi bằng dữ liệu mô phỏng. Chưa xác minh cập nhật toàn kho thật hoặc đường proxy sau thay đổi.
- Kho thật lần cuối ghi nhận 60.172 số trả trước, 382.432 số trả sau. Không dùng kết quả thử một đầu số để thay kho thật. Không chạy toàn mạng chỉ để kiểm tra cấu hình.

## Trình tự tiếp tục

1. Chạy `python -m unittest discover -s tests` từ backend bằng Python đã cài requirements. Chạy `npm run build` từ Portfolio. Nếu cần import app để thử, dùng bản sao trong thư mục tạm với DB riêng vì khởi tạo JobStore có thể cập nhật DB.
2. Khi có hạn mức, dùng một lượt tìm SIM thường, một luồng, đầu 034512, một loại thuê bao. Trong Jobs nhập 034512, API dùng 034512????. Kiểm tra dữ liệu phân trang nếu trang hiển thị hoặc tài liệu tích hợp cung cấp. Nếu không quan sát được thì ghi rõ chưa xác minh. Không lưu cookie, token hay nội dung phiên vào tài liệu.
3. Đối chiếu từng số với đầu số đã nhập, kiểm tra CSV không trùng. Nếu gặp RATE_LIMIT hoặc yêu cầu xác minh thì dừng. Kiểm tra lại quota trước lần thử tiếp.
4. Thử cập nhật phạm vi nhỏ trên DB tạm. Kiểm tra đúng scope, không sinh job, không thay kho khi lỗi, luồng khác và kho thật vẫn nguyên vẹn. Ghi kết quả vào PROGRESS.md của cả hai repo.

## Bản đồ mã nguồn và lưu ý Git

- Backend dùng app.py cho tạo, resume và chỉnh luồng, crawlers/viettel_v2.py cho Chromium, core/base_crawler.py và core/job_store.py cho hàng đợi, core/refresh.py và core/inventory.py cho kho. Kiểm thử chính ở tests/test_viettel_v2.py và tests/test_inventory.py.
- Frontend nằm trong Portfolio/src/features/phone-crawler, gồm pages/Jobs.jsx, Inventory.jsx và api.js. Chuỗi dịch ở src/Assets/lang/i18n.js. Không phục hồi ui/ cũ ở backend.
- Backend còn thay đổi cục bộ có từ trước ở app.py phần list_data_files, cache, jobs.db, ui/ đã xóa, CSV và log. Xem git status và git diff trước khi sửa. Không reset, không stage cả thư mục. Giữ dữ liệu cục bộ ngoài commit.
