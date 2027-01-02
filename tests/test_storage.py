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

    def test_fifo_retry_survives_restart_and_manual_retry(self):
        store, jid = self.store, self.job
        store.enqueue(jid, ["B", "C"])
        self.assertEqual(store.pop_next(jid), "all")
        self.assertEqual(store.mark_failed(jid, "all", retry=True), 1)
        store.enqueue(jid, ["D"])
        self.assertEqual(store.queue_count(jid), 4)
        store.conn.close()
        store = self.open_store()
        for pattern in ("B", "C"):
            self.assertEqual(store.pop_next(jid), pattern)
            store.mark_done(jid, pattern)
        self.assertEqual(store.pop_next(jid), "all")
        store.requeue_processing(jid)
        self.assertEqual(store.pop_next(jid), "all")
        self.assertEqual(store.mark_failed(jid, "all", retry=True), 2)
        self.assertEqual(store.pop_next(jid), "D")
        store.mark_done(jid, "D")
        for expected in (3, 4, 5, 0):
            self.assertEqual(store.get_progress(jid)["failed"], 0)
            self.assertEqual(store.pop_next(jid), "all")
            self.assertEqual(store.mark_failed(jid, "all", retry=True), expected)
        self.assertIsNone(store.pop_next(jid))
        self.assertEqual(store.get_progress(jid)["failed"], 1)
        self.assertEqual(store.queue_count(jid), 4)
        store.requeue_failed(jid)
        self.assertEqual(store.pop_next(jid), "all")
        self.assertEqual(store.mark_failed(jid, "all", retry=True), 1)

    def test_legacy_queue_migration(self):
        import sqlite3
        path = self.root / "old.db"
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE queue(id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT, "
                     "pattern TEXT, status TEXT DEFAULT 'pending')")
        conn.execute("INSERT INTO queue(job_id,pattern,status) VALUES('old','A','failed')")
        conn.commit()
        conn.close()
        store = db.JobStore(str(path))
        self.addCleanup(store.conn.close)
        self.assertIsNone(store.pop_next("old"))
        self.assertEqual(tuple(store.conn.execute("SELECT status,retry_count FROM queue").fetchone()),
                         ("failed", 0))

    def test_transient_failure_is_retried_at_tail(self):
        crawler = VNPTCrawler(self.job, self.store)
        self.addCleanup(crawler._session.close)
        for handler in crawler.logger.handlers:
            self.addCleanup(handler.close)
        calls = []

        def query(prefix, search):
            calls.append(prefix)
            if len(calls) == 1:
                raise ValueError("errorCode=-1")
            return [], 0

        crawler._query = query
        crawler.run()
        self.assertEqual(len(calls), 6)
        self.assertEqual(calls[0], calls[-1])
        self.assertEqual(len(set(calls[:5])), 5)
        self.assertEqual(self.store.get_progress(self.job)["done"], 5)
        self.assertEqual(self.store.get_job(self.job)["status"], "completed")
        from core import request_history
        result = request_history.page(source=self.job)["items"][0]
        self.assertEqual((result["pattern_status"], result["retry_count"]), ("done", 1))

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

        attempts = []
        def query(prefix, search):
            if prefix == "82":
                attempts.append(prefix)
                raise requests.exceptions.ProxyError("407 Proxy Authentication Required secret")
            return ["001", "002", "002"], 3

        crawler._query = query
        crawler.run(threads=3)
        self.assertEqual(len(attempts), 6)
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

    def test_completed_job_auto_publishes_to_inventory(self):
        from core.inventory import Inventory
        with patch.object(db, "JobStore", return_value=self.store):
            import app
        inv = Inventory(self.root / "inventory.db")
        with patch.object(app, "store", self.store), patch.object(app, "inventory", inv), \
                patch.object(app, "_start"):
            self.store.delete_job(self.job)
            jid = app.create_job(app.CreateJobRequest(network="vnpt"))["job_id"]
            Path(self.store.get_output_file(jid)).write_text("821111111\n")
            self.store.increment_saved(jid, 1)
            self.store.set_status(jid, db.JobStatus.PAUSED)
            app._publish_if_complete(jid)
            self.assertEqual(app.inventory_report()["runs"], [])
            self.store.mark_done(jid, self.store.pop_next(jid))
            self.store.set_status(jid, db.JobStatus.COMPLETED)
            app._publish_if_complete(jid)
            runs = app.inventory_report()["runs"]
            self.assertEqual(len(runs), 1)
            self.assertEqual((runs[0]["scope"], runs[0]["total"]), ("vnpt:0:all", 1))
            app.delete_job(jid)
            self.assertEqual(len(app.inventory_report()["runs"]), 1)
