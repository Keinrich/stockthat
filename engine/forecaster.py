"""Inventory health metrics, stock-out/dead-stock detection, and demand forecasting."""

from __future__ import annotations

import numpy as np
import pandas as pd


STATUS_ORDER: dict[str, int] = {
    "Kritik (Acil Sipariş)": 0,
    "Ölü Stok Riski": 1,
    "Fazla Stok": 2,
    "Sağlıklı": 3,
}

SERVICE_LEVEL_Z: float = 1.65  # 95% service level


def _compute_sku_metrics(
    sku_df: pd.DataFrame,
    full_date_index: pd.DatetimeIndex,
    ref_date: pd.Timestamp,
    demand_multiplier: float,
) -> dict[str, object]:
    """Compute inventory KPIs, ROP, DOI, suggested order qty, and status for one SKU."""
    latest_row = sku_df.iloc[-1]

    # Reindex to continuous daily calendar so zero-sale days are properly represented
    daily_series = (
        sku_df.set_index("date")["units_sold"]
        .reindex(full_date_index, fill_value=0.0)
        .astype(float)
    )

    total_days = len(daily_series)
    last_7_start = ref_date - pd.Timedelta(days=6)
    prev_23_start = ref_date - pd.Timedelta(days=29)
    prev_23_end = ref_date - pd.Timedelta(days=7)
    last_45_start = ref_date - pd.Timedelta(days=44)

    last_7_series = daily_series.loc[daily_series.index >= last_7_start]
    prev_23_series = daily_series.loc[
        (daily_series.index >= prev_23_start) & (daily_series.index <= prev_23_end)
    ]

    last_7_avg = float(last_7_series.sum()) / max(min(7, total_days), 1)
    if len(prev_23_series) > 0:
        prev_23_denom = min(23, max(total_days - 7, 1))
        prev_23_avg = float(prev_23_series.sum()) / prev_23_denom
    else:
        prev_23_avg = last_7_avg

    base_daily_avg_sales = (0.50 * last_7_avg) + (0.50 * prev_23_avg)
    base_std_dev = float(daily_series.std(ddof=1)) if total_days > 1 else 0.0

    daily_avg_sales = base_daily_avg_sales * demand_multiplier
    sales_std_dev = base_std_dev * demand_multiplier

    lead_time_days = int(latest_row["lead_time_days"])
    current_stock = float(latest_row["current_stock"])
    unit_cost = float(latest_row["unit_cost"])
    selling_price = float(latest_row["selling_price"])

    safety_stock = SERVICE_LEVEL_Z * sales_std_dev * float(np.sqrt(lead_time_days))
    reorder_point = (daily_avg_sales * lead_time_days) + safety_stock

    if daily_avg_sales > 0:
        days_of_inventory = current_stock / daily_avg_sales
    else:
        days_of_inventory = 999.0

    sales_last_45_days = float(
        daily_series.loc[daily_series.index >= last_45_start].sum()
    )
    sales_last_30_days = float(
        daily_series.loc[daily_series.index >= prev_23_start].sum()
    )
    sales_total_180d = float(daily_series.sum())

    # Classification rules:
    # Check dead stock before ROP so dormant items with historical variance aren't flagged for reorder.
    if sales_last_45_days == 0 and current_stock > 0:
        status = "Ölü Stok Riski"
        suggested_order_qty = 0
    elif current_stock <= reorder_point:
        status = "Kritik (Acil Sipariş)"
        target_stock = (daily_avg_sales * 30.0) + safety_stock
        suggested_order_qty = int(np.ceil(max(0.0, target_stock - current_stock)))
    elif days_of_inventory > 90.0:
        status = "Fazla Stok"
        suggested_order_qty = 0
    else:
        status = "Sağlıklı"
        suggested_order_qty = 0

    stock_value_cost = current_stock * unit_cost
    dead_stock_capital = stock_value_cost if status == "Ölü Stok Riski" else 0.0
    expected_30d_revenue = daily_avg_sales * 30.0 * selling_price
    suggested_order_cost = suggested_order_qty * unit_cost

    # Profitability & capital efficiency metrics
    unit_profit = selling_price - unit_cost
    gross_margin_pct = (
        ((selling_price - unit_cost) / selling_price) * 100.0
        if selling_price > 0
        else 0.0
    )
    dead_capital = (
        stock_value_cost
        if (status == "Ölü Stok Riski" or days_of_inventory > 120.0)
        else 0.0
    )
    unmet_30d_units = max(0.0, (daily_avg_sales * 30.0) - current_stock)
    stockout_profit_loss_30d = unmet_30d_units * max(0.0, unit_profit)
    capital_efficiency_score = (daily_avg_sales * unit_profit) / max(unit_cost, 1.0)

    return {
        "sku": str(latest_row["sku"]),
        "product_name": str(latest_row["product_name"]),
        "category": str(latest_row["category"]),
        "current_stock": int(round(current_stock)),
        "unit_cost": round(unit_cost, 2),
        "selling_price": round(selling_price, 2),
        "unit_profit": round(unit_profit, 2),
        "gross_margin_pct": round(gross_margin_pct, 1),
        "lead_time_days": lead_time_days,
        "daily_avg_sales": round(daily_avg_sales, 2),
        "sales_std_dev": round(sales_std_dev, 2),
        "safety_stock": round(safety_stock, 1),
        "reorder_point": round(reorder_point, 1),
        "days_of_inventory": round(min(days_of_inventory, 999.0), 1),
        "suggested_order_qty": suggested_order_qty,
        "suggested_order_cost": round(suggested_order_cost, 2),
        "stock_value_cost": round(stock_value_cost, 2),
        "dead_stock_capital": round(dead_stock_capital, 2),
        "dead_capital": round(dead_capital, 2),
        "stockout_profit_loss_30d": round(stockout_profit_loss_30d, 2),
        "capital_efficiency_score": round(capital_efficiency_score, 4),
        "expected_30d_revenue": round(expected_30d_revenue, 2),
        "sales_last_30_days": int(round(sales_last_30_days)),
        "sales_last_45_days": int(round(sales_last_45_days)),
        "sales_total_period": int(round(sales_total_180d)),
        "status": status,
        "status_priority": STATUS_ORDER[status],
    }


def analyze_inventory(
    df: pd.DataFrame,
    demand_change_pct: float = 0.0,
) -> pd.DataFrame:
    """
    Analyze all SKUs in the cleaned daily sales dataframe.

    Parameters
    ----------
    df : pd.DataFrame
        Validated daily sales dataframe from `load_and_validate_data`.
    demand_change_pct : float
        Percentage demand adjustment for scenario simulation (-30 to +100).
    """
    if df.empty:
        return pd.DataFrame()

    demand_multiplier = max(0.0, 1.0 + (demand_change_pct / 100.0))
    min_date = df["date"].min()
    ref_date = df["date"].max()
    full_date_index = pd.date_range(start=min_date, end=ref_date, freq="D")

    records = [
        _compute_sku_metrics(
            sku_df=group,
            full_date_index=full_date_index,
            ref_date=ref_date,
            demand_multiplier=demand_multiplier,
        )
        for _, group in df.groupby("sku", sort=False)
    ]

    summary_df = pd.DataFrame(records)
    summary_df = summary_df.sort_values(
        by=["status_priority", "days_of_inventory", "suggested_order_qty"],
        ascending=[True, True, False],
    ).reset_index(drop=True)
    return summary_df


def generate_sku_forecast_series(
    df: pd.DataFrame,
    sku: str,
    daily_avg_sales: float,
    sales_std_dev: float,
    forecast_days: int = 30,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Build historical daily sales + 7-day moving average and a 30-day forward forecast
    with a 95% prediction band for a selected SKU.
    """
    min_date = df["date"].min()
    ref_date = df["date"].max()
    full_date_index = pd.date_range(start=min_date, end=ref_date, freq="D")

    sku_df = df[df["sku"] == sku]
    hist_series = (
        sku_df.set_index("date")["units_sold"]
        .reindex(full_date_index, fill_value=0.0)
        .astype(float)
    )

    history_df = pd.DataFrame(
        {
            "date": full_date_index,
            "units_sold": hist_series.values,
        }
    )
    history_df["rolling_7d_avg"] = (
        history_df["units_sold"].rolling(window=7, min_periods=1).mean()
    )

    # Estimate subtle day-of-week profile from history when SKU is active
    if hist_series.sum() > 0 and daily_avg_sales > 0:
        dow_means = history_df.groupby(history_df["date"].dt.dayofweek)["units_sold"].mean()
        overall_mean = float(dow_means.mean())
        if overall_mean > 0:
            dow_factors = (dow_means / overall_mean).clip(0.7, 1.35).to_dict()
        else:
            dow_factors = {d: 1.0 for d in range(7)}
    else:
        dow_factors = {d: 1.0 for d in range(7)}

    future_dates = pd.date_range(
        start=ref_date + pd.Timedelta(days=1),
        periods=forecast_days,
        freq="D",
    )
    forecast_values = [
        round(max(0.0, daily_avg_sales * dow_factors.get(d.dayofweek, 1.0)), 2)
        for d in future_dates
    ]

    band_half_width = SERVICE_LEVEL_Z * sales_std_dev
    forecast_df = pd.DataFrame(
        {
            "date": future_dates,
            "forecast_units": forecast_values,
            "upper_bound": [round(v + band_half_width, 2) for v in forecast_values],
            "lower_bound": [round(max(0.0, v - band_half_width), 2) for v in forecast_values],
        }
    )

    return history_df, forecast_df
