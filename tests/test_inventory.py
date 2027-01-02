import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from core.inventory import Inventory


class InventoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = Inventory(self.root / "inventory.db")

    def snapshot(self, seq, numbers, network="vnpt", meta="{}"):
        path = self.root / f"{seq}.csv"
        path.write_text("".join(f"{num},2026-01-01\n" for num in numbers))
        return dict(id=str(seq), status="completed", network=network, updated_at=str(seq),
                    pattern="all", meta=meta, output_file=path, total_saved=len(numbers))

    def test_changes_and_return(self):
        a, b, c = "821111111", "822222222", "823333333"
        self.db.publish(self.snapshot(1, [a, a, b]))
        self.db.publish(self.snapshot(2, [b, c]))
        run = self.db.report()["runs"][0]
        self.assertEqual([run[k] for k in ("total","added","retained","missing","returned")],
                         [2, 1, 1, 1, 0])
        self.assertFalse(self.db.lookup("0" + a)[0]["present"])
        self.db.publish(self.snapshot(3, [a, b]))
        run = self.db.report()["runs"][0]
        self.assertEqual((run["returned"], run["added"], run["missing"]), (1, 0, 1))
        for group, values in {"added": [], "returned": [a], "missing": [c], "retained": [b], "all": [a,b]}.items():
            lines = "".join(self.db.export("3", group)).splitlines()
            self.assertEqual(lines, ["phone"] + ["0" + num for num in values])
        with self.assertRaises(ValueError):
            list(self.db.export("2", "missing"))
        hit = self.db.lookup(a)[0]
        self.assertEqual((hit["first_seen"], hit["last_seen"], hit["present"]), ("1", "3", 1))

    def test_partial_invalid_and_empty_preserve_baseline(self):
        self.db.publish(self.snapshot(1, ["821111111"]))
        with self.assertRaises(ValueError):
            self.db.publish(dict(self.snapshot(2, ["822222222"]), status="completed_with_errors"))
        for numbers in [[], ["invalid"]]:
            with self.assertRaises(ValueError):
                self.db.publish(self.snapshot(3, numbers))
        self.assertTrue(self.db.lookup("821111111")[0]["present"])
        self.assertEqual(len(self.db.report()["runs"]), 1)

    def test_isolate_contract_types(self):
        for i, kind in enumerate([2, 22], 1):
            self.db.publish(self.snapshot(i, ["0911111111"], "viettel", '{"isdn_type":%d}' % kind))
        self.assertEqual(len(self.db.lookup("0911111111")), 2)
        self.assertTrue(all(r["baseline"] is None for r in self.db.report()["runs"]))

    def test_refresh_without_jobs(self):
        from core.refresh import Refresh
        from crawlers.vnpt import VNPTCrawler
        from core.job_store import JobStore
        root = patch("core.job_store.ROOT_DIR", str(self.root))
        root.start()
        self.addCleanup(root.stop)
        service = Refresh(self.db)

        def wait():
            deadline = time.monotonic() + 5
            while service.report()["active"] and time.monotonic() < deadline:
                time.sleep(.04)
            self.assertIsNone(service.report()["active"])

        with patch.object(JobStore, "create_job", side_effect=AssertionError("must not create jobs")), \
                patch.object(VNPTCrawler, "_query", return_value=(["821111111"], 1)):
            self.assertTrue(service.start("vnpt:0:all", "vnpt", "all", {"threads": 2}))
            wait()
            self.assertIsNone(service.error)
            self.assertEqual(self.db.report()["runs"][0]["total"], 1)
        with patch.object(VNPTCrawler, "_query", side_effect=ValueError("bad response")):
            service.start("vnpt:0:all", "vnpt", "all", {"threads": 1})
            wait()
            self.assertTrue(service.error)
            self.assertEqual(len(self.db.report()["runs"]), 1)
        with patch.object(VNPTCrawler, "_query", return_value=(["822222222"], 1)):
            service.start("vnpt:0:all", "vnpt", "all", {"threads": 1})
            self.assertTrue(service.cancel())
            wait()
            self.assertEqual(len(self.db.report()["runs"]), 1)

    def test_viettel_v2_inventory_is_atomic_and_independent(self):
        from core.refresh import Refresh
        from crawlers.viettel_v2 import ViettelV2Crawler
        from core.job_store import JobStore
        service = Refresh(self.db)
        root = "0?????????"
        meta = dict(viettel_version="v2", threads=45, isdn_type=22, no_proxy=True)
        scope = "viettel:22:" + root
        def scan(fetch):
            with patch.object(JobStore, "create_job", side_effect=AssertionError()), \
                    patch.object(ViettelV2Crawler, "fetch", side_effect=fetch), \
                    patch("core.job_store.ROOT_DIR", str(self.root)):
                self.assertTrue(service.start(scope, "viettel", root, meta))
                deadline = time.monotonic() + 8
                while service.report()["active"] and time.monotonic() < deadline:
                    time.sleep(.03)
                self.assertIsNone(service.report()["active"])

        def numbers(pattern):
            if pattern == "034???????":
                return [f"034{i:07d}" for i in range(30)]
            if pattern.startswith("0340"):
                return ["0340000001", "0340000030"]
            return []

        scan(numbers)
        self.assertIsNone(service.error)
        run = self.db.report()["runs"][0]
        self.assertEqual((run["scope"], run["total"]), (scope, 31))
        scan(lambda pattern: [])
        self.assertTrue(service.error)
        scan(lambda pattern: (_ for _ in ()).throw(ValueError("test")) if pattern.startswith("035") else numbers(pattern))
        self.assertTrue(service.error)
        self.assertEqual(self.db.report()["runs"], [run])
