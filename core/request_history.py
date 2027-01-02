"""Bounded local diagnostics. Do not store request headers, parameters or credentials."""
import json
import logging
import re
import sqlite3
import threading
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from . import job_store

LIMIT = 2000
MAX_BYTES = 16384
_LOCK = threading.Lock()
_SECRET = re.compile(r"token|secret|password|passwd|authorization|cookie|csrf|session|api.?key|signature|credential|d1n", re.I)
_PAIR = re.compile(r"""(?i)(["']?[\w.-]{0,64}(?:token|secret|password|passwd|authorization|cookie|csrf|session|api.?key|signature|credential|d1n)[\w.-]*["']?\s*[:=]\s*)(?:"[^"]*"|'[^']*'|[^\r\n&<]+)""")
_PHONE = re.compile(r"(?<!\d)\d{9,12}(?!\d)")


def clean_text(text):
    text = re.sub(r"(?i)(bearer|basic)\s+[^\s,;]+", r"\1 [hidden]", text)
    text = re.sub(r"(?i)(https?://)[^/\s@]+@", r"\1[hidden]@", text)
    text = re.sub(r"(?is)<script\b[^>]*>.*?</script>|<(?:input|meta)\b[^>]*>", "[hidden]", text)
    text = _PAIR.sub(r"\1[hidden]", text)
    return _PHONE.sub("[phone]", text)


def clean_json(value):
    if isinstance(value, dict):
        return {k: "[hidden]" if _SECRET.search(k) else clean_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean_json(v) for v in value]
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, int) and _PHONE.fullmatch(str(value)):
        return "[phone]"
    return value


def snapshot(response):
    if response is None:
        return None, None, None, "", False
    mime = response.headers.get("Content-Type", "").split(";")[0].lower()
    if mime and not (mime.startswith("text/") or "json" in mime or "xml" in mime):
        return response.status_code, mime, None, "", False
    raw = response.content
    code = None
    if len(raw) > 512 * 1024:
        return response.status_code, mime, None, "[response > 512 KiB]", True
    text = raw.decode("utf-8", errors="replace")
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            value = obj.get("errorCode", obj.get("code"))
            if value is not None and re.fullmatch(r"[-\w.]{1,32}", str(value)):
                code = str(value)
        text = json.dumps(clean_json(obj), ensure_ascii=False, indent=2)
    except (ValueError, RecursionError):
        text = clean_text(text)
    data = text.encode("utf-8", "replace")
    return response.status_code, mime, code, data[:MAX_BYTES].decode("utf-8", "ignore"), len(data) > MAX_BYTES


def connect():
    db = sqlite3.connect(Path(job_store.ROOT_DIR) / "request_history.db", timeout=3)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS failures (
        id INTEGER PRIMARY KEY AUTOINCREMENT, time TEXT, source TEXT, network TEXT,
        thread INTEGER, pattern TEXT, method TEXT, endpoint TEXT, duration INTEGER,
        status INTEGER, mime TEXT, code TEXT, message TEXT, body TEXT, truncated INTEGER)""")
    return db


def record(source, network, thread, pattern, message, method="", url="", duration=None, response=None):
    try:
        status, mime, code, body, truncated = snapshot(response)
        parts = urlsplit(url)
        endpoint = (parts.hostname or "") + parts.path
        with _LOCK, closing(connect()) as db, db:
            key = db.execute("""INSERT INTO failures VALUES
              (NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (datetime.now().isoformat(timespec="milliseconds"), source, network, thread,
               pattern[:80], method, endpoint, duration, status, mime, code, message[:500],
               body, truncated)).lastrowid
            db.execute("DELETE FROM failures WHERE id<=?", (key - LIMIT,))
        return key
    except Exception:
        logging.getLogger(__name__).warning("Could not store request diagnostic")


def with_pattern_status(items):
    """Read current job state without rewriting the original HTTP failure."""
    path = Path(job_store.ROOT_DIR) / "jobs.db"
    if items and path.is_file():
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as jobs:
            jobs.execute("BEGIN")
            for item in items:
                match = jobs.execute(
                    "SELECT status, retry_count FROM queue WHERE job_id=? AND pattern=? ORDER BY id DESC LIMIT 1",
                    (item["source"], item["pattern"]),
                ).fetchone()
                if match:
                    item["pattern_status"] = match[0]
                    item["retry_count"] = match[1]
                    item["max_retries"] = job_store.JobStore.MAX_RETRIES
    return items


def page(source="", thread="", q="", offset=0, limit=10):
    where, args = [], []
    for field, value in (("source", source), ("thread", thread)):
        if value:
            where.append(field + "=?")
            args.append(value)
    if q.strip():
        where.append("instr(lower(pattern||' '||message||' '||coalesce(status,'')||' '||coalesce(code,'')||' '||network||' '||source),lower(?))>0")
        args.append(q.strip()[:120])
    conditions = (" WHERE " + " AND ".join(where)) if where else ""
    with closing(connect()) as db:
        db.execute("BEGIN")
        total = db.execute("SELECT count(*) FROM failures" + conditions, args).fetchone()[0]
        rows = db.execute("""SELECT id,time,source,network,thread,pattern,method,endpoint,
                          duration,status,mime,code,message,'error' AS kind FROM failures"""
                          + conditions + " ORDER BY id DESC LIMIT ? OFFSET ?",
                          [*args, min(max(1, limit), 100), max(0, offset)])
        items = [dict(row) for row in rows]
    return {"total": total, "items": with_pattern_status(items)}


def detail(entry_id):
    with closing(connect()) as db:
        row = db.execute("SELECT * FROM failures WHERE id=?", (entry_id,)).fetchone()
    return with_pattern_status([dict(row, loaded=True)])[0] if row else None
