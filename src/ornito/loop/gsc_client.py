"""Google Search Console CSV / JSON loader for offline and CI workflows."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from .models import GscRow


def load_gsc_rows(path: Path) -> list[GscRow]:
    """Load Search Console performance rows from a CSV or JSON file."""
    suffix = path.suffix.lower()
    if suffix == ".json":
        raw = json.loads(path.read_text(encoding="utf-8"))
        rows_raw = raw.get("rows", raw) if isinstance(raw, dict) else raw
        return [
            GscRow(
                page=str(r.get("page") or r.get("url") or ""),
                query=str(r.get("query") or ""),
                clicks=int(float(r.get("clicks", 0) or 0)),
                impressions=int(float(r.get("impressions", 0) or 0)),
                ctr=float(r.get("ctr", 0.0) or 0.0),
                position=float(r.get("position", 0.0) or 0.0),
            )
            for r in rows_raw
            if isinstance(r, dict)
        ]

    rows: list[GscRow] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            page = (r.get("page") or r.get("Page") or r.get("url") or "").strip()
            query = (r.get("query") or r.get("Query") or "").strip()
            if not page and not query:
                continue
            ctr_raw = str(r.get("ctr") or r.get("CTR") or "0").strip().rstrip("%")
            ctr_val = float(ctr_raw or 0.0)
            if "%" in str(r.get("ctr") or r.get("CTR") or ""):
                ctr_val = ctr_val / 100.0
            rows.append(
                GscRow(
                    page=page,
                    query=query,
                    clicks=int(float(r.get("clicks") or r.get("Clicks") or 0)),
                    impressions=int(float(r.get("impressions") or r.get("Impressions") or 0)),
                    ctr=ctr_val,
                    position=float(r.get("position") or r.get("Position") or 0.0),
                )
            )
    return rows
