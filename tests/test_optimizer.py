"""Unit tests for profitability metrics, capital reallocation optimizer, and edge cases."""

from __future__ import annotations

import io
import unittest

import openpyxl
import pandas as pd

from engine.forecaster import analyze_inventory
from engine.optimizer import export_executive_report_excel, generate_reallocation_plan
from engine.processor import load_and_validate_data


class TestProfitabilityAndOptimizer(unittest.TestCase):
    def test_sample_sales_reallocation_and_excel_export(self) -> None:
        raw_df, _ = load_and_validate_data("data/sample_sales.csv")
        summary_df = analyze_inventory(raw_df)

        for col in (
            "unit_profit",
            "gross_margin_pct",
            "dead_capital",
            "stockout_profit_loss_30d",
            "capital_efficiency_score",
        ):
            self.assertIn(col, summary_df.columns)

        plan_30 = generate_reallocation_plan(summary_df, liquidation_discount_pct=30)
        plan_60 = generate_reallocation_plan(summary_df, liquidation_discount_pct=60)

        self.assertGreater(plan_30["total_dead_capital"], 0)
        self.assertGreater(plan_30["total_recoverable_cash"], 0)
        self.assertGreater(plan_30["total_allocated_budget"], 0)
        self.assertGreater(plan_30["net_additional_gross_profit_30d"], 0)
        self.assertGreater(plan_30["roi_pct"], 0)
        # Higher discount yields <= recoverable cash than lower discount
        self.assertLessEqual(
            plan_60["total_recoverable_cash"], plan_30["total_recoverable_cash"]
        )

        # Verify multi-sheet Excel output
        xlsx_bytes = export_executive_report_excel(plan_30)
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
        self.assertEqual(
            wb.sheetnames,
            ["Yönetici Özeti", "Tasfiye_Olu_Stoklar", "Oncelikli_Kritik_Urunler"],
        )

    def test_zero_cost_zero_price_and_negative_margin_edge_cases(self) -> None:
        df = pd.DataFrame(
            [
                # Zero selling price & zero unit cost -> must not raise ZeroDivisionError
                {
                    "date": pd.Timestamp("2026-12-12"),
                    "sku": "FREE-01",
                    "product_name": "Bedelsiz Numune",
                    "category": "Genel",
                    "units_sold": 5,
                    "current_stock": 1,
                    "unit_cost": 0.0,
                    "selling_price": 0.0,
                    "lead_time_days": 7,
                },
                # Negative margin critical SKU -> excluded from profitable target pool
                {
                    "date": pd.Timestamp("2026-12-12"),
                    "sku": "LOSS-01",
                    "product_name": "Zararına Ürün",
                    "category": "Genel",
                    "units_sold": 10,
                    "current_stock": 1,
                    "unit_cost": 200.0,
                    "selling_price": 150.0,
                    "lead_time_days": 7,
                },
                # Overstock DOI > 120 -> included in dead_capital
                {
                    "date": pd.Timestamp("2026-12-12"),
                    "sku": "SLOW-01",
                    "product_name": "Çok Yavaş Ürün",
                    "category": "Genel",
                    "units_sold": 1,
                    "current_stock": 200,
                    "unit_cost": 50.0,
                    "selling_price": 100.0,
                    "lead_time_days": 7,
                },
            ]
        )

        summary_df = analyze_inventory(df)
        free_row = summary_df[summary_df["sku"] == "FREE-01"].iloc[0]
        self.assertEqual(float(free_row["gross_margin_pct"]), 0.0)
        self.assertEqual(float(free_row["capital_efficiency_score"]), 0.0)

        loss_row = summary_df[summary_df["sku"] == "LOSS-01"].iloc[0]
        self.assertLess(float(loss_row["unit_profit"]), 0.0)
        self.assertEqual(float(loss_row["stockout_profit_loss_30d"]), 0.0)

        slow_row = summary_df[summary_df["sku"] == "SLOW-01"].iloc[0]
        self.assertGreater(float(slow_row["days_of_inventory"]), 120.0)
        self.assertEqual(float(slow_row["dead_capital"]), 10000.0)

        plan = generate_reallocation_plan(summary_df, liquidation_discount_pct=30)
        self.assertEqual(len(plan["source_df"]), 1)
        # Negative margin SKU must NOT be in target_df
        self.assertTrue(plan["target_df"].empty)
        self.assertEqual(plan["roi_pct"], 0.0)

    def test_priority_allocation_by_capital_efficiency_score(self) -> None:
        synthetic = pd.DataFrame(
            [
                {
                    "sku": "DEAD-1",
                    "product_name": "Ölü Ürün",
                    "category": "Genel",
                    "status": "Ölü Stok Riski",
                    "current_stock": 10,
                    "unit_cost": 100.0,
                    "selling_price": 200.0,
                    "unit_profit": 100.0,
                    "gross_margin_pct": 50.0,
                    "daily_avg_sales": 0.0,
                    "days_of_inventory": 999.0,
                    "suggested_order_qty": 0,
                    "dead_capital": 1000.0,
                    "stockout_profit_loss_30d": 0.0,
                    "capital_efficiency_score": 0.0,
                },
                # Lower efficiency critical item
                {
                    "sku": "CRIT-LOW",
                    "product_name": "Düşük Verimli Kritik",
                    "category": "Genel",
                    "status": "Kritik (Acil Sipariş)",
                    "current_stock": 1,
                    "unit_cost": 100.0,
                    "selling_price": 120.0,
                    "unit_profit": 20.0,
                    "gross_margin_pct": 16.7,
                    "daily_avg_sales": 2.0,
                    "days_of_inventory": 0.5,
                    "suggested_order_qty": 10,
                    "dead_capital": 0.0,
                    "stockout_profit_loss_30d": 1180.0,
                    "capital_efficiency_score": 0.4,
                },
                # Higher efficiency critical item
                {
                    "sku": "CRIT-HIGH",
                    "product_name": "Yüksek Verimli Kritik",
                    "category": "Genel",
                    "status": "Kritik (Acil Sipariş)",
                    "current_stock": 1,
                    "unit_cost": 100.0,
                    "selling_price": 200.0,
                    "unit_profit": 100.0,
                    "gross_margin_pct": 50.0,
                    "daily_avg_sales": 5.0,
                    "days_of_inventory": 0.2,
                    "suggested_order_qty": 8,
                    "dead_capital": 0.0,
                    "stockout_profit_loss_30d": 14900.0,
                    "capital_efficiency_score": 5.0,
                },
            ]
        )

        # At 30% discount: liquidation_price = 140 > cost 100 -> recoverable = 10 * 100 = 1000 TL
        plan = generate_reallocation_plan(synthetic, liquidation_discount_pct=30)
        self.assertEqual(plan["total_recoverable_cash"], 1000.0)

        target = plan["target_df"]
        self.assertEqual(target.iloc[0]["sku"], "CRIT-HIGH")
        self.assertEqual(int(target.iloc[0]["funded_qty"]), 8)  # 800 TL used
        self.assertEqual(target.iloc[1]["sku"], "CRIT-LOW")
        self.assertEqual(int(target.iloc[1]["funded_qty"]), 2)  # remaining 200 TL buys 2 units
        self.assertEqual(plan["total_allocated_budget"], 1000.0)
        # Profit = 8*100 + 2*20 = 840 TL -> ROI = 84.0%
        self.assertEqual(plan["net_additional_gross_profit_30d"], 840.0)
        self.assertEqual(plan["roi_pct"], 84.0)


if __name__ == "__main__":
    unittest.main()
