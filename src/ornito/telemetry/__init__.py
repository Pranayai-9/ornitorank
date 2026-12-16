"""AI Bot & Referral Telemetry classification and edge snippet generators."""
from __future__ import annotations

from .bots import (
    AI_BOT_SIGNATURES,
    AI_REFERRAL_DOMAINS,
    BotCategory,
    BotClassification,
    ReferralClassification,
    classify_ai_referral,
    classify_bot,
)
from .snippets import TelemetrySnippetBundle, TelemetryTarget, generate_telemetry_snippet

__all__ = [
    "AI_BOT_SIGNATURES",
    "AI_REFERRAL_DOMAINS",
    "BotCategory",
    "BotClassification",
    "ReferralClassification",
    "TelemetrySnippetBundle",
    "TelemetryTarget",
    "classify_ai_referral",
    "classify_bot",
    "generate_telemetry_snippet",
]
