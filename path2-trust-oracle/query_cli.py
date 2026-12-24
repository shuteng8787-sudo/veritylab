"""VerityLab Path 2 (Layer 2) Offline Static Trust Lookup CLI.

Reads strictly pre-generated offline telemetry (`data/leaderboard.json`, `data/drift_events.json`).
ZERO outbound network requests (SSRF-proof) and strictly physically isolated from Layer-1 sandboxes.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DATA_DIR = Path(__file__).resolve().parent / "data"
DISCLAIMER = "Objective static metadata/hash telemetry by VerityLab Path 2. Not security certification or legal advice."


def _load(name: str) -> Any:
    p = DATA_DIR / name
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8", errors="replace"))


def query_leaderboard(query: str = "", limit: int = 20) -> dict[str, Any]:
    lb = _load("leaderboard.json")
    entries = lb.get("records") or lb.get("entries") or lb.get("servers") or lb.get("items") or []
    q = query.strip().lower()
    hits = [
        e for e in entries
        if isinstance(e, dict) and (not q or q in json.dumps(e, ensure_ascii=False).lower())
    ]
    return {
        "generated_at": lb.get("generated_at") if isinstance(lb, dict) else None,
        "count": len(hits),
        "matches": hits[: max(1, min(int(limit), 50))],
        "disclaimer": DISCLAIMER,
    }


def query_drift(limit: int = 20) -> dict[str, Any]:
    dr = _load("drift_events.json")
    events = dr if isinstance(dr, list) else (dr.get("events") if isinstance(dr, dict) else [])
    return {"count": len(events), "events": events[: max(1, min(int(limit), 50))], "disclaimer": DISCLAIMER}


def main() -> int:
    parser = argparse.ArgumentParser(description="VerityLab Path 2 offline static trust lookup CLI")
    parser.add_argument("--query", default="", help="Substring search across audited MCP/Skill entries")
    parser.add_argument("--drift", action="store_true", help="List historical SHA-256 fingerprint drift events")
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    out = query_drift(args.limit) if args.drift else query_leaderboard(args.query, args.limit)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
