# @veritylab/agent-verify

Zero-dependency, ultra-low-token deterministic verifier for **MCP tool manifests**, **`SKILL.md` agent packages**, and **OpenAPI 3.x** specs.

Every issue includes a concrete, machine-actionable `fix_hint` so AI agents resolve errors in a single turn instead of burning tokens in retry loops.

## Features

- **Zero dependencies**, **zero telemetry**, **zero network calls**
- **Three delivery modes**: CLI (`verity-verify`), stdio MCP Server (`verity-verify-mcp`), and `SKILL.md`
- **Built-in hygiene checks**: detects hidden/bidi Unicode smuggling and covert prompt-override directives
- **Token-budget guardrails**: flags bloated schemas and skill docs early

## Usage

```bash
# CLI
npx @veritylab/agent-verify --type mcp-manifest manifest.json
npx @veritylab/agent-verify --type skill-md skills/verity-verify/SKILL.md
npx @veritylab/agent-verify --type openapi openapi.json

# stdio MCP Server
npx -p @veritylab/agent-verify verity-verify-mcp
```

## License

MIT
