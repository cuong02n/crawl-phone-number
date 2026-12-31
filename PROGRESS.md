# Phone Crawler

## 2026-12-31 — Đã xác minh khởi động local

Frontend Portfolio tại src/features/phone-crawler, backend crawl-phone-number tại app.py. HTTP 200 cho /projects/phone-crawler trên 3000 và /api/stats trên 9000. Đã ghi cách tìm đường dẫn khi đổi máy. Tiếp theo kiểm tra WebSocket và thao tác job khi cần. Chưa chạy crawl.

## 2026-12-31 — Đã kiểm tra VNPT giới hạn, còn lỗi chuyển máy

Hai truy vấn thật qua VNPTCrawler._query trả 0 và 32 số. Phát lại lô 32 qua một worker với schema sao từ DB hiện có trong thư mục tạm. CSV 32 dòng có thời gian theo mã local chưa commit, SQLite 32, done 1, failed 0, log có nội dung. Không tạo job trên API. VNPT không gắn proxy từ config. Cache Viettel không hợp lệ, chưa thử Vietnamobile. Ba job completed đều trỏ về ổ E cũ. CSV VNPT 4e526d4c ít hơn bộ đếm 2661 dòng, Viettel f8ed5a0f ít hơn 4 dòng. DB mới lỗi ALTER trước CREATE. Tiếp theo kiểm tra nguyên nhân lệch số, xử lý đường dẫn và schema trước khi resume hoặc chuyển máy.
