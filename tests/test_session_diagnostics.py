import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from core import viettel_auth as auth
from core.request_errors import describe_error


class SessionDiagnostics(unittest.IsolatedAsyncioTestCase):
    async def run_case(self, status, cookies=(), csrf=""):
        steps = []
        page = MagicMock()
        page.goto = AsyncMock(return_value=SimpleNamespace(
            status=status, request=SimpleNamespace(redirected_from=None)))
        def register(event, callback):
            if event == "response" and status == 200:
                request = SimpleNamespace(is_navigation_request=lambda: True, frame=page.main_frame)
                for code in (200, 302, 200):
                    callback(SimpleNamespace(request=request, status=code))
        page.on.side_effect = register
        page.route = AsyncMock()
        page.wait_for_load_state = AsyncMock()
        page.evaluate = AsyncMock(return_value=csrf)
        context = AsyncMock()
        context.new_page.return_value = page
        context.cookies.return_value = [{"name": k, "value": "PRIVATE"} for k in cookies]
        browser = AsyncMock()
        browser.new_context.return_value = context
        with tempfile.TemporaryDirectory() as folder, patch.object(auth, "_JS_CACHE_DIR", folder), \
                patch.object(auth, "_TIMEOUT", 0), patch.object(auth, "async_playwright") as pw:
            pw.return_value.__aenter__.return_value.chromium.launch = AsyncMock(return_value=browser)
            try:
                await auth._fetch_credentials(None, None, None, steps.append)
            except RuntimeError as exc:
                message = describe_error(exc)
            else:
                message = "ok"
        browser.close.assert_awaited_once()
        self.assertNotIn("PRIVATE", str(steps) + message)
        self.assertNotIn("✓ Done", str(steps))
        return message, context

    def test_empty_or_html_is_not_a_cached_script(self):
        for data in (b"", b"  ", b"  <html>error</html>"):
            self.assertFalse(auth._usable_script(data))
        self.assertTrue(auth._usable_script(b"console.log(1)"))

    async def test_http_failure_does_not_wait_for_cookies(self):
        for status in (403, 429, 503):
            message, context = await self.run_case(status)
            self.assertIn(f"HTTP {status}", message)
            context.cookies.assert_not_awaited()

    async def test_specific_missing_cookie(self):
        message, _ = await self.run_case(200, ["D1N"])
        self.assertIn("HTTP 200 → 302 → 200", message)
        self.assertIn("laravel_session", message)
        self.assertNotIn("D1N", message)

    async def test_empty_csrf_is_not_success(self):
        message, _ = await self.run_case(200, ["D1N", "laravel_session"])
        self.assertIn("CSRF", message)
        message, _ = await self.run_case(200, ["D1N", "laravel_session"], "PRIVATE")
        self.assertEqual(message, "ok")
