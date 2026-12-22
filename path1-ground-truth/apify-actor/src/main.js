import { Actor } from "apify";

await Actor.init();

const input = (await Actor.getInput()) ?? {};
const provider = typeof input.provider === "string" ? input.provider.trim().toLowerCase() : "";
const maxResults = Number.isInteger(input.maxResults) ? input.maxResults : 50;
const snapshotUrl =
  input.snapshotUrl ||
  "https://raw.githubusercontent.com/verity-agent-lab/models-ground-truth/main/data/models_truth.json";

const res = await fetch(snapshotUrl, {
  headers: { "User-Agent": "VerityLab-ApifyActor/0.1" },
});
if (!res.ok) {
  throw new Error(`Failed to fetch VerityLab snapshot: HTTP ${res.status}`);
}
const snapshot = await res.json();
const filtered = (snapshot.models ?? [])
  .filter((m) => (!provider ? true : m.provider === provider))
  .slice(0, maxResults);

await Actor.pushData(
  filtered.map((m) => ({
    ...m,
    generated_at: snapshot.generated_at,
    source_sha256: snapshot.source_sha256,
  }))
);

await Actor.exit();
