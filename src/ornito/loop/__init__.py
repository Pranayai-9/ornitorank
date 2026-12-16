"""Self-Driving SEO + GEO Growth Loop (Find -> Rolling Draft -> Approve -> 14-Day Watch)."""
from .drafter import approve_draft, build_rolling_draft
from .finder import find_opportunities
from .gsc_client import load_gsc_rows
from .models import FORBIDDEN_ACTIONS, DraftPatch, GscRow, Opportunity, RollingDraft, WatchResult
from .watcher import evaluate_watch, register_watch

__all__ = [
    "FORBIDDEN_ACTIONS",
    "DraftPatch",
    "GscRow",
    "Opportunity",
    "RollingDraft",
    "WatchResult",
    "approve_draft",
    "build_rolling_draft",
    "evaluate_watch",
    "find_opportunities",
    "load_gsc_rows",
    "register_watch",
]
