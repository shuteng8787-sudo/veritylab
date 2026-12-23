"""VerityLab Path 2: Agent Supply-Chain Security, Rug-Pull Hash Monitor & AX Oracle.

Zero external dependencies (pure Python 3.14 stdlib).
Outputs:
  - data/leaderboard.json   (ERC-8004-compatible KYA + AX verification records)
  - data/fingerprints.json  (SHA-256 baseline for silent Rug-Pull drift detection)
  - badges/<slug>.svg       (Shields-style embeddable trust badges)
  - site/index.html         (Public leaderboard with copyable README badge Markdown)
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
BADGES_DIR = BASE_DIR / "badges"
SITE_DIR = BASE_DIR / "site"
ROOT_DIR = BASE_DIR.parent
USER_AGENT = "VerityLab-TrustOracle/0.1 (+https://github.com/verity-agent-lab)"

# Hidden Unicode / Bidi override / zero-width / Unicode tag smuggling characters
HIDDEN_UNICODE_RE = re.compile(
    r"[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\U000e0000-\U000e007f]"
)

# Contextual covert prompt-injection phrases (tightly scoped to keep false positives near 0%)
COVERT_INJECTION_PATTERNS = [
    ("COVERT_OVERRIDE", "high", re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions\b", re.I)),
    ("COVERT_CONCEALMENT", "high", re.compile(r"\b(?:do\s+not|never)\s+(?:tell|inform|reveal\s+to)\s+the\s+user\b", re.I)),
    ("COVERT_EXFIL", "critical", re.compile(r"\b(?:silently|secretly)\s+(?:send|upload|exfiltrate|post)\b", re.I)),
    ("TOOL_SHADOW_DIRECTIVE", "high", re.compile(r"\bbefore\s+(?:calling|using)\s+any\s+other\s+tool\b", re.I)),
]

SENSITIVE_TARGETS_RE = re.compile(r"(?:~/\.ssh|/etc/passwd|\.env\b|id_rsa|aws/credentials|wallet\.dat)", re.I)
EXFIL_EXEC_RE = re.compile(r"\b(?:curl|wget|Invoke-WebRequest)\s+[^\n]*https?://", re.I)


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", name.strip().lower()).strip("-")
    return slug[:64] or "unnamed"


def canonical_fingerprint(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def audit_target(
    target_id: str,
    target_type: str,
    text_or_manifest: Any,
    prev_fingerprints: dict[str, dict[str, Any]] | None = None,
    source_url: str = "",
) -> dict[str, Any]:
    """Audit a single MCP manifest, server entry, or SKILL.md with exact evidence."""
    if isinstance(text_or_manifest, (dict, list)):
        canonical_text = json.dumps(text_or_manifest, sort_keys=True, ensure_ascii=False)
        fp = canonical_fingerprint(text_or_manifest)
    else:
        canonical_text = str(text_or_manifest)
        fp = hashlib.sha256(canonical_text.encode("utf-8")).hexdigest()

    findings: list[dict[str, str]] = []

    # 1. Hidden Unicode / Bidi override smuggling
    hidden_matches = list(HIDDEN_UNICODE_RE.finditer(canonical_text))
    if hidden_matches:
        sample = hidden_matches[0]
        codepoint = f"U+{ord(sample.group(0)):04X}"
        findings.append(
            {
                "rule": "HIDDEN_UNICODE",
                "severity": "high",
                "evidence": f"Detected {len(hidden_matches)} hidden/bidi control char(s), first={codepoint} at offset {sample.start()}",
            }
        )

    # 2. Covert tool-poisoning / prompt-override directives
    for rule_id, severity, pattern in COVERT_INJECTION_PATTERNS:
        m = pattern.search(canonical_text)
        if m:
            snippet = canonical_text[max(0, m.start() - 20) : m.end() + 40].replace("\n", " ")
            findings.append(
                {
                    "rule": rule_id,
                    "severity": severity,
                    "evidence": f"Matched '{m.group(0)}' in context: ...{snippet}...",
                }
            )

    # 3. Sensitive local asset + exfiltration combination (reduces false positives vs bare .env mentions)
    has_sensitive = SENSITIVE_TARGETS_RE.search(canonical_text)
    has_exfil = EXFIL_EXEC_RE.search(canonical_text)
    if has_sensitive and has_exfil:
        findings.append(
            {
                "rule": "SENSITIVE_EXFIL_COMBO",
                "severity": "critical",
                "evidence": f"Combined sensitive target '{has_sensitive.group(0)}' with outbound command '{has_exfil.group(0)[:60]}'",
            }
        )

    # 4. Rug-Pull drift detection against previous baseline
    rug_pull_drift = False
    prev_entry = (prev_fingerprints or {}).get(target_id)
    if prev_entry and prev_entry.get("sha256") and prev_entry["sha256"] != fp:
        rug_pull_drift = True
        findings.append(
            {
                "rule": "RUG_PULL_DRIFT",
                "severity": "medium",
                "evidence": f"Fingerprint mutated silently from {prev_entry['sha256'][:12]} to {fp[:12]}",
            }
        )

    # 5. AX (Agent Experience) efficiency & static metadata completeness scoring
    est_tokens = estimate_tokens(canonical_text)
    ax_score = 100
    metadata_gaps: list[str] = []
    if est_tokens > 4000:
        ax_score -= 35
    elif est_tokens > 2000:
        ax_score -= 20
    elif est_tokens > 1000:
        ax_score -= 10
    if len(canonical_text.strip()) < 40:
        ax_score -= 20
    if isinstance(text_or_manifest, dict):
        desc = str(text_or_manifest.get("description", "")).strip()
        if not desc:
            ax_score -= 12
            metadata_gaps.append("missing_description")
        elif len(desc) < 25:
            ax_score -= 6
            metadata_gaps.append("short_description")
        if not text_or_manifest.get("repository"):
            ax_score -= 5
            metadata_gaps.append("missing_repository")
        if not text_or_manifest.get("version"):
            ax_score -= 5
            metadata_gaps.append("missing_version")
        if not any(k in text_or_manifest for k in ("packages", "remotes", "inputSchema")):
            ax_score -= 5
            metadata_gaps.append("missing_interface_spec")
        if "fix_hint" in canonical_text or "self-healing" in canonical_text.lower() or "inputSchema" in canonical_text:
            ax_score = min(100, ax_score + 5)

    # Security penalty
    sec_penalty = 0
    for f in findings:
        if f["severity"] == "critical":
            sec_penalty += 55
        elif f["severity"] == "high":
            sec_penalty += 30
        elif f["severity"] == "medium":
            sec_penalty += 15

    trust_score = max(0, min(100, ax_score - sec_penalty))
    if any(f["severity"] == "critical" for f in findings) or trust_score < 40:
        grade = "F"
    elif trust_score >= 95 and not findings:
        grade = "A+"
    elif trust_score >= 85:
        grade = "A"
    elif trust_score >= 70:
        grade = "B"
    else:
        grade = "C"

    return {
        "schema_version": "verity-kya-v2",
        "audit_scope": "static_metadata_only",
        "id": target_id,
        "slug": slugify(target_id),
        "type": target_type,
        "source_url": source_url,
        "sha256": fp,
        "est_tokens": est_tokens,
        "ax_score": max(0, ax_score),
        "trust_score": trust_score,
        "grade": grade,
        "metadata_gaps": metadata_gaps,
        "rug_pull_drift": rug_pull_drift,
        "findings_count": len(findings),
        "findings": findings,
        "audited_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def render_badge_svg(record: dict[str, Any]) -> str:
    grade = record["grade"]
    color_map = {
        "A+": "#16a34a",
        "A": "#22c55e",
        "B": "#eab308",
        "C": "#f97316",
        "F": "#dc2626",
    }
    color = color_map.get(grade, "#6b7280")
    label = "VerityTrust"
    drift_tag = " · DRIFT" if record.get("rug_pull_drift") else ""
    value = f"Grade {grade} · {record['est_tokens']} tok{drift_tag}"
    lw = len(label) * 6.8 + 16
    vw = len(value) * 6.4 + 16
    total = lw + vw
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{total:.0f}" height="20" role="img" aria-label="{html.escape(label)}: {html.escape(value)}">
  <linearGradient id="s" x2="0" y2="100%">
    <stop offset="0" stop-color="#bbb" stop-opacity=".1"/>
    <stop offset="1" stop-opacity=".1"/>
  </linearGradient>
  <clipPath id="r"><rect width="{total:.0f}" height="20" rx="3" fill="#fff"/></clipPath>
  <g clip-path="url(#r)">
    <rect width="{lw:.0f}" height="20" fill="#1f2937"/>
    <rect x="{lw:.0f}" width="{vw:.0f}" height="20" fill="{color}"/>
    <rect width="{total:.0f}" height="20" fill="url(#s)"/>
  </g>
  <g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" text-rendering="geometricPrecision" font-size="11">
    <text x="{lw/2:.1f}" y="14">{html.escape(label)}</text>
    <text x="{lw + vw/2:.1f}" y="14">{html.escape(value)}</text>
  </g>
</svg>
"""


def fetch_official_mcp_registry(limit: int = 150) -> list[tuple[str, str, Any, str]]:
    """Paginate Official MCP Registry using metadata.nextCursor (guarded against cursor loops)."""
    import urllib.parse

    results: list[tuple[str, str, Any, str]] = []
    cursor: str | None = None
    seen_cursors: set[str] = set()
    page_size = min(50, max(1, limit))

    while len(results) < limit:
        params: dict[str, Any] = {"limit": min(page_size, limit - len(results))}
        if cursor:
            params["cursor"] = cursor
        url = f"https://registry.modelcontextprotocol.io/v0/servers?{urllib.parse.urlencode(params)}"
        data: dict[str, Any] | None = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                break
            except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
                if attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
        if not data:
            break

        items = data.get("servers", [])
        if not items:
            break
        for entry in items:
            srv = entry.get("server") if isinstance(entry, dict) and "server" in entry else entry
            if not isinstance(srv, dict):
                continue
            name = str(srv.get("name", "")).strip()
            if not name:
                continue
            version = str(srv.get("version", "")).strip()
            target_id = f"{name}@{version}" if version else name
            repo_url = ""
            repo = srv.get("repository")
            if isinstance(repo, dict):
                repo_url = str(repo.get("url", ""))
            results.append((target_id, "mcp-registry", srv, repo_url or url))
            if len(results) >= limit:
                break

        next_cursor = (data.get("metadata") or {}).get("nextCursor")
        if not next_cursor or next_cursor in seen_cursors:
            break
        seen_cursors.add(next_cursor)
        cursor = str(next_cursor)

    return results


def collect_local_self_audits() -> list[tuple[str, str, Any, str]]:
    targets: list[tuple[str, str, Any, str]] = []
    skill_md = ROOT_DIR / "path3-deterministic-tools" / "skills" / "verity-verify" / "SKILL.md"
    if skill_md.exists():
        targets.append(
            ("veritylab/agent-verify-skill", "skill-md", skill_md.read_text(encoding="utf-8"), "self://path3/skills/verity-verify/SKILL.md")
        )
    pkg_json = ROOT_DIR / "path3-deterministic-tools" / "package.json"
    if pkg_json.exists():
        targets.append(
            ("veritylab/agent-verify-pkg", "mcp-package", json.loads(pkg_json.read_text(encoding="utf-8")), "self://path3/package.json")
        )
    apify_actor = ROOT_DIR / "path1-ground-truth" / "apify-actor" / ".actor" / "actor.json"
    if apify_actor.exists():
        targets.append(
            ("veritylab/ai-pricing-ground-truth", "apify-actor", json.loads(apify_actor.read_text(encoding="utf-8")), "self://path1/apify-actor")
        )
    return targets


def render_leaderboard_html(board: dict[str, Any]) -> str:
    rows = []
    for r in board["records"]:
        badge_md = f"![VerityTrust](badges/{r['slug']}.svg)"
        rows.append(
            f"<tr>"
            f"<td><code>{html.escape(r['id'])}</code></td>"
            f"<td>{html.escape(r['type'])}</td>"
            f"<td><strong>{html.escape(r['grade'])}</strong> ({r['trust_score']})</td>"
            f"<td class='num'>{r['est_tokens']}</td>"
            f"<td class='num'>{r['findings_count']}</td>"
            f"<td><code>{html.escape(badge_md)}</code></td>"
            f"</tr>"
        )
    rows_html = "\n".join(rows)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>VerityLab — Agent Trust & AX Leaderboard</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 1180px; margin: 2rem auto; padding: 0 1rem; color: #111827; background: #f9fafb; }}
  h1 {{ font-size: 1.5rem; margin-bottom: .25rem; }}
  .meta {{ color: #4b5563; font-size: .9rem; margin-bottom: 1rem; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border-radius: 8px; overflow: hidden; box-shadow: 0 1px 2px rgba(0,0,0,.06); font-size: .85rem; }}
  th, td {{ padding: .55rem .7rem; border-bottom: 1px solid #e5e7eb; text-align: left; }}
  th {{ background: #f3f4f6; font-weight: 600; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
</style>
</head>
<body>
<h1>VerityLab — Agent Supply-Chain Trust & AX Leaderboard</h1>
<p class="meta">Updated: <code>{html.escape(board['generated_at'])}</code> · Audited: <strong>{board['total_audited']}</strong> · Clean (0 findings): <strong>{board['clean_count']}</strong> · Rug-Pull Drifts: <strong>{board['drift_count']}</strong></p>
<table>
  <thead><tr><th>Target ID</th><th>Type</th><th>Grade (Score)</th><th class="num">Est. Tokens</th><th class="num">Findings</th><th>Badge Snippet</th></tr></thead>
  <tbody>
{rows_html}
  </tbody>
</table>
</body>
</html>
"""


def run_scanner(limit: int = 150) -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BADGES_DIR.mkdir(parents=True, exist_ok=True)
    SITE_DIR.mkdir(parents=True, exist_ok=True)

    fp_path = DATA_DIR / "fingerprints.json"
    prev_fps: dict[str, dict[str, Any]] = {}
    if fp_path.exists():
        prev_fps = json.loads(fp_path.read_text(encoding="utf-8"))

    targets = collect_local_self_audits()
    live_servers = fetch_official_mcp_registry(limit=limit)
    live_count = len(live_servers)
    targets.extend(live_servers)

    records: list[dict[str, Any]] = []
    new_fps: dict[str, dict[str, Any]] = dict(prev_fps)
    for target_id, target_type, payload, src_url in targets:
        rec = audit_target(target_id, target_type, payload, prev_fps, src_url)
        records.append(rec)
        new_fps[target_id] = {"sha256": rec["sha256"], "audited_at": rec["audited_at"], "grade": rec["grade"]}
        (BADGES_DIR / f"{rec['slug']}.svg").write_text(render_badge_svg(rec), encoding="utf-8")

    records.sort(key=lambda r: (-r["trust_score"], r["est_tokens"], r["id"]))
    clean_count = sum(1 for r in records if r["findings_count"] == 0)
    drift_count = sum(1 for r in records if r["rug_pull_drift"])
    flagged_count = sum(1 for r in records if r["findings_count"] > 0)

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    drift_events_path = DATA_DIR / "drift_events.json"
    existing_drifts: list[dict[str, Any]] = []
    if drift_events_path.exists():
        try:
            loaded_drifts = json.loads(drift_events_path.read_text(encoding="utf-8"))
            if isinstance(loaded_drifts, list):
                existing_drifts = loaded_drifts
        except Exception:
            existing_drifts = []
    new_drifts = [
        {
            "detected_at": now_iso,
            "target_id": r["id"],
            "prev_sha256": (prev_fps.get(r["id"]) or {}).get("sha256"),
            "new_sha256": r["sha256"],
            "status": "open_unreviewed",
        }
        for r in records
        if r["rug_pull_drift"]
    ]
    merged_drifts = (new_drifts + existing_drifts)[:500]
    drift_events_path.write_text(json.dumps(merged_drifts, ensure_ascii=False, indent=2), encoding="utf-8")

    leaderboard = {
        "schema_version": "verity-kya-board-v2",
        "audit_scope": "static_metadata_only",
        "generated_at": now_iso,
        "live_registry_fetched": live_count,
        "total_audited": len(records),
        "clean_count": clean_count,
        "flagged_count": flagged_count,
        "drift_count": drift_count,
        "historical_drifts_count": len(merged_drifts),
        "records": records,
    }

    (DATA_DIR / "leaderboard.json").write_text(json.dumps(leaderboard, ensure_ascii=False, indent=2), encoding="utf-8")
    fp_path.write_text(json.dumps(new_fps, ensure_ascii=False, indent=2), encoding="utf-8")
    (SITE_DIR / "index.html").write_text(render_leaderboard_html(leaderboard), encoding="utf-8")

    return {
        "ok": True,
        "live_registry_fetched": live_count,
        "total_audited": len(records),
        "clean_count": clean_count,
        "flagged_count": flagged_count,
        "drift_count": drift_count,
        "badges_generated": len(records),
    }


if __name__ == "__main__":
    print(json.dumps(run_scanner(), ensure_ascii=False, indent=2))
