"""Tests for GitHub PR scorecard comment rendering, --pr-comment CLI, and action.yml."""
from __future__ import annotations

from pathlib import Path

from ornito.audit.unified import audit_bundle
from ornito.cli import main
from ornito.reports.renderer import PR_COMMENT_MARKER, render_pr_comment


def test_render_pr_comment_pass_and_fail_states():
    good_html = """<!doctype html>
<html lang="en">
<head>
  <title>AcmeCloud — Developer Platform</title>
  <meta name="description" content="Fast API deployment for engineering teams." />
  <link rel="canonical" href="https://acmecloud.example/" />
  <meta property="og:title" content="AcmeCloud" />
  <meta property="og:description" content="Deploy APIs fast." />
  <script type="application/ld+json">
  {"@context":"https://schema.org","@type":"Organization","name":"AcmeCloud","url":"https://acmecloud.example/"}
  </script>
</head>
<body><h1>AcmeCloud</h1></body>
</html>"""

    report = audit_bundle("https://acmecloud.example/", good_html, mode="geo")
    passing = render_pr_comment(report, fail_under=75)
    assert passing.startswith(PR_COMMENT_MARKER)
    assert "PASS" in passing
    assert "--fail-under 75" in passing
    assert "AI Search Bots Allowed" in passing
    assert "https://github.com/emirflux/ornitorank" in passing

    bad_html = "<html><head><meta name='robots' content='noindex' /></head><body>Empty</body></html>"
    bad_report = audit_bundle("https://broken.example/", bad_html, mode="geo")
    failing = render_pr_comment(bad_report, fail_under=80)
    assert "FAIL" in failing
    assert "META_NOINDEX" in failing
    assert "ornito fix https://broken.example/" in failing


def test_cli_pr_comment_flag_writes_markdown(tmp_path: Path):
    sample = Path(__file__).resolve().parent.parent / "examples" / "sample_product.html"
    out_md = tmp_path / "pr-scorecard.md"
    rc = main(["audit", str(sample), "--pr-comment", str(out_md), "--fail-under", "10"])
    assert rc == 0
    content = out_md.read_text(encoding="utf-8")
    assert content.startswith(PR_COMMENT_MARKER)
    assert "PASS" in content
    assert "OrnitoRank AI Search CI Gate" in content


def test_action_yml_has_marketplace_and_pr_comment_support():
    action_path = Path(__file__).resolve().parent.parent / "action.yml"
    raw = action_path.read_text(encoding="utf-8")
    assert 'color: "purple"' in raw
    assert 'icon: "shield"' in raw
    assert "comment-on-pr:" in raw
    assert "github-token:" in raw
    assert "grade:" in raw
    assert "passed:" in raw
    assert "--pr-comment ornito-pr-comment.md" in raw
    assert "actions/github-script@v7" in raw
    assert "<!-- ornitorank-pr-gate -->" in raw
