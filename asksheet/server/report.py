"""Build a downloadable report of a session's questions, answers and charts."""

from __future__ import annotations

import base64
import html
import mimetypes
import os
import time
from typing import List

from asksheet.branding import AUTHOR, PROJECT
from asksheet.server.store import ApiSession

IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}


def _when(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(ts))


def markdown_report(session: ApiSession) -> str:
    lines: List[str] = [f"# {PROJECT['name']} report", ""]
    lines.append(f"Created: {_when(session.created_at)}")
    if session.files:
        lines.append(f"Files: {', '.join(session.files)}")
    lines.append("")
    if not session.history:
        lines.append("_No questions yet._")
    for i, e in enumerate(session.history, start=1):
        lines += [f"## {i}. {e.question}", "", e.answer or "_No answer._", ""]
        for name in e.artifacts:
            if os.path.splitext(name)[1].lower() in IMAGE_TYPES:
                lines.append(f"![{name}](artifacts/{name})")
            else:
                lines.append(f"- Result file: `{name}`")
        if e.code:
            lines += ["", "<details><summary>Code used</summary>", ""]
            for block in e.code:
                lines += ["```python", block.rstrip(), "```", ""]
            lines.append("</details>")
        lines.append("")
    lines += ["---", f"Made with {PROJECT['name']} by {AUTHOR['name']} ({AUTHOR['email']}). {PROJECT['repository']}"]
    return "\n".join(lines) + "\n"


def html_report(session: ApiSession) -> str:
    """A single HTML file; charts are embedded so the file works offline."""
    parts: List[str] = [
        "<!DOCTYPE html><html><head><meta charset='utf-8'>",
        f"<title>{html.escape(PROJECT['name'])} report</title>",
        "<style>body{font-family:system-ui,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;"
        "line-height:1.55;color:#1f2328}h2{margin-top:2rem;border-bottom:1px solid #ddd;padding-bottom:.3rem}"
        "img{max-width:100%;border:1px solid #eee;border-radius:6px;margin:.5rem 0}"
        "pre{background:#f6f8fa;padding:.8rem;overflow:auto;border-radius:6px}"
        ".answer{white-space:pre-wrap}footer{margin-top:3rem;color:#666;font-size:.9rem}</style></head><body>",
        f"<h1>{html.escape(PROJECT['name'])} report</h1>",
        f"<p>Created: {_when(session.created_at)}"
        + (f"<br>Files: {html.escape(', '.join(session.files))}" if session.files else "")
        + "</p>",
    ]
    if not session.history:
        parts.append("<p><em>No questions yet.</em></p>")
    for i, e in enumerate(session.history, start=1):
        parts.append(f"<h2>{i}. {html.escape(e.question)}</h2>")
        parts.append(f"<div class='answer'>{html.escape(e.answer or 'No answer.')}</div>")
        for name in e.artifacts:
            path = os.path.join(session.artifact_dir, name)
            ext = os.path.splitext(name)[1].lower()
            if ext in IMAGE_TYPES and os.path.isfile(path):
                mime = mimetypes.guess_type(name)[0] or "image/png"
                with open(path, "rb") as f:
                    data = base64.b64encode(f.read()).decode()
                parts.append(f"<img alt='{html.escape(name)}' src='data:{mime};base64,{data}'>")
            else:
                parts.append(f"<p>Result file: <code>{html.escape(name)}</code></p>")
        if e.code:
            parts.append("<details><summary>Code used</summary>")
            parts += [f"<pre><code>{html.escape(block)}</code></pre>" for block in e.code]
            parts.append("</details>")
    parts.append(
        f"<footer>Made with <a href='{PROJECT['repository']}'>{html.escape(PROJECT['name'])}</a> by "
        f"{html.escape(AUTHOR['name'])} (<a href='mailto:{AUTHOR['email']}'>{AUTHOR['email']}</a>).</footer>",
    )
    parts.append("</body></html>")
    return "".join(parts)
