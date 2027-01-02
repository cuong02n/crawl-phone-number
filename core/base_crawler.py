import logging
import os
import sqlite3
import queue
import threading
import time
from abc import ABC, abstractmethod
from datetime import datetime

from . import request_history
from .request_errors import describe_error
from .job_store import JobStatus, JobStore


class SessionExpiredError(Exception):
    """Raised when the carrier rejects our session/cookie — stop the job immediately."""


class BaseCrawler(ABC):
    THRESHOLD = 30

    def __init__(self, job_id: str, store: JobStore):
        self.job_id = job_id
        self.store = store
        self._stop_event = threading.Event()
        self._file_lock = threading.Lock()
        self._seen = None

        self._threads_lock = threading.Lock()
        self._active_count = 0
        self._next_idx = 1
        self._target_threads = 1
        self._exit_queue = queue.Queue()  # sentinels tell excess workers to exit
        self._tl = threading.local()      # per-thread: self._tl.num

        log_file = store.get_log_file(job_id)
        self.logger = logging.getLogger(f"crawler.{job_id}")
        for h in self.logger.handlers[:]:
            h.close()
            self.logger.removeHandler(h)
        handler = logging.FileHandler(log_file, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        self.logger.addHandler(handler)
        self.logger.setLevel(logging.INFO)

    # ── Public API ─────────────────────────────────────────────────────────────

    def run(self, threads: int = 1):
        self._stop_event.clear()
        self._exit_queue = queue.Queue()  # reset on each run
        self.store.requeue_processing(self.job_id)  # reclaim orphaned in-flight rows
        with self._threads_lock:
            self._target_threads = threads
            self._next_idx = threads + 1
        self.store.set_status(self.job_id, JobStatus.RUNNING)
        self.logger.info(f"=== Job {self.job_id} RUNNING ({threads} thread(s)) ===")
        self._run_workers(threads)

    def pause(self):
        self._stop_event.set()

    def set_threads(self, n: int):
        """Adjust thread count at runtime."""
        n = max(1, min(50, n))
        with self._threads_lock:
            old = self._target_threads
            self._target_threads = n
            active = self._active_count
            start_idx = self._next_idx
            if n > active:
                self._next_idx += (n - active)

        if n < old:
            # Signal excess workers to exit gracefully
            for _ in range(old - n):
                self._exit_queue.put(None)
            self.logger.info(f"[CTRL] threads {old} → {n}")
        elif n > active:
            to_spawn = n - active
            for i in range(to_spawn):
                self._spawn_worker(start_idx + i)
            self.logger.info(f"[CTRL] threads {old} → {n} (+{to_spawn} spawned)")

    # ── Subclass interface ─────────────────────────────────────────────────────

    @abstractmethod
    def fetch(self, pattern: str) -> list[str]:
        """Call the carrier API for `pattern`. Raise on error."""
        ...

    # ── Internal ───────────────────────────────────────────────────────────────

    def _run_workers(self, threads: int):
        for i in range(1, threads + 1):
            self._spawn_worker(i)

        # Wait until every worker has exited
        while True:
            with self._threads_lock:
                if self._active_count == 0:
                    break
            time.sleep(0.3)

        if self._seen is not None:
            self._seen.close()
            self._seen = None
        if self._stop_event.is_set():
            # _pause() already wrote PAUSED to DB before setting stop_event.
            # Don't overwrite — a resume() may have already set status back to RUNNING.
            self.logger.info("Job %s stopped", self.job_id)
        else:
            job = self.store.get_job(self.job_id)
            if job and job["status"] == JobStatus.PAUSED:
                self.logger.info(f"=== Job {self.job_id} PAUSED (DB signal) ===")
            else:
                failed = self.store.get_progress(self.job_id)["failed"]
                status = JobStatus.PARTIAL if failed else JobStatus.COMPLETED
                self.store.set_status(self.job_id, status, job["fail_reason"] if failed else "")
                self.logger.info("Job %s %s, failed=%d", self.job_id, status.value, failed)

    def _spawn_worker(self, idx: int):
        with self._threads_lock:
            self._active_count += 1

        def _run():
            try:
                self._worker_loop(idx)
            finally:
                with self._threads_lock:
                    self._active_count -= 1

        threading.Thread(target=_run, daemon=True).start()

    def _worker_loop(self, thread_num: int):
        self._tl.num = thread_num
        spin_cycles = 0
        while not self._stop_event.is_set():
            # Scale-down: consume a sentinel and exit
            try:
                self._exit_queue.get_nowait()
                self.logger.info(f"[T{thread_num}] scaling down, exiting")
                return
            except queue.Empty:
                pass

            job = self.store.get_job(self.job_id)
            if job and job["status"] == JobStatus.PAUSED:
                return

            pattern = self.store.pop_next(self.job_id)
            if pattern is None:
                progress = self.store.get_progress(self.job_id)
                if progress["pending"] == 0:
                    return  # queue truly empty

                spin_cycles += 1
                # If this is the last active worker and still no pending rows after
                # 2s of spinning, all remaining rows are stuck in 'processing' from
                # a previous crash. Safe to requeue since no other worker holds them.
                if spin_cycles >= 10:
                    with self._threads_lock:
                        is_last = self._active_count == 1
                    if is_last:
                        self.store.requeue_processing(self.job_id)
                        self.logger.info(f"[T{thread_num}] requeued stuck processing rows")
                    spin_cycles = 0
                time.sleep(0.2)
                continue

            spin_cycles = 0
            try:
                self._tl.pattern = pattern
                self._tl.request = None
                self._tl.recorded = False
                self._process(pattern)
            except Exception:
                self.logger.exception("Could not process pattern %s", pattern)
                self.store.mark_failed(self.job_id, pattern)
                self.store.set_status(self.job_id, JobStatus.FAILED, reason="Worker error, see log")
                self._stop_event.set()
                return

    def _send(self, send, url, **kwargs):
        # One response per thread, reset before every attempt including retries.
        self._tl.request = dict(method=getattr(send, "__name__", "request").upper(), url=url)
        self._tl.recorded = False
        started = time.monotonic()
        try:
            response = send(url, **kwargs)
        except Exception as exc:
            self._tl.request["duration"] = round((time.monotonic() - started) * 1000)
            self._tl.request["response"] = getattr(exc, "response", None)
            self._capture_failure(describe_error(exc))
            raise
        self._tl.request.update(response=response, duration=round((time.monotonic()-started)*1000))
        if response.status_code >= 400:
            self._capture_failure(describe_error(ValueError(f"HTTP {response.status_code}")))
        return response

    def _capture_failure(self, message, pattern=None):
        if getattr(self._tl, "recorded", False):
            return
        self._tl.recorded = True
        network = self.store.get_job(self.job_id)["network"]
        source = self.job_id if isinstance(self.store, JobStore) else "inventory:" + self.job_id
        self._tl.failure_id = request_history.record(source, network, getattr(self._tl, "num", 1),
                               pattern or getattr(self._tl, "pattern", ""), message,
                               **(getattr(self._tl, "request", None) or {}))

    def _request_failed(self, pattern: str, exc: Exception):
        network = self.store.get_job(self.job_id)["network"]
        via = "proxy" if network != "vnpt" and not getattr(self, "_no_proxy", False) else "direct"
        reason = f"{network} · {via} · {pattern[:60]} · {describe_error(exc)}"
        self._capture_failure(describe_error(exc), pattern)
        ref = getattr(self._tl, "failure_id", None)
        if isinstance(self.store, JobStore):
            retry = self.store.mark_failed(self.job_id, pattern, reason, retry=True)
            outcome = f" · retry {retry}/{self.store.MAX_RETRIES} queued" if retry else " · retries exhausted"
        else:
            self.store.mark_failed(self.job_id, pattern, reason)
            outcome = ""
        self.logger.error("[T%s] %s%s%s", getattr(self._tl, "num", 1), reason, outcome,
                          f" [failure:{ref}]" if ref else "")

    def _process(self, pattern: str):
        t = getattr(self._tl, 'num', 1)
        try:
            numbers = self.fetch(pattern)
        except InterruptedError as exc:
            if not self._stop_event.is_set():
                self._request_failed(pattern, exc)
            return
        except SessionExpiredError as e:
            reason = describe_error(e.__cause__ or e)
            if reason.startswith("SessionExpiredError"):
                reason = "SESSION · Phiên Viettel không hợp lệ. Lấy lại cookie và CSRF."
            self._capture_failure(reason, pattern)
            ref = getattr(self._tl, "failure_id", None)
            self.logger.error("[T%s] %s%s", t, reason, f" [failure:{ref}]" if ref else "")
            self.store.set_status(self.job_id, JobStatus.FAILED, reason=reason)
            self._stop_event.set()
            return
        except Exception as e:
            self._request_failed(pattern, e)
            return

        self._accept_result(pattern, numbers)

    def _accept_result(self, pattern: str, numbers: list[str]):
        t = getattr(self._tl, "num", 1)
        if len(numbers) < self.THRESHOLD:
            saved = self._save(numbers)
            self.store.mark_done(self.job_id, pattern)
            self.logger.info(f"[T{t}] leaf pattern={pattern} got={len(numbers)} saved={saved}")
        elif "?" in pattern:
            idx = pattern.index("?")
            children = [pattern[:idx] + d + pattern[idx + 1:] for d in "0123456789"]
            self.store.enqueue(self.job_id, children)
            self.store.mark_done(self.job_id, pattern)
            self.logger.info(
                f"[T{t}] expand pattern={pattern} got={len(numbers)} ≥ {self.THRESHOLD} "
                f"→ split into {len(children)} children"
            )
        else:
            self._save(numbers)
            self.store.mark_done(self.job_id, pattern)

    def _save(self, numbers: list[str]) -> int:
        if not numbers:
            return 0
        path = self.store.get_output_file(self.job_id)
        with self._file_lock:
            # A temporary SQLite index bounds memory even for multi-million-row resumes.
            if self._seen is None:
                index = sqlite3.connect("", check_same_thread=False)
                index.execute("CREATE TABLE seen(phone TEXT PRIMARY KEY) WITHOUT ROWID")
                if os.path.exists(path):
                    with open(path, encoding="utf-8-sig") as src:
                        index.executemany("INSERT OR IGNORE INTO seen VALUES (?)",
                                          ((line.partition(",")[0].strip(),) for line in src))
                index.commit()
                self._seen = index
            with self._seen:
                fresh = [n for n in sorted(set(numbers)) if n and self._seen.execute(
                    "INSERT OR IGNORE INTO seen VALUES (?)", (n,)
                ).rowcount]
                if fresh:
                    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    with open(path, "a+", encoding="utf-8") as out:
                        if out.tell():
                            out.seek(out.tell() - 1)
                            if out.read() != "\n":
                                out.write("\n")
                        out.writelines(f"{n},{stamp}\n" for n in fresh)
                    self.store.increment_saved(self.job_id, len(fresh))
            return len(fresh)
