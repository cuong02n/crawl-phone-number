## Quy tắc cập nhật Phone Crawler

Đọc README.md và PROGRESS.md trước khi làm việc. Luôn cập nhật tài liệu cùng phiên với thay đổi. Ghi ngày, kết quả kiểm tra và bước tiếp theo vào PROGRESS.md kể cả khi chỉ khởi động hoặc xác minh. Khi đổi mã, cấu hình, cách chạy hay vị trí nguồn, cập nhật README.md và hướng dẫn liên quan. Nếu thay đổi ảnh hưởng cả hai repo, đồng bộ README.md của crawl-phone-number và docs/phone-crawler.md của Portfolio. Ghi tên repo, đường dẫn tương đối và ví dụ đường dẫn tuyệt đối. Xác định lại gốc Git trên từng máy, không phụ thuộc ổ đĩa cố định. Frontend nằm trong Portfolio tại src/features/phone-crawler, không phục hồi ui/ cũ.

Kho số độc lập với Jobs. Không tạo job khi cập nhật kho, không tự nhập CSV hay đồng bộ kho từ job. Giữ hai luồng riêng trên giao diện và API.
