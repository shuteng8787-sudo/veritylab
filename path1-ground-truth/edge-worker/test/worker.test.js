import test from "node:test";
import assert from "node:assert/strict";
import worker from "../src/index.js";

const MOCK_TRUTH = {
  schema_version: "verity-truth-v1",
  generated_at: "2026-12-22T00:00:00Z",
  source_sha256: "abc123",
  models: [
    { id: "openai/gpt-test", provider: "openai", context_length: 128000, input_usd_per_1m: 1, output_usd_per_1m: 2 },
    { id: "anthropic/claude-test", provider: "anthropic", context_length: 200000, input_usd_per_1m: 3, output_usd_per_1m: 15 },
  ],
};

const MOCK_TRUST = {
  schema_version: "verity-kya-board-v1",
  generated_at: "2026-12-22T00:00:00Z",
  records: [
    { id: "veritylab/agent-verify-skill", slug: "veritylab-agent-verify-skill", grade: "A+", trust_score: 100, est_tokens: 180 },
    { id: "acme/tool@1.0.0", slug: "acme-tool-1-0-0", grade: "B", trust_score: 75, est_tokens: 420 },
  ],
};

const BASE_ENV = {
  TRUTH_SNAPSHOT_URL: "https://example.test/truth.json",
  TRUST_SNAPSHOT_URL: "https://example.test/trust.json",
  X402_ENABLED: "false",
  X402_PAY_TO: "",
};

const origFetch = globalThis.fetch;
test.beforeEach(() => {
  globalThis.fetch = async (url) => {
    const body = String(url).includes("truth.json") ? MOCK_TRUTH : MOCK_TRUST;
    return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  };
});
test.after(() => {
  globalThis.fetch = origFetch;
});

test("health endpoint works free", async () => {
  const res = await worker.fetch(new Request("https://api.test/v1/health"), BASE_ENV);
  assert.equal(res.status, 200);
  const data = await res.json();
  assert.equal(data.ok, true);
  assert.equal(data.service, "veritylab-api");
});

test("models filter by provider", async () => {
  const res = await worker.fetch(new Request("https://api.test/v1/models?provider=openai"), BASE_ENV);
  assert.equal(res.status, 200);
  const data = await res.json();
  assert.equal(data.count, 1);
  assert.equal(data.models[0].id, "openai/gpt-test");
});

test("trust filter by grade and single slug lookup", async () => {
  const res1 = await worker.fetch(new Request("https://api.test/v1/trust?grade=A%2B"), BASE_ENV);
  const d1 = await res1.json();
  assert.equal(res1.status, 200);
  assert.equal(d1.count, 1);

  const res2 = await worker.fetch(new Request("https://api.test/v1/trust/veritylab-agent-verify-skill"), BASE_ENV);
  const d2 = await res2.json();
  assert.equal(res2.status, 200);
  assert.equal(d2.record.grade, "A+");
});

test("x402 gate returns HTTP 402 when enabled without X-PAYMENT", async () => {
  const env = { ...BASE_ENV, X402_ENABLED: "true", X402_PAY_TO: "0x000000000000000000000000000000000000dEaD", X402_PRICE_USD: "0.005" };
  const res = await worker.fetch(new Request("https://api.test/v1/trust/veritylab-agent-verify-skill"), env);
  assert.equal(res.status, 402);
  const data = await res.json();
  assert.equal(data.protocol, "x402");
  assert.equal(data.asset, "USDC");
});
