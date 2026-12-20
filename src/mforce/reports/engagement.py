"""Engagement reports in Markdown, JSON and self-contained HTML.

The report is a faithful, deterministic rendering of an engagement: its
authorization, scope, findings (most severe first) and the run log. Output is
stable for the same input so reports can be diffed and regenerated. The HTML
is a single escaped document with no external assets. Standard library only.
"""
from __future__ import annotations

import html
import json

from ..findings import SEVERITIES, severity_counts


def _summary(engagement):
    findings = engagement.sorted_findings()
    counts = severity_counts(findings)
    auth = engagement.authorization
    return {
        "engagement": engagement.id,
        "name": engagement.name,
        "client": engagement.client,
        "operator": engagement.operator,
        "created_at": engagement.created_at,
        "authorized": auth.authorized,
        "authorized_by": auth.authorized_by,
        "authorization_reference": auth.reference,
        "scope": engagement.scope.to_list(),
        "finding_total": len(findings),
        "severity_counts": counts,
    }


def to_json(engagement):
    """Return the engagement and a precomputed summary as a JSON string."""
    payload = {"summary": _summary(engagement), "engagement": engagement.to_dict()}
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def to_markdown(engagement):
    findings = engagement.sorted_findings()
    counts = severity_counts(findings)
    auth = engagement.authorization
    out = []
    w = out.append
    w(f"# Engagement report: {engagement.name}")
    w("")
    w(f"- Engagement id: `{engagement.id}`")
    if engagement.client:
        w(f"- Client: {engagement.client}")
    if engagement.operator:
        w(f"- Operator: {engagement.operator}")
    w(f"- Created: {engagement.created_at}")
    w("")
    w("## Authorization")
    if auth.authorized:
        w(f"- Authorized by: {auth.authorized_by}")
        w(f"- Reference: {auth.reference}")
        w(f"- Recorded: {auth.authorized_at}")
        if auth.note:
            w(f"- Note: {auth.note}")
    else:
        w("- **Not authorized.** Active testing was not permitted for this engagement.")
    w("")
    w("## Scope")
    if engagement.scope:
        for entry in engagement.scope.to_list():
            w(f"- `{entry}`")
    else:
        w("- (empty)")
    w("")
    w("## Findings")
    w("")
    w("| Severity | " + " | ".join(s.capitalize() for s in SEVERITIES) + " |")
    w("| --- | " + " | ".join("---" for _ in SEVERITIES) + " |")
    w("| Count | " + " | ".join(str(counts[s]) for s in SEVERITIES) + " |")
    w("")
    if not findings:
        w("No findings recorded.")
    for finding in findings:
        w(f"### [{finding.severity.upper()}] {finding.title}")
        w(f"- Target: `{finding.target}`")
        if finding.module:
            w(f"- Module: `{finding.module}`")
        w(f"- Status: {finding.status}")
        if finding.description:
            w(f"- Description: {finding.description}")
        if finding.evidence:
            w(f"- Evidence: {finding.evidence}")
        if finding.recommendation:
            w(f"- Recommendation: {finding.recommendation}")
        w("")
    if engagement.run_log:
        w("## Run log")
        for entry in engagement.run_log:
            w(f"- {entry.get('at','')} `{entry.get('module','')}` -> "
              f"{entry.get('target','')} ({entry.get('decision','')})")
        w("")
    return "\n".join(out).rstrip() + "\n"


def to_html(engagement):
    findings = engagement.sorted_findings()
    counts = severity_counts(findings)
    auth = engagement.authorization
    e = html.escape

    def row(cells, header=False):
        tag = "th" if header else "td"
        return "<tr>" + "".join(f"<{tag}>{c}</{tag}>" for c in cells) + "</tr>"

    parts = [
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        f"<title>Engagement report: {e(engagement.name)}</title>",
        "<style>body{font-family:system-ui,sans-serif;margin:2rem;max-width:60rem}"
        "table{border-collapse:collapse}th,td{border:1px solid #ccc;padding:.3rem .6rem}"
        ".sev-critical{color:#7f1d1d;font-weight:700}.sev-high{color:#b91c1c;font-weight:700}"
        ".sev-medium{color:#b45309}.sev-low{color:#2563eb}.sev-info{color:#374151}"
        "</style></head><body>",
        f"<h1>Engagement report: {e(engagement.name)}</h1>",
        "<ul>",
        f"<li>Engagement id: <code>{e(engagement.id)}</code></li>",
    ]
    if engagement.client:
        parts.append(f"<li>Client: {e(engagement.client)}</li>")
    if engagement.operator:
        parts.append(f"<li>Operator: {e(engagement.operator)}</li>")
    parts.append(f"<li>Created: {e(engagement.created_at)}</li></ul>")

    parts.append("<h2>Authorization</h2>")
    if auth.authorized:
        parts.append("<ul>"
                     f"<li>Authorized by: {e(auth.authorized_by)}</li>"
                     f"<li>Reference: {e(auth.reference)}</li>"
                     f"<li>Recorded: {e(auth.authorized_at)}</li>"
                     + (f"<li>Note: {e(auth.note)}</li>" if auth.note else "")
                     + "</ul>")
    else:
        parts.append("<p><strong>Not authorized.</strong> Active testing was not "
                     "permitted for this engagement.</p>")

    parts.append("<h2>Scope</h2>")
    if engagement.scope:
        parts.append("<ul>" + "".join(f"<li><code>{e(x)}</code></li>"
                                      for x in engagement.scope.to_list()) + "</ul>")
    else:
        parts.append("<p>(empty)</p>")

    parts.append("<h2>Findings</h2>")
    parts.append("<table>")
    parts.append(row([s.capitalize() for s in SEVERITIES], header=True))
    parts.append(row([str(counts[s]) for s in SEVERITIES]))
    parts.append("</table>")
    if not findings:
        parts.append("<p>No findings recorded.</p>")
    for finding in findings:
        parts.append(f'<h3 class="sev-{e(finding.severity)}">'
                     f"[{e(finding.severity.upper())}] {e(finding.title)}</h3>")
        parts.append("<ul>")
        parts.append(f"<li>Target: <code>{e(finding.target)}</code></li>")
        if finding.module:
            parts.append(f"<li>Module: <code>{e(finding.module)}</code></li>")
        parts.append(f"<li>Status: {e(finding.status)}</li>")
        if finding.description:
            parts.append(f"<li>Description: {e(finding.description)}</li>")
        if finding.evidence:
            parts.append(f"<li>Evidence: {e(finding.evidence)}</li>")
        if finding.recommendation:
            parts.append(f"<li>Recommendation: {e(finding.recommendation)}</li>")
        parts.append("</ul>")
    parts.append("</body></html>")
    return "\n".join(parts) + "\n"


FORMATS = {"markdown": to_markdown, "json": to_json, "html": to_html}


def render(engagement, fmt):
    """Render *engagement* in *fmt* (markdown, json or html)."""
    try:
        return FORMATS[fmt](engagement)
    except KeyError:
        raise ValueError(f"unknown report format {fmt!r}; expected one of {sorted(FORMATS)}")
