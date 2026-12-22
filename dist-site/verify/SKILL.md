---
name: verity-verify
description: Deterministically validate MCP tool manifests, SKILL.md files, and OpenAPI 3.x specs with ultra-compact output and self-healing fix hints.
---

# Verity Verify

Use this skill whenever creating or modifying an MCP manifest, a `SKILL.md` package, or an OpenAPI JSON specification.

## Workflow

1. Run the local zero-dependency CLI:
   - MCP manifest: `node bin/cli.js --type mcp-manifest <file.json>`
   - Skill file: `node bin/cli.js --type skill-md <SKILL.md>`
   - OpenAPI spec: `node bin/cli.js --type openapi <openapi.json>`
2. Read the compact JSON response `{ ok, score, est_tokens, issues }`.
3. For each entry in `issues`, apply its `fix_hint` directly at `path` and re-run until `ok: true`.

## Guarantees

- Zero network access, zero telemetry, zero external npm dependencies.
- Checks structural schema validity, token-budget bloat, hidden Unicode smuggling, and covert override phrases.
