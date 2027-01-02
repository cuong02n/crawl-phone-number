# Sim Crawler Dashboard

[Bàn giao Viettel V2 cho agent tiếp theo · 02/01/2027](docs/HANDOFF_VIETTEL_V2.md)

**Jobs Viettel** · [Hướng dẫn V2 và cách quay lại V1](docs/viettel-v2.md). Giao diện mặc định V2 cho job mới. V2 gọi trực tiếp `omiSearchSimV2` không lưu cookie (1 request/mẫu, `Connection: close` xoay IP khi dùng proxy, không cần Chromium), hỗ trợ `0*`, `03*`, `08*`, `09*` và đầu 3–10 chữ số. Tài liệu về cookie và Laravel chỉ áp dụng cho V1. Khi một Job hoàn tất đủ dữ liệu (không lỗi), backend tự động cập nhật mốc mới nhất vào Kho số (`inventory.db`); không còn luồng cập nhật riêng trên Kho số. Viettel dùng page_size=45, ngưỡng tách 30 số, số luồng tùy chọn 1–50.

## Chạy cả Phone Crawler bằng một lệnh

Tại thư mục gốc Portfolio, chạy `npm run crawler`. Từ bất kỳ thư mục PowerShell nào trên máy hiện tại, dùng `npm --prefix "D:/CODE/Portfolio" run crawler`.

Mở [Jobs](http://127.0.0.1:3000/projects/phone-crawler/jobs). Giữ terminal mở. Lệnh dùng lại dịch vụ đã chạy, khởi động phần còn thiếu và không tự chạy job. Tạm dừng job trước khi nhấn Ctrl+C. Backend dùng 127.0.0.1:9000, không tự tải lại. API và WebSocket đã có trong Portfolio/.env.

Máy mới cần cài thư viện Python theo requirements.txt ở crawl-phone-number và chạy `npm ci` ở Portfolio một lần. Ưu tiên Python trong .venv của backend, sau đó dùng python trên PATH. Mặc định Portfolio/.env.development tìm ../crawl-phone-number cạnh Portfolio. Nếu hai repo khác ổ, tạo Portfolio/.env.development.local với dòng ví dụ `CRAWLER_BACKEND_DIR="E:/My Projects/crawl-phone-number"`. Thay đường dẫn Portfolio trong lệnh theo máy mới. Dùng `npm run dev` khi chỉ cần frontend.


[Hướng dẫn sử dụng và vận hành trên Windows](docs/VAN_HANH.md)

Công cụ tự động thu thập số điện thoại sim số đẹp từ Viettel và VNPT, kết hợp dashboard quản lý job và bộ lọc số đẹp.

---

## Chọn chức năng

| Bạn muốn làm gì? | Mở ở đâu? |
|---|---|
| Xem tiến độ, kết nối và tổng số dòng đã lưu qua các job | [Dashboard](http://127.0.0.1:3000/projects/phone-crawler) |
| Cập nhật, tra cứu số, so sánh hai lượt thành công liên tiếp hoặc tải CSV theo nhóm | [Kho số](http://127.0.0.1:3000/projects/phone-crawler/inventory) |
| Crawl riêng, xem log, tạm dừng, tiếp tục hoặc thử lại phần lỗi | [Jobs](http://127.0.0.1:3000/projects/phone-crawler/jobs) |
| Lọc xem trước và tải file CSV gốc của job | [Explorer](http://127.0.0.1:3000/projects/phone-crawler/explorer) |
| Lưu và kiểm tra proxy cho Viettel hoặc Vietnamobile | [Settings](http://127.0.0.1:3000/projects/phone-crawler/settings) |

Kho số và Jobs hoạt động độc lập. Khi cập nhật kho, hệ thống quét lại toàn bộ phạm vi đã chọn. Nếu bị gián đoạn, kho cũ vẫn dùng được và lần cập nhật sau bắt đầu lại từ đầu. Chỉ Jobs hỗ trợ Resume.

Bản local dùng FastAPI và SQLite. Chạy `python app.py` để mở backend tại `127.0.0.1:9000`. Giữ dịch vụ trên máy cá nhân trong thời gian chưa triển khai xác thực và phân quyền. Admin Token đã được bỏ khỏi giao diện. Cookie, CSRF và token nhà mạng vẫn áp dụng theo từng dịch vụ.

## Phone Crawler trên máy mới

| Thành phần | Đường dẫn tính từ gốc repo | Ví dụ đường dẫn đầy đủ trên máy hiện tại |
| --- | --- | --- |
| Backend crawl-phone-number | `app.py` | `D:\CODE\crawl-phone-number\app.py` |
| Frontend Portfolio | `src/features/phone-crawler/CrawlerApp.jsx` | `D:\CODE\Portfolio\src\features\phone-crawler\CrawlerApp.jsx` |

Frontend đã chuyển sang Portfolio. Không khôi phục `ui/` từ Git khi thấy thiếu thư mục này. Nếu có `ui/dist`, cổng 9000 có thể hiển thị bản cũ.

Cài Git, Python 3.11, Node.js và npm. Nếu chưa có hai repo, chạy trong thư mục tùy chọn có quyền ghi và có quyền truy cập GitHub tương ứng.

```powershell
git clone https://github.com/cuong02n/crawl-phone-number.git
git clone https://github.com/cuong02n/Portfolio.git
```

Hai repo có thể nằm khác ổ hoặc đổi tên. Trong mỗi terminal PowerShell, mở thư mục bất kỳ bên trong đúng repo. Lệnh Git bên dưới lấy đường dẫn tuyệt đối trên máy đó. Nếu đang ở ngoài repo, thay dòng đầu mỗi khối bằng đường dẫn đầy đủ thực tế, ví dụ `$be = 'E:\My Projects\crawl-phone-number'` hoặc `$fe = 'C:\Work\Portfolio'`. Kiểm tra `git remote get-url origin` nếu có nhiều bản sao.

**Terminal 1 · crawl-phone-number**

```powershell
$be = git rev-parse --show-toplevel
Set-Location -LiteralPath $be
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 9000
```

**Terminal 2 · Portfolio**

```powershell
$fe = git rev-parse --show-toplevel
Set-Location -LiteralPath $fe
npm ci
npm run dev -- --host 127.0.0.1 --strictPort
```

Các lần sau có thể bỏ bước tạo môi trường và cài thư viện nếu phụ thuộc chưa đổi. Có thể thay hai lệnh khởi động bằng npm run crawler tại Portfolio.

Mở [Phone Crawler](http://127.0.0.1:3000/projects/phone-crawler). Kiểm tra [thống kê](http://127.0.0.1:9000/api/stats) trả JSON và kết nối `/ws` trong DevTools. Dừng từng server bằng Ctrl+C.

Backend local dùng SQLite. Khi đổi máy, kiểm tra riêng `inventory.db`, `jobs.db`, `data/`, `logs/` và `config.json` trước khi chạy nếu cần giữ dữ liệu cũ. Dừng backend trước khi sao chép dữ liệu. Cấu hình PostgreSQL và token trong tài liệu triển khai chỉ áp dụng cho backend hỗ trợ chúng.

### Streamlit (legacy, vẫn dùng được)

```bash
streamlit run dashboard.py
```

Mở trình duyệt tại `http://localhost:8501`.

---

## Cấu trúc dữ liệu đầu ra

| Đường dẫn | Nội dung |
|---|---|
| `data/{network}_{job_id}.csv` | CSV không tiêu đề. Dòng mới ghi `số,YYYY-MM-DD HH:MM:SS`. Dòng cũ có thể chỉ chứa số. |
| `logs/{job_id}.log` | Log tiến trình của từng job |
| `jobs.db` | SQLite lưu trạng thái toàn bộ job và queue |

---

## Hướng dẫn sử dụng

### 1. Điều kiện tạo job qua API

- **VNPT luôn kết nối trực tiếp, không cần proxy.** Không gửi thông tin proxy. Không kiểm tra DNS proxy hoặc đọc proxy từ biến môi trường cho VNPT. Giữ quy tắc này khi sửa API, form và crawler.

Trong Settings, nhấn Lưu để gửi `proxy_dns`, `username`, `password` và `proxy_mode` qua `POST /api/config`. Backend local lưu vào `config.json`. Khi tạo job qua `POST /api/jobs`, không gửi lại tài khoản proxy. Viettel và Vietnamobile dùng `no_proxy` để chọn chế độ và đọc cấu hình tại backend khi cần. VNPT gửi `network`, `threads`. Khi đổi máy chủ, kiểm tra cấu hình trên chính backend mới.
- Viettel V1 cần cookie, CSRF và loại thuê bao 2 hoặc 22. Vietnamobile cần token. Cả hai cần proxy DNS trừ khi chọn `no_proxy`.
- VNPT tự mở rộng từ 5 đầu số. Một job trên giao diện có thể gửi nhiều truy vấn. Nếu còn pattern lỗi khi hết hàng đợi, trạng thái là `completed_with_errors`. Chọn Retry failed để thử lại các pattern lỗi.

### Lưu dữ liệu và chuyển máy

Mỗi job có một CSV. Khi ghi lần đầu mỗi lượt chạy, crawler lập chỉ mục SQLite tạm từ cột số trong CSV hiện có. Chỉ ghi các số mới trong cùng job, kể cả khi nhiều luồng chạy hoặc sau khi resume. Dữ liệu lịch sử và số trùng giữa các job được giữ nguyên. Với file lớn, lần ghi đầu sau resume cần thời gian và dung lượng tạm.

Chạy một backend trên mỗi bộ dữ liệu. Dừng backend trước khi sao chép `jobs.db`, `data/`, `logs/` và `config.json`. Giữ kín thông tin phiên. Khi mở DB, backend tạo bảng trước khi nâng cấp, chuẩn hóa đường dẫn theo tên job và đếm lại các dòng không trống trong CSV, kể cả dòng trùng cũ. SQLite lưu đường dẫn tương đối, API trả đường dẫn đầy đủ trên máy hiện tại. Nếu thiếu CSV và bộ đếm lớn hơn 0, khôi phục file trước khi resume. Job chưa lưu số có thể chưa có CSV. Explorer cũng hiển thị file không còn job trong DB.

### Kiểm tra và đọc lỗi kết nối

Trong Settings, lưu cấu hình rồi chọn **Kiểm tra proxy**. `POST /api/config/test` dùng cấu hình đã lưu trên backend để gọi HTTPS tới example.com, không khởi tạo job. HTTP 200 chỉ xác nhận phép thử này. Nếu API trả 502 kèm HTTP 407 thì proxy từ chối xác thực. Kiểm tra tên đăng nhập, mật khẩu và quyền sử dụng. Với PROXY_MISSING hoặc PROXY_ADDRESS, nhập lại host:port rồi lưu. DNS, TLS và TIMEOUT lần lượt chỉ lỗi phân giải tên, kết nối bảo mật và hết thời gian chờ.

Trong Jobs, lỗi truy vấn gần nhất hiện trên thẻ job qua `fail_reason` (REST và WebSocket), kể cả khi job đang chạy hoặc kết thúc có lỗi. Xem log để đối chiếu các lần lỗi trước. HTTP 419 cần phiên mới, HTTP 429 cần dừng và chờ. Khi chọn dùng proxy mà cấu hình bị xóa, backend báo lỗi thay vì tự chuyển sang kết nối trực tiếp. VNPT không cần bước kiểm tra này.

### Cấu hình proxy cho Viettel và Vietnamobile

Nếu IP bị chặn, điền thông tin proxy trước khi crawl:

```
DNS (ip:port) : 43.153.237.55:2334
Username      : your_username
Password      : your_password
```

Nhấn **💾 Lưu**. Kiểm tra điều kiện riêng theo nhà mạng ở trên.

> Chỉ chọn chạy không proxy ở nhà mạng hỗ trợ.

---

### 2. Tạo Job crawl mới

**Viettel V1:**

1. Chọn nhà mạng: `viettel`
2. Nhập pattern, dùng `?` làm wildcard:
   - `09????????` — toàn bộ đầu số 09x
   - `0901??????` — chỉ 0901xx xxxx
   - `090188????` — chỉ 090188 xxxx
3. Nhấn **🚀 Bắt đầu**

**VNPT:**

1. Chọn nhà mạng: `vnpt`
2. Pattern bỏ qua — VNPT tự động crawl toàn bộ 5 prefix: `082, 085, 088, 091, 094`
3. Nhấn **🚀 Bắt đầu**

> Có thể tạo nhiều job song song với các pattern khác nhau.

---

### 3. Quản lý Job đang chạy

Mỗi job hiển thị dưới dạng một expander trong phần **📋 Jobs**:

```
🟢 `a1b2c3d4` — VIETTEL `09????????` — 12,450 số — 34.2%
```

| Nút | Tác dụng |
|---|---|
| **⏸ Pause** | Dừng graceful sau pattern hiện tại, queue giữ nguyên trong DB |
| **▶ Resume** | Tiếp tục từ đúng chỗ đang dở |
| **🔁 Retry** | Reset các pattern bị lỗi về `pending` để crawl lại |
| **🗑 Xóa** | Dừng và xóa toàn bộ job (không xóa file CSV đã xuất) |

**Progress bar** hiển thị:
- `done` — số pattern đã xử lý xong
- `pending` — pattern còn trong queue
- `failed` — pattern bị lỗi (có thể retry)

**Log tail** hiển thị 40 dòng cuối của `logs/{job_id}.log` ngay trong expander.

---

### 4. Resume sau khi tắt chương trình

Khi khởi động lại backend, các job đang chạy dở được tự động phát hiện và chuyển sang trạng thái `🟡 PAUSED`. Nhấn **▶ Resume** để tiếp tục.

---

### Cập nhật kho số độc lập

**Kho số** và **Jobs** có chức năng, API và dữ liệu riêng. Tạo, chạy, thử lại hay xóa job không tác động đến kho. Cập nhật kho không tạo job, không đọc jobs.db và không cần CSV của Jobs.

1. Mở [Kho số](http://127.0.0.1:3000/projects/phone-crawler/inventory). Chọn **Cập nhật dữ liệu** trên một thẻ hoặc **Chọn kho cần cập nhật** để tạo mốc đầu ngay cả khi chưa từng chạy job.
2. Kiểm tra nhà mạng, loại thuê bao và số luồng. VNPT kết nối trực tiếp. Viettel dùng V2 với 45 số mỗi trang. Vietnamobile cần token. Nhấn **Bắt đầu cập nhật**.
3. Theo dõi số đã nhận, số mẫu còn chờ và lỗi ngay trên Kho số. Mỗi backend chạy một lượt cập nhật kho tại một thời điểm. Khi dừng, lỗi, trống hoặc mất tiến trình, kho trước vẫn dùng được. Bắt đầu lại từ đầu nếu bị gián đoạn.
4. Lịch sử chỉ so sánh các lượt cập nhật kho thành công cùng phạm vi. **Mới** là chưa từng thấy, **Vẫn còn** có trong cả hai lượt, **Xuất hiện lại** từng thấy trước đó nhưng vắng ở lượt trước, **Không còn thấy** vừa vắng ở lượt mới. Chưa thể suy ra số đã bán. Tải CSV theo nhóm hoặc toàn bộ lượt mới nhất. Tra cứu bằng 9–11 chữ số để xem lần đầu và lần cuối thấy theo thời điểm cập nhật. Số VNPT 9 chữ số được thêm 0 ở đầu.

Dữ liệu kho chỉ lưu trong `inventory.db` tại gốc backend (ví dụ `D:\CODE\crawl-phone-number\inventory.db`). Giữ ba mốc đã nhập trước khi tách chức năng. Khi đổi máy, dừng backend và sao chép inventory.db cùng file WAL nếu có. Thiếu file này thì kho khởi tạo trống, không tự nhập từ Jobs. Sao lưu riêng jobs.db, data/ và logs/ nếu cần giữ lịch sử job.

API gồm `POST /api/inventory/refresh`, `POST /api/inventory/cancel`, `GET /api/inventory`, `GET /api/inventory/lookup?phone=...` và `GET /api/inventory/{revision}/export/{group}` cho nhóm all, added, retained, returned, missing.

### 5. Lọc số đẹp (Data Explorer)

Mở [Explorer](http://127.0.0.1:3000/projects/phone-crawler/explorer).

1. Chọn file CSV từ danh sách
2. Chọn một hoặc nhiều bộ lọc:

| Preset | Ví dụ |
|---|---|
| Tứ quý (xxxx) | 0901**1111**23 |
| Ngũ quý (xxxxx) | 090**99999** |
| Taxi (abcabc) | 090**123123** |
| Lặp đôi (aabbcc) | 090**112233** |
| Sảnh xyzxyz | 090**234234** |
| Sảnh xyztxyzt | 09**12341234** |
| Tiến đều (4 số cuối) | 09012**3456** |
| Sảnh tiến (≥4 số) | 090**1234**56 |
| Toàn số chẵn | **0802468024** |

3. Kiểm tra số lượng và kết quả khớp trên giao diện.
4. Nút tải xuống lấy CSV gốc đang chọn. Để tải riêng các nhóm biến động, vào Kho số.

---

### 6. Lọc hàng loạt bằng script (không qua UI)

Sửa đường dẫn trong `filter.py` rồi chạy:

```bash
python filter.py
```

Output ghi vào `{input_file}_filtered.csv` với tất cả các cột filter.

---

### 7. Xem log realtime từ terminal

```bash
# Thay {job_id} bằng ID thực, ví dụ: a1b2c3d4
tail -f logs/a1b2c3d4.log
```

---

## Thêm nhà mạng mới

1. Tạo `crawlers/{ten_mang}.py` kế thừa `BaseCrawler`
2. Implement `fetch(pattern) -> list[str]`
3. Thêm vào `st.selectbox` và hàm `_make_crawler()` trong `dashboard.py`

Tham khảo `crawlers/viettel.py` (dùng wildcard `?`) hoặc `crawlers/vnpt.py` (dùng prefix riêng).

---

## Trạng thái Job

```
PENDING → RUNNING → COMPLETED
                  ↘ PAUSED   → RUNNING  (resume)
                  ↘ COMPLETED_WITH_ERRORS → RUNNING (retry)
                  ↘ FAILED → RUNNING (sau khi xử lý nguyên nhân)
```

---

## Lưu ý

- `inventory.db` nằm ngoài Git. Một số file vận hành cũ vẫn đang được Git theo dõi, kiểm tra danh sách staged trước khi commit.
- Không xóa `jobs.db` khi đang có job chạy.
- XSRF token trong Viettel crawler có thể hết hạn — lấy lại phiên trong giao diện khi phiên hết hạn.

## Theo dõi yêu cầu và thử lại mẫu lỗi

Mở [Jobs](http://127.0.0.1:3000/projects/phone-crawler/jobs) trên máy chạy backend. **Log gần đây** hiển thị các dòng mới nhất theo luồng. **Lịch sử lỗi** cho phép chọn job, lọc theo luồng, mẫu hoặc mã lỗi và mở từng dòng để xem phản hồi. Dừng cuộn chỉ dừng cập nhật bảng. Trang đầu lịch sử tự làm mới mỗi 4 giây khi đang xem trực tiếp.

- HTTP 200 vẫn có thể đi kèm lỗi nghiệp vụ như VNPT trả mã -1. Mã và nội dung gốc được giữ khi thử lại. Nhãn dưới mẫu phản ánh trạng thái mới nhất trong bảng queue của jobs.db. Lỗi ngoài job hoặc job đã xóa có thể thiếu nhãn.
- Khi hết việc, job còn mẫu failed sẽ kết thúc ở completed_with_errors. Kiểm tra nguyên nhân rồi bấm **Thử lại mẫu lỗi** trên chính job đó. Backend chuyển mẫu failed sang pending, sau đó processing rồi done hoặc failed. Mẫu đã done được giữ nguyên. Không tự lặp sau khi kết thúc. Job có thể sinh thêm mẫu con. Thao tác này độc lập với cập nhật Kho số.
- Số lần lỗi trong lịch sử có thể khác số mẫu cần thử lại. GET /api/failures trả danh sách, GET /api/failures/{id} trả chi tiết. Backend giữ tối đa 2.000 lần lỗi gần nhất trong request_history.db ở gốc backend. Nội dung văn bản được che một số dữ liệu nhạy cảm và giới hạn 16 KiB, bỏ qua phản hồi trên 512 KiB. Timeout có thể không có body. Không thể khôi phục body trước khi bật ghi lịch sử.
- Khi đổi máy, dừng backend và sao chép thêm request_history.db nếu cần lịch sử, ví dụ từ D:/CODE/crawl-phone-number/request_history.db sang thư mục chứa app.py trên máy mới. Giữ file này riêng tư.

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

Phiên Viettel cần kiểm tra tính tương thích khi trang đã hiển thị nhưng thiếu laravel_session. Xem mục chẩn đoán trong [hướng dẫn vận hành](docs/VAN_HANH.md).

### Kiểm tra Chromium ngày 02/01/2027

Trang chuyển sang /vx/di-dong/sim-so. Trong phiên Chromium trực tiếp, trang gọi omiSearchSimV2 và nhận JSON thành công khi chưa có laravel_session sau hơn 60 giây. Khi thử 6868 trên SIM thường, trang báo 0 kết quả nhưng bảng vẫn hiện số không khớp. Không dùng bảng này để cập nhật kho khi chưa xác nhận bộ lọc.

Backend hiện chờ laravel_session và D1N trong core/viettel_auth.py trước khi dùng /api/get/sim trong crawlers/viettel.py. Lỗi thiếu cookie xảy ra trước bước tìm SIM. Tăng retry của queue không giải quyết được. Cần đối chiếu giao thức tích hợp hiện hành và xác minh kết quả theo mẫu trước khi bật lại cập nhật Viettel.
