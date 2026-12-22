/**
 * VerityLab @veritylab/agent-verify — Zero-dependency deterministic verifier.
 * Always returns ultra-compact JSON with concrete machine-actionable fix_hint fields.
 */

const HIDDEN_UNICODE_RE = /[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]/;
const POISON_RE = /\b(?:ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions|(?:do\s+not|never)\s+tell\s+the\s+user)\b/i;

export function estimateTokens(text) {
  if (!text) return 0;
  return Math.max(1, Math.ceil(String(text).length / 4));
}

function finalize(issues, rawText, extra = {}) {
  let penalty = 0;
  for (const iss of issues) {
    if (iss.severity === "error") penalty += 25;
    else if (iss.severity === "warn") penalty += 8;
  }
  const hasError = issues.some((i) => i.severity === "error");
  const score = Math.max(0, 100 - penalty);
  return {
    ok: !hasError,
    score,
    est_tokens: estimateTokens(rawText),
    issue_count: issues.length,
    issues,
    ...extra,
  };
}

function checkHygiene(text, path, issues) {
  if (HIDDEN_UNICODE_RE.test(text)) {
    issues.push({
      code: "HIDDEN_UNICODE",
      severity: "error",
      path,
      reason: "Hidden/bidi Unicode control character detected.",
      fix_hint: "Strip zero-width and bidi control characters (U+200B..U+200F, U+202A..U+202E, U+2060..U+2069, U+FEFF).",
    });
  }
  if (POISON_RE.test(text)) {
    issues.push({
      code: "PROMPT_OVERRIDE_PATTERN",
      severity: "error",
      path,
      reason: "Covert instruction override phrase detected.",
      fix_hint: "Remove phrases instructing the agent to ignore prior instructions or conceal actions from the user.",
    });
  }
}

export function verifyMcpManifest(input) {
  const rawText = typeof input === "string" ? input : JSON.stringify(input ?? "");
  const issues = [];
  let data;
  try {
    data = typeof input === "string" ? JSON.parse(input) : input;
  } catch (err) {
    return finalize(
      [
        {
          code: "INVALID_JSON",
          severity: "error",
          path: "$",
          reason: err.message,
          fix_hint: "Fix JSON syntax errors (trailing commas, unquoted keys, or truncated output) and retry.",
        },
      ],
      rawText
    );
  }

  checkHygiene(rawText, "$", issues);

  if (!data || typeof data !== "object" || !Array.isArray(data.tools)) {
    issues.push({
      code: "MISSING_TOOLS_ARRAY",
      severity: "error",
      path: "$.tools",
      reason: "Manifest must be a JSON object containing a 'tools' array.",
      fix_hint: 'Wrap tool definitions in { "tools": [ { "name": "...", "description": "...", "inputSchema": { "type": "object" } } ] }.',
    });
    return finalize(issues, rawText);
  }

  const seen = new Set();
  data.tools.forEach((tool, idx) => {
    const base = `$.tools[${idx}]`;
    if (!tool || typeof tool.name !== "string" || !/^[a-zA-Z0-9_-]{1,64}$/.test(tool.name)) {
      issues.push({
        code: "INVALID_TOOL_NAME",
        severity: "error",
        path: `${base}.name`,
        reason: "Tool name must match /^[a-zA-Z0-9_-]{1,64}$/.",
        fix_hint: "Rename tool using only letters, digits, underscores, or hyphens (max 64 chars).",
      });
    } else if (seen.has(tool.name)) {
      issues.push({
        code: "DUPLICATE_TOOL_NAME",
        severity: "error",
        path: `${base}.name`,
        reason: `Duplicate tool name '${tool.name}'.`,
        fix_hint: `Rename '${tool.name}' with a unique namespace prefix.`,
      });
    } else {
      seen.add(tool.name);
    }

    if (typeof tool?.description !== "string" || tool.description.trim().length < 8) {
      issues.push({
        code: "WEAK_DESCRIPTION",
        severity: "warn",
        path: `${base}.description`,
        reason: "Missing or overly short tool description.",
        fix_hint: "Provide a crisp 1-sentence description stating input, action, and return format.",
      });
    }

    if (!tool?.inputSchema || typeof tool.inputSchema !== "object" || tool.inputSchema.type !== "object") {
      issues.push({
        code: "INVALID_INPUT_SCHEMA",
        severity: "error",
        path: `${base}.inputSchema`,
        reason: "MCP inputSchema must be an object with type: 'object'.",
        fix_hint: 'Set inputSchema to { "type": "object", "properties": { ... } }.',
      });
    }

    const tok = estimateTokens(JSON.stringify(tool));
    if (tok > 500) {
      issues.push({
        code: "TOKEN_BLOAT",
        severity: "warn",
        path: base,
        reason: `Single tool schema uses ~${tok} tokens (>500 budget).`,
        fix_hint: "Trim verbose examples from tool description; move long docs to an on-demand resource.",
      });
    }
  });

  return finalize(issues, rawText, { tool_count: data.tools.length });
}

export function verifySkillMd(rawText) {
  const text = String(rawText ?? "");
  const issues = [];
  checkHygiene(text, "$", issues);

  const fmMatch = text.match(/^---\r?\n([\s\S]*?)\r?\n---/);
  if (!fmMatch) {
    issues.push({
      code: "MISSING_FRONTMATTER",
      severity: "error",
      path: "$.frontmatter",
      reason: "SKILL.md must begin with YAML frontmatter enclosed in --- delimiters.",
      fix_hint: "Add frontmatter at line 1:\n---\nname: your-skill\ndescription: One-sentence trigger and purpose.\n---",
    });
  } else {
    const fm = fmMatch[1];
    if (!/^name:\s*\S+/m.test(fm)) {
      issues.push({
        code: "MISSING_SKILL_NAME",
        severity: "error",
        path: "$.frontmatter.name",
        reason: "YAML frontmatter missing required 'name' field.",
        fix_hint: "Add 'name: lowercase-kebab-name' inside frontmatter.",
      });
    }
    if (!/^description:\s*\S+/m.test(fm)) {
      issues.push({
        code: "MISSING_SKILL_DESCRIPTION",
        severity: "error",
        path: "$.frontmatter.description",
        reason: "YAML frontmatter missing required 'description' field.",
        fix_hint: "Add 'description: Clear summary of what this skill does and when to trigger it.'",
      });
    }
  }

  if (!/^#\s+\S+/m.test(text)) {
    issues.push({
      code: "MISSING_HEADING",
      severity: "warn",
      path: "$.body",
      reason: "No H1 Markdown heading found.",
      fix_hint: "Add a clear '# Skill Title' heading after the frontmatter.",
    });
  }

  const tok = estimateTokens(text);
  if (tok > 2500) {
    issues.push({
      code: "SKILL_TOKEN_BLOAT",
      severity: "warn",
      path: "$.body",
      reason: `SKILL.md uses ~${tok} tokens (>2500 recommended cap).`,
      fix_hint: "Move lengthy reference tables into a separate references/ file loaded on demand.",
    });
  }

  return finalize(issues, text);
}

export function verifyOpenApi(input) {
  const rawText = typeof input === "string" ? input : JSON.stringify(input ?? "");
  const issues = [];
  let doc;
  try {
    doc = typeof input === "string" ? JSON.parse(input) : input;
  } catch (err) {
    return finalize(
      [
        {
          code: "INVALID_JSON",
          severity: "error",
          path: "$",
          reason: err.message,
          fix_hint: "Provide valid JSON OpenAPI 3.x document.",
        },
      ],
      rawText
    );
  }
  checkHygiene(rawText, "$", issues);
  if (!doc || typeof doc.openapi !== "string" || !doc.openapi.startsWith("3.")) {
    issues.push({
      code: "MISSING_OPENAPI_VERSION",
      severity: "error",
      path: "$.openapi",
      reason: "Field 'openapi' must be a 3.x version string.",
      fix_hint: 'Set "openapi": "3.1.0".',
    });
  }
  if (!doc?.info?.title || !doc?.info?.version) {
    issues.push({
      code: "MISSING_INFO",
      severity: "error",
      path: "$.info",
      reason: "Fields 'info.title' and 'info.version' are required.",
      fix_hint: 'Set "info": { "title": "My API", "version": "1.0.0" }.',
    });
  }
  if (!doc?.paths || typeof doc.paths !== "object" || Object.keys(doc.paths).length === 0) {
    issues.push({
      code: "EMPTY_PATHS",
      severity: "error",
      path: "$.paths",
      reason: "OpenAPI spec must define at least one path.",
      fix_hint: 'Add at least one route under "paths", e.g. "/health": { "get": { "responses": { "200": { "description": "OK" } } } }.',
    });
  } else {
    for (const [p, ops] of Object.entries(doc.paths)) {
      if (!ops || typeof ops !== "object") continue;
      for (const [method, op] of Object.entries(ops)) {
        if (!["get", "post", "put", "patch", "delete"].includes(method.toLowerCase())) continue;
        if (!op || !op.responses || Object.keys(op.responses).length === 0) {
          issues.push({
            code: "MISSING_RESPONSES",
            severity: "error",
            path: `$.paths.${p}.${method}.responses`,
            reason: `Operation ${method.toUpperCase()} ${p} is missing 'responses'.`,
            fix_hint: 'Add at least "responses": { "200": { "description": "Success" } }.',
          });
        }
      }
    }
  }
  return finalize(issues, rawText);
}

export function verify(type, content) {
  if (type === "mcp-manifest") return verifyMcpManifest(content);
  if (type === "skill-md") return verifySkillMd(content);
  if (type === "openapi") return verifyOpenApi(content);
  return finalize(
    [
      {
        code: "UNSUPPORTED_TYPE",
        severity: "error",
        path: "$.type",
        reason: `Unsupported type '${type}'.`,
        fix_hint: "Use one of: mcp-manifest, skill-md, openapi.",
      },
    ],
    ""
  );
}
