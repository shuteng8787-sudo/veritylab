# VerityLab（Verity Agent Lab）

面向 AI Agent 生态（B2A: Business-to-Agent）的**中立开源基础设施实验室**。  
严格遵循 **0 本金起步、全自动每日推进、先赢机器与生态信任、后期自然变现** 原则。

## 三条正交产品线

| 路径 | 目录 | 定位 | 变现与分发 |
| :--- | :--- | :--- | :--- |
| **路径一：Live Ground-Truth** | `path1-ground-truth/` | 全球 AI 模型 / API / 云基建实时定价、上下文限额与变更事实库（官方一手源 + SHA-256 溯源） | GitHub 开源仓 + Cloudflare Pages + Apify PPE Actor + Edge API（预埋 x402） |
| **路径二：Trust & AX Oracle** | `path2-trust-oracle/` | MCP Server 与 `SKILL.md` 低误报安全审计、防 Rug Pull 指纹监控与 Token 效能评级 Oracle | 公开榜单 + 动态 SVG 信任徽章（病毒式外链）+ x402 安检 API + ERC-8004 兼容凭据 |
| **路径三：Deterministic Tools** | `path3-deterministic-tools/` | 零依赖、极低 Token 占用、自带自愈修复指令（`fix_hint`）的确定性核验工具与认证 Skills | `@veritylab/agent-verify`（CLI + Local MCP + `SKILL.md`）+ Agensi / MCPize |

## 每日自动运行时间窗

- **启动时间**：每天 **05:05（Asia/Shanghai）**（避开 `03:00–05:00` 其他定时任务）
- **硬性停机线**：最晚 **06:55（Asia/Shanghai）** 前主动收尾停机，严格不超过 07:00
- **总时长上限**：`max_total_runtime_seconds = 6300`（105 分钟）
- **周度复盘**：每周日在 06:55 前额外执行 `ops/run_weekly_audit.py`，对照 30/60/90/180 天淘汰线输出 3 分钟极简周报

## 目录结构

```text
D:\赚钱项目\
├── README.md                       # 项目总览与常用命令
├── 账号与上线配置清单.md            # 一次性人工账号/Token 配置清单（约 45-60 分钟）
├── .env.example                    # 环境变量模板（填入真实 Token 并复制为 .env 后启用自动发布）
├── docs/
│   └── B2A调研与三路径蓝图.md       # 完整实证调研报告、三路径方案及 1M/6M/12M 盈亏预测
├── ops/
│   ├── config.json                 # 调度窗口、超时、重试上限与淘汰线阈值
│   ├── run_daily.py                # 每日三线自动流水线总控（支持 --enforce-window 06:55 硬停）
│   └── run_weekly_audit.py         # 周日淘汰线审计报告生成器
├── path1-ground-truth/             # 路径一：实时事实库 + Edge Worker + Apify Actor 模板
├── path2-trust-oracle/             # 路径二：安全/防 Rug Pull/AX 扫描器 + SVG 徽章生成器
├── path3-deterministic-tools/      # 路径三：零依赖 Node.js 24 CLI + stdio MCP + SKILL.md
└── reports/
    ├── metrics.jsonl               # 每日结构化指标流水
    ├── daily/                      # 每日运行日报 YYYY-MM-DD.md
    └── weekly/                     # 每周复盘周报 YYYY-Www.md
```

## 常用本地命令

```powershell
# 运行每日三线全流程（带 06:55 硬停保护）
python D:\赚钱项目\ops\run_daily.py --enforce-window

# 运行每日三线全流程（手动随时测试，不触发 06:55 时钟截断）
python D:\赚钱项目\ops\run_daily.py

# 生成周度战略审计报告
python D:\赚钱项目\ops\run_weekly_audit.py

# 分别运行三线单元测试
python -m unittest discover -s D:\赚钱项目\path1-ground-truth\tests -v
python -m unittest discover -s D:\赚钱项目\path2-trust-oracle\tests -v
node --test D:\赚钱项目\path3-deterministic-tools\tests\verifier.test.js
```

> **提示**：在尚未配置 Git/GitHub/Cloudflare/Apify Token 前，本地流水线依然可以 100% 独立完成真实数据抓取、安全扫描、SVG 徽章生成、确定性测试与日报归档。完成账号配置后见 [账号与上线配置清单.md](账号与上线配置清单.md)。
