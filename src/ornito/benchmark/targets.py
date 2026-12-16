"""Curated 60-brand global benchmark targets across SaaS, AI, and E-Commerce cohorts."""
from __future__ import annotations

BENCHMARK_TARGETS: list[dict[str, str]] = [
    # SaaS (25)
    {"domain": "stripe.com", "name": "Stripe", "cohort": "saas"},
    {"domain": "linear.app", "name": "Linear", "cohort": "saas"},
    {"domain": "vercel.com", "name": "Vercel", "cohort": "saas"},
    {"domain": "supabase.com", "name": "Supabase", "cohort": "saas"},
    {"domain": "notion.so", "name": "Notion", "cohort": "saas"},
    {"domain": "figma.com", "name": "Figma", "cohort": "saas"},
    {"domain": "github.com", "name": "GitHub", "cohort": "saas"},
    {"domain": "cloudflare.com", "name": "Cloudflare", "cohort": "saas"},
    {"domain": "datadoghq.com", "name": "Datadog", "cohort": "saas"},
    {"domain": "sentry.io", "name": "Sentry", "cohort": "saas"},
    {"domain": "posthog.com", "name": "PostHog", "cohort": "saas"},
    {"domain": "resend.com", "name": "Resend", "cohort": "saas"},
    {"domain": "clerk.com", "name": "Clerk", "cohort": "saas"},
    {"domain": "neon.tech", "name": "Neon", "cohort": "saas"},
    {"domain": "fly.io", "name": "Fly.io", "cohort": "saas"},
    {"domain": "railway.com", "name": "Railway", "cohort": "saas"},
    {"domain": "render.com", "name": "Render", "cohort": "saas"},
    {"domain": "raycast.com", "name": "Raycast", "cohort": "saas"},
    {"domain": "loom.com", "name": "Loom", "cohort": "saas"},
    {"domain": "miro.com", "name": "Miro", "cohort": "saas"},
    {"domain": "webflow.com", "name": "Webflow", "cohort": "saas"},
    {"domain": "framer.com", "name": "Framer", "cohort": "saas"},
    {"domain": "airtable.com", "name": "Airtable", "cohort": "saas"},
    {"domain": "cal.com", "name": "Cal.com", "cohort": "saas"},
    {"domain": "dub.co", "name": "Dub", "cohort": "saas"},
    # AI (15)
    {"domain": "openai.com", "name": "OpenAI", "cohort": "ai"},
    {"domain": "anthropic.com", "name": "Anthropic", "cohort": "ai"},
    {"domain": "perplexity.ai", "name": "Perplexity", "cohort": "ai"},
    {"domain": "cursor.com", "name": "Cursor", "cohort": "ai"},
    {"domain": "mistral.ai", "name": "Mistral AI", "cohort": "ai"},
    {"domain": "huggingface.co", "name": "Hugging Face", "cohort": "ai"},
    {"domain": "replicate.com", "name": "Replicate", "cohort": "ai"},
    {"domain": "together.ai", "name": "Together AI", "cohort": "ai"},
    {"domain": "groq.com", "name": "Groq", "cohort": "ai"},
    {"domain": "cohere.com", "name": "Cohere", "cohort": "ai"},
    {"domain": "elevenlabs.io", "name": "ElevenLabs", "cohort": "ai"},
    {"domain": "runwayml.com", "name": "Runway", "cohort": "ai"},
    {"domain": "langchain.com", "name": "LangChain", "cohort": "ai"},
    {"domain": "pinecone.io", "name": "Pinecone", "cohort": "ai"},
    {"domain": "modal.com", "name": "Modal", "cohort": "ai"},
    # E-Commerce (20)
    {"domain": "allbirds.com", "name": "Allbirds", "cohort": "ecommerce"},
    {"domain": "gymshark.com", "name": "Gymshark", "cohort": "ecommerce"},
    {"domain": "glossier.com", "name": "Glossier", "cohort": "ecommerce"},
    {"domain": "bombas.com", "name": "Bombas", "cohort": "ecommerce"},
    {"domain": "ruggable.com", "name": "Ruggable", "cohort": "ecommerce"},
    {"domain": "brooklinen.com", "name": "Brooklinen", "cohort": "ecommerce"},
    {"domain": "ridge.com", "name": "Ridge", "cohort": "ecommerce"},
    {"domain": "awaytravel.com", "name": "Away", "cohort": "ecommerce"},
    {"domain": "huel.com", "name": "Huel", "cohort": "ecommerce"},
    {"domain": "olipop.com", "name": "OLIPOP", "cohort": "ecommerce"},
    {"domain": "chubbies.com", "name": "Chubbies", "cohort": "ecommerce"},
    {"domain": "mvmt.com", "name": "MVMT", "cohort": "ecommerce"},
    {"domain": "puravidabracelets.com", "name": "Pura Vida", "cohort": "ecommerce"},
    {"domain": "kyliecosmetics.com", "name": "Kylie Cosmetics", "cohort": "ecommerce"},
    {"domain": "colourpop.com", "name": "ColourPop", "cohort": "ecommerce"},
    {"domain": "vuoriclothing.com", "name": "Vuori", "cohort": "ecommerce"},
    {"domain": "tentree.com", "name": "tentree", "cohort": "ecommerce"},
    {"domain": "nativecos.com", "name": "Native", "cohort": "ecommerce"},
    {"domain": "drinklmnt.com", "name": "LMNT", "cohort": "ecommerce"},
    {"domain": "stanley1913.com", "name": "Stanley 1913", "cohort": "ecommerce"},
]


def load_benchmark_targets(path: "Path | str") -> list[dict[str, str]]:
    """Load target dicts `{domain, name, cohort}` from JSON or CSV."""
    import csv
    import json
    from pathlib import Path

    p = Path(path)
    if p.suffix.lower() == ".json":
        raw = json.loads(p.read_text(encoding="utf-8"))
        return [
            {
                "domain": str(item["domain"]).strip().lower(),
                "name": str(item.get("name") or item["domain"]).strip(),
                "cohort": str(item.get("cohort") or "saas").strip().lower(),
            }
            for item in raw
            if item.get("domain")
        ]
    rows: list[dict[str, str]] = []
    with p.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        for row in csv.DictReader(fh):
            dom = (row.get("domain") or "").strip().lower()
            if dom:
                rows.append(
                    {
                        "domain": dom,
                        "name": (row.get("name") or dom).strip(),
                        "cohort": (row.get("cohort") or "saas").strip().lower(),
                    }
                )
    return rows
