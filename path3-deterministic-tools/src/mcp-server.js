#!/usr/bin/env node
/**
 * VerityLab @veritylab/agent-verify — Zero-dependency MCP Server (stdio JSON-RPC 2.0).
 */
import readline from "node:readline";
import { verifyMcpManifest, verifySkillMd } from "./verifier.js";

const TOOLS = [
  {
    name: "verify_mcp_manifest",
    description: "Deterministically validate an MCP tools JSON manifest for schema errors, token bloat, and poisoning hygiene with self-healing fix hints.",
    inputSchema: {
      type: "object",
      properties: {
        manifest_json: { type: "string", description: "Raw JSON string of the MCP manifest containing a tools array." },
      },
      required: ["manifest_json"],
    },
  },
  {
    name: "verify_skill_md",
    description: "Deterministically validate a SKILL.md document for frontmatter, token budget, and prompt-injection hygiene with self-healing fix hints.",
    inputSchema: {
      type: "object",
      properties: {
        content: { type: "string", description: "Raw Markdown text of the SKILL.md file." },
      },
      required: ["content"],
    },
  },
];

function send(msg) {
  process.stdout.write(JSON.stringify(msg) + "\n");
}

function handleRequest(req) {
  if (!req || req.jsonrpc !== "2.0") return;
  const { id, method, params } = req;

  if (method === "notifications/initialized") {
    return;
  }

  if (method === "initialize") {
    send({
      jsonrpc: "2.0",
      id,
      result: {
        protocolVersion: "2024-11-05",
        capabilities: { tools: {} },
        serverInfo: { name: "verity-verify-mcp", version: "0.1.0" },
      },
    });
    return;
  }

  if (method === "tools/list") {
    send({ jsonrpc: "2.0", id, result: { tools: TOOLS } });
    return;
  }

  if (method === "tools/call") {
    const toolName = params?.name;
    const args = params?.arguments ?? {};
    let result;
    if (toolName === "verify_mcp_manifest") {
      result = verifyMcpManifest(args.manifest_json);
    } else if (toolName === "verify_skill_md") {
      result = verifySkillMd(args.content);
    } else {
      send({
        jsonrpc: "2.0",
        id,
        error: { code: -32601, message: `Unknown tool '${toolName}'. Available: verify_mcp_manifest, verify_skill_md` },
      });
      return;
    }
    send({
      jsonrpc: "2.0",
      id,
      result: {
        content: [{ type: "text", text: JSON.stringify(result) }],
        isError: !result.ok,
      },
    });
    return;
  }

  if (id !== undefined) {
    send({ jsonrpc: "2.0", id, error: { code: -32601, message: `Method not found: ${method}` } });
  }
}

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on("line", (line) => {
  const trimmed = line.trim();
  if (!trimmed) return;
  try {
    handleRequest(JSON.parse(trimmed));
  } catch (err) {
    send({ jsonrpc: "2.0", id: null, error: { code: -32700, message: `Parse error: ${err.message}` } });
  }
});
