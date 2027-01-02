"""Viettel V2. Search through the public SIM form, using its own response."""
import re
import time
from contextlib import ExitStack


import requests
from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout

from core.base_crawler import BaseCrawler, SessionExpiredError
from core.request_errors import SessionSetupError
from core.config import load_config
from core.viettel_auth import _build_proxy_args

PAGE = "https://vietteltelecom.vn/di-dong/sim-so"
SEARCH = "https://apigami.viettel.vn/mvt-api/myviettel.php/omiSearchSimV2"


def search_text(pattern):
    if len(pattern) != 10 or not re.fullmatch(r"0[0-9]{2,9}\?*", pattern):
        raise ValueError("V2 cần 10 ký tự, ít nhất 3 số đầu, sau đó chỉ dùng dấu ?.")
    return pattern.rstrip("?") + ("*" if "?" in pattern else "")


def parse_result(data, pattern):
    search_text(pattern)
    if not isinstance(data, dict):
        raise SessionSetupError("V2 thiếu đối tượng JSON.")
    if data.get("request_captcha") not in (0, "0", None):
        raise SessionSetupError("Viettel yêu cầu xác minh. Đã dừng job V2.")
    if data.get("errorCode") not in (0, "0"):
        raise SessionSetupError("Viettel V2 trả mã lỗi hoặc thiếu errorCode.")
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
    if type(total) is not int or total < 0 or (total > len(rows) and "?" not in pattern):
        raise SessionSetupError("V2 trả thiếu dữ liệu hoặc thay đổi phân trang.")
    return numbers


class ViettelV2Crawler(BaseCrawler):
    def __init__(self, job_id, store):
        super().__init__(job_id, store)
        meta = store.get_meta(job_id)
        self._no_proxy = meta["no_proxy"]
        self.min_digits = meta.get("min_prefix_digits", 3)
        self._postpaid = meta["isdn_type"] == 22

    def _worker_loop(self, thread_num):
        with ExitStack() as stack:
            self._tl.stack = stack
            self._tl.page = None
            super()._worker_loop(thread_num)

    def _action(self, page, action):
        def matches(response):
            return response.request.method == "POST" and response.url.split("?")[0] == SEARCH

        if hasattr(self._tl, "last_response"):
            time.sleep(max(0, 5 - (time.monotonic() - self._tl.last_response)))
        start = time.monotonic()
        self._tl.request = dict(method="POST", url=SEARCH)
        with page.expect_response(matches) as pending:
            action()
        response = pending.value
        self._tl.last_response = time.monotonic()
        snapshot = requests.Response()
        snapshot.status_code = response.status
        snapshot.headers["Content-Type"] = response.headers.get("content-type", "")
        snapshot._content = response.body()
        self._tl.request.update(response=snapshot, duration=round((time.monotonic()-start)*1000))
        if response.status != 200:
            raise SessionSetupError(f"Viettel V2 HTTP {response.status}.")
        try:
            result = snapshot.json()
        except ValueError:
            raise SessionSetupError("Viettel V2 không trả JSON.") from None
        if not isinstance(result, dict) or result.get("request_captcha") not in (0, "0", None):
            raise SessionSetupError("Viettel yêu cầu xác minh hoặc đã đổi phản hồi.")
        if "quá nhanh" in str(result.get("message", "")).lower():
            raise SessionSetupError("Viettel báo thao tác quá nhanh. Đã dừng, hãy chờ trước khi tiếp tục.")
        if result.get("errorCode") not in (0, "0"):
            raise SessionSetupError("Viettel V2 từ chối yêu cầu. Kiểm tra lịch sử lỗi.")
        return result

    def _open(self):
        proxy = None
        if not self._no_proxy:
            _, server, username, password = _build_proxy_args(load_config())
            proxy = dict(server=server, username=username, password=password)
        pw = self._tl.stack.enter_context(sync_playwright())
        browser = pw.chromium.launch(proxy=proxy)
        self._tl.stack.callback(browser.close)
        page = browser.new_page()
        page.set_default_timeout(30000)
        self._action(page, lambda: page.goto(PAGE, wait_until="domcontentloaded"))
        self._action(page, page.get_by_text("Sim thường", exact=True).filter(visible=True).first.click)
        # Both checkboxes can be selected. Pick the requested one before clearing the other.
        labels = ["Trả trước", "Trả sau"]
        if self._postpaid:
            labels.reverse()
        for label in labels:
            self._select(page, label, label == labels[0])
        return page

    @staticmethod
    def _select(page, label, wanted):
        control = page.locator("label:visible").filter(has_text=re.compile("^" + label + "$"))
        check = control.locator('input[type="checkbox"]')
        if check.is_checked() != wanted:
            control.get_by_text(label, exact=True).click()
        if check.is_checked() != wanted:
            raise SessionSetupError("Không xác nhận được loại thuê bao " + label)

    def fetch(self, pattern):
        query = search_text(pattern)
        try:
            if self._tl.page is None:
                self._tl.page = self._open()
            page = self._tl.page
            self._select(page, "Trả trước", not self._postpaid)
            self._select(page, "Trả sau", self._postpaid)
            page.locator('input[type=text]:visible').fill(query)
            button = page.get_by_text("Tìm kiếm", exact=True).filter(visible=True).first
            data = self._action(page, button.click)
            self._tl.total = data.get("totalItems", 0)
            numbers = parse_result(data, pattern)
            if not numbers:
                self._close_empty_result(page)
            return numbers
        except SessionSetupError as error:
            raise SessionExpiredError(str(error)) from error
        except BrowserTimeout:
            error = SessionSetupError("V2 hết thời gian chờ trang hoặc phản hồi tìm SIM.")
            raise SessionExpiredError(str(error)) from error

    @staticmethod
    def _close_empty_result(page):
        # An empty search leaves the previous table behind a blocking dialog.
        dialog = page.get_by_role("dialog").filter(has_text="Không có dữ liệu. Vui lòng thử lại.")
        try:
            dialog.wait_for(state="visible", timeout=2500)
        except BrowserTimeout:
            if page.get_by_role("dialog").count():
                raise SessionSetupError("V2 gặp thông báo chưa nhận diện. Kiểm tra trang Viettel.")
            return
        dialog.get_by_text("Quay lại", exact=True).click()
        dialog.wait_for(state="hidden")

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
        self.logger.info("[T1] V2 pattern=%s got=%d saved=%d children=%d",
                         pattern, len(numbers), saved, len(children))
