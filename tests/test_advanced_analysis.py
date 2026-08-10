import unittest

import numpy as np
import pandas as pd

from src.advanced_analysis import (
    build_geographic_summary,
    build_repurchase_snapshot,
    score_repurchase_propensity,
    simulate_campaign_roi,
    train_repurchase_propensity_model,
)


class GeographicAnalysisTests(unittest.TestCase):
    def test_primary_region_assignment_and_metrics_are_deterministic(self):
        orders = pd.DataFrame(
            {
                "user_id": ["u1", "u1", "u2", "u2", "u3"],
                "pay_time": pd.to_datetime(
                    ["2024-01-01", "2024-02-01", "2024-01-03", "2024-01-04", "2024-01-05"]
                ),
                "amount": [100, 80, 50, 60, 40],
                "net_amount": [100, 80, 50, 0, 40],
                "quantity": [1, 1, 1, 1, 1],
                "refund_flag": [0, 0, 0, 1, 0],
                "province": ["A", "B", "B", "B", "A"],
                "city": ["a1", "b1", "b1", "b1", "a1"],
            }
        )

        result = build_geographic_summary(orders, level="province", min_users=1)
        by_region = result.set_index("region")

        # u1 has a tie, so the region of the earliest order (A) wins.
        self.assertEqual(int(by_region.loc["A", "user_count"]), 2)
        self.assertEqual(int(by_region.loc["B", "user_count"]), 1)
        self.assertEqual(float(by_region.loc["A", "repurchase_rate_pct"]), 50.0)
        self.assertEqual(float(by_region.loc["B", "refund_rate_pct"]), 50.0)
        self.assertAlmostEqual(float(result["user_share_pct"].sum()), 100.0, places=1)

    def test_mixed_timestamp_formats_are_not_dropped(self):
        orders = pd.DataFrame(
            {
                "user_id": ["u1", "u2"],
                "pay_time": ["2024-01-01 10:00:00.000", "2024-01-02 11:00:00"],
                "amount": [10, 20],
                "province": ["A", "B"],
            }
        )

        result = build_geographic_summary(orders, min_users=1)

        self.assertEqual(int(result["user_count"].sum()), 2)


class RepurchaseModelTests(unittest.TestCase):
    def _orders(self):
        rows = []
        for index in range(80):
            user = f"u{index:03d}"
            first_day = 1 + index % 20
            rows.append((user, f"2024-01-{first_day:02d}", 50 + index, 0))
            if index % 3 == 0:
                rows.append((user, "2024-02-10", 80, 0))
            # Past repeat behavior is intentionally predictive in this fixture.
            if index % 3 == 0 or index % 11 == 0:
                rows.append((user, "2024-03-15", 100, 0))
        return pd.DataFrame(
            rows,
            columns=["user_id", "pay_time", "amount", "refund_flag"],
        ).assign(
            pay_time=lambda frame: pd.to_datetime(frame["pay_time"]),
            net_amount=lambda frame: frame["amount"],
            quantity=1,
        )

    def test_snapshot_features_do_not_use_future_values(self):
        orders = self._orders()
        original = build_repurchase_snapshot(orders, "2024-02-29", "2024-03-31")
        changed = orders.copy()
        changed.loc[changed["pay_time"] >= "2024-03-01", ["amount", "net_amount"]] = 999999
        modified = build_repurchase_snapshot(changed, "2024-02-29", "2024-03-31")

        feature_columns = [
            "recency_days",
            "customer_age_days",
            "order_count",
            "active_days",
            "active_months",
            "total_net_amount",
            "avg_order_value",
            "total_quantity",
            "refund_rate",
        ]
        pd.testing.assert_frame_equal(original[feature_columns], modified[feature_columns])
        self.assertFalse(original["future_net_amount"].equals(modified["future_net_amount"]))

    def test_model_scores_and_reports_holdout_ranking_metrics(self):
        snapshot = build_repurchase_snapshot(self._orders(), "2024-02-29", "2024-03-31")
        result = train_repurchase_propensity_model(snapshot, max_iter=600, random_state=7)

        self.assertGreaterEqual(result["metrics"]["roc_auc"], 0.5)
        self.assertGreater(result["metrics"]["lift_at_top"], 1.0)
        self.assertTrue(result["scored_users"]["propensity_score"].between(0, 1).all())
        rescored = score_repurchase_propensity(snapshot, result["model"])
        np.testing.assert_allclose(
            rescored,
            result["scored_users"].sort_values("user_id")["propensity_score"].to_numpy(),
        )


class RoiScenarioTests(unittest.TestCase):
    def test_roi_increases_with_assumed_uplift_and_includes_cannibalization_cost(self):
        scored = pd.DataFrame(
            {
                "propensity_score": np.linspace(0.9, 0.1, 100),
                "repurchase_next_window": [1] * 10 + [0] * 90,
                "future_net_amount": [100] * 10 + [0] * 90,
            }
        )

        result = simulate_campaign_roi(
            scored,
            target_fraction=0.2,
            absolute_uplift_rates=[0.01, 0.03],
            average_revenue_per_conversion=100,
            gross_margin_rate=0.4,
            contact_cost_per_user=0.5,
            incentive_cost_per_conversion=5,
        )

        self.assertEqual(result["targeted_users"].tolist(), [20, 20])
        self.assertGreater(result.loc[1, "net_benefit"], result.loc[0, "net_benefit"])
        # Baseline converters also redeem the incentive, so campaign cost exceeds contact cost.
        self.assertGreater(result.loc[0, "campaign_cost"], 20 * 0.5)


if __name__ == "__main__":
    unittest.main()
