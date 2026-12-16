"""14-Day Post-Publish Watch & Rollback Detector backed by SQLite."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .models import WatchResult

WATCH_SCHEMA = """
CREATE TABLE IF NOT EXISTS loop_watches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id TEXT NOT NULL,
    url TEXT NOT NULL,
    baseline_clicks INTEGER NOT NULL,
    baseline_impressions INTEGER NOT NULL,
    expected_schema_types_json TEXT NOT NULL,
    watch_days INTEGER NOT NULL DEFAULT 14,
    published_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS watch_checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    watch_id INTEGER NOT NULL,
    days_elapsed INTEGER NOT NULL,
    http_status INTEGER NOT NULL,
    current_clicks INTEGER NOT NULL,
    current_impressions INTEGER NOT NULL,
    verdict TEXT NOT NULL,
    reasons_json TEXT NOT NULL,
    checked_at TEXT NOT NULL
);
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    con.executescript(WATCH_SCHEMA)
    return con


def register_watch(
    db_path: Path,
    *,
    draft_id: str,
    url: str,
    baseline_clicks: int,
    baseline_impressions: int,
    expected_schema_types: list[str],
    watch_days: int = 14,
    published_at: str | None = None,
) -> int:
    """Register a shipped URL for 14-day post-publish health & traffic monitoring."""
    ts = published_at or _utc_now()
    norm_types = sorted({t.strip().lower() for t in expected_schema_types if t.strip()})
    with _connect(db_path) as con:
        cur = con.execute(
            """
            INSERT INTO loop_watches (
                draft_id, url, baseline_clicks, baseline_impressions,
                expected_schema_types_json, watch_days, published_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                draft_id,
                url,
                int(baseline_clicks),
                int(baseline_impressions),
                json.dumps(norm_types),
                int(watch_days),
                ts,
            ),
        )
        con.commit()
        return int(cur.lastrowid)


def evaluate_watch(
    db_path: Path,
    *,
    watch_id: int,
    http_status: int,
    current_schema_types: list[str],
    current_clicks: int,
    current_impressions: int,
    days_elapsed: int,
    click_drop_threshold: float = 0.25,
) -> WatchResult:
    """Evaluate live health and GSC clicks against baseline and trigger rollback alerts if needed."""
    with _connect(db_path) as con:
        row = con.execute("SELECT * FROM loop_watches WHERE id = ?", (watch_id,)).fetchone()
        if row is None:
            raise ValueError(f"Watch id {watch_id} not found.")

        expected = set(json.loads(row["expected_schema_types_json"]))
        current_set = {t.strip().lower() for t in current_schema_types if t.strip()}
        baseline_clicks = int(row["baseline_clicks"])
        watch_days = int(row["watch_days"])

        reasons: list[str] = []
        rollback = False

        if http_status != 200:
            rollback = True
            reasons.append(f"HTTP status {http_status} != 200")

        missing_schemas = sorted(expected - current_set)
        if missing_schemas:
            rollback = True
            reasons.append(f"Expected JSON-LD schema missing: {', '.join(missing_schemas)}")

        click_delta_pct: float | None = None
        if baseline_clicks > 0:
            click_delta_pct = round(((current_clicks - baseline_clicks) / baseline_clicks) * 100.0, 1)

        if baseline_clicks >= 20 and days_elapsed >= 3:
            drop_ratio = (baseline_clicks - current_clicks) / baseline_clicks
            if drop_ratio >= click_drop_threshold:
                rollback = True
                reasons.append(
                    f"Clicks dropped {round(drop_ratio * 100, 1)}% ({baseline_clicks} -> {current_clicks})"
                )

        if rollback:
            verdict = "ROLLBACK_RECOMMENDED"
        elif days_elapsed >= watch_days:
            verdict = "HEALTHY"
            reasons.append(f"Completed {watch_days}-day watch window with no regressions.")
        else:
            verdict = "WATCHING"
            if baseline_clicks < 20:
                reasons.append("Monitoring active (baseline clicks < 20; percentage traffic alert suppressed).")
            else:
                reasons.append(f"Monitoring active (day {days_elapsed}/{watch_days}).")

        ts = _utc_now()
        con.execute(
            """
            INSERT INTO watch_checks (
                watch_id, days_elapsed, http_status, current_clicks,
                current_impressions, verdict, reasons_json, checked_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                watch_id,
                int(days_elapsed),
                int(http_status),
                int(current_clicks),
                int(current_impressions),
                verdict,
                json.dumps(reasons),
                ts,
            ),
        )
        con.commit()

    return WatchResult(
        watch_id=watch_id,
        draft_id=str(row["draft_id"]),
        url=str(row["url"]),
        verdict=verdict,
        days_elapsed=days_elapsed,
        http_status=http_status,
        baseline_clicks=baseline_clicks,
        current_clicks=current_clicks,
        click_delta_pct=click_delta_pct,
        reasons=reasons,
        checked_at=ts,
    )
