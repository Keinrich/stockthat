"""Unit tests for Turkish column auto-detection, template JSON, and messy data cleaning."""

from __future__ import annotations

import unittest
import pandas as pd

from engine.forecaster import analyze_inventory
from engine.mapper import (
    auto_detect_columns,
    export_mapping_template,
    import_mapping_template,
    normalize_column_name,
    validate_mapping,
)
from engine.processor import DataValidationError, process_mapped_data


class TestColumnMapperAndProcessor(unittest.TestCase):
    def test_turkish_normalization(self) -> None:
        self.assertEqual(normalize_column_name("İşlem Tarihi"), "islem_tarihi")
        self.assertEqual(normalize_column_name("Ürün Adı"), "urun_adi")
        self.assertEqual(normalize_column_name("Alış Fiyatı (₺)"), "alis_fiyati")
        self.assertEqual(normalize_column_name("Satılan Adet"), "satilan_adet")

    def test_auto_detect_turkish_columns_no_collision(self) -> None:
        cols = [
            "Barkod",
            "Ürün Adı",
            "İşlem Tarihi",
            "Satılan Adet",
            "Depo Stok",
            "Alış Fiyatı",
        ]
        detected = auto_detect_columns(cols)

        self.assertEqual(detected["sku"], "Barkod")
        self.assertEqual(detected["product_name"], "Ürün Adı")
        self.assertEqual(detected["date"], "İşlem Tarihi")
        self.assertEqual(detected["units_sold"], "Satılan Adet")
        self.assertEqual(detected["current_stock"], "Depo Stok")
        self.assertEqual(detected["unit_cost"], "Alış Fiyatı")

        # Absent optional fields should remain None
        self.assertIsNone(detected["category"])
        self.assertIsNone(detected["selling_price"])
        self.assertIsNone(detected["lead_time_days"])

        # Ensure no column is assigned to multiple fields
        assigned = [v for v in detected.values() if v is not None]
        self.assertEqual(len(assigned), len(set(assigned)))
        self.assertEqual(validate_mapping(detected, cols), [])

    def test_messy_turkish_data_cleaning_and_deduplication(self) -> None:
        raw_df = pd.DataFrame(
            [
                # Two receipt rows on the same date & SKU: units_sold should sum (4+6=10), stock should take last (40)
                {
                    "Barkod": "8690001",
                    "Ürün Adı": "Bluetooth Kulaklık",
                    "İşlem Tarihi": "05.12.2026",
                    "Satılan Adet": "4 adet",
                    "Depo Stok": "46",
                    "Alış Fiyatı": "₺1.250,50",
                },
                {
                    "Barkod": " 8690001 ",
                    "Ürün Adı": "Bluetooth Kulaklık",
                    "İşlem Tarihi": "05/12/2026",
                    "Satılan Adet": "6",
                    "Depo Stok": "40",
                    "Alış Fiyatı": "1.250,50 TL",
                },
                # Different date format (ISO) + US currency style
                {
                    "Barkod": "8690002",
                    "Ürün Adı": "Pamuk Tişört",
                    "İşlem Tarihi": "2026-12-06",
                    "Satılan Adet": "3",
                    "Depo Stok": "1.200,00",
                    "Alış Fiyatı": "$149.90",
                },
                # Negative units_sold should clamp to 0
                {
                    "Barkod": "8690002",
                    "Ürün Adı": "Pamuk Tişört",
                    "İşlem Tarihi": "07.12.2026",
                    "Satılan Adet": "-2",
                    "Depo Stok": "1200",
                    "Alış Fiyatı": "150,00",
                },
                # Invalid date row should be dropped
                {
                    "Barkod": "8690003",
                    "Ürün Adı": "Bozuk Tarihli Ürün",
                    "İşlem Tarihi": "gecersiz_tarih",
                    "Satılan Adet": "5",
                    "Depo Stok": "20",
                    "Alış Fiyatı": "80 TL",
                },
            ]
        )

        mapping = auto_detect_columns(raw_df.columns)
        defaults = {
            "category": "Genel",
            "unit_cost": 100.0,
            "selling_price": 199.0,
            "lead_time_days": 9,
        }
        clean_df, report = process_mapped_data(raw_df, mapping, defaults=defaults)

        self.assertEqual(report["rows_raw"], 5)
        self.assertEqual(report["dropped_invalid_dates"], 1)
        self.assertEqual(report["duplicate_rows_merged"], 1)
        self.assertEqual(report["rows_clean"], 3)
        self.assertEqual(report["sku_count"], 2)

        # Verify summed sales and 'last' current_stock for 8690001 on 2026-12-05
        row_1 = clean_df[
            (clean_df["sku"] == "8690001")
            & (clean_df["date"] == pd.Timestamp("2026-12-05"))
        ].iloc[0]
        self.assertEqual(float(row_1["units_sold"]), 10.0)
        self.assertEqual(float(row_1["current_stock"]), 40.0)
        self.assertAlmostEqual(float(row_1["unit_cost"]), 1250.50, places=2)
        self.assertEqual(row_1["category"], "Genel")
        self.assertAlmostEqual(float(row_1["selling_price"]), 199.0, places=2)
        self.assertEqual(int(row_1["lead_time_days"]), 9)

        # Verify US currency parsing and ISO date parsing on 8690002
        row_2 = clean_df[
            (clean_df["sku"] == "8690002")
            & (clean_df["date"] == pd.Timestamp("2026-12-06"))
        ].iloc[0]
        self.assertAlmostEqual(float(row_2["unit_cost"]), 149.90, places=2)
        self.assertEqual(float(row_2["current_stock"]), 1200.0)

        # Verify negative sales clamped to 0
        row_3 = clean_df[
            (clean_df["sku"] == "8690002")
            & (clean_df["date"] == pd.Timestamp("2026-12-07"))
        ].iloc[0]
        self.assertEqual(float(row_3["units_sold"]), 0.0)

        # Verify end-to-end compatibility with forecasting engine
        summary_df = analyze_inventory(clean_df)
        self.assertEqual(len(summary_df), 2)

    def test_missing_product_name_copies_sku(self) -> None:
        raw_df = pd.DataFrame(
            [
                {
                    "İşlem Tarihi": "10.12.2026",
                    "Barkod": "BRK-991",
                    "Satılan Adet": "5",
                    "Depo Stok": "25",
                }
            ]
        )
        mapping = auto_detect_columns(raw_df.columns)
        self.assertIsNone(mapping["product_name"])

        clean_df, _ = process_mapped_data(raw_df, mapping)
        self.assertEqual(clean_df.iloc[0]["product_name"], "BRK-991")
        self.assertEqual(clean_df.iloc[0]["category"], "Genel")
        self.assertEqual(float(clean_df.iloc[0]["unit_cost"]), 100.0)
        self.assertEqual(float(clean_df.iloc[0]["selling_price"]), 150.0)
        self.assertEqual(int(clean_df.iloc[0]["lead_time_days"]), 7)

    def test_template_export_and_import(self) -> None:
        cols = ["Barkod", "İşlem Tarihi", "Satılan Adet", "Depo Stok", "Alış Fiyatı"]
        mapping = auto_detect_columns(cols)
        defaults = {
            "category": "Elektronik",
            "unit_cost": 120.0,
            "selling_price": 250.0,
            "lead_time_days": 10,
        }
        tpl_json = export_mapping_template(mapping, defaults)

        # Import against a file missing "Alış Fiyatı"
        new_cols = ["Barkod", "İşlem Tarihi", "Satılan Adet", "Depo Stok"]
        restored_map, restored_defaults, warnings = import_mapping_template(
            tpl_json, new_cols
        )

        self.assertEqual(restored_map["sku"], "Barkod")
        self.assertIsNone(restored_map["unit_cost"])
        self.assertEqual(restored_defaults["selling_price"], 250.0)
        self.assertEqual(restored_defaults["lead_time_days"], 10)
        self.assertEqual(len(warnings), 1)

    def test_missing_required_column_raises_validation_error(self) -> None:
        raw_df = pd.DataFrame([{"Barkod": "A1", "İşlem Tarihi": "10.12.2026"}])
        mapping = auto_detect_columns(raw_df.columns)
        with self.assertRaises(DataValidationError):
            process_mapped_data(raw_df, mapping)

    def test_auto_detect_urun_basligi_trendyol_ikas(self) -> None:
        cols = ["Barkod", "Ürün Başlığı", "Sipariş Tarihi", "Satış Adedi", "Kalan Stok"]
        detected = auto_detect_columns(cols)
        self.assertEqual(detected["product_name"], "Ürün Başlığı")

        cols_short = ["Barkod", "Başlık", "Tarih", "Adet", "Stok"]
        detected_short = auto_detect_columns(cols_short)
        self.assertEqual(detected_short["product_name"], "Başlık")


if __name__ == "__main__":
    unittest.main()
