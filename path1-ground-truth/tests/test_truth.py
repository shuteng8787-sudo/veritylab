import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import collector


def _sample_models(price_in: float = 1.0, count: int = 12) -> list[dict]:
    return [
        {
            "id": f"openai/model-{i}",
            "provider": "openai",
            "context_length": 128000,
            "input_usd_per_1m": price_in,
            "output_usd_per_1m": price_in * 2,
            "updated_at": "2026-12-22",
        }
        for i in range(count)
    ]


def _wrap(models: list[dict], ts: str = "2026-12-22T00:00:00Z") -> dict:
    return {
        "schema_version": "verity-truth-v1",
        "generated_at": ts,
        "source_urls": ["https://openrouter.ai/api/v1/models"],
        "source_sha256": collector.sha256_bytes(b"test"),
        "model_count": len(models),
        "models": models,
    }


class TestGroundTruthCollector(unittest.TestCase):
    def test_valid_snapshot_passes(self):
        curr = _wrap(_sample_models(2.0, 12))
        ok, errs = collector.validate_snapshot(None, curr, min_models=10)
        self.assertTrue(ok, errs)
        self.assertEqual(errs, [])

    def test_negative_price_rejected(self):
        models = _sample_models(1.0, 12)
        models[0]["input_usd_per_1m"] = -0.5
        ok, errs = collector.validate_snapshot(None, _wrap(models), min_models=10)
        self.assertFalse(ok)
        self.assertTrue(any("Negative" in e for e in errs))

    def test_mass_price_drop_anomaly_guard(self):
        prev = _wrap(_sample_models(10.0, 12), "2026-12-21T00:00:00Z")
        curr = _wrap(_sample_models(1.0, 12), "2026-12-22T00:00:00Z")
        ok, errs = collector.validate_snapshot(prev, curr, min_models=10, max_mass_drop_ratio=0.25, single_price_drop_threshold=0.5)
        self.assertFalse(ok)
        self.assertTrue(any("Anomaly guard" in e for e in errs))

    def test_compute_diff_detects_add_remove_change(self):
        prev_models = _sample_models(1.0, 3)
        curr_models = _sample_models(1.0, 4)
        curr_models.pop(0)  # removed model-0
        curr_models[0]["input_usd_per_1m"] = 2.5  # changed model-1
        diff = collector.compute_diff(_wrap(prev_models), _wrap(curr_models))
        self.assertEqual(diff["added_count"], 1)
        self.assertEqual(diff["removed_count"], 1)
        self.assertEqual(diff["changed_count"], 1)
        self.assertEqual(diff["added"], ["openai/model-3"])
        self.assertEqual(diff["removed"], ["openai/model-0"])
        self.assertEqual(collector.shanghai_date_str(datetime(2027, 1, 1, 17, 5, 0, tzinfo=timezone.utc)), "2027-01-02")
        self.assertIn("date_cst", diff)

    def test_render_html_and_llms_txt(self):
        snap = _wrap(_sample_models(1.5, 5))
        html_doc = collector.render_static_html(snap)
        llms_doc = collector.render_llms_txt(snap)
        self.assertIn("application/ld+json", html_doc)
        self.assertIn("openai/model-0", html_doc)
        self.assertIn("VerityLab Live AI Model Pricing", llms_doc)

    def test_normalize_openrouter(self):
        payload = {
            "data": [
                {
                    "id": "anthropic/claude-test",
                    "pricing": {"prompt": "0.000003", "completion": "0.000015"},
                    "context_length": 200000,
                    "created": 1700000000,
                },
                {
                    "id": "ignored/foo",
                    "pricing": {"prompt": "0.000001", "completion": "0.000001"},
                    "context_length": 1000,
                },
            ]
        }
        out = collector.normalize_openrouter(payload, {"anthropic"})
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["input_usd_per_1m"], 3.0)
        self.assertEqual(out[0]["output_usd_per_1m"], 15.0)

    def test_resolve_diff_baseline_preserves_same_day_diff_on_rerun(self):
        with tempfile.TemporaryDirectory() as td:
            bfile = Path(td) / "daily_baseline.json"
            yesterday = _wrap(_sample_models(1.0, 3), "2026-12-30T00:00:00Z")
            first_run = _wrap(_sample_models(2.0, 3), "2026-12-31T01:01:00Z")
            # First run of 2026-12-31 locks yesterday as the daily baseline
            base1 = collector.resolve_diff_baseline(yesterday, today_cst="2026-12-31", baseline_file=bfile)
            self.assertEqual(base1["generated_at"], "2026-12-30T00:00:00Z")
            self.assertEqual(collector.compute_diff(base1, first_run)["changed_count"], 3)

            # Same-day rerun passes the intermediate snapshot, but baseline stays locked to yesterday
            base2 = collector.resolve_diff_baseline(first_run, today_cst="2026-12-31", baseline_file=bfile)
            self.assertEqual(base2["generated_at"], "2026-12-30T00:00:00Z")
            self.assertEqual(collector.compute_diff(base2, first_run)["changed_count"], 3)


if __name__ == "__main__":
    unittest.main()
