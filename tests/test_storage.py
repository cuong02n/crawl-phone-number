import tempfile
import unittest
import requests
from core.request_errors import describe_error
from pathlib import Path
from unittest.mock import patch

import core.job_store as db
from crawlers.vnpt import VNPTCrawler


class StorageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        paths = patch.multiple(db, ROOT_DIR=tmp.name, DATA_DIR=str(self.root / "data"),
                               LOG_DIR=str(self.root / "logs"))
        paths.start()
        self.addCleanup(paths.stop)
        self.store = self.open_store()
        self.job = self.store.create_job("vnpt", "all")
        self.csv = Path(self.store.get_output_file(self.job))

    def open_store(self):
        store = db.JobStore(str(self.root / "jobs.db"))
        self.addCleanup(store.conn.close)
        return store

    def test_move_recount_and_legacy_csv(self):
        self.csv.write_text("001\n002,2026-01-01 00:00:00\n")
        with self.store.conn as conn:
            conn.execute("UPDATE jobs SET output_file='E:/old.csv', log_file='E:/old.log', total_saved=99")
        store = self.open_store()
        self.assertEqual(store.get_job(self.job)["total_saved"], 2)
        self.assertEqual(Path(store.get_output_file(self.job)), self.csv)
        self.assertEqual(Path(store.get_log_file(self.job)).parent, self.root / "logs")
        raw = store.conn.execute("SELECT output_file FROM jobs").fetchone()[0]
        self.assertEqual(raw, "data/" + self.csv.name)

    def test_parallel_retry_and_direct_vnpt(self):
        self.csv.write_text("001")
        self.store = self.open_store()
        crawler = VNPTCrawler(self.job, self.store)
        self.addCleanup(crawler._session.close)
        for handler in crawler.logger.handlers:
            self.addCleanup(handler.close)
        self.assertFalse(crawler._session.trust_env)

        def query(prefix, search):
            if prefix == "82":
                raise requests.exceptions.ProxyError("407 Proxy Authentication Required secret")
            return ["001", "002", "002"], 3

        crawler._query = query
        crawler.run(threads=3)
        self.assertEqual(self.store.get_job(self.job)["status"], "completed_with_errors")
        self.assertEqual(self.store.get_progress(self.job)["failed"], 1)
        reason = self.store.get_job(self.job)["fail_reason"]
        self.assertIn("407", reason)
        self.assertNotIn("secret", reason)
        self.store.requeue_failed(self.job)
        crawler._query = lambda *_: (["002", "003"], 2)
        crawler.run()
        self.assertEqual(self.store.get_job(self.job)["status"], "completed")
        self.assertFalse(self.store.get_job(self.job)["fail_reason"])
        self.assertEqual(self.store.get_job(self.job)["total_saved"], 3)
        self.assertEqual([line.split(",")[0] for line in self.csv.read_text().splitlines()],
                         ["001", "002", "003"])

    def test_api_without_proxy(self):
        with patch.object(db, "JobStore", return_value=self.store):
            import app
        with patch.object(app, "store", self.store), patch.object(app, "_start") as start, \
                patch.object(app, "load_config", return_value={}) as config:
            self.store.set_status(self.job, db.JobStatus.COMPLETED)
            body = app.CreateJobRequest(network="vnpt")
            result = app.create_job(body)
            with self.assertRaises(app.HTTPException) as duplicate:
                app.create_job(body)
            self.assertEqual(duplicate.exception.status_code, 409)
            config.assert_not_called()
            start.assert_called_once_with(result["job_id"], "vnpt")
            with self.assertRaises(app.HTTPException) as err:
                app.create_job(app.CreateJobRequest(network="viettel"))
            self.assertEqual(err.exception.status_code, 400)

    def test_diagnostics(self):
        for error, label in [
            (requests.Timeout("secret"), "TIMEOUT"),
            (requests.ConnectionError("getaddrinfo failed secret"), "DNS"),
            (requests.exceptions.SSLError("secret"), "TLS"),
            (requests.exceptions.ProxyError("secret"), "PROXY_CONNECT"),
            (ValueError("HTTP 429: secret"), "429"),
            (ValueError("Non-JSON: secret"), "INVALID_JSON"),
        ]:
            self.assertIn(label, describe_error(error))
            self.assertNotIn("secret", describe_error(error))

    def test_proxy_check(self):
        with patch.object(db, "JobStore", return_value=self.store):
            import app
        with patch.object(app, "load_config") as config, patch.object(app.requests, "Session") as session:
            for dns, msg in [("", "PROXY_MISSING"), ("example:99999", "PROXY_ADDRESS")]:
                config.return_value = {"proxy_dns": dns}
                with self.assertRaises(app.HTTPException) as err:
                    app.test_proxy()
                self.assertIn(msg, err.exception.detail)
            session.assert_not_called()
            config.return_value = {"proxy_dns": "localhost:8888"}
            session.return_value.__enter__.return_value.get.side_effect = requests.Timeout()
            with self.assertRaises(app.HTTPException) as err:
                app.test_proxy()
            self.assertIn("TIMEOUT", err.exception.detail)

    def test_job_lifecycle_does_not_publish_inventory(self):
        from core.inventory import Inventory
        from core.refresh import Refresh
        with patch.object(db, "JobStore", return_value=self.store):
            import app
        inv = Inventory(self.root / "inventory.db")
        with patch.object(app, "store", self.store), patch.object(app, "inventory", inv), \
                patch.object(app, "refresh", Refresh(inv)), patch.object(app, "_start"):
            self.store.delete_job(self.job)
            before = app.inventory_report()
            jid = app.create_job(app.CreateJobRequest(network="vnpt"))["job_id"]
            Path(self.store.get_output_file(jid)).write_text("821111111\n")
            self.store.increment_saved(jid, 1)
            self.store.mark_done(jid, self.store.pop_next(jid))
            self.store.set_status(jid, db.JobStatus.COMPLETED)
            self.assertEqual(app.inventory_report(), before)
            app.delete_job(jid)
            self.assertEqual(app.inventory_report(), before)
