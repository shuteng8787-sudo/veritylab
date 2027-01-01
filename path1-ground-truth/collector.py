"""VerityLab Path 1: Machine-Native Live AI Model Pricing & Context Ground-Truth Collector.

Zero external dependencies (pure Python 3.14 stdlib).
Outputs:
  - data/models_truth.json  (compact, provenance-hashed JSON)
  - data/diff_latest.json     (latest delta vs previous snapshot)
  - data/CHANGELOG.md         (append-only machine/human readable change history)
  - site/index.html           (static searchable HTML with Schema.org JSON-LD Dataset)
  - site/llms.txt             (concise Markdown summary for coding agents)
"""

from __future__ import annotations

import hashlib
import html
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
SITE_DIR = BASE_DIR / "site"
SOURCES_FILE = BASE_DIR / "sources.json"
BASELINE_FILE = BASE_DIR.parent / "reports" / "path1_daily_baseline.json"
SHANGHAI_TZ = timezone(timedelta(hours=8))
USER_AGENT = "VerityLab-TruthCollector/0.1 (+https://github.com/verity-agent-lab)"


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def fetch_url(url: str, timeout: int = 15, max_retries: int = 2) -> tuple[bytes, str]:
    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                return raw, sha256_bytes(raw)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = exc
            if attempt < max_retries:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url}: {last_err}")


def _to_usd_per_1m(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v < 0:
        return None
    # OpenRouter reports USD per single token as string
    return round(v * 1_000_000, 6)


def normalize_openrouter(payload: dict[str, Any], tracked_providers: set[str]) -> list[dict[str, Any]]:
    models: list[dict[str, Any]] = []
    items = payload.get("data", [])
    if not isinstance(items, list):
        return models
    for item in items:
        model_id = str(item.get("id", "")).strip()
        if not model_id or "/" not in model_id:
            continue
        provider = model_id.split("/", 1)[0].lower()
        if tracked_providers and provider not in tracked_providers:
            continue
        pricing = item.get("pricing") or {}
        in_price = _to_usd_per_1m(pricing.get("prompt"))
        out_price = _to_usd_per_1m(pricing.get("completion"))
        ctx = item.get("context_length")
        if in_price is None or out_price is None or not isinstance(ctx, (int, float)) or ctx <= 0:
            continue
        created_ts = item.get("created")
        updated_at = ""
        if isinstance(created_ts, (int, float)) and created_ts > 0:
            updated_at = datetime.fromtimestamp(created_ts, tz=timezone.utc).strftime("%Y-%m-%d")
        models.append(
            {
                "id": model_id,
                "provider": provider,
                "context_length": int(ctx),
                "input_usd_per_1m": in_price,
                "output_usd_per_1m": out_price,
                "updated_at": updated_at,
            }
        )
    models.sort(key=lambda m: (m["provider"], m["id"]))
    return models


def normalize_litellm(payload: dict[str, Any], tracked_providers: set[str]) -> list[dict[str, Any]]:
    models: list[dict[str, Any]] = []
    for raw_id, meta in payload.items():
        if raw_id == "sample_spec" or not isinstance(meta, dict):
            continue
        provider = str(meta.get("litellm_provider", "")).lower().strip()
        if not provider and "/" in raw_id:
            provider = raw_id.split("/", 1)[0].lower()
        # Normalize a few provider aliases
        if provider == "meta":
            provider = "meta-llama"
        if provider == "vertex_ai":
            provider = "google"
        if tracked_providers and provider not in tracked_providers:
            continue
        in_price = _to_usd_per_1m(meta.get("input_cost_per_token"))
        out_price = _to_usd_per_1m(meta.get("output_cost_per_token"))
        ctx = meta.get("max_input_tokens") or meta.get("max_tokens")
        if in_price is None or out_price is None or not isinstance(ctx, (int, float)) or ctx <= 0:
            continue
        models.append(
            {
                "id": raw_id,
                "provider": provider,
                "context_length": int(ctx),
                "input_usd_per_1m": in_price,
                "output_usd_per_1m": out_price,
                "updated_at": "",
            }
        )
    models.sort(key=lambda m: (m["provider"], m["id"]))
    return models


def validate_snapshot(
    prev: dict[str, Any] | None,
    curr: dict[str, Any],
    min_models: int = 10,
    max_mass_drop_ratio: float = 0.25,
    single_price_drop_threshold: float = 0.5,
) -> tuple[bool, list[str]]:
    errors: list[str] = []
    required_top = {"schema_version", "generated_at", "source_urls", "source_sha256", "model_count", "models"}
    missing = required_top - set(curr.keys())
    if missing:
        errors.append(f"Missing top-level keys: {sorted(missing)}")
        return False, errors

    models = curr.get("models", [])
    if not isinstance(models, list) or len(models) < min_models:
        errors.append(f"Insufficient model count: {len(models) if isinstance(models, list) else 'invalid'} < {min_models}")
        return False, errors

    seen_ids: set[str] = set()
    for m in models:
        mid = m.get("id")
        if not mid or mid in seen_ids:
            errors.append(f"Invalid or duplicate model id: {mid!r}")
            break
        seen_ids.add(mid)
        if m.get("input_usd_per_1m", -1) < 0 or m.get("output_usd_per_1m", -1) < 0:
            errors.append(f"Negative pricing detected for {mid}")
            break
        if m.get("context_length", 0) <= 0:
            errors.append(f"Invalid context_length detected for {mid}")
            break

    # Cross-snapshot mass price drop guard (prevents publishing broken upstream scrapes)
    if prev and isinstance(prev.get("models"), list) and prev["models"]:
        prev_map = {m["id"]: m for m in prev["models"] if "id" in m}
        comparable = 0
        sharp_drops = 0
        for m in models:
            pm = prev_map.get(m["id"])
            if not pm:
                continue
            p_in = pm.get("input_usd_per_1m", 0)
            if p_in > 0:
                comparable += 1
                if m["input_usd_per_1m"] < p_in * (1.0 - single_price_drop_threshold):
                    sharp_drops += 1
        if comparable >= min_models:
            drop_ratio = sharp_drops / comparable
            if drop_ratio > max_mass_drop_ratio:
                errors.append(
                    f"Anomaly guard triggered: {sharp_drops}/{comparable} ({drop_ratio:.1%}) models dropped >{single_price_drop_threshold:.0%} in input price."
                )

    return len(errors) == 0, errors


def shanghai_date_str(now_dt: datetime | None = None) -> str:
    ref = now_dt or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    return ref.astimezone(SHANGHAI_TZ).strftime("%Y-%m-%d")


def compute_diff(prev: dict[str, Any] | None, curr: dict[str, Any]) -> dict[str, Any]:
    prev_map = {m["id"]: m for m in (prev or {}).get("models", [])}
    curr_map = {m["id"]: m for m in curr.get("models", [])}

    added = sorted(set(curr_map) - set(prev_map))
    removed = sorted(set(prev_map) - set(curr_map))
    changed: list[dict[str, Any]] = []

    for mid in sorted(set(curr_map) & set(prev_map)):
        pm, cm = prev_map[mid], curr_map[mid]
        diffs: dict[str, dict[str, Any]] = {}
        for field in ("context_length", "input_usd_per_1m", "output_usd_per_1m"):
            if pm.get(field) != cm.get(field):
                diffs[field] = {"old": pm.get(field), "new": cm.get(field)}
        if diffs:
            changed.append({"id": mid, "changes": diffs})

    return {
        "generated_at": curr["generated_at"],
        "date_cst": curr.get("date_cst") or shanghai_date_str(),
        "previous_at": (prev or {}).get("generated_at"),
        "added_count": len(added),
        "removed_count": len(removed),
        "changed_count": len(changed),
        "added": added[:50],
        "removed": removed[:50],
        "changed": changed[:50],
    }


def render_static_html(snapshot: dict[str, Any]) -> str:
    models = snapshot["models"]
    top_preview = models[:250]
    rows_html = "\n".join(
        f"<tr><td><code>{html.escape(m['id'])}</code></td>"
        f"<td>{html.escape(m['provider'])}</td>"
        f"<td class='num'>{m['context_length']:,}</td>"
        f"<td class='num'>${m['input_usd_per_1m']:.4g}</td>"
        f"<td class='num'>${m['output_usd_per_1m']:.4g}</td></tr>"
        for m in top_preview
    )
    json_ld = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "Dataset",
            "name": "VerityLab Live AI Model Pricing & Context Ground-Truth Registry",
            "description": "Machine-native, SHA-256 provenance-hashed pricing and context limits for major AI models.",
            "dateModified": snapshot["generated_at"],
            "variableMeasured": ["input_usd_per_1m", "output_usd_per_1m", "context_length"],
        },
        ensure_ascii=False,
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>VerityLab — Live AI Model Pricing & Context Registry</title>
<script type="application/ld+json">{json_ld}</script>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 1120px; margin: 2rem auto; padding: 0 1rem; color: #111827; background: #f9fafb; }}
  h1 {{ font-size: 1.5rem; margin-bottom: .25rem; }}
  .meta {{ color: #4b5563; font-size: .9rem; margin-bottom: 1rem; }}
  input {{ width: 100%; max-width: 380px; padding: .5rem .75rem; border: 1px solid #d1d5db; border-radius: 6px; margin-bottom: 1rem; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border-radius: 8px; overflow: hidden; box-shadow: 0 1px 2px rgba(0,0,0,.06); font-size: .88rem; }}
  th, td {{ padding: .55rem .75rem; border-bottom: 1px solid #e5e7eb; text-align: left; }}
  th {{ background: #f3f4f6; font-weight: 600; }}
  .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
</style>
</head>
<body>
<h1>VerityLab — Live AI Model Pricing & Context Ground-Truth</h1>
<p class="meta">Updated: <code>{html.escape(snapshot['generated_at'])}</code> · Models tracked: <strong>{snapshot['model_count']}</strong> · Provenance SHA-256: <code>{html.escape(snapshot['source_sha256'][:16])}…</code></p>
<p class="meta">Machine-readable JSON: <code>data/models_truth.json</code> · Coding-agent index: <code>llms.txt</code></p>
<input id="q" type="search" placeholder="Filter by model id or provider..." oninput="filterRows()" />
<table id="tbl">
  <thead><tr><th>Model ID</th><th>Provider</th><th class="num">Context</th><th class="num">Input $/1M</th><th class="num">Output $/1M</th></tr></thead>
  <tbody>
{rows_html}
  </tbody>
</table>
<script>
function filterRows() {{
  const v = document.getElementById('q').value.toLowerCase();
  for (const tr of document.querySelectorAll('#tbl tbody tr')) {{
    tr.style.display = tr.textContent.toLowerCase().includes(v) ? '' : 'none';
  }}
}}
</script>
</body>
</html>
"""


def render_llms_txt(snapshot: dict[str, Any]) -> str:
    lines = [
        "# VerityLab Live AI Model Pricing & Context Ground-Truth",
        "",
        f"> Generated: {snapshot['generated_at']}",
        f"> Models tracked: {snapshot['model_count']}",
        f"> Provenance SHA-256: {snapshot['source_sha256']}",
        "",
        "Sample (id | provider | ctx | in_$/1M | out_$/1M):",
    ]
    for m in snapshot["models"][:60]:
        lines.append(
            f"- {m['id']} | {m['provider']} | {m['context_length']} | {m['input_usd_per_1m']} | {m['output_usd_per_1m']}"
        )
    return "\n".join(lines) + "\n"


def append_changelog(diff: dict[str, Any]) -> None:
    changelog_path = DATA_DIR / "CHANGELOG.md"
    if not changelog_path.exists():
        changelog_path.write_text("# VerityLab Ground-Truth Changelog\n\n", encoding="utf-8")
    entry = [
        f"## {diff['generated_at']}",
        f"- Added: {diff['added_count']} | Removed: {diff['removed_count']} | Changed: {diff['changed_count']}",
    ]
    if diff["added"]:
        entry.append(f"- Sample added: `{', '.join(diff['added'][:5])}`")
    if diff["changed"]:
        changed_ids = [c["id"] for c in diff["changed"][:5]]
        entry.append(f"- Sample changed: `{', '.join(changed_ids)}`")
    entry.append("")
    with changelog_path.open("a", encoding="utf-8") as f:
        f.write("\n".join(entry) + "\n")


def resolve_diff_baseline(
    prev_snapshot: dict[str, Any] | None,
    today_cst: str | None = None,
    baseline_file: Path = BASELINE_FILE,
) -> dict[str, Any] | None:
    """Keep the first pre-run snapshot of each Asia/Shanghai day so same-day reruns never erase diffs."""
    date_key = today_cst or datetime.now(SHANGHAI_TZ).strftime("%Y-%m-%d")
    if baseline_file.exists():
        try:
            saved = json.loads(baseline_file.read_text(encoding="utf-8"))
            if isinstance(saved, dict) and saved.get("baseline_date") == date_key:
                snap = saved.get("snapshot")
                if isinstance(snap, dict):
                    return snap
        except Exception:
            pass
    if prev_snapshot is not None:
        baseline_file.parent.mkdir(parents=True, exist_ok=True)
        baseline_file.write_text(
            json.dumps({"baseline_date": date_key, "snapshot": prev_snapshot}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return prev_snapshot


def run_collector() -> dict[str, Any]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SITE_DIR.mkdir(parents=True, exist_ok=True)

    config = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    tracked = {p.lower() for p in config.get("tracked_providers", [])}
    guard = config.get("anomaly_guard", {})

    used_urls: list[str] = []
    source_hashes: list[str] = []
    models: list[dict[str, Any]] = []
    fetch_errors: list[str] = []
    primary_source = ""

    for src in config.get("sources", []):
        if not src.get("enabled", True):
            continue
        url = src["url"]
        stype = src.get("type")
        try:
            raw, digest = fetch_url(url)
            payload = json.loads(raw.decode("utf-8"))
            parsed = (
                normalize_openrouter(payload, tracked)
                if stype == "openrouter_catalog"
                else normalize_litellm(payload, tracked)
            )
            if parsed:
                used_urls.append(url)
                source_hashes.append(digest)
                if not models:
                    models = parsed
                    primary_source = src["name"]
                elif len(parsed) > len(models) and stype == "openrouter_catalog":
                    models = parsed
                    primary_source = src["name"]
        except Exception as exc:
            fetch_errors.append(f"{src['name']}: {exc}")

    if not models:
        raise RuntimeError(f"All ground-truth sources failed: {fetch_errors}")

    combined_hash = sha256_bytes("|".join(source_hashes).encode("utf-8"))
    now_utc = datetime.now(timezone.utc)
    now_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    date_cst = shanghai_date_str(now_utc)
    snapshot: dict[str, Any] = {
        "schema_version": "verity-truth-v1",
        "generated_at": now_iso,
        "date_cst": date_cst,
        "primary_source": primary_source,
        "source_urls": used_urls,
        "source_sha256": combined_hash,
        "model_count": len(models),
        "models": models,
    }

    truth_path = DATA_DIR / "models_truth.json"
    prev_snapshot: dict[str, Any] | None = None
    if truth_path.exists():
        prev_snapshot = json.loads(truth_path.read_text(encoding="utf-8"))

    ok, errors = validate_snapshot(
        prev_snapshot,
        snapshot,
        min_models=int(guard.get("min_models", 10)),
        max_mass_drop_ratio=float(guard.get("max_mass_drop_ratio", 0.25)),
        single_price_drop_threshold=float(guard.get("single_price_drop_threshold", 0.5)),
    )
    if not ok:
        raise ValueError(f"Snapshot rejected by anomaly guard: {errors}")

    diff_baseline = resolve_diff_baseline(prev_snapshot)
    diff = compute_diff(diff_baseline, snapshot)

    truth_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    (DATA_DIR / "diff_latest.json").write_text(json.dumps(diff, ensure_ascii=False, indent=2), encoding="utf-8")
    append_changelog(diff)
    (SITE_DIR / "index.html").write_text(render_static_html(snapshot), encoding="utf-8")
    (SITE_DIR / "llms.txt").write_text(render_llms_txt(snapshot), encoding="utf-8")

    return {
        "ok": True,
        "primary_source": primary_source,
        "model_count": snapshot["model_count"],
        "sources_ok": len(used_urls),
        "fetch_errors": fetch_errors,
        "added": diff["added_count"],
        "removed": diff["removed_count"],
        "changed": diff["changed_count"],
        "sha256": combined_hash[:16],
    }


if __name__ == "__main__":
    result = run_collector()
    print(json.dumps(result, ensure_ascii=False, indent=2))
