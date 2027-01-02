"""Viettel V2. Search through the public SIM form, using its own response."""
import asyncio
import re
import time
from contextlib import AsyncExitStack
from types import SimpleNamespace

import requests
from playwright.async_api import async_playwright, TimeoutError as BrowserTimeout

from core.base_crawler import BaseCrawler, SessionExpiredError
from core.request_errors import CarrierLimitError, SessionSetupError
from core.config import VIETTEL_PAGE_SIZE, load_config
from core.viettel_auth import _build_proxy_args

PAGE = "https://vietteltelecom.vn/di-dong/sim-so"
SEARCH = "https://apigami.viettel.vn/mvt-api/myviettel.php/omiSearchSimV2"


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
        self._no_proxy = meta["no_proxy"]
        self.min_digits = meta.get("min_prefix_digits", 3)
        self._postpaid = meta["isdn_type"] == 22

    def run(self, threads=1):
        # All Playwright objects belong to this loop. Only plain results cross threads.
        asyncio.run(self._run_browser(threads))

    async def _run_browser(self, threads):
        self._loop = asyncio.get_running_loop()
        self._browser = None
        self._launch_lock = asyncio.Lock()
        self._action_lock = asyncio.Lock()
        self._next_action = 0
        self._pages = {}
        async with AsyncExitStack() as stack:
            self._stack = stack
            try:
                await asyncio.to_thread(super().run, threads)
            finally:
                self._pages.clear()

    async def _close_worker(self, num):
        worker = self._pages.pop(num, None)
        if worker and worker.page:
            await worker.page.close()

    def _worker_loop(self, thread_num):
        try:
            super()._worker_loop(thread_num)
        finally:
            # Live thread reductions must not leave idle Chromium tabs behind.
            asyncio.run_coroutine_threadsafe(self._close_worker(thread_num), self._loop).result()

    async def _action(self, worker, action):
        page = worker.page

        def matches(response):
            return response.request.method == "POST" and response.url.split("?")[0] == SEARCH

        # All tabs share the same site session. Space actions across the entire scan.
        async with self._action_lock:
            while not self._stop_event.is_set() and time.monotonic() < self._next_action:
                await asyncio.sleep(0.1)
            if self._stop_event.is_set():
                raise InterruptedError("V2 stopped")
            self._next_action = time.monotonic() + 5
        start = time.monotonic()
        worker.request.update(method="POST", url=SEARCH)
        async with page.expect_response(matches) as pending:
            await action()
        response = await pending.value
        snapshot = requests.Response()
        snapshot.status_code = response.status
        snapshot.headers["Content-Type"] = response.headers.get("content-type", "")
        snapshot._content = await response.body()
        worker.request.update(response=snapshot, duration=round((time.monotonic()-start)*1000))
        if response.status == 429:
            raise CarrierLimitError("Viettel HTTP 429. Chờ trước khi tiếp tục.")
        if response.status != 200:
            raise SessionSetupError(f"Viettel V2 HTTP {response.status}.")
        try:
            result = snapshot.json()
        except ValueError:
            raise SessionSetupError("Viettel V2 không trả JSON.") from None
        check_response(result)
        return result

    async def _open(self, worker):
        async with self._launch_lock:
            if self._browser is None:
                proxy = None
                if not self._no_proxy:
                    _, server, username, password = _build_proxy_args(load_config())
                    proxy = dict(server=server, username=username, password=password)
                pw = await self._stack.enter_async_context(async_playwright())
                self._browser = await pw.chromium.launch(proxy=proxy)
                self._stack.push_async_callback(self._browser.close)
                # Viettel's form selects page_size=45 on desktop and 15 on mobile.
                self._context = await self._browser.new_context(
                    is_mobile=False, viewport={"width": 1440, "height": 900},
                )
            if self._stop_event.is_set():
                raise InterruptedError("V2 stopped")
            worker.page = page = await self._context.new_page()
        page.set_default_timeout(30000)
        await self._action(worker, lambda: page.goto(PAGE, wait_until="domcontentloaded"))
        await self._action(worker, page.get_by_text("Sim thường", exact=True).filter(visible=True).first.click)
        # Both checkboxes can be selected. Pick the requested one before clearing the other.
        labels = ["Trả trước", "Trả sau"]
        if self._postpaid:
            labels.reverse()
        for label in labels:
            await self._select(page, label, label == labels[0])
        return page

    @staticmethod
    async def _select(page, label, wanted):
        control = page.locator("label:visible").filter(has_text=re.compile("^" + label + "$"))
        check = control.locator('input[type="checkbox"]')
        if await check.is_checked() != wanted:
            await control.get_by_text(label, exact=True).click()
        if await check.is_checked() != wanted:
            raise SessionSetupError("Không xác nhận được loại thuê bao " + label)

    async def _search(self, num, pattern, request):
        worker = self._pages.setdefault(num, SimpleNamespace(page=None))
        worker.request = request
        try:
            page = worker.page or await self._open(worker)
            await self._select(page, "Trả trước", not self._postpaid)
            await self._select(page, "Trả sau", self._postpaid)
            await page.locator('input[type=text]:visible').fill(search_text(pattern))
            button = page.get_by_text("Tìm kiếm", exact=True).filter(visible=True).first
            data = await self._action(worker, button.click)
            numbers = parse_result(data, pattern)
            if not numbers:
                await self._close_empty_result(page)
            return numbers, data.get("totalItems", 0)
        except Exception:
            if worker.page:
                page, worker.page = worker.page, None
                await page.close()
            raise

    def fetch(self, pattern):
        self._tl.request = {}
        try:
            task = self._search(self._tl.num, pattern, self._tl.request)
            numbers, self._tl.total = asyncio.run_coroutine_threadsafe(task, self._loop).result()
            return numbers
        except SessionSetupError as error:
            raise SessionExpiredError(str(error)) from error
        except BrowserTimeout:
            error = SessionSetupError("V2 hết thời gian chờ trang hoặc phản hồi tìm SIM.")
            raise SessionExpiredError(str(error)) from error

    @staticmethod
    async def _close_empty_result(page):
        # An empty search leaves the previous table behind a blocking dialog.
        dialog = page.get_by_role("dialog").filter(has_text="Không có dữ liệu. Vui lòng thử lại.")
        try:
            await dialog.wait_for(state="visible", timeout=2500)
        except BrowserTimeout:
            if await page.get_by_role("dialog").count():
                raise SessionSetupError("V2 gặp thông báo chưa nhận diện. Kiểm tra trang Viettel.")
            return
        await dialog.get_by_text("Quay lại", exact=True).click()
        await dialog.wait_for(state="hidden")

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
