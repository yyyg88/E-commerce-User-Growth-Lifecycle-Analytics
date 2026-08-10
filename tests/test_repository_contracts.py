import unittest
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class RepositoryContractTests(unittest.TestCase):
    def test_orders_schema_defines_refund_flag(self):
        create_tables = (PROJECT_ROOT / "sql" / "01_create_tables.sql").read_text(encoding="utf-8")
        clean_orders = (PROJECT_ROOT / "sql" / "02_clean_orders.sql").read_text(encoding="utf-8")

        self.assertIn("refund_flag", create_tables)
        self.assertIn("o.refund_flag", clean_orders)

    def test_sample_import_scripts_do_not_switch_to_a_fixed_database(self):
        scripts = [
            PROJECT_ROOT / "temp" / "import_data.sql",
            PROJECT_ROOT / "temp" / "update_refund.sql",
            PROJECT_ROOT / "temp" / "update_refund_only.sql",
        ]

        for script in scripts:
            with self.subTest(script=script.name):
                sql = script.read_text(encoding="utf-8")
                self.assertNotIn("USE ecommerce_lifecycle", sql)

    def test_exported_cohort_contains_only_observable_periods(self):
        orders = pd.read_csv(PROJECT_ROOT / "data" / "clean_orders.csv")
        orders["pay_time"] = pd.to_datetime(orders["pay_time"], format="mixed")
        latest_month = orders["pay_time"].max().to_period("M")
        cohort = pd.read_csv(PROJECT_ROOT / "data" / "cohort_retention_matrix.csv")

        observable = [
            pd.Period(month, freq="M") + int(offset) <= latest_month
            for month, offset in zip(cohort["cohort_month"], cohort["month_offset"])
        ]
        self.assertTrue(all(observable))


if __name__ == "__main__":
    unittest.main()
