"""Capital reallocation engine: liquidate dead stock to fund high-margin critical SKUs."""

from __future__ import annotations

import io
from typing import Any

import pandas as pd


def generate_reallocation_plan(
    df: pd.DataFrame,
    liquidation_discount_pct: float = 30.0,
) -> dict[str, Any]:
    """
    Build a capital reallocation plan shifting cash locked in dead/slow-moving
    inventory toward high-margin critical stock-out SKUs.

    Parameters
    ----------
    df : pd.DataFrame
        SKU summary dataframe produced by `engine.forecaster.analyze_inventory`.
    liquidation_discount_pct : float
        Discount rate (%) applied to selling_price when liquidating dead stock.
    """
    discount_clamped = max(0.0, min(95.0, float(liquidation_discount_pct)))

    if df.empty:
        return {
            "source_df": pd.DataFrame(),
            "target_df": pd.DataFrame(),
            "liquidation_discount_pct": discount_clamped,
            "total_stockout_profit_loss_30d": 0.0,
            "total_dead_capital": 0.0,
            "total_recoverable_cash": 0.0,
            "total_liquidation_discount_loss": 0.0,
            "total_required_budget": 0.0,
            "total_allocated_budget": 0.0,
            "unused_cash": 0.0,
            "net_additional_gross_profit_30d": 0.0,
            "roi_pct": 0.0,
            "funded_units_total": 0,
            "requested_units_total": 0,
            "funded_sku_count": 0,
        }

    total_stockout_profit_loss_30d = float(
        df["stockout_profit_loss_30d"].clip(lower=0.0).sum()
    )

    # --- 1. SOURCE POOL: Dead/Excess Capital (dead_capital > 0) ---
    source_df = df[df["dead_capital"] > 0].copy()
    if not source_df.empty:
        source_df = source_df.sort_values(
            by=["dead_capital", "days_of_inventory"],
            ascending=[False, False],
        ).reset_index(drop=True)

        source_df["liquidation_price"] = (
            source_df["selling_price"].clip(lower=0.0)
            * (1.0 - (discount_clamped / 100.0))
        ).round(2)

        effective_unit_cash = source_df[["liquidation_price", "unit_cost"]].min(axis=1).clip(lower=0.0)
        source_df["recoverable_cash"] = (
            source_df["current_stock"].clip(lower=0.0) * effective_unit_cash
        ).round(2)
        source_df["liquidation_loss"] = (
            (source_df["dead_capital"] - source_df["recoverable_cash"]).clip(lower=0.0)
        ).round(2)
    else:
        source_df = pd.DataFrame(
            columns=list(df.columns)
            + ["liquidation_price", "recoverable_cash", "liquidation_loss"]
        )

    total_dead_capital = float(source_df["dead_capital"].sum()) if not source_df.empty else 0.0
    total_recoverable_cash = (
        float(source_df["recoverable_cash"].sum()) if not source_df.empty else 0.0
    )
    total_liquidation_discount_loss = max(0.0, total_dead_capital - total_recoverable_cash)

    # --- 2. TARGET POOL: Profitable Critical SKUs ---
    target_df = df[
        (df["status"] == "Kritik (Acil Sipariş)")
        & (df["unit_profit"] > 0)
        & (df["suggested_order_qty"] > 0)
    ].copy()

    if not target_df.empty:
        target_df = target_df.sort_values(
            by=["capital_efficiency_score", "gross_margin_pct"],
            ascending=[False, False],
        ).reset_index(drop=True)

        target_df["required_budget"] = (
            target_df["suggested_order_qty"].clip(lower=0)
            * target_df["unit_cost"].clip(lower=0.0)
        ).round(2)
        target_df["expected_gross_profit"] = (
            target_df["suggested_order_qty"].clip(lower=0)
            * target_df["unit_profit"].clip(lower=0.0)
        ).round(2)

        # --- 3. GREEDY CAPITAL ALLOCATION ---
        remaining_cash = total_recoverable_cash
        funded_qtys: list[int] = []
        allocated_budgets: list[float] = []
        funded_profits: list[float] = []
        coverage_pcts: list[float] = []
        funding_statuses: list[str] = []

        for _, row in target_df.iterrows():
            req_qty = int(max(0, row["suggested_order_qty"]))
            u_cost = float(max(0.0, row["unit_cost"]))
            u_profit = float(max(0.0, row["unit_profit"]))
            req_budget = float(row["required_budget"])

            if req_qty == 0:
                funded_qty = 0
                alloc = 0.0
            elif u_cost <= 0.0:
                # Zero-cost guard: cannot divide by 0; no budget consumed
                funded_qty = req_qty
                alloc = 0.0
            elif remaining_cash >= req_budget:
                funded_qty = req_qty
                alloc = req_budget
            elif remaining_cash >= u_cost:
                funded_qty = int(remaining_cash // u_cost)
                funded_qty = min(funded_qty, req_qty)
                alloc = float(funded_qty * u_cost)
            else:
                funded_qty = 0
                alloc = 0.0

            remaining_cash = max(0.0, remaining_cash - alloc)
            funded_profit = float(funded_qty * u_profit)
            coverage = (funded_qty / req_qty * 100.0) if req_qty > 0 else 0.0

            if funded_qty >= req_qty and req_qty > 0:
                f_status = "Tam Karşılandı"
            elif funded_qty > 0:
                f_status = "Kısmi Karşılandı"
            else:
                f_status = "Bütçe Yetersiz"

            funded_qtys.append(funded_qty)
            allocated_budgets.append(round(alloc, 2))
            funded_profits.append(round(funded_profit, 2))
            coverage_pcts.append(round(coverage, 1))
            funding_statuses.append(f_status)

        target_df["funded_qty"] = funded_qtys
        target_df["allocated_budget"] = allocated_budgets
        target_df["funded_gross_profit"] = funded_profits
        target_df["funding_coverage_pct"] = coverage_pcts
        target_df["funding_status"] = funding_statuses
    else:
        target_df = pd.DataFrame(
            columns=list(df.columns)
            + [
                "required_budget",
                "expected_gross_profit",
                "funded_qty",
                "allocated_budget",
                "funded_gross_profit",
                "funding_coverage_pct",
                "funding_status",
            ]
        )

    total_required_budget = (
        float(target_df["required_budget"].sum()) if not target_df.empty else 0.0
    )
    total_allocated_budget = (
        float(target_df["allocated_budget"].sum()) if not target_df.empty else 0.0
    )
    unused_cash = max(0.0, total_recoverable_cash - total_allocated_budget)
    net_additional_gross_profit_30d = (
        float(target_df["funded_gross_profit"].sum()) if not target_df.empty else 0.0
    )
    roi_pct = (
        (net_additional_gross_profit_30d / total_allocated_budget) * 100.0
        if total_allocated_budget > 0
        else 0.0
    )
    funded_units_total = (
        int(target_df["funded_qty"].sum()) if not target_df.empty else 0
    )
    requested_units_total = (
        int(target_df["suggested_order_qty"].sum()) if not target_df.empty else 0
    )
    funded_sku_count = (
        int((target_df["funded_qty"] > 0).sum()) if not target_df.empty else 0
    )

    return {
        "source_df": source_df,
        "target_df": target_df,
        "liquidation_discount_pct": discount_clamped,
        "total_stockout_profit_loss_30d": round(total_stockout_profit_loss_30d, 2),
        "total_dead_capital": round(total_dead_capital, 2),
        "total_recoverable_cash": round(total_recoverable_cash, 2),
        "total_liquidation_discount_loss": round(total_liquidation_discount_loss, 2),
        "total_required_budget": round(total_required_budget, 2),
        "total_allocated_budget": round(total_allocated_budget, 2),
        "unused_cash": round(unused_cash, 2),
        "net_additional_gross_profit_30d": round(net_additional_gross_profit_30d, 2),
        "roi_pct": round(roi_pct, 1),
        "funded_units_total": funded_units_total,
        "requested_units_total": requested_units_total,
        "funded_sku_count": funded_sku_count,
    }


def export_executive_report_excel(plan: dict[str, Any]) -> bytes:
    """
    Export the Capital Reallocation Executive Summary, Source Dead Stock Pool,
    and Target Critical Order Pool into a multi-sheet `.xlsx` workbook.
    """
    summary_rows = [
        ("Tasfiye İndirim Oranı (%)", plan["liquidation_discount_pct"]),
        (
            "Stoksuz Kalma Nedeniyle Kaçacak 30 Günlük Brüt Kâr (TL)",
            plan["total_stockout_profit_loss_30d"],
        ),
        ("Ölü / Atıl Stokta Bağlı Toplam Sermaye (TL)", plan["total_dead_capital"]),
        ("Tasfiye İskonto Kaybı (TL)", plan["total_liquidation_discount_loss"]),
        ("Ölü Stoktan Kurtarılabilir Nakit Havuzu (TL)", plan["total_recoverable_cash"]),
        ("Kritik Siparişler İçin Toplam İhtiyaç Bütçesi (TL)", plan["total_required_budget"]),
        ("Kritik Ürünlere Aktarılan Sipariş Bütçesi (TL)", plan["total_allocated_budget"]),
        ("Aktarım Sonrası Kalan Nakit (TL)", plan["unused_cash"]),
        (
            "Sermaye Kaydırma Sonrası 30 Günlük Ek Brüt Kâr (TL)",
            plan["net_additional_gross_profit_30d"],
        ),
        ("Yatırım Getirisi - ROI (%)", plan["roi_pct"]),
        ("Finanse Edilen Kritik SKU Sayısı", plan["funded_sku_count"]),
        ("Finanse Edilen Sipariş Adedi", plan["funded_units_total"]),
    ]
    summary_df = pd.DataFrame(summary_rows, columns=["Metrik", "Değer"])

    src = plan["source_df"]
    if not src.empty:
        src_export = src[
            [
                "sku",
                "product_name",
                "category",
                "status",
                "current_stock",
                "days_of_inventory",
                "unit_cost",
                "selling_price",
                "dead_capital",
                "liquidation_price",
                "recoverable_cash",
                "liquidation_loss",
            ]
        ].rename(
            columns={
                "sku": "SKU",
                "product_name": "Ürün Adı",
                "category": "Kategori",
                "status": "Durum",
                "current_stock": "Mevcut Stok",
                "days_of_inventory": "Stok Ömrü (Gün)",
                "unit_cost": "Birim Maliyet (TL)",
                "selling_price": "Liste Satış Fiyatı (TL)",
                "dead_capital": "Bağlı Maliyet (TL)",
                "liquidation_price": "Önerilen Kampanya Fiyatı (TL)",
                "recoverable_cash": "Kurtarılacak Nakit (TL)",
                "liquidation_loss": "Tasfiye İskonto Farkı (TL)",
            }
        )
    else:
        src_export = pd.DataFrame(
            columns=["SKU", "Ürün Adı", "Bağlı Maliyet (TL)", "Kurtarılacak Nakit (TL)"]
        )

    tgt = plan["target_df"]
    if not tgt.empty:
        tgt_export = tgt[
            [
                "sku",
                "product_name",
                "category",
                "gross_margin_pct",
                "capital_efficiency_score",
                "suggested_order_qty",
                "funded_qty",
                "funding_status",
                "required_budget",
                "allocated_budget",
                "expected_gross_profit",
                "funded_gross_profit",
            ]
        ].rename(
            columns={
                "sku": "SKU",
                "product_name": "Ürün Adı",
                "category": "Kategori",
                "gross_margin_pct": "Kâr Marjı (%)",
                "capital_efficiency_score": "Sermaye Verimlilik Skoru",
                "suggested_order_qty": "Önerilen Sipariş Adedi",
                "funded_qty": "Finanse Edilen Adet",
                "funding_status": "Bütçe Durumu",
                "required_budget": "Gereken Bütçe (TL)",
                "allocated_budget": "Ayrılan Bütçe (TL)",
                "expected_gross_profit": "Hedef 30G Brüt Kâr (TL)",
                "funded_gross_profit": "Beklenen 30G Ek Kâr (TL)",
            }
        )
    else:
        tgt_export = pd.DataFrame(
            columns=["SKU", "Ürün Adı", "Kâr Marjı (%)", "Sipariş Adedi", "Gereken Bütçe (TL)"]
        )

    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Yönetici Özeti", index=False)
        src_export.to_excel(writer, sheet_name="Tasfiye_Olu_Stoklar", index=False)
        tgt_export.to_excel(writer, sheet_name="Oncelikli_Kritik_Urunler", index=False)

    buffer.seek(0)
    return buffer.getvalue()
