import unittest

import pandas as pd

from src.demo_generator import (
    generate_demo_cohort_matrix,
    generate_demo_features,
    generate_demo_orders,
    generate_demo_repurchase,
)


EXPECTED_FEATURE_COLUMNS = [
    "user_id",
    "first_purchase_date",
    "last_purchase_date",
    "active_span_days",
    "days_since_last_purchase",
    "days_since_first_purchase",
    "order_count",
    "active_days",
    "purchase_month_count",
    "total_amount",
    "avg_order_amount",
    "avg_purchase_interval_days",
]


class DemoGeneratorContractTests(unittest.TestCase):
    def test_feature_schema_and_aggregates_match_sql_contract(self):
        orders = generate_demo_orders(n_users=30, n_orders=120, seed=7)
        features = generate_demo_features(n_users=30, n_orders=120, seed=7)

        self.assertEqual(features.columns.tolist(), EXPECTED_FEATURE_COLUMNS)
        self.assertEqual(int(features["order_count"].sum()), len(orders))
        self.assertAlmostEqual(features["total_amount"].sum(), orders["net_amount"].sum(), places=2)

    def test_repurchase_data_contains_both_binary_flags(self):
        repurchase = generate_demo_repurchase(n_users=30, n_orders=120, seed=7)

        pd.testing.assert_series_equal(
            repurchase["repurchase_flag"],
            repurchase["has_second_purchase"],
            check_names=False,
        )

    def test_cohort_future_periods_are_missing(self):
        orders = generate_demo_orders(n_users=30, n_orders=120, seed=7)
        matrix = generate_demo_cohort_matrix(
            n_users=30,
            n_orders=120,
            n_periods=6,
            seed=7,
        )

        self.assertTrue((matrix["month_0_pct"] == 100).all())
        max_activity_month = orders["pay_time"].max().to_period("M")
        for cohort_month, row in matrix.iterrows():
            for offset in range(6):
                is_future = pd.Period(cohort_month, freq="M") + offset > max_activity_month
                self.assertEqual(pd.isna(row[f"month_{offset}_pct"]), is_future)


if __name__ == "__main__":
    unittest.main()
