"""End-to-end integration tests: FastAPI HTTP API + SQLite JobStore + Crawler + Inventory."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

import core.job_store as db
from core.inventory import Inventory
from crawlers.viettel_v2 import SEARCH


def _json_response(payload: dict, status_code: int = 200) -> Mock:
    resp = Mock(status_code=status_code)
    resp.headers = {"Content-Type": "application/json"}
    resp.content = json.dumps(payload).encode("utf-8")
    resp.text = resp.content.decode("utf-8")
    resp.json.return_value = payload
    return resp


class PhoneCrawlerIntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

        self._paths = patch.multiple(
            db,
            ROOT_DIR=str(self.root),
            DATA_DIR=str(self.root / "data"),
            LOG_DIR=str(self.root / "logs"),
        )
        self._paths.start()
        self.addCleanup(self._paths.stop)

        self.store = db.JobStore(str(self.root / "jobs.db"))
        self.addCleanup(self.store.conn.close)
        self.inv = Inventory(str(self.root / "inventory.db"))

        import app as app_mod
        self.app_mod = app_mod
        self._app_patches = patch.multiple(
            app_mod,
            store=self.store,
            inventory=self.inv,
            _crawlers={},
            _job_threads={},
        )
        self._app_patches.start()
        self.addCleanup(self._app_patches.stop)

        def close_loggers():
            for c in self.app_mod._crawlers.values():
                for h in c.logger.handlers[:]:
                    h.close()
                    c.logger.removeHandler(h)
        self.addCleanup(close_loggers)

        self._cfg_patch = patch(
            "crawlers.viettel_v2.load_config",
            return_value={"proxy_dns": "127.0.0.1:8888", "username": "u", "password": "p"},
        )
        self._cfg_patch.start()
        self.addCleanup(self._cfg_patch.stop)

        self._app_cfg_patch = patch(
            "app.load_config",
            return_value={"proxy_dns": "127.0.0.1:8888", "username": "u", "password": "p"},
        )
        self._app_cfg_patch.start()
        self.addCleanup(self._app_cfg_patch.stop)

        self.client = TestClient(app_mod.app)

    def _wait_job(self, job_id: str, timeout: float = 10.0) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            worker = self.app_mod._job_threads.get(job_id)
            jobs = {j["id"]: j for j in self.client.get("/api/jobs").json()}
            job = jobs[job_id]
            if job["status"] not in ("pending", "running") and (worker is None or not worker.is_alive()):
                return job
            time.sleep(0.05)
        self.fail(f"Job {job_id} did not finish within {timeout}s")

    def test_viettel_v2_full_network_auto_publishes_and_updates_inventory(self):
        seen_calls = []

        def fake_post(url, *, params=None, headers=None, proxies=None, timeout=None):
            self.assertEqual(url, SEARCH)
            self.assertEqual(params["page_size"], "45")
            self.assertEqual(params["isdn_type"], "2")
            self.assertEqual(headers["Connection"], "close")
            self.assertNotIn("-session-", proxies["https"])
            key = params["key_search"]
            seen_calls.append(key)
            if key == "034*":
                # 30 numbers triggers split into 0340*..0349*
                return _json_response({
                    "errorCode": 0,
                    "totalItems": 0,
                    "data": [{"isdn": f"34{i:07d}"} for i in range(30)],
                })
            if key == "0340*":
                # Overlap 0340000001 + 1 brand new number 0340000099
                return _json_response({
                    "errorCode": 0,
                    "totalItems": 0,
                    "data": [{"isdn": "340000001"}, {"isdn": "340000099"}],
                })
            if key == "098*":
                return _json_response({
                    "errorCode": 0,
                    "totalItems": 0,
                    "data": [{"isdn": "981234567"}],
                })
            return _json_response({"errorCode": 0, "totalItems": 0, "data": []})

        with patch("crawlers.viettel_v2.requests.post", side_effect=fake_post):
            res = self.client.post("/api/jobs", json={
                "network": "viettel",
                "viettel_version": "v2",
                "pattern": "0?????????",
                "isdn_type": 2,
                "threads": 4,
                "no_proxy": False,
            })
            self.assertEqual(res.status_code, 200)
            job1_id = res.json()["job_id"]
            job1 = self._wait_job(job1_id)

        self.assertEqual(job1["status"], "completed")
        # 30 unique from 034* + 1 new from 0340* + 1 from 098* = 32
        self.assertEqual(job1["total_saved"], 32)
        # 30 root seeds + 10 child splits under 034* = 40 requests
        self.assertEqual(len(seen_calls), 40)

        # Auto-published to Inventory
        inv1 = self.client.get("/api/inventory").json()
        self.assertEqual(len(inv1["runs"]), 1)
        run1 = inv1["runs"][0]
        self.assertEqual(run1["scope"], "viettel:2:0?????????")
        self.assertEqual(run1["total"], 32)
        self.assertIsNone(run1["baseline"])

        # Lookup & Export CSV
        hit = self.client.get("/api/inventory/lookup?phone=0981234567").json()
        self.assertEqual(len(hit), 1)
        self.assertEqual((hit[0]["phone"], hit[0]["present"]), ("0981234567", 1))
        csv_all = self.client.get(f"/api/inventory/{run1['revision']}/export/all")
        self.assertEqual(csv_all.status_code, 200)
        self.assertEqual(len(csv_all.text.strip().splitlines()), 33)  # header + 32 numbers

        # Second completed job for the same scope updates snapshot & computes diff
        def fake_post_run2(url, *, params=None, headers=None, proxies=None, timeout=None):
            key = params["key_search"]
            if key == "098*":
                # 0981234567 retained, 0987654321 added; all 034* numbers missing
                return _json_response({
                    "errorCode": 0,
                    "totalItems": 0,
                    "data": [{"isdn": "981234567"}, {"isdn": "987654321"}],
                })
            return _json_response({"errorCode": 0, "totalItems": 0, "data": []})

        with patch("crawlers.viettel_v2.requests.post", side_effect=fake_post_run2):
            res2 = self.client.post("/api/jobs", json={
                "network": "viettel",
                "viettel_version": "v2",
                "pattern": "0?????????",
                "isdn_type": 2,
                "threads": 4,
                "no_proxy": False,
            })
            self.assertEqual(res2.status_code, 200)
            job2 = self._wait_job(res2.json()["job_id"])

        self.assertEqual(job2["status"], "completed")
        inv2 = self.client.get("/api/inventory").json()
        self.assertEqual(len(inv2["runs"]), 2)
        run2 = inv2["runs"][0]
        self.assertEqual((run2["total"], run2["added"], run2["retained"], run2["missing"]),
                         (2, 1, 1, 31))
        added_csv = self.client.get(f"/api/inventory/{run2['revision']}/export/added").text.splitlines()
        self.assertEqual(added_csv, ["phone", "0987654321"])

    def test_partial_job_does_not_publish_until_retry_succeeds(self):
        fail_always = True

        def fake_post(url, *, params=None, headers=None, proxies=None, timeout=None):
            if fail_always:
                return _json_response({"errorCode": 1, "message": "Vượt quá hạn mức tìm kiếm sim số"})
            return _json_response({
                "errorCode": 0,
                "totalItems": 0,
                "data": [{"isdn": "345127708"}],
            })

        with patch("crawlers.viettel_v2.requests.post", side_effect=fake_post):
            res = self.client.post("/api/jobs", json={
                "network": "viettel",
                "viettel_version": "v2",
                "pattern": "034512????",
                "isdn_type": 2,
                "threads": 1,
                "no_proxy": False,
            })
            self.assertEqual(res.status_code, 200)
            jid = res.json()["job_id"]
            job = self._wait_job(jid)

        self.assertEqual(job["status"], "completed_with_errors")
        self.assertEqual(self.client.get("/api/inventory").json()["runs"], [])

        # Retry succeeds -> auto-publishes to inventory
        fail_always = False
        with patch("crawlers.viettel_v2.requests.post", side_effect=fake_post):
            retry_res = self.client.post(f"/api/jobs/{jid}/retry")
            self.assertEqual(retry_res.status_code, 200)
            job_after = self._wait_job(jid)

        self.assertEqual(job_after["status"], "completed")
        self.assertEqual(job_after["total_saved"], 1)
        runs = self.client.get("/api/inventory").json()["runs"]
        self.assertEqual(len(runs), 1)
        self.assertEqual((runs[0]["scope"], runs[0]["total"]), ("viettel:2:034512????", 1))

    def test_removed_inventory_refresh_endpoints_are_not_available(self):
        self.assertIn(self.client.post("/api/inventory/refresh", json={"network": "vnpt"}).status_code, (404, 405))
        self.assertIn(self.client.post("/api/inventory/cancel").status_code, (404, 405))
