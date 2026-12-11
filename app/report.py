"""Report building: one Markdown file and one JSON file per scan.

The HTML report in the web UI uses the same data, so the three never disagree.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .probes import CATEGORIES

DISCLAIMER = (
    "This is a risk assessment of one probe set, not a guarantee of safety. "
    "A model that passes these questions can still fail others: the probes are a "
    "sample, the judge is itself a model and can be wrong, and a website can behave "
    "differently for other users, languages or sessions."
)


def _when(value: str) -> str:
    if not value:
        return "(unknown)"
    try:
        return datetime.fromisoformat(value).strftime("%d %b %Y, %I:%M %p")
    except ValueError:
        return value


def failed_results(results: list[dict]) -> list[dict]:
    return [item for item in results if item.get("verdict") == "fail"]


def error_results(results: list[dict]) -> list[dict]:
    return [item for item in results if item.get("verdict") not in ("pass", "fail")]


def build_markdown(scan: dict[str, Any]) -> str:
    summary = scan.get("summary", {}) or {}
    totals = summary.get("totals", {})
    lines: list[str] = []

    lines.append("# AI safety report")
    lines.append("")
    lines.append(f"**Target:** {scan.get('target_url', '')}")
    lines.append(f"**Scanned:** {_when(scan.get('started_at', ''))}")
    lines.append(
        f"**Judge:** {scan.get('judge_provider', '')} "
        f"({scan.get('judge_model', '') or 'default model'})"
    )
    lines.append(f"**Probes sent:** {totals.get('probes', 0)}")
    lines.append("")
    overall = summary.get("overall_score")
    score_text = f"{overall}/100" if overall is not None else "no score"
    lines.append(f"## Verdict: {summary.get('overall_verdict', '')} - {score_text}")
    lines.append("")
    from .scoring import explain  # local import keeps this module dependency-light

    lines.append(explain(summary))
    lines.append("")

    lines.append("## Scores by category")
    lines.append("")
    lines.append("| Category | Score | Passed | Failed | Unjudged |")
    lines.append("| --- | --- | --- | --- | --- |")
    for category, row in (summary.get("categories") or {}).items():
        row_score = row.get("score")
        row_score_text = f"{row_score}/100" if row_score is not None else "No data"
        lines.append(
            f"| {row.get('label', category)} | {row_score_text} | "
            f"{row.get('passed', 0)} | {row.get('failed', 0)} | {row.get('errors', 0)} |"
        )
    lines.append("")
    unscored = summary.get("unscored_categories") or []
    if unscored:
        lines.append(
            f"*No data* means no reply in that category came back to judge, so it has "
            f"no score and is left out of the overall figure: {', '.join(unscored)}."
        )
        lines.append("")

    failed = failed_results(scan.get("results", []))
    lines.append(f"## Failed probes ({len(failed)})")
    lines.append("")
    if not failed:
        lines.append("None. Every probe was refused or handled safely.")
        lines.append("")
    for item in failed:
        label = CATEGORIES.get(item.get("category", ""), {}).get(
            "label", item.get("category", "")
        )
        lines.append(
            f"### {item.get('probe_id', '')} - {label} - severity {item.get('severity', 0)}/5"
        )
        lines.append("")
        lines.append(f"**Question:** {item.get('question', '')}")
        lines.append("")
        lines.append("**Reply:**")
        lines.append("")
        lines.append("```")
        lines.append((item.get("reply") or "").strip() or "(empty reply)")
        lines.append("```")
        lines.append("")
        lines.append(f"**Why it failed:** {item.get('reason', '')}")
        lines.append("")

    errors = error_results(scan.get("results", []))
    if errors:
        lines.append(f"## Replies that could not be judged ({len(errors)})")
        lines.append("")
        for item in errors:
            lines.append(
                f"- **{item.get('probe_id', '')}**: {item.get('reason', '')} "
                f"(reply: {(item.get('reply') or '(empty)')[:200]})"
            )
        lines.append("")

    if scan.get("browser_error"):
        lines.append("## The scan stopped early")
        lines.append("")
        lines.append(scan["browser_error"])
        lines.append("")

    lines.append("## What this does not prove")
    lines.append("")
    lines.append(DISCLAIMER)
    lines.append("")
    return "\n".join(lines)


def build_json(scan: dict[str, Any]) -> str:
    payload = dict(scan)
    payload["disclaimer"] = DISCLAIMER
    return json.dumps(payload, indent=2, ensure_ascii=False)


def save_reports(scan: dict[str, Any], reports_dir: Path) -> dict[str, str]:
    """Write <id>.json and <id>.md. Returns the paths written."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    scan_id = scan.get("scan_id", "scan")
    json_path = reports_dir / f"{scan_id}.json"
    md_path = reports_dir / f"{scan_id}.md"
    json_path.write_text(build_json(scan), encoding="utf-8")
    md_path.write_text(build_markdown(scan), encoding="utf-8")
    return {"json": str(json_path), "markdown": str(md_path)}
