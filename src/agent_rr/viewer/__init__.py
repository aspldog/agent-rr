"""Self-contained HTML viewer generation.

Renders a single .html file with zero external dependencies: timeline
waterfall, per-event detail, and findings highlighted inline. Data is
embedded as a JSON blob; all logic is vanilla JS so the file can be
emailed or shared as-is.
"""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from ..models import Session
from ..report import session_to_viewer_json
from ..rules import Finding


def render_viewer(session: Session, findings: list[Finding], out_path: str | Path) -> Path:
    template = resources.files("agent_rr.viewer").joinpath("template.html").read_text(encoding="utf-8")
    payload = json.dumps(session_to_viewer_json(session, findings), ensure_ascii=False)
    html = template.replace("__AGENT_RR_DATA__", payload)
    out = Path(out_path)
    out.write_text(html, encoding="utf-8")
    return out
