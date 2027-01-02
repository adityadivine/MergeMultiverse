"""Safe investigation report exporters (JSON, CSV, Markdown, HTML) (M15)."""

from __future__ import annotations

import csv
import html
import io
import json
from collections.abc import Mapping, Sequence

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula injection in CSV exports."""
    text = str(value)
    if text.startswith(_CSV_FORMULA_PREFIXES):
        return "'" + text
    return text


def export_csv(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    """Export tabular findings as formula-injection-safe CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow([sanitize_csv_cell(h) for h in headers])
    for row in rows:
        writer.writerow([sanitize_csv_cell(c) for c in row])
    return buf.getvalue()


def export_json(report: Mapping[str, object]) -> str:
    """Export report as canonical sorted JSON."""
    return json.dumps(report, sort_keys=True, indent=2) + "\n"


def export_markdown(title: str, sections: Sequence[tuple[str, str]]) -> str:
    """Export report as clean Markdown."""
    lines = [f"# {title}", ""]
    for heading, body in sections:
        lines.extend([f"## {heading}", "", body, ""])
    return "\n".join(lines).rstrip() + "\n"


def export_html(title: str, sections: Sequence[tuple[str, str]]) -> str:
    """Export self-contained HTML report with strict escaping against XSS."""
    esc_title = html.escape(title, quote=True)
    body_parts = [f"<h1>{esc_title}</h1>"]
    for heading, body in sections:
        esc_h = html.escape(heading, quote=True)
        esc_b = html.escape(body, quote=True)
        body_parts.append(f"<section><h2>{esc_h}</h2><pre>{esc_b}</pre></section>")
    inner = "\n".join(body_parts)
    return (
        "<!doctype html>\n"
        "<html lang=\"en\"><head><meta charset=\"utf-8\">"
        f"<title>{esc_title}</title>"
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; "
        "style-src 'unsafe-inline'\">"
        "<style>body{font-family:system-ui,sans-serif;max-width:960px;margin:2rem auto;"
        "padding:0 1rem;color:#111}pre{white-space:pre-wrap;background:#f5f5f5;"
        "padding:1rem;border-radius:6px}</style>"
        f"</head><body>\n{inner}\n</body></html>\n"
    )
