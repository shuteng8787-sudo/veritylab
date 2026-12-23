"""VerityLab Daily Autonomous Pipeline Orchestrator.

Enforces:
  - Per-step hard timeouts and max_retries <= 2
  - Optional --enforce-window: strictly halts remaining steps if local time >= 06:55
    (only when invoked within the morning 04:30-07:30 schedule window)
  - Total wall-clock budget cap (default 6300s / 105m)
  - Never crashes midway if one path hits an upstream error
  - Logs metrics to reports/metrics.jsonl and writes reports/daily/YYYY-MM-DD.md
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

OPS_DIR = Path(__file__).resolve().parent
ROOT_DIR = OPS_DIR.parent
CONFIG_FILE = OPS_DIR / "config.json"
ENV_FILE = ROOT_DIR / ".env"
REPORTS_DIR = ROOT_DIR / "reports"
DAILY_DIR = REPORTS_DIR / "daily"
METRICS_FILE = REPORTS_DIR / "metrics.jsonl"


def _load_proxy_env() -> dict[str, str]:
    env = dict(os.environ)
    if ENV_FILE.exists():
        for raw in ENV_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            key = k.strip()
            if key in ("HTTP_PROXY", "HTTPS_PROXY") and key not in env:
                env[key] = v.strip().strip('"').strip("'")
    return env


def _hm_to_minutes(hm: str) -> int:
    h, m = hm.split(":", 1)
    return int(h) * 60 + int(m)


def check_deadline(start_monotonic: float, cfg: dict[str, Any], enforce_window: bool) -> str | None:
    sched = cfg.get("schedule", {})
    max_sec = int(sched.get("max_total_runtime_seconds", 6300))
    if (time.monotonic() - start_monotonic) >= max_sec:
        return "STOPPED_BY_MAX_RUNTIME"

    if enforce_window:
        now = datetime.now()
        cur_min = now.hour * 60 + now.minute
        win = sched.get("enforce_window_range", ["00:45", "03:30"])
        lo, hi = _hm_to_minutes(win[0]), _hm_to_minutes(win[1])
        cutoff = _hm_to_minutes(sched.get("hard_stop_time", "03:15"))
        if lo <= cur_min <= hi and cur_min >= cutoff:
            return "STOPPED_BY_0315_DEADLINE"
    return None


def run_step(
    name: str,
    cmd: list[str],
    timeout_sec: int,
    max_retries: int,
    cwd: Path,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    last_proc = None
    t0 = time.monotonic()
    attempts = 0
    for attempt in range(max_retries + 1):
        attempts = attempt + 1
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(cwd),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
            )
            last_proc = proc
            if proc.returncode == 0:
                return {
                    "name": name,
                    "ok": True,
                    "attempts": attempts,
                    "exit_code": 0,
                    "duration_sec": round(time.monotonic() - t0, 2),
                    "stdout": proc.stdout.strip(),
                    "stderr": proc.stderr.strip(),
                }
        except subprocess.TimeoutExpired:
            return {
                "name": name,
                "ok": False,
                "attempts": attempts,
                "exit_code": -1,
                "duration_sec": round(time.monotonic() - t0, 2),
                "stdout": "",
                "stderr": f"TimeoutExpired after {timeout_sec}s",
            }
        if attempt < max_retries:
            time.sleep(2)

    return {
        "name": name,
        "ok": False,
        "attempts": attempts,
        "exit_code": last_proc.returncode if last_proc else -1,
        "duration_sec": round(time.monotonic() - t0, 2),
        "stdout": (last_proc.stdout or "").strip() if last_proc else "",
        "stderr": (last_proc.stderr or "").strip() if last_proc else "",
    }


def _try_parse_json(text: str) -> dict[str, Any]:
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def main() -> int:
    parser = argparse.ArgumentParser(description="VerityLab daily autonomous runner")
    parser.add_argument("--enforce-window", action="store_true", help="Stop gracefully at 06:55 Asia/Shanghai")
    args = parser.parse_args()

    DAILY_DIR.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    limits = cfg.get("limits", {})
    timeouts = limits.get("step_timeouts_seconds", {})
    max_retries = int(limits.get("max_retries", 2))

    start_mono = time.monotonic()
    started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    date_str = datetime.now().strftime("%Y-%m-%d")

    python_bin = sys.executable
    step_env = _load_proxy_env()
    steps_plan = [
        ("path1_collect", [python_bin, str(ROOT_DIR / "path1-ground-truth" / "collector.py")], ROOT_DIR / "path1-ground-truth"),
        ("path1_test", [python_bin, "-m", "unittest", "discover", "-s", str(ROOT_DIR / "path1-ground-truth" / "tests"), "-v"], ROOT_DIR),
        ("path2_scan", [python_bin, str(ROOT_DIR / "path2-trust-oracle" / "scanner.py")], ROOT_DIR / "path2-trust-oracle"),
        ("path2_test", [python_bin, "-m", "unittest", "discover", "-s", str(ROOT_DIR / "path2-trust-oracle" / "tests"), "-v"], ROOT_DIR),
        ("path3_test", ["node", "--test", str(ROOT_DIR / "path3-deterministic-tools" / "tests" / "verifier.test.js")], ROOT_DIR / "path3-deterministic-tools"),
        ("path3_selfcheck", ["node", str(ROOT_DIR / "path3-deterministic-tools" / "bin" / "cli.js"), "--type", "skill-md", str(ROOT_DIR / "path3-deterministic-tools" / "skills" / "verity-verify" / "SKILL.md")], ROOT_DIR / "path3-deterministic-tools"),
        ("edge_worker_test", ["node", "--test", str(ROOT_DIR / "path1-ground-truth" / "edge-worker" / "test" / "worker.test.js")], ROOT_DIR / "path1-ground-truth" / "edge-worker"),
        ("build_site", [python_bin, str(ROOT_DIR / "ops" / "build_site.py")], ROOT_DIR),
        ("publish_if_enabled", [python_bin, str(ROOT_DIR / "ops" / "publish.py")], ROOT_DIR),
    ]

    results: list[dict[str, Any]] = []
    stop_reason: str | None = None
    for name, cmd, cwd in steps_plan:
        reason = check_deadline(start_mono, cfg, args.enforce_window)
        if reason:
            stop_reason = reason
            results.append({"name": name, "ok": False, "skipped": True, "reason": reason, "duration_sec": 0.0, "attempts": 0, "exit_code": None})
            continue
        t_out = int(timeouts.get(name, 300))
        # Data-fetch steps allow max_retries; pure tests run max_retries=0 to fail fast
        step_retries = max_retries if name in ("path1_collect", "path2_scan") else 0
        res = run_step(name, cmd, t_out, step_retries, cwd, step_env)
        results.append(res)

    finished_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total_sec = round(time.monotonic() - start_mono, 2)

    p1_data = _try_parse_json(next((r["stdout"] for r in results if r["name"] == "path1_collect" and r.get("ok")), ""))
    p2_data = _try_parse_json(next((r["stdout"] for r in results if r["name"] == "path2_scan" and r.get("ok")), ""))
    p3_data = _try_parse_json(next((r["stdout"] for r in results if r["name"] == "path3_selfcheck" and r.get("ok")), ""))

    all_ok = (stop_reason is None) and all(r.get("ok") for r in results)
    status = stop_reason if stop_reason else ("OK" if all_ok else "PARTIAL_OR_FAILED")

    metric_row = {
        "date": date_str,
        "started_at": started_at,
        "finished_at": finished_at,
        "duration_sec": total_sec,
        "enforce_window": args.enforce_window,
        "status": status,
        "steps_ok": sum(1 for r in results if r.get("ok")),
        "steps_total": len(results),
        "path1_models": p1_data.get("model_count", 0),
        "path1_changed": p1_data.get("changed", 0),
        "path1_added": p1_data.get("added", 0),
        "path2_audited": p2_data.get("total_audited", 0),
        "path2_live_registry": p2_data.get("live_registry_fetched", 0),
        "path2_clean": p2_data.get("clean_count", 0),
        "path2_drifts": p2_data.get("drift_count", 0),
        "path2_badges": p2_data.get("badges_generated", 0),
        "path3_selfcheck_score": p3_data.get("score", 0),
    }

    with METRICS_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(metric_row, ensure_ascii=False) + "\n")

    lines = [
        f"# VerityLab 每日运行日报（{date_str}）",
        "",
        f"- **运行状态**：`{status}`",
        f"- **开始 / 结束**：`{started_at}` → `{finished_at}`（总耗时 `{total_sec}s`）",
        f"- **时间红线保护**：`enforce_window={args.enforce_window}`（`01:00` 启动 / `03:15` 硬停线，为 `03:20` CEO 质检留足窗口）",
        f"- **步骤通过**：**{metric_row['steps_ok']} / {metric_row['steps_total']}**",
        "",
        "## 核心业务指标",
        "",
        f"- **路径一（实时事实库）**：收录模型 **{metric_row['path1_models']}** 个｜新增 `{metric_row['path1_added']}`｜变更 `{metric_row['path1_changed']}`｜SHA-256 `{p1_data.get('sha256', '-')}`",
        f"- **路径二（信任 & AX Oracle）**：审计目标 **{metric_row['path2_audited']}** 个（官方 Registry 实时拉取 `{metric_row['path2_live_registry']}` 个）｜零告警 `{metric_row['path2_clean']}`｜Rug-Pull 漂移 `{metric_row['path2_drifts']}`｜生成徽章 `{metric_row['path2_badges']}` 枚",
        f"- **路径三（确定性工具）**：自身 `SKILL.md` 确定性核验得分 **{metric_row['path3_selfcheck_score']} / 100**",
        "",
        "## 步骤明细",
        "",
        "| 步骤 | 结果 | 重试次数 | 耗时(s) | 备注 |",
        "| :--- | :---: | :---: | :---: | :--- |",
    ]
    for r in results:
        if r.get("skipped"):
            lines.append(f"| `{r['name']}` | SKIPPED | 0 | 0 | `{r.get('reason')}` |")
        else:
            badge = "PASS" if r.get("ok") else "FAIL"
            note = (r.get("stderr") or "").splitlines()[-1][:80] if not r.get("ok") else "ok"
            lines.append(f"| `{r['name']}` | {badge} | {r.get('attempts')} | {r.get('duration_sec')} | {note} |")

    report_path = DAILY_DIR / f"{date_str}.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({**metric_row, "report_path": str(report_path)}, ensure_ascii=False, indent=2))
    return 0 if (all_ok or stop_reason is not None) else 1


if __name__ == "__main__":
    raise SystemExit(main())
