"""Ephemeral inventory scan. Only a complete snapshot reaches inventory.db."""
from collections import deque
from datetime import datetime
import json
import os
import tempfile
import threading
import uuid

from crawlers.viettel_v2 import ViettelV2Crawler, inventory_seeds
from crawlers.vnpt import VNPTCrawler
from crawlers.vietnamobile import VietnamobileCrawler


class ScanBuffer:
    """In-memory queue implementing the shared crawler callbacks for one scan."""

    def __init__(self, folder, network, pattern, meta):
        self.cancelled = False
        self.meta = meta
        self.folder = folder
        roots = inventory_seeds(pattern) if network == "viettel" else [pattern]
        self.pending = deque(roots)
        self.lock = threading.Lock()
        self.done = self.failed = self.saved = self.processing = 0
        self.state = dict(network=network, pattern=pattern, status="pending", fail_reason="")

    def get_meta(self, _):
        return self.meta.copy()

    def set_meta(self, _, meta):
        self.meta = meta

    def get_job(self, _):
        return dict(self.state, status="paused") if self.cancelled else self.state.copy()

    def set_status(self, _, status, reason=""):
        self.state.update(status=status, fail_reason=reason)

    def get_log_file(self, _):
        return os.path.join(self.folder, "scan.log")

    def get_output_file(self, _):
        return os.path.join(self.folder, "snapshot.csv")

    def queue_count(self, _):
        return len(self.pending)

    def clear_queue(self, _):
        self.pending.clear()

    def requeue_processing(self, _):
        # This buffer is never resumed. Workers finish their own requests.
        pass

    def enqueue(self, _, patterns):
        with self.lock:
            self.pending.extend(patterns)

    def pop_next(self, _):
        with self.lock:
            if self.pending:
                self.processing += 1
                return self.pending.popleft()

    def mark_done(self, _, pattern):
        self.finish_with_children(_, pattern, [])

    def finish_with_children(self, _, pattern, children):
        with self.lock:
            self.pending.extend(children)
            self.done += 1
            self.processing -= 1

    def mark_failed(self, _, pattern, reason=""):
        with self.lock:
            self.failed += 1
            self.processing -= 1
            self.state["fail_reason"] = reason

    def increment_saved(self, _, count):
        with self.lock:
            self.saved += count

    def get_progress(self, _):
        with self.lock:
            return dict(done=self.done, failed=self.failed, saved=self.saved,
                        pending=len(self.pending) + self.processing)


class Refresh:
    def __init__(self, inventory):
        self.inventory = inventory
        self.lock = threading.Lock()
        self.current = None
        self.error = None
        self.scanner = None
        self.cancelled = False

    def report(self):
        with self.lock:
            active = None
            if self.current:
                key, buf = self.current
                active = dict(scope=key, threads=buf.meta["threads"], **buf.get_progress(None),
                              publishing=buf.state["status"] == "completed")
            return dict(active=active, error=self.error)

    def start(self, key, network, pattern, meta):
        with self.lock:
            if self.current:
                return False
            folder = tempfile.TemporaryDirectory(prefix="inventory-")
            buf = ScanBuffer(folder.name, network, pattern, meta)
            self.current = (key, buf)
            self.error = None
            self.cancelled = False
            threading.Thread(target=self._run, args=(folder, buf), daemon=True).start()
            return True

    def cancel(self):
        with self.lock:
            if not self.current or self.current[1].state["status"] == "completed":
                return False
            self.cancelled = True
            self.current[1].cancelled = True
            if self.scanner:
                self.scanner.pause()
            return True

    def _run(self, folder, buf):
        revision = uuid.uuid4().hex
        error = None
        try:
            with folder:
                cls = {"vnpt": VNPTCrawler, "viettel": ViettelV2Crawler,
                       "vietnamobile": VietnamobileCrawler}[buf.state["network"]]
                crawler = cls(revision, buf)
                try:
                    with self.lock:
                        self.scanner = crawler
                        if self.cancelled:
                            return
                    crawler.run(threads=buf.meta["threads"])
                    if self.cancelled:
                        return
                    if (buf.state["status"] != "completed" or buf.failed or not buf.done
                            or buf.pending or buf.processing or not buf.saved):
                        error = buf.state["fail_reason"] or "INCOMPLETE"
                        return
                    self.inventory.publish(dict(**buf.state, id=revision,
                        updated_at=datetime.now().isoformat(), total_saved=buf.saved,
                        meta=json.dumps({"isdn_type": buf.meta.get("isdn_type", 2)}),
                        output_file=buf.get_output_file(None)))
                finally:
                    for handler in crawler.logger.handlers[:]:
                        handler.close()
                        crawler.logger.removeHandler(handler)
        except ValueError as exc:
            error = str(exc) if str(exc) in ("STALE", "INCOMPLETE", "INVALID") else "INVALID"
        except Exception:
            error = "STORAGE"
        finally:
            with self.lock:
                self.current = self.scanner = None
                self.error = error
