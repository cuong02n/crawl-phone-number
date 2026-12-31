import tempfile
import unittest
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
                raise ValueError("temporary failure")
            return ["001", "002", "002"], 3

        crawler._query = query
        crawler.run(threads=3)
        self.assertEqual(self.store.get_job(self.job)["status"], "completed_with_errors")
        self.assertEqual(self.store.get_progress(self.job)["failed"], 1)
        self.store.requeue_failed(self.job)
        crawler._query = lambda *_: (["002", "003"], 2)
        crawler.run()
        self.assertEqual(self.store.get_job(self.job)["status"], "completed")
        self.assertEqual(self.store.get_job(self.job)["total_saved"], 3)
        self.assertEqual([line.split(",")[0] for line in self.csv.read_text().splitlines()],
                         ["001", "002", "003"])

    def test_api_without_proxy(self):
        with patch.object(db, "JobStore", return_value=self.store):
            import app
        with patch.object(app, "store", self.store), patch.object(app, "_start") as start, \
                patch.object(app, "load_config", return_value={}) as config:
            result = app.create_job(app.CreateJobRequest(network="vnpt"))
            config.assert_not_called()
            start.assert_called_once_with(result["job_id"], "vnpt")
            with self.assertRaises(app.HTTPException) as err:
                app.create_job(app.CreateJobRequest(network="viettel"))
            self.assertEqual(err.exception.status_code, 400)
