# Sim Crawler Dashboard

Công cụ tự động thu thập số điện thoại sim số đẹp từ Viettel và VNPT, kết hợp dashboard quản lý job và bộ lọc số đẹp.

---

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
$env:VITE_CRAWLER_API = 'http://127.0.0.1:9000/api'
$env:VITE_CRAWLER_WS = 'ws://127.0.0.1:9000/ws'
npm run dev -- --host 127.0.0.1 --strictPort
```

Các lần sau có thể bỏ bước tạo môi trường và cài thư viện nếu phụ thuộc chưa đổi. Đặt lại hai biến mỗi khi mở terminal mới hoặc lưu chúng trong `Portfolio/.env.local` theo cú pháp `KEY=value` rồi khởi động lại Vite.

Mở [Phone Crawler](http://127.0.0.1:3000/projects/phone-crawler). Kiểm tra [thống kê](http://127.0.0.1:9000/api/stats) trả JSON và kết nối `/ws` trong DevTools. Dừng từng server bằng Ctrl+C.

Backend local dùng SQLite. Khi đổi máy, kiểm tra riêng `jobs.db`, `data/` và `config.json` trước khi chạy nếu cần giữ dữ liệu cũ. Dừng backend trước khi sao chép dữ liệu. Cấu hình PostgreSQL và token trong tài liệu triển khai chỉ áp dụng cho backend hỗ trợ chúng.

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

Trong Settings, nhấn Lưu để gửi `proxy_dns`, `username`, `password` và `proxy_mode` qua `POST /api/config`. Backend local lưu vào `config.json`. Khi tạo job qua `POST /api/jobs`, không gửi lại tài khoản proxy. Viettel và Vietnamobile dùng `no_proxy` để chọn chế độ và đọc cấu hình tại backend khi cần. VNPT gửi `network`, `threads` và thêm `update_from` khi quét lại. Khi đổi máy chủ, kiểm tra cấu hình trên chính backend mới.
- Viettel cần cookie, CSRF và loại thuê bao 2 hoặc 22. Vietnamobile cần token. Cả hai cần proxy DNS trừ khi chọn `no_proxy`.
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

**Viettel:**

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

### Cập nhật kho số từ Jobs

1. Mở [Jobs](http://127.0.0.1:3000/projects/phone-crawler/jobs). Với quyền quản trị, chọn **Cập nhật dữ liệu** tại thẻ kho hoặc job đã xong. Thiếu quyền thì vào Settings.
2. Kiểm tra phạm vi đã khóa, số luồng và phiên. VNPT luôn trực tiếp. Viettel cần phiên còn hiệu lực, Vietnamobile cần token. Chọn **Bắt đầu quét lại** để tạo job và CSV riêng. Resume tiếp tục phần dở, Retry xử lý phần lỗi.
3. Theo dõi lịch sử quét. Kho cũ vẫn tra cứu được khi quét. Sau khi job hoàn tất, backend tự đối chiếu nền theo nhà mạng, loại thuê bao và pattern. Cùng phạm vi chỉ có một job chờ, đang chạy hoặc tạm dừng khi tạo mới.
4. Mốc đầu dùng số riêng biệt. Các lượt sau so với mốc thành công gần nhất. **Mới** là chưa từng thấy, **Vẫn còn** có ở cả hai lượt, **Xuất hiện lại** từng thấy trước đó nhưng vắng ở lượt trước, **Không còn thấy** vắng ở lượt mới. Không suy ra số đã bán. Chọn nhóm có dữ liệu để tải CSV hoặc tải toàn bộ kho hiện tại. Cột phone nên nhập dạng văn bản. Số VNPT 9 chữ số được thêm 0 ở đầu trong kho.
5. Tra cứu chính xác 9–11 chữ số để xem lần đầu và lần cuối thấy theo thời điểm hoàn thành job. Dashboard đếm dòng CSV của các job, có thể trùng giữa các lượt. Explorer giữ file gốc.

Backend dùng `inventory.db` cùng cấp `jobs.db` (ví dụ `D:\CODE\crawl-phone-number\inventory.db`). Dừng backend trước khi chuyển cả hai DB, file WAL nếu có, data/, logs/ và config.json. Khi thiếu kho, backend dựng lại từ job completed còn trong jobs.db và CSV tương ứng. CSV không có job bị bỏ qua. Không xóa job nếu cần dựng lại lịch sử. Lượt lỗi, trống, thiếu file, sai định dạng hoặc chưa xử lý hết hàng đợi không thay thế kho. Khi đã sửa file lỗi, khởi động lại backend để thử nhập lại.

API đọc gồm `GET /api/inventory`, `GET /api/inventory/lookup?phone=...` và `GET /api/inventory/{job_id}/export/{group}` cho lượt mới nhất của phạm vi (all, added, retained, returned, missing). Khi quét lại, `POST /api/jobs` có thêm `update_from` chứa ID job gốc.

**Progress bar** hiển thị:
- `done` — số pattern đã xử lý xong
- `pending` — pattern còn trong queue
- `failed` — pattern bị lỗi (có thể retry)

**Log tail** hiển thị 40 dòng cuối của `logs/{job_id}.log` ngay trong expander.

---

### 4. Resume sau khi tắt chương trình

Khi restart `dashboard.py`, các job đang chạy dở được tự động phát hiện và chuyển sang trạng thái `🟡 PAUSED`. Nhấn **▶ Resume** để tiếp tục — không mất dữ liệu.

---

### 5. Lọc số đẹp (Data Explorer)

Mở expander **📊 Data Explorer** ở phần main:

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

3. Preview hiển thị tối đa 5.000 dòng
4. Nhấn **📤 Xuất toàn bộ file** để lọc toàn bộ CSV (xử lý theo chunk, không giới hạn kích thước) — kết quả lưu vào `{tên_file}_filtered.csv`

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
                  ↘ FAILED   → PAUSED   (sau retry)
```

---

## Lưu ý

- `inventory.db` nằm ngoài Git. Một số file vận hành cũ vẫn đang được Git theo dõi, kiểm tra danh sách staged trước khi commit.
- Không xóa `jobs.db` khi đang có job chạy.
- XSRF token trong Viettel crawler có thể hết hạn — cập nhật lại trong `crawlers/viettel.py` nếu gặp lỗi 401/403.
