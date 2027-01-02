# Phone Crawler

## 2026-12-31 — Đã xác minh khởi động local

Frontend Portfolio tại src/features/phone-crawler, backend crawl-phone-number tại app.py. HTTP 200 cho /projects/phone-crawler trên 3000 và /api/stats trên 9000. Đã ghi cách tìm đường dẫn khi đổi máy. Tiếp theo kiểm tra WebSocket và thao tác job khi cần. Chưa chạy crawl.

## 2026-12-31 — Đã kiểm tra VNPT giới hạn, còn lỗi chuyển máy

Hai truy vấn thật qua VNPTCrawler._query trả 0 và 32 số. Phát lại lô 32 qua một worker với schema sao từ DB hiện có trong thư mục tạm. CSV 32 dòng có thời gian theo mã local chưa commit, SQLite 32, done 1, failed 0, log có nội dung. Không tạo job trên API. VNPT không gắn proxy từ config. Cache Viettel không hợp lệ, chưa thử Vietnamobile. Ba job completed đều trỏ về ổ E cũ. CSV VNPT 4e526d4c ít hơn bộ đếm 2661 dòng, Viettel f8ed5a0f ít hơn 4 dòng. DB mới lỗi ALTER trước CREATE. Tiếp theo kiểm tra nguyên nhân lệch số, xử lý đường dẫn và schema trước khi resume hoặc chuyển máy.

## 2026-12-31 — Đã xác minh lưu trữ và VNPT trực tiếp

VNPT không dùng proxy cấu hình hoặc proxy môi trường. Đã kiểm tra truy vấn thật 82:234 trả 32 số, đưa lô nhân đôi qua worker tạm lưu đúng 32. Ba test unittest qua cho DB trống, chuyển máy, API không proxy, đa luồng và retry. Jobs dùng đường dẫn tương đối, đọc lại CSV khi mở DB, chống ghi trùng theo job và phân biệt completed_with_errors. Backend python app.py tự reload đã di chuyển DB local. Kiểm tra integrity_check ok, metadata khác ngoài đường dẫn/bộ đếm và queue không thay đổi. CSV 3 job lần lượt 382737, 60172 và 5231820 dòng, log đều tồn tại. Bản trước chuyển đổi từ Git lưu tại Documents/crawl-phone-number-backups/jobs-before-20261231.db trên máy hiện tại. Không đưa DB vận hành vào commit này. Tiếp theo duyệt PR và kiểm thử giao diện với quyền quản trị nếu cần. Không chạy job toàn mạng.

## 2026-12-31 — Đã đối chiếu cấu hình proxy

Đọc Settings.jsx, Jobs.jsx, api.js, app.py và ba crawler. Settings lưu cấu hình riêng tại backend, VNPT bỏ qua proxy. Chưa thay đổi cấu hình thật. Tiếp theo kiểm tra Settings khi đổi backend.

## 2026-12-31 — Đã xác minh chẩn đoán proxy và lỗi truy vấn

Settings kiểm tra proxy đã lưu bằng POST /api/config/test tới example.com, nhận HTTP 200 với cấu hình hiện có. Giữ nguyên cấu hình và VNPT trực tiếp. Lỗi request gần nhất được lưu vào fail_reason và hiện trên thẻ job. Năm test backend qua, Portfolio build thành công. Chromium giả lập HTTP 407, PROXY_MISSING và TIMEOUT hiển thị đúng. Chưa chạy job diện rộng. Tiếp theo duyệt PR và triển khai cả hai repo cùng nhau.

## 2026-12-31 14:44 — Đã xác minh trạng thái

Kiểm tra trạng thái Phone Crawler. FE 3000 và API 9000 trả HTTP 200, trình duyệt nhận dữ liệu WebSocket /ws. Không có job đang chạy. Có thể mở dashboard.

## 2026-12-31 14:45 — Đã đối chiếu API và queue về chạy lại

Ba job đã hoàn tất, không còn pattern chờ hoặc lỗi. Để cập nhật kho số, tạo job mới cùng phạm vi và giữ CSV cũ để so sánh. Chưa có đồng bộ giữa các lần chạy. Chưa khởi chạy lại. Bước tiếp theo nếu cần là đối chiếu từng cặp CSV cùng loại thuê bao.

## 2026-12-31 — Đã xác minh cập nhật kho số trên Jobs

Cập nhật dữ liệu tạo job riêng cùng phạm vi, có bước xác nhận. Kho inventory.db lưu lịch sử lần thấy, tự đối chiếu khi job hoàn tất đủ dữ liệu, hỗ trợ tra cứu và tải CSV theo nhóm. Mốc VNPT 5230092, Viettel trả trước 60172, trả sau 382432. Đã thử export 60172 số, lookup và kiểm tra form 390/1240 px với POST tạo job giả lập. 8 test backend và build Portfolio qua. Không chạy quét thật. Chỉ chuyển DB vận hành khi dừng backend. Tiếp theo duyệt PR và theo dõi đối chiếu sau lần quét thật đầu tiên.

## 2026-12-31 14:57 — Đã đối chiếu quy tắc giữ số với core/inventory.py và API

Một job hoàn tất đủ dữ liệu là mốc để cập nhật. Hai lượt hợp lệ cùng phạm vi mới có chênh lệch. Kho hiện tại gồm số vẫn còn, mới và xuất hiện lại. Số vắng mặt giữ lịch sử. API xác nhận ba phạm vi chỉ có mốc đầu. Lần quét tiếp theo có thể tải nhóm Vẫn còn.

## 2026-12-31 — Đã xác minh tách Kho số và Jobs

Thay thế quyết định liên kết cập nhật với job trước đó. /projects/phone-crawler/inventory dùng API /api/inventory/refresh và /cancel, có tiến độ và lịch sử riêng trong inventory.db. Không tự đồng bộ từ Jobs. Giữ nguyên ba mốc đã nhập. Khi đổi máy phải mang theo inventory.db để giữ kho. Kiểm tra 10 test gồm hai chiều độc lập, dừng và lỗi, kiểm tra Chromium 390 px với POST giả lập. Chưa quét diện rộng. Tiếp theo duyệt PR hai repo.

## 2026-12-31 18:28 — Đã xác minh các luồng sử dụng

Tóm tắt 5 màn hình Dashboard, Kho số, Jobs, Explorer và Settings. Đã đối chiếu README.md, route và API. Kho số cập nhật độc lập, Jobs tạo CSV riêng. Không chạy crawl. Bước tiếp theo khi cần là kiểm tra lượt cập nhật kho thực tế.

## 2026-12-31 18:30 — Đã xác minh chức năng chính

Tóm tắt chức năng chính theo mục đích sử dụng. Cập nhật và tra cứu kho độc lập, crawl theo yêu cầu, lọc và tải CSV. Đã đối chiếu README. Không thay đổi chức năng. Tiếp theo kiểm tra khi có lượt cập nhật kho thực tế.

## 2026-12-31 18:33 — Đã xác minh luồng cập nhật kho

Giải thích cập nhật kho quét lại toàn bộ phạm vi đã chọn, đối chiếu dữ liệu tạm rồi ghi inventory.db khi thành công. Đã kiểm tra core/refresh.py và API, không có lượt đang chạy. Lượt mới chỉ bắt đầu khi người dùng chọn cập nhật.

## 2027-01-01 23:18 — Đã xác minh hướng dẫn vận hành

Đã viết docs/VAN_HANH.md về mở ứng dụng, cập nhật kho độc lập, thao tác Jobs, xử lý lỗi và chuyển máy. Backend 9000 hoạt động, khởi động lại FE 3000 và xác nhận HTTP 200. Chưa chạy cập nhật. Tiếp theo chọn kho cần cập nhật khi có nhu cầu.

## 2027-01-01 23:21 — Đề xuất kiến trúc xác thực, chưa triển khai

Đánh giá dịch vụ đăng nhập chung. Đề xuất Keycloak tự vận hành với Google, quyền theo hành động do từng backend kiểm tra. Admin token hiện chỉ điều khiển UI local. Đã cài Authlib 1.10.0 vào Python hiện tại để khảo sát, chưa chuyển cơ chế đăng nhập. Tiếp theo chốt mô hình, OAuth client và danh sách người dùng.

## 2027-01-01 23:44 — Đã xác minh bỏ Admin Token tạm thời

Giao diện local cho phép thao tác trực tiếp, không gửi Admin Token. Giữ thông tin xác thực nhà mạng. Build Portfolio và thử Chromium không token trên Settings, Jobs, Kho số đều đạt, giả lập POST. Chưa triển khai OAuth/OIDC hay SSO. Dùng local, bổ sung xác thực và phân quyền backend trước khi chia sẻ dịch vụ.

## 2027-01-01 23:54 — Đã xác minh backend local

Đã đổi python app.py sang 127.0.0.1:9000 đến khi xem xét SSO. Khởi động lại lúc không có tác vụ, netstat chỉ thấy loopback, API 200, giao diện nhận WebSocket và hiển thị 3 kho. Tóm tắt chức năng Kho số, Jobs, Explorer, Dashboard và Settings. Tiếp theo giữ chạy local cho đến khi có xác thực và phân quyền.

## 2027-01-01 23:56 — Đã xác minh tài liệu và phạm vi PR

Đồng bộ 5 màn hình, vận hành local 127.0.0.1, phân biệt Kho số với Jobs và tải CSV. 10 kiểm thử backend từ mã Git đạt, frontend build thành công với cảnh báo kích thước chunk. PR https://github.com/cuong02n/crawl-phone-number/pull/1 đã mở từ plan vào master. Tiếp theo chờ duyệt, chưa merge.

## 2027-01-02 00:04 — Đã xác minh truy cập giao diện local

Hỏi cách mở giao diện. Đã kiểm tra http://127.0.0.1:3000/projects/phone-crawler và API cổng 9000 đều trả 200. Mở Dashboard trên cùng máy, chọn Kho số hoặc Jobs.

## 2027-01-02 — Đã xác minh bảng yêu cầu và trạng thái sau thử lại

Jobs có bảng log và lịch sử lỗi, chi tiết body giới hạn dung lượng trong request_history.db. Đọc trạng thái hiện tại từ jobs.db theo job và mẫu. 12 kiểm thử backend đạt, gồm thử lại giả lập thành công giữ body lỗi gốc. Frontend build đạt với cảnh báo chunk. Playwright kiểm tra log, chi tiết lỗi thật HTTP 200 / API -1 và chiều rộng 390 px. Đã tạm dừng an toàn và tiếp tục job VNPT 6b872522 với 50 luồng, giữ 167.369 dòng và 55.839 mẫu chờ khi khởi động lại. Tiếp theo theo dõi job, xem nguyên nhân trước khi chủ động thử lại mẫu lỗi. Chưa thử lại hàng loạt.

## 2027-01-02 — Đã xác minh khởi động chung

Portfolio/scripts/crawler.mjs dùng npm run crawler để mở Vite và Uvicorn trên loopback. Cấu hình trong Portfolio/.env và .env.development, hỗ trợ đường dẫn riêng qua .env.development.local. Chạy thật, kiểm tra API 200, WebSocket và bảng Jobs bằng Chromium, gọi lại lệnh không tạo thêm server. Job VNPT 6b872522 completed_with_errors, chưa retry. Tiếp theo duyệt PR và xem mẫu lỗi trước khi thử lại.

## 2027-01-02 10:41 — Đã xác minh cơ chế retry VNPT
Đối chiếu crawlers/vnpt.py, core/base_crawler.py, app.py và SQLite. Job 6b872522 có 146.225 mẫu xong, 27.710 lỗi. 2.000 bản ghi còn lưu đều HTTP 200, mã -1. Chỉ thao tác retry đưa mẫu lỗi về pending. Chưa chạy lại hay thay logic. Bước tiếp theo đánh giá thử lại có giới hạn cho lỗi tạm thời.

## 2027-01-02 — Đã xác minh FIFO và giới hạn thử lại của Jobs

Lỗi truy vấn đưa mẫu về cuối hàng đợi tối đa 5 lần sau lần đầu. Lưu retry_count trong SQLite, giữ khi resume, khởi tạo lại khi người dùng thử lại thủ công. Kho số độc lập. 15 kiểm thử Python đạt, gồm FIFO, xử lý song song, nâng cấp DB và mở lại giữa lượt. Build và check:i18n đạt. Khởi động lại khi không có job hoặc cập nhật kho đang chạy. API xác nhận còn 27.710 mẫu lỗi cũ, kiểm tra UI mô phỏng 3/5 ở danh sách và chi tiết. Tiếp theo duyệt PR, chưa chạy lại dữ liệu cũ.

## 2027-01-02 14:26 — Đã kiểm thử chẩn đoán phiên Viettel, chờ nạp backend
Log thiếu laravel_session, HTTP chưa được ghi. core/viettel_auth.py báo HTTP, thiếu cookie và CSRF, không ghi token hoặc báo Done khi đóng. Phát hiện file JS rỗng, bỏ qua cache rỗng/HTML và không lưu phản hồi lỗi. 19 test cách ly đạt. VNPT 6b872522 đang chạy 50 luồng, chưa restart. Tiếp theo nạp lại khi an toàn, kiểm tra mã HTTP và kết quả phiên thật. Chưa xác định nguyên nhân từ dịch vụ hoặc proxy.

## 2027-01-02 15:04 — Đã xác minh phản hồi ban đầu của Viettel
Backend đã chạy bản chẩn đoán. GET trang SIM qua proxy cấu hình và kết nối trực tiếp đều HTTP 200, không chuyển hướng, không có cookie hoặc CSRF, có dấu hiệu D1N. Qua proxy, HTML đọc được 177 byte, một script, không có title hoặc Set-Cookie. Đây là phản hồi trung gian, chưa xác định vì sao lần tạo phiên trước không đi tiếp. Job VNPT đang chạy khi kiểm tra, không thao tác job. Bước tiếp theo đối chiếu mã HTTP và cookie trong log lần tạo phiên hợp lệ.

## 2027-01-02 15:07 — Viettel, xác minh điểm dừng tạo phiên
Chromium mặc định trực tiếp hiển thị trang Kho SIM sau 200 → 302 → 200. Sau 61 giây vẫn thiếu laravel_session và thẻ meta CSRF. Thêm chuỗi HTTP vào chẩn đoán. 19 test đạt. Chưa tạo được phiên. VNPT đang chạy, cần tải lại backend khi an toàn và đối chiếu tài liệu tích hợp Viettel.

## 2027-01-02 15:09 — Kiểm tra giao diện Viettel
Trang chuyển sang /vx/di-dong/sim-so, tìm 6868 trên SIM thường trả trước và trả sau đều hiện 0 kết quả và yêu cầu thử lại. Chưa xác định yêu cầu phiên của API. Cần đối chiếu tài liệu tích hợp được Viettel cấp.

## 2027-01-02 21:33 — Đã kiểm tra mẫu SIM dễ nhớ
Quét 5.282.177 dòng data/vnpt_6b872522.csv, tìm được 24 số đối xứng đủ 10 chữ số sau khi thêm số 0 đầu. Đã đối chiếu 12 lựa chọn với CSV và lưu bảng riêng ngoài repo. Tách dữ liệu Viettel cũ trong inventory.db. Cần xác nhận tình trạng còn số trực tiếp với nhà mạng trước khi đăng ký.

## 2027-01-02 — Đã xác minh 44 mẫu VNPT
Đã đối chiếu 44 số riêng biệt, mỗi mẫu một số trong data/vnpt_6b872522.csv. Bảng Documents/VNPT-44-mau.html ngoài repo ghi lượt khớp từng mẫu, có giao nhau. Bước tiếp theo là kiểm tra còn bán khi chọn số.

## 2027-01-02 — Đã kiểm tra sảnh và lặp sát đuôi
Ưu tiên sảnh và lặp ở cuối. CSV VNPT 6b872522 có 11 sảnh lùi 5 số và 47 số lặp ngay trước sảnh lùi 4 số theo ba mẫu AAA, ABAB, AABB. Đã lưu 58 số khác nhau trong Documents/VNPT-sanh-duoi.html ngoài repo. Kiểm tra còn bán trước khi chọn.

## 2027-01-02 — Đã kiểm tra cặp tăng 1
Ưu tiên lặp và cặp tăng 1 gần đuôi, loại sảnh lùi. VNPT 6b872522 có đúng một dòng chứa 676869 ở vị trí 4–9. Không có ba cặp tăng 1 liên tiếp sát đuôi trong CSV này hoặc kho Viettel tháng 5. Kiểm tra còn bán khi chọn.

## 2027-01-02 — Đã xác minh quy luật cặp tăng đều
Ưu tiên quy luật chính xác đến cuối, không cố định bước 1. CSV VNPT 6b872522 có 62 dòng tăng đều 4 cặp cuối, trong đó một dòng tăng đều cả 5 cặp. Cần xác nhận còn bán trước khi chọn.

## 2027-01-02 — Đã xác minh hai kiểu lặp tăng
Thay tiêu chí cách đều bằng giữ một hàng và tăng nghiêm ngặt hàng kia ở ba cặp cuối. VNPT 6b872522 có 4 giữ hàng chục, 414 giữ đơn vị. Viettel trả sau 23/05/2026 có 500 và 675. Không có bốn cặp. Đã kiểm tra cú pháp JS của Documents/SIM-lap-tang-1593.html ngoài repo. Cần kiểm tra còn bán khi chọn.

## 2027-01-02 — Đã kiểm tra lại số có ít chữ số khác nhau
Ưu tiên cụm lặp rõ và bộ chữ số nhỏ. Quét toàn CSV VNPT và kho Viettel, đối chiếu NumPy với set trên từng dòng. Không có bộ 2. Bộ 3 sau khi bỏ 0 đầu có 415 VNPT, 488 Viettel trả sau, trong đó 17 và 45 tính cả 0. Sửa con số 12 trước đây do dùng tập lọc sẵn. Bảng Documents/SIM-3-chu-so.html ngoài Git đã kiểm tra cú pháp. Xác nhận còn bán trước khi chọn.

## 2027-01-02 — Đã kiểm tra tần suất chữ số
Đếm đủ 10 vị trí, kiểm tra chéo bằng sắp xếp từng dòng VNPT 6b872522 và Viettel tháng 5. Không có 7 lần trở lên, 65 số đạt 6 lần, 10.104 số đạt 5 lần. Bảng Documents/SIM-lap-5-6.html ngoài repo đã kiểm tra cú pháp JS. Xác nhận còn bán trước khi chọn.

## 2027-01-02 — Đã kiểm tra mẫu 0 ABA ACA ADA
Không có dòng nào trùng cả 6 vị trí A trong CSV VNPT 6b872522 hoặc inventory.db kể cả khi cho phép các chữ còn lại trùng nhau. Kiểm tra lại khi có dữ liệu mới.

## 2027-01-02 — Đã xác minh lỗi tạo phiên Viettel, tích hợp còn bị chặn
Chromium trực tiếp không có laravel_session sau hơn 60 giây. Trang mới gọi omiSearchSimV2, trả mã nghiệp vụ 0 nhưng tìm 6868 hiện 0 kết quả và bảng không khớp. README.md ghi khác biệt so với mã cũ. Cần kiểm chứng giao thức tìm kiếm và phân trang trước khi cập nhật kho.

## 2027-01-02 — Đã xác minh Viettel V2 cho Jobs
Giữ V1. V2 dùng form Chromium, một luồng, giữ số ở cha, tách khi từ 30 dòng, khi tổng báo thiếu hoặc chưa đủ độ sâu tùy chọn. Kiểm thử SQLite giả lập cha 40, con 20/30/20. Đã sửa hộp thoại rỗng chặn lần tìm sau. Thử trực tiếp trả trước 03444* và 10 nhánh con được cùng 24 số, không chênh lệch. Job tạm 034512 trả trước lưu 1, trả sau 12. 26 test đạt. Xem docs/viettel-v2.md. Chưa kiểm tra proxy hoặc độ phủ toàn mạng, giữ cập nhật kho độc lập V1.

## 2027-01-02 — Đã xác minh 45 luồng Viettel và cập nhật kho V2, thử kho thật bị giới hạn
Viettel cố định 45 luồng, giữ tách từ 30. Dùng chung Chromium và giãn thao tác tối thiểu 5 giây trong từng lượt vì hai tab độc lập bị báo quá nhanh. Jobs tạm chạy 2 mẫu thật hoàn thành 4 số. Kho tạm bị báo vượt hạn mức, không công bố. Đã kiểm tra 45 luồng bằng dữ liệu giả, cập nhật kho V2 trả trước và trả sau độc lập, 29 test đạt. Đã chạy lại dịch vụ, không thay kho thật. Khi có hạn mức, xác minh cập nhật thực tế trên phạm vi nhỏ theo docs/viettel-v2.md.

## 2027-01-02 — Đã sửa cách hiểu 45 cho Viettel
Thay quyết định khóa luồng trước đây. V1 và debug gửi page_size=45, V2 chọn desktop theo mã trang (45, mobile 15). Tách từ 30. Khôi phục luồng tùy chọn 1–50 cho Jobs và Kho số V2. 30 kiểm thử đạt, API giữ 7 luồng và chỉnh được khi tiếp tục. Đã khởi động lại. Chưa kiểm tra trực tiếp POST tìm kiếm V2 sau khi chạm hạn mức. Đối chiếu lại khi nhà mạng cấp hạn mức.

## 2027-01-02 23:19 UTC+7 — Đã hoàn tất [bàn giao Viettel V2](docs/HANDOFF_VIETTEL_V2.md)
Đã kiểm tra API và giao diện phản hồi, 4 job hoàn thành, kho không chạy. Không gửi thêm lượt tìm kiếm. Quyết định cuối là 45 số/trang, 1–50 luồng tùy chọn, tách từ 30. Tiếp theo xác minh POST V2 khi có hạn mức và thử cập nhật kho nhỏ trong DB tạm.
