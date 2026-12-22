"""VerityLab Weekly Anti-Blindness Audit (Kill / Pivot / Double-Down)."""

from __future__ import annotations

import json
import sys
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
REPORTS_DIR = ROOT_DIR / "reports"
WEEKLY_DIR = REPORTS_DIR / "weekly"
METRICS_FILE = REPORTS_DIR / "metrics.jsonl"


def main() -> int:
    WEEKLY_DIR.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    m30 = cfg.get("milestones", {}).get("day_30", {})

    rows: list[dict[str, Any]] = []
    if METRICS_FILE.exists():
        for line in METRICS_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    recent = rows[-7:]
    now = datetime.now()
    iso_year, iso_week, _ = now.isocalendar()
    week_id = f"{iso_year}-W{iso_week:02d}"

    latest = recent[-1] if recent else {}
    ok_runs = sum(1 for r in recent if r.get("status") == "OK")
    stopped_runs = sum(1 for r in recent if str(r.get("status", "")).startswith("STOPPED_"))

    p1_ok = latest.get("path1_models", 0) >= m30.get("path1_min_models", 50)
    p2_ok = latest.get("path2_audited", 0) >= m30.get("path2_min_scanned", 15)
    p3_ok = latest.get("path3_selfcheck_score", 0) >= 85

    lines = [
        f"# VerityLab 周度战略复盘与淘汰线审计（{week_id}）",
        "",
        f"- **生成时间**：`{now.strftime('%Y-%m-%d %H:%M:%S')}`",
        f"- **近 7 次运行稳定度**：正常完成 **{ok_runs} / {len(recent)}**｜触发时间红线收尾 `{stopped_runs}` 次",
        f"- **当前累计记录天数**：{len(rows)} 次",
        "",
        "## 30 天冷启动基线达标情况",
        "",
        "| 路径 | 当前指标 | 30 天门槛 | 判定 | 建议动作 |",
        "| :--- | :--- | :--- | :---: | :--- |",
        f"| **路径一（实时事实库）** | 收录模型 `{latest.get('path1_models', 0)}` 个 | ≥ `{m30.get('path1_min_models', 50)}` 个 | {'PASS' if p1_ok else 'PENDING'} | {'保持自动抓取并准备接入 GitHub/Apify' if p1_ok else '排查数据源连接与解析规则'} |",
        f"| **路径二（信任 Oracle）** | 审计 `{latest.get('path2_audited', 0)}` 个 / 徽章 `{latest.get('path2_badges', 0)}` 枚 | ≥ `{m30.get('path2_min_scanned', 15)}` 个 | {'PASS' if p2_ok else 'PENDING'} | {'扩大 Registry 扫描覆盖至 300+ 并准备发布徽章页' if p2_ok else '排查 MCP Registry 访问与扫描规则'} |",
        f"| **路径三（确定性工具）** | 自检得分 `{latest.get('path3_selfcheck_score', 0)}` / 100 | ≥ 85 & 全测试通过 | {'PASS' if p3_ok else 'PENDING'} | {'保持零依赖，准备发布 npm/ClawHub/Agensi' if p3_ok else '优先修复失败单元测试'} |",
        "",
        "## 下一步人工提醒（仅需 3 分钟）",
        "",
        "- 若尚未配置 Git/GitHub/Cloudflare，见 `D:\\赚钱项目\\账号与上线配置清单.md`。",
        "- 连续 90 天零真实外部信号的支线将建议归档冻结，算力倾斜给数据最佳路线。",
    ]

    out_path = WEEKLY_DIR / f"{week_id}.md"
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "week": week_id, "report_path": str(out_path)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
