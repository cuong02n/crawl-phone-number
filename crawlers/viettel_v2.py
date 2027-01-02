"""Viettel V2. Stateless single-request HTTP search via omiSearchSimV2."""
import re
import threading
import time
import requests

from core.base_crawler import BaseCrawler, SessionExpiredError
from core.config import VIETTEL_PAGE_SIZE, build_proxies, load_config
from core.request_errors import CarrierLimitError, ProxyConfigError, SessionSetupError

SEARCH = "https://apigami.viettel.vn/mvt-api/myviettel.php/omiSearchSimV2"

_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://vietteltelecom.vn",
    "Referer": "https://vietteltelecom.vn/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    # Close each TCP tunnel so rotating proxies assign 1 fresh IP per request.
    "Connection": "close",
}

_DIRECT_DELAY = 5.0


def inventory_seeds(pattern):
    """Keep the original scope key but search at least three digits per request."""
    if pattern in ("0?????????", "03????????", "08????????", "09????????"):
        prefixes = ("03", "08", "09") if pattern == "0?????????" else (pattern[:2],)
        return [prefix + digit + "???????" for prefix in prefixes for digit in "0123456789"]
    search_text(pattern)
    return [pattern]


def search_text(pattern):
    if len(pattern) != 10 or not re.fullmatch(r"0[0-9]{2,9}\?*", pattern):
        raise ValueError("V2 cần 10 ký tự, ít nhất 3 số đầu, sau đó chỉ dùng dấu ?.")
    return pattern.rstrip("?") + ("*" if "?" in pattern else "")


def check_response(data):
    if not isinstance(data, dict):
        raise SessionSetupError("V2 thiếu đối tượng JSON.")
    message = str(data.get("message", "")).casefold()
    if "hạn mức" in message:
        raise CarrierLimitError("Vượt quá hạn mức tìm kiếm SIM Viettel. Chờ hạn mức được cấp lại.")
    if "quá nhanh" in message:
        raise CarrierLimitError("Viettel báo thao tác quá nhanh. Hãy chờ trước khi tiếp tục.")
    if data.get("request_captcha") not in (0, "0", None):
        raise SessionSetupError("Viettel yêu cầu xác minh. Đã dừng job V2.")
    if data.get("errorCode") not in (0, "0"):
        raise SessionSetupError("Viettel V2 trả mã lỗi hoặc thiếu errorCode.")


def parse_result(data, pattern):
    search_text(pattern)
    check_response(data)
    rows = data.get("data")
    if not isinstance(rows, list):
        raise SessionSetupError("V2 thiếu danh sách data.")
    numbers = []
    for row in rows:
        phone = str(row.get("isdn", "")) if isinstance(row, dict) else ""
        if len(phone) == 9:
            phone = "0" + phone
        if not re.fullmatch(r"0[0-9]{9}", phone) or not phone.startswith(pattern.rstrip("?")):
            raise SessionSetupError("V2 trả số sai định dạng hoặc lệch đầu số. Không lưu.")
        numbers.append(phone)
    if len(numbers) != len(set(numbers)):
        raise SessionSetupError("V2 có số trùng trong cùng phản hồi.")
    # totalItems is often zero even with 45 rows. Never infer empty from it.
    total = data.get("totalItems", 0)
    if len(rows) > VIETTEL_PAGE_SIZE:
        raise SessionSetupError(f"Viettel trả quá {VIETTEL_PAGE_SIZE} số. Kiểm tra page_size.")
    if type(total) is not int or total < 0 or (total > len(rows) and "?" not in pattern):
        raise SessionSetupError("V2 trả thiếu dữ liệu hoặc thay đổi phân trang.")
    return numbers


class ViettelV2Crawler(BaseCrawler):
    def __init__(self, job_id, store):
        super().__init__(job_id, store)
        meta = store.get_meta(job_id)
        self._no_proxy = bool(meta.get("no_proxy", False))
        self.min_digits = meta.get("min_prefix_digits", 3)
        self._isdn_type = int(meta.get("isdn_type", 2))
        self._direct_lock = threading.Lock()
        self._next_direct = 0.0

    def run(self, threads: int = 1):
        """Expand 0* / 03* / 08* / 09* roots into 3-digit Viettel seeds on a fresh job."""
        if self.store.queue_count(self.job_id) == 1:
            job = self.store.get_job(self.job_id)
            root = job.get("pattern") if job else None
            if root in ("0?????????", "03????????", "08????????", "09????????"):
                seeds = inventory_seeds(root)
                self.store.clear_queue(self.job_id)
                self.store.enqueue(self.job_id, seeds)
                self.logger.info("V2 seed %s → %d 3-digit prefixes", root, len(seeds))
        super().run(threads)

    def _pace_direct(self):
        with self._direct_lock:
            while not self._stop_event.is_set() and time.monotonic() < self._next_direct:
                time.sleep(0.1)
            if self._stop_event.is_set():
                raise InterruptedError("V2 stopped")
            self._next_direct = time.monotonic() + _DIRECT_DELAY

    def fetch(self, pattern):
        key = search_text(pattern)
        params = {
            "isdn_type": str(self._isdn_type),
            "page_type": "",
            "page": "1",
            "page_size": str(VIETTEL_PAGE_SIZE),
            "key_search": key,
            "total_record": "1",
            "captcha": "",
            "sid": "",
        }
        try:
            # No session_id: rotating proxy assigns a fresh IP per request.
            proxies = None if self._no_proxy else build_proxies(load_config())
        except ProxyConfigError as error:
            raise SessionExpiredError(str(error)) from error

        if self._no_proxy:
            self._pace_direct()
        try:
            response = self._send(
                requests.post,
                SEARCH,
                params=params,
                headers=_HEADERS,
                proxies=proxies,
                timeout=20,
            )
        finally:
            if self._no_proxy:
                with self._direct_lock:
                    self._next_direct = max(self._next_direct, time.monotonic() + _DIRECT_DELAY)

        try:
            if response.status_code == 429:
                raise CarrierLimitError("Viettel HTTP 429. Chờ trước khi tiếp tục.")
            if response.status_code != 200:
                raise ValueError(f"HTTP {response.status_code}")
            try:
                data = response.json()
            except ValueError:
                raise SessionSetupError("Viettel V2 không trả JSON.") from None
            numbers = parse_result(data, pattern)
            self._tl.total = data.get("totalItems", 0)
            return numbers
        except CarrierLimitError as error:
            # Direct single IP cannot rotate away from rate limits -> stop cleanly.
            # Rotating proxy retries the pattern on a new IP via the FIFO queue.
            if self._no_proxy:
                raise SessionExpiredError(str(error)) from error
            raise
        except SessionSetupError as error:
            raise SessionExpiredError(str(error)) from error

    def _accept_result(self, pattern, numbers):
        # A short response can be a sample. Keep parent-only numbers too.
        prefix = pattern.rstrip("?")
        split = len(prefix) < 10 and (
            len(prefix) < self.min_digits or len(numbers) >= self.THRESHOLD
            or getattr(self._tl, "total", 0) > len(numbers)
        )
        children = [(prefix + digit).ljust(10, "?") for digit in "0123456789"] if split else []
        saved = self._save(numbers)
        self.store.finish_with_children(self.job_id, pattern, children)
        self.logger.info("[T%s] V2 pattern=%s got=%d saved=%d children=%d",
                         getattr(self._tl, "num", 1), pattern, len(numbers), saved, len(children))
