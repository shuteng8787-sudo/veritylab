#!/usr/bin/env node
import { readFileSync } from "node:fs";
import { verify } from "../src/verifier.js";

const args = process.argv.slice(2);
let type = "";
let filePath = "";

for (let i = 0; i < args.length; i++) {
  if (args[i] === "--type" && args[i + 1]) {
    type = args[++i];
  } else if (!args[i].startsWith("-")) {
    filePath = args[i];
  }
}

if (!type || !filePath) {
  console.log(
    JSON.stringify({
      ok: false,
      error: "usage",
      fix_hint: "Run: verity-verify --type <mcp-manifest|skill-md|openapi> <filePath>",
    })
  );
  process.exit(1);
}

const content = readFileSync(filePath, "utf8");
const result = verify(type, content);
console.log(JSON.stringify(result));
process.exit(result.ok ? 0 : 1);
