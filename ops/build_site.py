"""VerityLab unified static site builder for GitHub Pages / Cloudflare Pages."""

from __future__ import annotations

import html
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT_DIR / "dist-site"


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _copy_if_exists(src: Path, dst: Path) -> bool:
    if not src.exists():
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return True


def _render_root_index(truth: dict[str, Any], board: dict[str, Any], built_at: str) -> str:
    models_count = truth.get("model_count", 0)
    truth_hash = str(truth.get("source_sha256", ""))[:16]
    audited = board.get("total_audited", 0)
    clean = board.get("clean_count", 0)
    drifts = board.get("drift_count", 0)
    json_ld = json.dumps(
        [
            {
                "@context": "https://schema.org",
                "@type": "Organization",
                "name": "VerityLab",
                "description": "Neutral open-source infrastructure for AI agent ground-truth data, trust & AX verification, and deterministic self-healing tools.",
            },
            {
                "@context": "https://schema.org",
                "@type": "Dataset",
                "name": "VerityLab Live AI Model Pricing & Context Ground-Truth",
                "dateModified": truth.get("generated_at", built_at),
                "url": "./truth/data/models_truth.json",
            },
        ],
        ensure_ascii=False,
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>VerityLab — Deterministic Infrastructure &amp; Trust Oracle for AI Agents</title>
<meta name="description" content="Neutral open-source AI agent infrastructure: live model pricing ground-truth, MCP/SKILL trust &amp; AX security oracle, and zero-dependency deterministic verifier." />
<meta property="og:title" content="VerityLab — AI Agent Ground-Truth &amp; Trust Oracle" />
<meta property="og:description" content="Live AI model pricing registry, MCP/SKILL rug-pull drift detection, and deterministic agent tools." />
<meta property="og:type" content="website" />
<meta property="og:url" content="https://shuteng8787-sudo.github.io/veritylab/" />
<script type="application/ld+json">{json_ld}</script>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 1060px; margin: 2.5rem auto; padding: 0 1.25rem; color: #111827; background: #f9fafb; line-height: 1.55; }}
  h1 {{ font-size: 1.9rem; margin-bottom: .35rem; }}
  .sub {{ color: #4b5563; margin-top: 0; margin-bottom: 2rem; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 1rem; }}
  .card {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 10px; padding: 1.25rem; box-shadow: 0 1px 2px rgba(0,0,0,.04); }}
  .card h2 {{ font-size: 1.15rem; margin-top: 0; }}
  .stat {{ font-size: 1.5rem; font-weight: 700; color: #0f766e; margin: .4rem 0; }}
  .meta {{ font-size: .85rem; color: #6b7280; }}
  a.btn {{ display: inline-block; margin-top: .75rem; padding: .45rem .8rem; background: #111827; color: #fff; text-decoration: none; border-radius: 6px; font-size: .88rem; }}
  a.btn.sec {{ background: #f3f4f6; color: #111827; margin-left: .4rem; }}
  footer {{ margin-top: 2.5rem; font-size: .85rem; color: #6b7280; border-top: 1px solid #e5e7eb; padding-top: 1rem; }}
</style>
</head>
<body>
<h1>VerityLab</h1>
<p class="sub">Neutral, open-source, provenance-hashed infrastructure for AI Agents: live ground-truth data, low-false-positive trust &amp; AX auditing, and zero-dependency self-healing tools.</p>

<div class="grid">
  <section class="card">
    <h2>1. Live Ground-Truth Registry</h2>
    <div class="stat">{models_count} Models</div>
    <p>Machine-native pricing ($/1M tokens), context limits, and SHA-256 provenance snapshots across major AI providers.</p>
    <p class="meta">SHA-256: <code>{html.escape(truth_hash or 'n/a')}</code></p>
    <a class="btn" href="./truth/">Browse Registry</a>
    <a class="btn sec" href="./truth/data/models_truth.json">JSON</a>
  </section>

  <section class="card">
    <h2>2. Trust &amp; AX Oracle</h2>
    <div class="stat">{audited} Audited</div>
    <p>Low-false-positive MCP &amp; <code>SKILL.md</code> security scanning, silent Rug-Pull hash drift detection, and embeddable SVG trust badges.</p>
    <p class="meta">Clean: <strong>{clean}</strong> · Rug-Pull Drifts: <strong>{drifts}</strong></p>
    <a class="btn" href="./trust/">View Leaderboard</a>
    <a class="btn sec" href="./trust/leaderboard.json">JSON</a>
  </section>

  <section class="card">
    <h2>3. verity-agent-verify</h2>
    <div class="stat">0 Dependencies</div>
    <p>Deterministic CLI, stdio MCP Server, and <code>SKILL.md</code> verifier outputting compact JSON with machine-actionable <code>fix_hint</code> guidance.</p>
    <p class="meta">Targets: MCP Manifest · SKILL.md · OpenAPI 3.x</p>
    <a class="btn" href="./verify/">Read Docs</a>
    <a class="btn sec" href="./verify/SKILL.md">SKILL.md</a>
  </section>
</div>

<footer>
  Edge API: <a href="https://veritylab-api.veritylab.workers.dev/v1/health"><code>veritylab-api.veritylab.workers.dev</code></a> · Built at <code>{html.escape(built_at)}</code> · Zero telemetry · MIT License
</footer>
</body>
</html>
"""


def _render_verify_index(built_at: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>verity-agent-verify — Deterministic Verifier &amp; MCP Server</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 860px; margin: 2.5rem auto; padding: 0 1.25rem; color: #111827; background: #f9fafb; line-height: 1.6; }}
  pre {{ background: #111827; color: #f9fafb; padding: 1rem; border-radius: 8px; overflow-x: auto; font-size: .88rem; }}
  a {{ color: #0f766e; }}
</style>
</head>
<body>
<p><a href="../">&larr; Back to VerityLab</a></p>
<h1>verity-agent-verify</h1>
<p>Zero-dependency deterministic verifier for MCP tool manifests, <code>SKILL.md</code> packages, and OpenAPI 3.x JSON specifications. Designed specifically for AI agents with compact token output and self-healing <code>fix_hint</code> suggestions.</p>
<h2>Quick Usage</h2>
<pre><code># CLI
node bin/cli.js --type mcp-manifest manifest.json
node bin/cli.js --type skill-md skills/verity-verify/SKILL.md
node bin/cli.js --type openapi openapi.json

# stdio MCP Server
node src/mcp-server.js</code></pre>
<h2>Machine-Readable Assets</h2>
<ul>
  <li><a href="./SKILL.md">SKILL.md</a></li>
  <li><a href="./server.json">server.json (Official MCP Registry metadata)</a></li>
</ul>
<p>Updated: <code>{html.escape(built_at)}</code> · MIT License</p>
</body>
</html>
"""


def build_all() -> dict[str, Any]:
    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    (DIST_DIR / ".nojekyll").write_text("", encoding="utf-8")

    built_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    truth_json = ROOT_DIR / "path1-ground-truth" / "data" / "models_truth.json"
    board_json = ROOT_DIR / "path2-trust-oracle" / "data" / "leaderboard.json"
    truth = _read_json(truth_json)
    board = _read_json(board_json)

    # Root landing page
    (DIST_DIR / "index.html").write_text(_render_root_index(truth, board, built_at), encoding="utf-8")

    # Path 1: /truth/
    p1_root = ROOT_DIR / "path1-ground-truth"
    truth_dist = DIST_DIR / "truth"
    _copy_if_exists(p1_root / "site" / "index.html", truth_dist / "index.html")
    _copy_if_exists(p1_root / "site" / "llms.txt", truth_dist / "llms.txt")
    _copy_if_exists(p1_root / "data" / "models_truth.json", truth_dist / "data" / "models_truth.json")
    _copy_if_exists(p1_root / "data" / "models_truth.json", truth_dist / "models_truth.json")
    _copy_if_exists(p1_root / "data" / "diff_latest.json", truth_dist / "data" / "diff_latest.json")
    _copy_if_exists(p1_root / "data" / "CHANGELOG.md", truth_dist / "data" / "CHANGELOG.md")

    # Path 2: /trust/
    p2_root = ROOT_DIR / "path2-trust-oracle"
    trust_dist = DIST_DIR / "trust"
    _copy_if_exists(p2_root / "site" / "index.html", trust_dist / "index.html")
    _copy_if_exists(p2_root / "data" / "leaderboard.json", trust_dist / "leaderboard.json")
    badges_src = p2_root / "badges"
    badges_count = 0
    if badges_src.exists():
        for svg in badges_src.glob("*.svg"):
            _copy_if_exists(svg, trust_dist / "badges" / svg.name)
            badges_count += 1

    # Path 3: /verify/
    p3_root = ROOT_DIR / "path3-deterministic-tools"
    verify_dist = DIST_DIR / "verify"
    verify_dist.mkdir(parents=True, exist_ok=True)
    (verify_dist / "index.html").write_text(_render_verify_index(built_at), encoding="utf-8")
    _copy_if_exists(p3_root / "skills" / "verity-verify" / "SKILL.md", verify_dist / "SKILL.md")
    _copy_if_exists(p3_root / "server.json", verify_dist / "server.json")

    # SEO & GEO (AI-search discoverability) bundle
    base_url = "https://shuteng8787-sudo.github.io/veritylab"
    today = built_at[:10]
    (DIST_DIR / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n\n"
        "User-agent: OAI-SearchBot\nAllow: /\n\n"
        "User-agent: PerplexityBot\nAllow: /\n\n"
        "User-agent: ClaudeBot\nAllow: /\n\n"
        "User-agent: GPTBot\nAllow: /\n\n"
        f"Sitemap: {base_url}/sitemap.xml\n",
        encoding="utf-8",
    )
    (DIST_DIR / "llms.txt").write_text(
        "# VerityLab\n\n"
        "> Neutral, open-source, provenance-hashed infrastructure for AI agents.\n\n"
        "## Live Pages & Data\n"
        f"- [Ground-Truth AI Model Pricing]({base_url}/truth/): {truth.get('model_count', 0)} live models (`{base_url}/truth/data/models_truth.json`)\n"
        f"- [Trust & AX Oracle Leaderboard]({base_url}/trust/): {board.get('total_audited', 0)} audited MCP/SKILL targets (`{base_url}/trust/leaderboard.json`)\n"
        f"- [verity-agent-verify]({base_url}/verify/): Zero-dependency deterministic verifier & stdio MCP server\n\n"
        "## Edge API\n"
        "- Base URL: `https://veritylab-api.veritylab.workers.dev`\n"
        "- Routes: `/v1/health`, `/v1/models`, `/v1/trust`, `/v1/trust/<slug>`\n",
        encoding="utf-8",
    )
    urls = ["/", "/truth/", "/trust/", "/verify/"]
    sm_items = "\n".join(f"  <url><loc>{base_url}{u}</loc><lastmod>{today}</lastmod></url>" for u in urls)
    (DIST_DIR / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{sm_items}\n</urlset>\n",
        encoding="utf-8",
    )
    pub_date = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S +0000")
    (DIST_DIR / "feed.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"><channel>'
        "<title>VerityLab Telemetry Feed</title>"
        f"<link>{base_url}/</link>"
        "<description>Daily AI model pricing ground-truth and MCP/SKILL trust oracle updates.</description>"
        f"<lastBuildDate>{pub_date}</lastBuildDate>"
        "<item>"
        f"<title>Snapshot {today}: {truth.get('model_count', 0)} models, {board.get('total_audited', 0)} audited MCP targets</title>"
        f"<link>{base_url}/</link><guid>{base_url}/#{today}</guid><pubDate>{pub_date}</pubDate>"
        f"<description>Clean: {board.get('clean_count', 0)}, Drifts: {board.get('drift_count', 0)}</description>"
        "</item></channel></rss>\n",
        encoding="utf-8",
    )

    return {
        "ok": True,
        "built_at": built_at,
        "dist_dir": str(DIST_DIR),
        "truth_models": truth.get("model_count", 0),
        "trust_audited": board.get("total_audited", 0),
        "trust_badges": badges_count,
    }


if __name__ == "__main__":
    print(json.dumps(build_all(), ensure_ascii=False, indent=2))
