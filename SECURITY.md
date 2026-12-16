# Security Policy

## Reporting a Vulnerability

Please report security issues privately to **hello@ornitorank.me** rather than opening a public GitHub issue.

## Security Design Principles

- **Zero Telemetry:** The `ornito` CLI and MCP server do not phone home or upload local site HTML/GSC data.
- **Loop Safety Guardrails:** `ornito.loop.drafter` blocks destructive actions (`modify_robots_disallow`, `delete_page`, `edit_tracking_script`, `fabricate_gtin`) from automated patch outputs.
- **No Credential Storage:** BYOK visibility API keys are read from environment variables and never persisted to SQLite.
