import unittest

import pandas as pd

from src.analysis import (
    summarize_customer_value_segments,
    summarize_purchase_interval_distribution,
    summarize_purchase_frequency,
    summarize_second_purchase_rate,
)


class AnalysisSummaryTests(unittest.TestCase):
    def test_purchase_frequency_includes_boundaries(self):
        features = pd.DataFrame({"order_count": [1, 2, 3, 4, 5, 6, 10, 11]})

        result = summarize_purchase_frequency(features)

        self.assertEqual(
            result.to_dict(),
            {"1次": 1, "2次": 1, "3-5次": 3, "6-10次": 2, ">10次": 1},
        )
        self.assertEqual(int(result.sum()), len(features))

    def test_customer_value_segments_include_zero_and_left_boundaries(self):
        features = pd.DataFrame({"total_amount": [0, 99.9, 100, 499.9, 500, 1000, 5000]})

        result = summarize_customer_value_segments(features)

        self.assertEqual(
            result["user_count"].astype(int).to_dict(),
            {"<100": 2, "100-500": 2, "500-1K": 1, "1K-5K": 1, ">5K": 1},
        )
        self.assertEqual(int(result["user_count"].sum()), len(features))

    def test_second_purchase_rate_uses_explicit_binary_flag(self):
        repurchase = pd.DataFrame({"has_second_purchase": [0, 1, 1, None]})

        result = summarize_second_purchase_rate(repurchase)

        self.assertEqual(result["second_purchase_users"], 2)
        self.assertEqual(result["rate_pct"], 50.0)

    def test_second_purchase_rate_rejects_invalid_flags(self):
        repurchase = pd.DataFrame({"has_second_purchase": [0, 2]})

        with self.assertRaises(ValueError):
            summarize_second_purchase_rate(repurchase)

    def test_purchase_interval_distribution_uses_repurchase_users_only(self):
        repurchase = pd.DataFrame({
            "purchase_interval_group": ["仅购买1次", "仅购买1次", "≤7天", "8-30天"]
        })

        result = summarize_purchase_interval_distribution(repurchase)

        self.assertEqual(result["user_count"].to_dict(), {"≤7天": 1, "8-30天": 1})
        self.assertEqual(result["pct"].to_dict(), {"≤7天": 50.0, "8-30天": 50.0})


if __name__ == "__main__":
    unittest.main()
