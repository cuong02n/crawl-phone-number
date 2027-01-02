import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import core.job_store as db
from core.request_errors import CarrierLimitError, SessionSetupError, describe_error
from crawlers.viettel_v2 import ViettelV2Crawler, parse_result, search_text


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


    def test_empty_dialog_closed_before_next_search(self):
        page = Mock()
        dialog = page.get_by_role.return_value.filter.return_value
        dialog.wait_for = AsyncMock()
        dialog.get_by_text.return_value.click = AsyncMock()
        asyncio.run(self.c._close_empty_result(page))
        dialog.get_by_text.assert_called_once_with("Quay lại", exact=True)
        dialog.get_by_text.return_value.click.assert_called_once()
        dialog.wait_for.assert_called_with(state="hidden")

    def test_24_stops_in_auto_mode(self):
        self.c.fetch = lambda pattern: ["03444" + str(i).zfill(5) for i in range(24)]
        self.c.run()
        self.assertEqual(self.store.get_progress(self.jid)["done"], 1)
        self.assertEqual(self.store.get_job(self.jid)["total_saved"], 24)

    def test_45_workers_share_loop_without_crossing_results(self):
        # Hold the first batch until every worker has picked a different task.
        self.store.enqueue(self.jid, [f"035{i:02d}?????" for i in range(44)])
        workers = set()
        async def search(num, pattern, request):
            workers.add(num)
            for _ in range(500):
                if len(workers) == 45:
                    break
                await asyncio.sleep(.01)
            return [pattern.replace("?", "0")], 0
        self.c._search = search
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
