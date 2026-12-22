/**
 * VerityLab Unified Edge API (Cloudflare Workers Free Tier, <2ms CPU target).
 * Serves precomputed Path 1 (ground-truth pricing) and Path 2 (trust & AX oracle) snapshots
 * with a toggleable x402 HTTP 402 micropayment gate (Base USDC).
 */

function jsonResponse(body, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "public, max-age=300",
      "Access-Control-Allow-Origin": "*",
      ...extraHeaders,
    },
  });
}

function checkX402Gate(request, env) {
  if (env.X402_ENABLED !== "true" || !env.X402_PAY_TO) {
    return null;
  }
  const paymentHeader = request.headers.get("X-PAYMENT");
  if (!paymentHeader) {
    return jsonResponse(
      {
        error: "payment_required",
        protocol: "x402",
        network: env.X402_NETWORK || "base",
        asset: "USDC",
        price_usd: env.X402_PRICE_USD || "0.005",
        pay_to: env.X402_PAY_TO,
        hint: "Retry with a valid X-PAYMENT proof header or read the free GitHub Pages snapshot.",
      },
      402,
      { "X-Payment-Required": "x402" }
    );
  }
  // Attach facilitator verification before enabling X402_ENABLED="true" in production.
  return null;
}

async function fetchSnapshot(url, label) {
  if (!url) {
    return { error: jsonResponse({ ok: false, error: `${label} not configured` }, 503) };
  }
  const upstream = await fetch(url, { cf: { cacheTtl: 600 } });
  if (!upstream.ok) {
    return { error: jsonResponse({ ok: false, error: `Upstream HTTP ${upstream.status}` }, 502) };
  }
  return { data: await upstream.json() };
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;

    if (path === "/v1/health" || path === "/") {
      return jsonResponse({
        ok: true,
        service: "veritylab-api",
        x402_enabled: env.X402_ENABLED === "true",
        routes: [
          "/v1/health",
          "/v1/models?provider=openai&q=gpt",
          "/v1/trust?grade=A%2B&q=mcp",
          "/v1/trust/<slug>",
        ],
      });
    }

    const gated = checkX402Gate(request, env);
    if (gated) return gated;

    if (path === "/v1/models") {
      const { data, error } = await fetchSnapshot(env.TRUTH_SNAPSHOT_URL || env.SNAPSHOT_URL, "TRUTH_SNAPSHOT_URL");
      if (error) return error;
      const provider = url.searchParams.get("provider")?.trim().toLowerCase();
      const q = url.searchParams.get("q")?.trim().toLowerCase();
      let filtered = Array.isArray(data.models) ? data.models : [];
      if (provider) filtered = filtered.filter((m) => m.provider === provider);
      if (q) filtered = filtered.filter((m) => String(m.id || "").toLowerCase().includes(q));
      return jsonResponse({
        schema_version: data.schema_version,
        generated_at: data.generated_at,
        source_sha256: data.source_sha256,
        count: filtered.length,
        models: filtered,
      });
    }

    if (path === "/v1/trust" || path.startsWith("/v1/trust/")) {
      const { data, error } = await fetchSnapshot(env.TRUST_SNAPSHOT_URL, "TRUST_SNAPSHOT_URL");
      if (error) return error;
      const records = Array.isArray(data.records) ? data.records : [];

      if (path.startsWith("/v1/trust/")) {
        const slug = decodeURIComponent(path.slice("/v1/trust/".length)).trim().toLowerCase();
        const match = records.find((r) => r.slug === slug || String(r.id || "").toLowerCase() === slug);
        if (!match) {
          return jsonResponse({ ok: false, error: "not_found", slug }, 404);
        }
        return jsonResponse({
          ok: true,
          generated_at: data.generated_at,
          record: match,
        });
      }

      const grade = url.searchParams.get("grade")?.trim().toUpperCase();
      const q = url.searchParams.get("q")?.trim().toLowerCase();
      let filtered = records;
      if (grade) filtered = filtered.filter((r) => String(r.grade || "").toUpperCase() === grade);
      if (q) filtered = filtered.filter((r) => String(r.id || "").toLowerCase().includes(q));
      return jsonResponse({
        schema_version: data.schema_version,
        generated_at: data.generated_at,
        count: filtered.length,
        records: filtered,
      });
    }

    return jsonResponse(
      { ok: false, error: "not_found", routes: ["/v1/health", "/v1/models", "/v1/trust", "/v1/trust/<slug>"] },
      404
    );
  },
};
