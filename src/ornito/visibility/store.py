"""SQLite historical visibility & quota tracking store."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def init_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                started_at TEXT NOT NULL,
                brand_slug TEXT NOT NULL,
                domain TEXT NOT NULL,
                engines_json TEXT NOT NULL,
                prompt_count INTEGER NOT NULL,
                visibility_rate REAL NOT NULL,
                somv_pct REAL NOT NULL,
                citation_rate REAL NOT NULL,
                win_rate_top3 REAL NOT NULL,
                sentiment_avg REAL,
                source_mode TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS responses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                brand_slug TEXT NOT NULL,
                engine TEXT NOT NULL,
                model TEXT NOT NULL,
                market TEXT NOT NULL,
                lang TEXT NOT NULL,
                intent_stage TEXT NOT NULL,
                prompt TEXT NOT NULL,
                answer_text TEXT NOT NULL,
                fanout_queries_json TEXT NOT NULL,
                brand_mentioned INTEGER NOT NULL,
                brand_cited INTEGER NOT NULL,
                presence_level TEXT NOT NULL,
                mention_rank INTEGER,
                sentiment_score REAL,
                sentiment_label TEXT,
                competitors_json TEXT NOT NULL,
                citation_urls_json TEXT NOT NULL,
                citation_domains_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS quota_usage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                month_ym TEXT NOT NULL,
                engine TEXT NOT NULL,
                brand_slug TEXT NOT NULL,
                queries_used INTEGER NOT NULL,
                recorded_at TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_runs_brand ON runs(brand_slug, started_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_resp_run ON responses(run_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_quota_month_engine ON quota_usage(month_ym, engine)")
        conn.commit()


def save_visibility_run(
    db_path: Path,
    run_summary: dict[str, Any],
    prompt_rows: list[dict[str, Any]],
) -> None:
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO runs (
                run_id, started_at, brand_slug, domain, engines_json, prompt_count,
                visibility_rate, somv_pct, citation_rate, win_rate_top3, sentiment_avg, source_mode
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_summary["run_id"],
                run_summary["started_at"],
                run_summary["brand_slug"],
                run_summary["domain"],
                json.dumps(run_summary["engines"], ensure_ascii=False),
                int(run_summary["prompt_count"]),
                float(run_summary["visibility_rate"]),
                float(run_summary["somv_pct"]),
                float(run_summary["citation_rate"]),
                float(run_summary["win_rate_top3"]),
                run_summary.get("sentiment_avg"),
                run_summary.get("source_mode", "api"),
            ),
        )
        for row in prompt_rows:
            conn.execute(
                """
                INSERT INTO responses (
                    run_id, brand_slug, engine, model, market, lang, intent_stage, prompt,
                    answer_text, fanout_queries_json, brand_mentioned, brand_cited,
                    presence_level, mention_rank, sentiment_score, sentiment_label,
                    competitors_json, citation_urls_json, citation_domains_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_summary["run_id"],
                    run_summary["brand_slug"],
                    row["engine"],
                    row["model"],
                    row["market"],
                    row["lang"],
                    row["intent_stage"],
                    row["prompt"],
                    row["answer_text"],
                    json.dumps(row.get("fanout_queries", []), ensure_ascii=False),
                    1 if row["brand_mentioned"] else 0,
                    1 if row["brand_cited"] else 0,
                    row["presence_level"],
                    row.get("mention_rank"),
                    row.get("sentiment_score"),
                    row.get("sentiment_label"),
                    json.dumps(row.get("competitors_found", []), ensure_ascii=False),
                    json.dumps(row.get("citation_urls", []), ensure_ascii=False),
                    json.dumps(row.get("citation_domains", []), ensure_ascii=False),
                    row["created_at"],
                ),
            )
        conn.commit()


def get_brand_drift(db_path: Path, brand_slug: str) -> dict[str, Any]:
    if not db_path.exists():
        return {"run_count": 0, "has_previous": False, "history": []}

    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT run_id, started_at, visibility_rate, somv_pct, citation_rate, win_rate_top3, sentiment_avg, prompt_count
            FROM runs
            WHERE brand_slug = ?
            ORDER BY started_at DESC
            LIMIT 12
            """,
            (brand_slug,),
        ).fetchall()

    history = [dict(r) for r in rows]
    if len(history) < 2:
        return {
            "run_count": len(history),
            "has_previous": False,
            "visibility_delta": None,
            "somv_delta": None,
            "citation_delta": None,
            "history": history,
        }

    curr = history[0]
    prev = history[1]
    return {
        "run_count": len(history),
        "has_previous": True,
        "previous_run_id": prev["run_id"],
        "previous_started_at": prev["started_at"],
        "visibility_delta": round(curr["visibility_rate"] - prev["visibility_rate"], 1),
        "somv_delta": round(curr["somv_pct"] - prev["somv_pct"], 1),
        "citation_delta": round(curr["citation_rate"] - prev["citation_rate"], 1),
        "history": history,
    }


def record_quota_usage(
    db_path: Path,
    engine: str,
    brand_slug: str,
    queries_used: int,
    recorded_at: str | None = None,
) -> None:
    if queries_used <= 0:
        return
    init_db(db_path)
    now_dt = datetime.now(timezone.utc)
    ts = recorded_at or now_dt.isoformat()
    month_ym = ts[:7] if len(ts) >= 7 else now_dt.strftime("%Y-%m")
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO quota_usage (month_ym, engine, brand_slug, queries_used, recorded_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (month_ym, engine, brand_slug, int(queries_used), ts),
        )
        conn.commit()


def get_monthly_quota_usage(
    db_path: Path,
    engine: str,
    month_ym: str | None = None,
) -> dict[str, Any]:
    ym = month_ym or datetime.now(timezone.utc).strftime("%Y-%m")
    if not db_path.exists():
        return {"month": ym, "engine": engine, "total_queries": 0, "by_brand": {}}

    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT brand_slug, SUM(queries_used)
            FROM quota_usage
            WHERE month_ym = ? AND engine = ?
            GROUP BY brand_slug
            """,
            (ym, engine),
        ).fetchall()

    by_brand = {str(r[0]): int(r[1] or 0) for r in rows}
    return {
        "month": ym,
        "engine": engine,
        "total_queries": sum(by_brand.values()),
        "by_brand": by_brand,
    }
