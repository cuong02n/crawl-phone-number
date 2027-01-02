import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import core.job_store as db
from core.request_errors import CarrierLimitError, SessionSetupError, describe_error
from crawlers.viettel_v2 import SEARCH, ViettelV2Crawler, parse_result, search_text


class ViettelV2Tests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        folder = Path(root.name)
        paths = patch.multiple(db, ROOT_DIR=root.name, DATA_DIR=str(folder / 'data'),
                               LOG_DIR=str(folder / 'logs'))
        paths.start()
        self.addCleanup(paths.stop)
        self.store = db.JobStore(str(folder / 'jobs.db'))
        self.addCleanup(self.store.conn.close)
        self.pattern = '03444?????'
        self.jid = self.store.create_job('viettel', self.pattern,
                                        dict(no_proxy=True, isdn_type=2, viettel_version='v2'))
        self.c = ViettelV2Crawler(self.jid, self.store)
        self.addCleanup(self.c.logger.handlers[0].close)

    def test_patterns(self):
        self.assertEqual(search_text(self.pattern), '03444*')
        self.assertEqual(search_text('0344400000'), '0344400000')
        for bad in ('0?????????', '034*', '034?1?????', '1234567890'):
            with self.assertRaises(ValueError):
                search_text(bad)

    def test_json(self):
        result = dict(errorCode=0, totalItems=0, data=[dict(isdn='344400001')])
        self.assertEqual(parse_result(result, self.pattern), ['0344400001'])
        self.assertEqual(parse_result(dict(result, data=[]), self.pattern), [])
        for change in [dict(data=None), dict(data=[dict(isdn='345555555')]),
                       dict(request_captcha=1), dict(errorCode=1), dict(data=result['data']*2)]:
            with self.assertRaises(SessionSetupError):
                parse_result(dict(result, **change), self.pattern)

    def test_boundary_and_parent_duplicates(self):
        calls = []
        def fetch(pattern):
            calls.append(pattern)
            prefix = pattern.rstrip('?')
            count = {'03444':40, '034440':20, '034441':30, '034442':20,
                     '0344410':29}.get(prefix, 0)
            return [prefix + str(i).zfill(10-len(prefix)) for i in range(count)]
        self.c.fetch = fetch
        self.c.run()
        self.assertEqual(len(calls), 21)
        self.assertEqual(calls[1:11], ['03444'+d+'????' for d in '0123456789'])
        self.assertEqual(calls[11:], ['034441'+d+'???' for d in '0123456789'])
        # 40 parent numbers include all 20 from 034440. Only 29 of 30 recur below 034441.
        lines = Path(self.store.get_output_file(self.jid)).read_text().splitlines()
        self.assertEqual(len(lines), 90)
        self.assertEqual(len({line.split(',')[0] for line in lines}), 90)
        self.assertEqual(self.store.get_progress(self.jid)['done'], 21)

    def test_force_short_branches_and_resume(self):
        self.c.min_digits = 6
        self.c.fetch = lambda pattern: []
        self.assertEqual(self.store.pop_next(self.jid), self.pattern)
        self.c.run()
        self.assertEqual(self.store.get_progress(self.jid)['done'], 11)

    def test_reported_more(self):
        self.store.pop_next(self.jid)
        self.c._tl.total = 50
        self.c._accept_result(self.pattern, [])
        self.assertEqual(self.store.get_progress(self.jid)['pending'], 10)

    def test_24_stops_in_auto_mode(self):
        self.c.fetch = lambda pattern: ["03444" + str(i).zfill(5) for i in range(24)]
        self.c.run()
        self.assertEqual(self.store.get_progress(self.jid)["done"], 1)
        self.assertEqual(self.store.get_job(self.jid)["total_saved"], 24)

    def test_45_workers_run_concurrently_without_crossing_results(self):
        self.store.enqueue(self.jid, [f"035{i:02d}?????" for i in range(44)])
        workers = set()
        barrier = threading.Barrier(45, timeout=5)
        def fetch(pattern):
            workers.add(self.c._tl.num)
            barrier.wait()
            return [pattern.replace("?", "0")]
        self.c.fetch = fetch
        self.c.run(45)
        self.assertEqual(len(workers), 45)
        self.assertEqual(self.store.get_job(self.jid)["total_saved"], 45)
        self.assertEqual(self.store.get_progress(self.jid)["done"], 45)

    def test_limit_is_not_empty_result(self):
        with self.assertRaises(CarrierLimitError) as err:
            parse_result(dict(errorCode=1, message="Vượt quá hạn mức tìm kiếm sim số"), self.pattern)
        self.assertTrue(describe_error(err.exception).startswith("RATE_LIMIT"))

    def test_page_size_is_separate_from_threads_and_split_threshold(self):
        from crawlers.viettel import ViettelCrawler
        from core.config import VIETTEL_PAGE_SIZE
        self.assertEqual(VIETTEL_PAGE_SIZE, 45)
        self.assertEqual(self.c.THRESHOLD, 30)
        legacy = Mock()
        legacy._no_proxy = True
        legacy._tl.last_req = 0
        ViettelCrawler._post(legacy, self.pattern)
        self.assertEqual(legacy._send.call_args.kwargs["json"]["page_size"], 45)
        rows = [dict(isdn=f"03444{i:05d}") for i in range(45)]
        self.assertEqual(len(parse_result(dict(errorCode=0, data=rows), self.pattern)), 45)

    def test_proxy_fetch_is_stateless_single_post_without_delay(self):
        jid = self.store.create_job('viettel', self.pattern,
                                    dict(no_proxy=False, isdn_type=22, viettel_version='v2'))
        c = ViettelV2Crawler(jid, self.store)
        self.addCleanup(c.logger.handlers[0].close)
        resp = Mock(status_code=200)
        resp.json.return_value = dict(errorCode=0, totalItems=0, data=[dict(isdn='344400001')])
        with patch("crawlers.viettel_v2.load_config",
                   return_value=dict(proxy_dns="1.2.3.4:8080", username="u", password="p")), \
             patch.object(c, "_send", return_value=resp) as send_mock, \
             patch.object(c, "_pace_direct") as pace_mock:
            out = c.fetch(self.pattern)
        self.assertEqual(out, ['0344400001'])
        pace_mock.assert_not_called()
        send_mock.assert_called_once()
        _, url = send_mock.call_args.args
        kw = send_mock.call_args.kwargs
        self.assertEqual(url, SEARCH)
        self.assertEqual(kw["params"]["page_size"], "45")
        self.assertEqual(kw["params"]["isdn_type"], "22")
        self.assertEqual(kw["params"]["key_search"], "03444*")
        self.assertEqual(kw["headers"]["Connection"], "close")
        self.assertNotIn("-session-", kw["proxies"]["https"])

    def test_proxy_rate_limit_retries_while_direct_stops(self):
        jid = self.store.create_job('viettel', self.pattern,
                                    dict(no_proxy=False, isdn_type=2, viettel_version='v2'))
        c = ViettelV2Crawler(jid, self.store)
        self.addCleanup(c.logger.handlers[0].close)
        limit_resp = Mock(status_code=200)
        limit_resp.json.return_value = dict(errorCode=1, message="Vượt quá hạn mức tìm kiếm sim số")
        ok_resp = Mock(status_code=200)
        ok_resp.json.return_value = dict(errorCode=0, totalItems=0, data=[dict(isdn='344400009')])
        with patch("crawlers.viettel_v2.load_config",
                   return_value=dict(proxy_dns="1.2.3.4:8080", username="u", password="p")), \
             patch.object(c, "_send", side_effect=[limit_resp, ok_resp]):
            c.run(threads=1)
        self.assertEqual(self.store.get_job(jid)["status"], "completed")
        self.assertEqual(self.store.get_job(jid)["total_saved"], 1)

    def test_v2_expands_full_network_root_to_30_seeds(self):
        jid = self.store.create_job('viettel', '0?????????',
                                    dict(no_proxy=True, isdn_type=2, viettel_version='v2'))
        c = ViettelV2Crawler(jid, self.store)
        self.addCleanup(c.logger.handlers[0].close)
        seen = []
        c.fetch = lambda p: (seen.append(p), [])[1]
        c.run(threads=1)
        self.assertEqual(len(seen), 30)
        self.assertEqual(seen[0], '030???????')
        self.assertEqual(seen[-1], '099???????')
        self.assertEqual(self.store.get_job(jid)["status"], "completed")
