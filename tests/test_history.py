import tempfile
import unittest
from unittest.mock import patch

import requests

from core import request_history as history
from core.job_store import JobStore
from crawlers.vnpt import VNPTCrawler


def response(content, status=200):
    r = requests.Response()
    r.status_code = status
    r.headers["Content-Type"] = "application/json"
    r._content = content
    return r


class HistoryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        paths = patch("core.job_store.ROOT_DIR", folder.name)
        paths.start()
        self.addCleanup(paths.stop)

    def test_http_and_app_errors_and_timeout(self):
        from pathlib import Path
        from core import job_store
        for sub in ("logs", "data"):
            (Path(job_store.ROOT_DIR) / sub).mkdir()
        store = JobStore(str(Path(job_store.ROOT_DIR) / "jobs.db"))
        self.addCleanup(store.conn.close)
        jid = store.create_job("vnpt", "all")
        crawler = VNPTCrawler(jid, store)
        for h in crawler.logger.handlers:
            self.addCleanup(h.close)
        self.addCleanup(crawler._session.close)
        with patch.object(store, "MAX_RETRIES", 0), patch.object(crawler._session, "get", side_effect=[
                response(b'{"errorCode":-1,"message":"busy","data":{"token":"SECRET"}}'),
                response(b'{"error":"no"}', 503), requests.Timeout("SECRET"),
                response(b'{"errorCode":0,"data":[],"totalItems":0}'),
                response(b'{"errorCode":0,"data":[],"totalItems":0}')]):
            crawler.run()
        rows = history.page(source=jid)["items"]
        self.assertEqual([r["status"] for r in rows], [None, 503, 200])
        self.assertEqual(rows[2]["code"], "-1")
        self.assertNotIn("body", rows[2])
        body = history.detail(rows[2]["id"])["body"]
        self.assertEqual(rows[2]["pattern_status"], "failed")
        store.requeue_failed(jid)
        self.assertEqual(history.detail(rows[2]["id"])["pattern_status"], "pending")
        with patch.object(crawler._session, "get", return_value=response(
                b'{"errorCode":0,"data":[],"totalItems":0}')):
            crawler.run()
        self.assertEqual(history.detail(rows[2]["id"])["pattern_status"], "done")
        self.assertEqual(history.detail(rows[2]["id"])["body"], body)
        self.assertIn("busy", body)
        self.assertNotIn("SECRET", body)
        self.assertEqual(history.detail(rows[0]["id"])["body"], "")
        self.assertEqual(history.page(thread="1", q="503")["total"], 1)
        self.assertIn("[failure:", Path(store.get_log_file(jid)).read_text(encoding="utf8"))

    def test_limits_and_redaction(self):
        with patch.object(history, "LIMIT", 2):
            for i in range(3):
                history.record("settings","proxy",1,"test","timeout","GET",
                               "https://u:SECRET@host/a?token=SECRET",response=response(
                                   b"password=SECRET\n" + b"a " * 10000))
        self.assertEqual(history.page()["total"], 2)
        self.assertIsNone(history.detail(1))
        item = history.detail(3)
        self.assertTrue(item["truncated"])
        self.assertNotIn("SECRET", str(item))
        self.assertLessEqual(len(item["body"].encode()), history.MAX_BYTES)
