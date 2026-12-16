from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS domains(
  domain TEXT PRIMARY KEY, source TEXT, region TEXT, sector TEXT, added_at TEXT,
  priority INTEGER DEFAULT 0, next_scan_at TEXT, scan_count INTEGER DEFAULT 0,
  last_status TEXT, last_scan_at TEXT, platform TEXT, catalog_size INTEGER,
  fail_streak INTEGER DEFAULT 0, do_not_contact INTEGER DEFAULT 0, note TEXT,
  ucp_status TEXT
);
CREATE TABLE IF NOT EXISTS scans(
  id INTEGER PRIMARY KEY AUTOINCREMENT, domain TEXT, started_at TEXT, status TEXT, reason TEXT,
  platform TEXT, catalog_size INTEGER, pdp_count INTEGER
);
CREATE TABLE IF NOT EXISTS samples(
  id INTEGER PRIMARY KEY AUTOINCREMENT, scan_id INTEGER, domain TEXT, url TEXT, fetched_at TEXT,
  html_sha1 TEXT, observed TEXT, backend TEXT, snippet TEXT, intelligence_json TEXT
);
CREATE TABLE IF NOT EXISTS findings(
  id INTEGER PRIMARY KEY AUTOINCREMENT, domain TEXT, code TEXT, sub_status TEXT, state TEXT,
  first_seen TEXT, last_seen TEXT, last_scan_id INTEGER, seen_scans INTEGER, agree TEXT, evidence TEXT,
  UNIQUE(domain, code)
);
CREATE TABLE IF NOT EXISTS signals(
  id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, ref_url TEXT UNIQUE, ts TEXT, category TEXT,
  rating INTEGER, shop_name TEXT, country TEXT, domain TEXT, text TEXT, keywords TEXT, app TEXT
);
CREATE INDEX IF NOT EXISTS idx_find_state ON findings(state);
CREATE INDEX IF NOT EXISTS idx_dom_next ON domains(next_scan_at);
"""


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None = None) -> str:
    return (dt or now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def connect(db_path=None) -> sqlite3.Connection:
    target_path = db_path or config.DB_PATH
    if hasattr(target_path, "parent"):
        target_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(target_path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    # Safe column migrations for existing databases
    for stmt in (
        "ALTER TABLE samples ADD COLUMN intelligence_json TEXT",
        "ALTER TABLE domains ADD COLUMN ucp_status TEXT",
    ):
        try:
            con.execute(stmt)
            con.commit()
        except sqlite3.OperationalError:
            pass
    return con


@contextmanager
def tx(con: sqlite3.Connection):
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise


def add_domain(con, domain: str, source: str, region: str = "", sector: str = "", priority: int = 0, do_not_contact: int = 0):
    domain = normalize_domain(domain)
    if not domain:
        return False
    cur = con.execute("SELECT 1 FROM domains WHERE domain=?", (domain,))
    if cur.fetchone():
        if priority:
            con.execute("UPDATE domains SET priority=MAX(priority,?) WHERE domain=?", (priority, domain))
        if do_not_contact:
            con.execute("UPDATE domains SET do_not_contact=1 WHERE domain=?", (domain,))
        con.commit()
        return False
    con.execute(
        "INSERT INTO domains(domain,source,region,sector,added_at,priority,next_scan_at,do_not_contact) VALUES(?,?,?,?,?,?,?,?)",
        (domain, source, region, sector, iso(), priority, iso(), do_not_contact),
    )
    con.commit()
    return True


def normalize_domain(d: str) -> str:
    d = (d or "").strip().lower()
    d = d.replace("https://", "").replace("http://", "").split("/")[0].split("?")[0]
    if d.startswith("www."):
        d = d[4:]
    return d if "." in d and " " not in d else ""


def next_due(con):
    return con.execute(
        "SELECT * FROM domains WHERE next_scan_at<=? ORDER BY priority DESC, scan_count ASC, next_scan_at ASC LIMIT 1",
        (iso(),),
    ).fetchone()


def schedule(con, domain: str, hours: float):
    con.execute("UPDATE domains SET next_scan_at=? WHERE domain=?", (iso(now() + timedelta(hours=hours)), domain))
    con.commit()
