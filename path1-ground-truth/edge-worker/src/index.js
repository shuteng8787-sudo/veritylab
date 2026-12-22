/**
 * VerityLab Path 1 Edge API (Cloudflare Workers Free Tier, <2ms CPU target).
 * Serves precomputed ground-truth model pricing snapshots with optional x402 HTTP 402 gate.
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
        price_usd: env.X402_PRICE_USD || "0.005",
        pay_to: env.X402_PAY_TO,
        hint: "Retry with a valid X-PAYMENT proof header or use the free GitHub snapshot.",
      },
      402,
      { "X-Payment-Required": "x402" }
    );
  }
  // Wire full facilitator verification (e.g. Coinbase CDP / Cloudflare x402 middleware) before enabling in prod.
  return null;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/v1/health") {
      return jsonResponse({ ok: true, service: "veritylab-ground-truth-api", x402_enabled: env.X402_ENABLED === "true" });
    }

    const gated = checkX402Gate(request, env);
    if (gated) return gated;

    if (url.pathname === "/v1/models") {
      const dataUrl = env.SNAPSHOT_URL;
      if (!dataUrl) {
        return jsonResponse(
          { ok: false, error: "SNAPSHOT_URL not configured", hint: "Bind SNAPSHOT_URL to Cloudflare Pages data/models_truth.json" },
          503
        );
      }
      const upstream = await fetch(dataUrl, { cf: { cacheTtl: 600 } });
      if (!upstream.ok) {
        return jsonResponse({ ok: false, error: `Upstream HTTP ${upstream.status}` }, 502);
      }
      const data = await upstream.json();
      const provider = url.searchParams.get("provider")?.toLowerCase();
      const filtered = provider ? data.models.filter((m) => m.provider === provider) : data.models;
      return jsonResponse({
        schema_version: data.schema_version,
        generated_at: data.generated_at,
        source_sha256: data.source_sha256,
        count: filtered.length,
        models: filtered,
      });
    }

    return jsonResponse({ ok: false, error: "not_found", routes: ["/v1/health", "/v1/models?provider=openai"] }, 404);
  },
};
