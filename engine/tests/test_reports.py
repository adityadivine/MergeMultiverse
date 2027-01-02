"""Tests for M15 safe report exporters (CSV formula and HTML XSS protection)."""

from __future__ import annotations

from mergemultiverse.reports import export_csv, export_html, export_json, export_markdown


def test_csv_neutralizes_formula_injection() -> None:
    csv_out = export_csv(["Name", "Formula"], [["alice", "=cmd|'/c calc'!A0"], ["bob", "+1+1"]])
    assert "'=cmd" in csv_out
    assert "'+1+1" in csv_out


def test_html_escapes_script_injection() -> None:
    html_out = export_html("<script>alert(1)</script>", [("Sec", "<img src=x onerror=alert(1)>")])
    assert "<script>" not in html_out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out
    assert "&lt;img src=x onerror=alert(1)&gt;" in html_out
    assert "Content-Security-Policy" in html_out


def test_json_and_markdown_exports() -> None:
    assert '"a": 1' in export_json({"b": 2, "a": 1})
    md = export_markdown("Report", [("Summary", "All good")])
    assert "# Report" in md and "## Summary" in md
