# VerityLab

[![VerityLab CI](https://github.com/shuteng8787-sudo/veritylab/actions/workflows/ci.yml/badge.svg)](https://github.com/shuteng8787-sudo/veritylab/actions/workflows/ci.yml)
[![Live Portal](https://img.shields.io/badge/Live_Portal-GitHub_Pages-0f766e)](https://shuteng8787-sudo.github.io/veritylab/)
[![Release](https://img.shields.io/github/v/release/shuteng8787-sudo/veritylab)](https://github.com/shuteng8787-sudo/veritylab/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Neutral, open-source, provenance-hashed infrastructure for AI agents: live ground-truth pricing data, low-false-positive MCP / `SKILL.md` security & AX auditing, and zero-dependency deterministic verifiers.

**Live Site:** https://shuteng8787-sudo.github.io/veritylab/  
**Live Edge API (Free Tier, `x402`-ready):** https://veritylab-api.veritylab.workers.dev/v1/health

## What It Answers

- **Which LLM providers changed token pricing or context limits today?** → SHA-256 verified daily snapshot & diff feed across 300+ models (`/truth/`).
- **Has an Official MCP Registry server or `SKILL.md` silently changed description since its last audit?** → Version-pinned `name@version` Rug-Pull hash-drift & hidden Unicode smuggling checks (`/trust/`).
- **Will an MCP manifest, `SKILL.md`, or OpenAPI 3.x spec pass deterministic validation before shipping?** → Zero-dependency Node.js CLI / stdio MCP verifier returning compact JSON with `fix_hint` guidance (`/verify/`).

## 30-Second Local Check (Zero External Dependencies)

```bash
git clone --depth 1 https://github.com/shuteng8787-sudo/veritylab.git
cd veritylab
node path3-deterministic-tools/bin/cli.js --type skill-md path3-deterministic-tools/skills/verity-verify/SKILL.md
```

### Edge API Endpoints

- `GET /v1/health` — service status & route index
- `GET /v1/models?provider=openai&q=gpt` — live ground-truth pricing & context limits
- `GET /v1/trust?grade=A%2B&q=mcp` — security & AX oracle leaderboard
- `GET /v1/trust/<slug>` — single-tool KYA / AX lookup for Router Agents

## Three Open-Source Pillars

| Pillar | Directory | Live View | What It Provides |
| :--- | :--- | :--- | :--- |
| **1. Live Ground-Truth Registry** | `path1-ground-truth/` | [Browse Registry](https://shuteng8787-sudo.github.io/veritylab/truth/) | Machine-native pricing (`$/1M` tokens), context limits, SHA-256 provenance snapshots, anomaly guards, and diff logs across major AI providers. Includes Edge Worker (`x402`-ready) & lightweight Apify Actor templates. |
| **2. Trust & AX Oracle** | `path2-trust-oracle/` | [View Leaderboard](https://shuteng8787-sudo.github.io/veritylab/trust/) | Low-false-positive scanning for hidden Unicode smuggling, covert prompt-injection / tool-poisoning phrases, version-pinned `name@version` Rug-Pull drift detection, AX token-cost scoring, and embeddable SVG badges. |
| **3. `verity-agent-verify`** | `path3-deterministic-tools/` | [Read Docs](https://shuteng8787-sudo.github.io/veritylab/verify/) | Zero-dependency Node.js CLI, stdio MCP server, and `SKILL.md` package that validates MCP manifests, `SKILL.md` docs, and OpenAPI 3.x JSON with machine-actionable `fix_hint` guidance. |

## Quick Start

```bash
# Run all deterministic unit tests (zero external dependencies)
python -m unittest discover -s path1-ground-truth/tests -v
python -m unittest discover -s path2-trust-oracle/tests -v
node --test path3-deterministic-tools/tests/verifier.test.js

# Verify an MCP manifest or SKILL.md locally
node path3-deterministic-tools/bin/cli.js --type mcp-manifest manifest.json
node path3-deterministic-tools/bin/cli.js --type skill-md path3-deterministic-tools/skills/verity-verify/SKILL.md

# Rebuild unified static site into dist-site/
python ops/build_site.py
```

## Design Principles

- **Zero telemetry, zero lock-in, MIT licensed.**
- **Provenance first:** SHA-256 hashing and deterministic anomaly guards before publishing snapshots.
- **Evidence over noise:** Security findings include exact rule IDs and context snippets; schema drift checks pin to `name@version` to avoid false-positive churn.
- **Agent Experience (AX) native:** Compact JSON output and actionable `fix_hint` fields minimize retry loops and token burn.

## License

[MIT](LICENSE)
