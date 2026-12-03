"""qa_agent — the QA reviewer keeps its YAML prompt; Python owns ONE number.

WHY THIS MODULE EXISTS (Rule 3 — bound every retry back-edge):

  The QA -> response_agent rework loop is capped by `revision_round`
  (back-edge when < 2, terminal route to queue_manager_human when >= 2).
  A counter the model maintains can be miscounted or dropped, which turns a
  bounded loop into an unbounded one. So the count lives HERE, per session:
  every review that sends the draft back (approved == false) adds 1.

Everything else (approved, issues, tone, PII / policy concerns, the echoed
ticket_id and reply_body) still comes from the YAML prompt unchanged.
"""
from __future__ import annotations

import json
import re
from typing import Any

from leafmesh import LeafMeshLogger

try:
    from ._shared.session_stash import resolve_session_id, stash_get, stash_put
except ImportError:  # pragma: no cover — direct-run / test fallback
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from _shared.session_stash import resolve_session_id, stash_get, stash_put  # type: ignore

logger = LeafMeshLogger(__name__)

_STASH_SUFFIX = ":qa_rework_rounds"   # own key, never clobbers the dispatcher's stash


def _parse_json(text: Any) -> dict[str, Any]:
    if isinstance(text, dict):
        return dict(text)
    if not isinstance(text, str):
        return {}
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except (ValueError, TypeError):
        pass
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        try:
            parsed = json.loads(m.group(0))
            return parsed if isinstance(parsed, dict) else {}
        except (ValueError, TypeError):
            return {}
    return {}


def _as_int(value: Any) -> int:
    try:
        return max(int(value), 0)
    except (TypeError, ValueError):
        return 0


def _upstream_round(input_data: Any) -> int:
    """revision_round as delivered upstream (flat, or under upstream_yields)."""
    if not isinstance(input_data, dict):
        return 0
    if "revision_round" in input_data:
        return _as_int(input_data.get("revision_round"))
    upstream = input_data.get("upstream_yields") or input_data.get("upstream_results") or {}
    if isinstance(upstream, dict):
        if "revision_round" in upstream:
            return _as_int(upstream.get("revision_round"))
        for v in upstream.values():
            if isinstance(v, dict) and "revision_round" in v:
                return _as_int(v.get("revision_round"))
    return 0


def next_revision_round(previous: int, approved: Any) -> int:
    """Deterministic counter: +1 only when the draft goes back for rework."""
    sent_back = approved is False or str(approved).strip().lower() == "false"
    return previous + 1 if sent_back else previous


async def qa_agent(llm_response: Any, input_data: Any, context: Any) -> dict[str, Any]:
    out = _parse_json(llm_response)
    sid = resolve_session_id(input_data if isinstance(input_data, dict) else {},
                             context if isinstance(context, dict) else {})
    key = f"{sid}{_STASH_SUFFIX}" if sid else ""
    # The larger of what this session counted and what arrived upstream, so a
    # dropped echo can never reset the bound.
    previous = max(_as_int(stash_get(key).get("rounds")), _upstream_round(input_data))
    rounds = next_revision_round(previous, out.get("approved"))
    if key:
        stash_put(key, {"rounds": rounds})
    if out.get("revision_round") != rounds:
        logger.info(f"[qa] revision_round set to {rounds} (model said {out.get('revision_round')!r})")
    out["revision_round"] = rounds
    return out
