"""Standalone inventory. Each published run is one fully validated CSV snapshot."""
import json
import os
import sqlite3
from contextlib import closing

ROOT_DIR = os.path.dirname(os.path.dirname(__file__))


def scope(snapshot):
    meta = json.loads(snapshot.get("meta") or "{}")
    kind = meta.get("isdn_type", 2) if snapshot["network"] == "viettel" else 0
    return f"{snapshot['network']}:{kind}:{snapshot['pattern']}"


def phone_key(value, network):
    if network == "vnpt" and len(value) == 9:
        return "0" + value
    return value


class Inventory:
    def __init__(self, path=None):
        self.path = path or os.path.join(ROOT_DIR, "inventory.db")
        with closing(self.connect()) as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS runs(
                    seq INTEGER PRIMARY KEY, job TEXT UNIQUE, scope TEXT, stamp TEXT,
                    baseline TEXT, total INTEGER, added INTEGER, retained INTEGER,
                    missing INTEGER, returned INTEGER
                );
                CREATE INDEX IF NOT EXISTS run_scope ON runs(scope, seq);
                CREATE TABLE IF NOT EXISTS phones(
                    scope TEXT, phone TEXT, first INTEGER, last INTEGER, previous INTEGER,
                    missing_since INTEGER, PRIMARY KEY(scope, phone)
                ) WITHOUT ROWID;
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA cache_size=-65536")
        return db

    def report(self):
        with closing(self.connect()) as db:
            # Keep the original on-disk column name for existing snapshots.
            rows = db.execute("""SELECT seq, job AS revision, scope, stamp, baseline, total,
                               added, retained, missing, returned FROM runs ORDER BY seq DESC""")
            return {"runs": [dict(r) for r in rows]}

    def publish(self, snapshot):
        if snapshot["status"] != "completed" or not snapshot["total_saved"]:
            raise ValueError("INCOMPLETE")
        key = scope(snapshot)
        def rows():
            with open(snapshot["output_file"], encoding="utf-8-sig") as src:
                for line in src:
                    if line.strip():
                        phone = phone_key(line.partition(",")[0].strip(), snapshot["network"])
                        if not (phone.isascii() and phone.isdigit() and 9 <= len(phone) <= 11):
                            raise ValueError("INVALID")
                        yield (phone,)

        with closing(self.connect()) as db, db:
            db.execute("CREATE TEMP TABLE batch(phone TEXT NOT NULL)")
            db.executemany("INSERT INTO batch VALUES (?)", rows())
            if db.execute("SELECT count(*) FROM batch").fetchone()[0] != snapshot["total_saved"]:
                raise ValueError("INCOMPLETE")
            db.execute("CREATE INDEX temp.batch_phone ON batch(phone)")
            prev = db.execute("SELECT * FROM runs WHERE scope=? ORDER BY seq DESC LIMIT 1", (key,)).fetchone()
            if prev and prev["stamp"] >= snapshot["updated_at"]:
                raise ValueError("STALE")
            seq = db.execute("INSERT INTO runs(job,scope,stamp,baseline) VALUES(?,?,?,?)",
                             (snapshot["id"], key, snapshot["updated_at"], prev and prev["job"])).lastrowid
            db.execute("""
                INSERT INTO phones(scope,phone,first,last)
                SELECT ?,phone,?,? FROM batch WHERE 1 GROUP BY phone ORDER BY phone
                ON CONFLICT(scope,phone) DO UPDATE SET
                    previous=last, last=excluded.last, missing_since=NULL
            """, (key, seq, seq))
            before = prev["seq"] if prev else 0
            missing = db.execute("UPDATE phones SET missing_since=? WHERE scope=? AND last=?",
                                 (seq, key, before)).rowcount
            total, added, retained = db.execute("""
                SELECT count(*),sum(first=?),sum(coalesce(previous=?,0))
                FROM phones WHERE scope=? AND last=?
            """, (seq, before, key, seq)).fetchone()
            db.execute("UPDATE runs SET total=?,added=?,retained=?,missing=?,returned=? WHERE seq=?",
                       (total, added, retained, missing, total-added-retained, seq))

    def lookup(self, phone):
        with closing(self.connect()) as db:
            results = []
            for row in db.execute("SELECT DISTINCT scope FROM runs"):
                key = row["scope"]
                info = db.execute("""
                    SELECT p.scope,p.phone,f.stamp first_seen,l.stamp last_seen,l.job last_revision,
                           p.missing_since IS NULL present
                    FROM phones p JOIN runs f ON f.seq=p.first JOIN runs l ON l.seq=p.last
                    WHERE p.scope=? AND p.phone=?
                """, (key, phone_key(phone, key.split(":")[0]))).fetchone()
                if info:
                    results.append(dict(info))
            return results

    def export(self, revision, group):
        # A read transaction pins the same snapshot throughout a download.
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            run = db.execute("SELECT * FROM runs WHERE job=?", (revision,)).fetchone()
            if not run:
                raise ValueError("UNKNOWN")
            latest = db.execute("SELECT max(seq) FROM runs WHERE scope=?", (run["scope"],)).fetchone()[0]
            if run["seq"] != latest:
                raise ValueError("STALE")
            predicates = {
                "all": "last=:seq",
                "added": "first=:seq",
                "missing": "missing_since=:seq",
                "retained": "last=:seq AND previous=(SELECT seq FROM runs WHERE job=:baseline)",
                "returned": "last=:seq AND previous<(SELECT seq FROM runs WHERE job=:baseline)",
            }
            if group not in predicates:
                raise ValueError("UNKNOWN")
            sql = "SELECT phone FROM phones WHERE scope=:scope AND " + predicates[group] + " ORDER BY phone"
            cursor = db.execute(sql, dict(run))
            yield "phone\r\n"
            while batch := cursor.fetchmany(4096):
                yield "".join(row[0] + "\r\n" for row in batch)
