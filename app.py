"""StockThat — KOBİ ve E-Ticaret İçin Kurumsal Stok ve Nakit Yönetimi Platformu."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from engine.forecaster import (
    STATUS_ORDER,
    analyze_inventory,
    generate_sku_forecast_series,
)
from engine.mapper import (
    DEFAULT_FIELD_VALUES,
    FIELD_SPECS,
    MISSING_COLUMN_SENTINEL,
    UNSELECTED_SENTINEL,
    auto_detect_columns,
    export_mapping_template,
    import_mapping_template,
    validate_mapping,
)
from engine.optimizer import export_executive_report_excel, generate_reallocation_plan
from engine.processor import (
    DataValidationError,
    REQUIRED_COLUMNS,
    load_and_validate_data,
    process_mapped_data,
    read_raw_dataframe,
)


SAMPLE_DATA_PATH = Path(__file__).resolve().parent / "data" / "sample_sales.csv"

STATUS_STYLES: dict[str, str] = {
    "Kritik (Acil Sipariş)": "background-color: #FEF2F2; color: #DC2626; font-weight: 600;",
    "Çok Acil": "background-color: #FEF2F2; color: #DC2626; font-weight: 600;",
    "Acil Sipariş": "background-color: #FFFBEB; color: #D97706; font-weight: 600;",
    "Ölü Stok Riski": "background-color: #FFFBEB; color: #D97706; font-weight: 600;",
    "Fazla Stok": "background-color: #F1F5F9; color: #475569; font-weight: 600;",
    "Sağlıklı": "background-color: #ECFDF5; color: #059669; font-weight: 600;",
}


def format_try(value: float, decimals: int = 0) -> str:
    """Format a numeric value as Turkish Lira with dot thousand separators."""
    formatted = f"{value:,.{decimals}f}"
    formatted = formatted.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"₺{formatted}"


def format_int_tr(value: int | float) -> str:
    """Format an integer with Turkish dot thousand separators."""
    return f"{int(round(value)):,}".replace(",", ".")


def inject_custom_css() -> None:
    """Inject a crisp B2B SaaS design system inspired by Stripe & Shopify Polaris."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        html, body, .stApp, [class*="css"], button, input, select, textarea {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
        }

        /* Hide default Streamlit chrome, red top line, and collapsed sidebar handle */
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
        [data-testid="stToolbar"] {visibility: hidden;}
        [data-testid="stDecoration"] {display: none !important;}
        [data-testid="stHeader"] {background: transparent; height: 0.25rem;}
        [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {
            display: none !important;
        }

        .stApp {
            background-color: #F8FAFC;
            color: #0F172A;
        }

        .block-container {
            max-width: 1280px;
            padding-top: 1.5rem;
            padding-bottom: 3rem;
            padding-left: 2.25rem;
            padding-right: 2.25rem;
        }

        /* Tabular numerals across KPIs, tables, and metrics */
        .tabular-num,
        [data-testid="stMetricValue"],
        [data-testid="stDataFrame"] {
            font-variant-numeric: tabular-nums !important;
        }

        /* Header Bar */
        .brand-title {
            font-size: 1.6rem;
            font-weight: 700;
            color: #0F172A;
            letter-spacing: -0.025em;
            line-height: 1.2;
            margin: 0;
        }
        .brand-subtitle {
            font-size: 0.9rem;
            color: #64748B;
            margin-top: 0.25rem;
            margin-bottom: 0;
            line-height: 1.4;
        }

        /* Framed Summary Band & Scenario Banner */
        .summary-band {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 0.9rem 1.25rem;
            margin-top: 1.25rem;
            margin-bottom: 1.25rem;
            box-shadow: 0 1px 2px 0 rgba(15, 23, 42, 0.04);
            font-size: 0.96rem;
            color: #0F172A;
            line-height: 1.5;
        }
        .scenario-band {
            background-color: #F1F5F9;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 0.7rem 1.1rem;
            margin-top: 0.9rem;
            font-size: 0.88rem;
            color: #334155;
        }

        /* Clean White KPI Cards */
        .kpi-card {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 1.2rem 1.3rem;
            box-shadow: 0 1px 2px 0 rgba(15, 23, 42, 0.04);
            min-height: 144px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
        }
        .kpi-top {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.5rem;
            margin-bottom: 0.55rem;
        }
        .kpi-label {
            font-size: 13px;
            font-weight: 500;
            color: #64748B;
            line-height: 1.3;
        }
        .kpi-pill {
            font-size: 11px;
            font-weight: 600;
            padding: 2px 8px;
            border-radius: 999px;
            white-space: nowrap;
        }
        .pill-risk {
            background-color: #FEF2F2;
            color: #DC2626;
        }
        .pill-warn {
            background-color: #FFFBEB;
            color: #D97706;
        }
        .pill-profit {
            background-color: #ECFDF5;
            color: #059669;
        }
        .kpi-value {
            font-size: 30px;
            font-weight: 700;
            color: #0F172A;
            letter-spacing: -0.025em;
            line-height: 1.15;
            font-variant-numeric: tabular-nums;
            margin-bottom: 0.55rem;
        }
        .kpi-sub {
            font-size: 13px;
            color: #64748B;
            line-height: 1.4;
        }

        /* Section spacing & White Surface Containers */
        .section-spacer {
            margin-top: 2.25rem;
        }
        .section-title {
            font-size: 1.12rem;
            font-weight: 600;
            color: #0F172A;
            letter-spacing: -0.015em;
            margin: 0 0 0.2rem 0;
        }
        .section-desc {
            font-size: 0.86rem;
            color: #64748B;
            margin: 0 0 0.9rem 0;
        }

        /* Streamlit bordered containers & expanders styled as Polaris cards */
        [data-testid="stVerticalBlockBorderWrapper"] {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0 !important;
            border-radius: 10px !important;
            box-shadow: 0 1px 2px 0 rgba(15, 23, 42, 0.04);
        }
        [data-testid="stExpander"] {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0 !important;
            border-radius: 10px !important;
            box-shadow: 0 1px 2px 0 rgba(15, 23, 42, 0.04);
        }
        div[data-testid="stMetric"] {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 0.9rem 1rem;
            box-shadow: 0 1px 2px 0 rgba(15, 23, 42, 0.04);
        }
        div[data-testid="stMetric"] label,
        div[data-testid="stMetricLabel"] p {
            font-size: 13px !important;
            font-weight: 500 !important;
            color: #64748B !important;
        }
        div[data-testid="stMetricValue"],
        div[data-testid="stMetricValue"] > div {
            font-size: 1.5rem !important;
            font-weight: 700 !important;
            color: #0F172A !important;
            font-variant-numeric: tabular-nums !important;
        }

        /* Compact secondary buttons */
        [data-testid="stDownloadButton"] button,
        [data-testid="stPopover"] > button {
            border-radius: 8px !important;
            border: 1px solid #E2E8F0 !important;
            font-weight: 500 !important;
            font-size: 0.86rem !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data(show_spinner=False)
def load_sample_cached(path_str: str, mtime: float) -> tuple[pd.DataFrame, dict]:
    """Load and cache the sample dataset using file modification time as cache key."""
    _ = mtime
    return load_and_validate_data(path_str)


def render_sku_forecast_chart(
    raw_df: pd.DataFrame,
    sku_row: pd.Series,
    demand_change_pct: int,
) -> None:
    """Render interactive 180-day sales trend and 30-day forecast Plotly chart."""
    history_df, forecast_df = generate_sku_forecast_series(
        df=raw_df,
        sku=str(sku_row["sku"]),
        daily_avg_sales=float(sku_row["daily_avg_sales"]),
        sales_std_dev=float(sku_row["sales_std_dev"]),
        forecast_days=30,
    )

    fig = go.Figure()

    fig.add_trace(
        go.Scatter(
            x=pd.concat([forecast_df["date"], forecast_df["date"].iloc[::-1]]),
            y=pd.concat(
                [forecast_df["upper_bound"], forecast_df["lower_bound"].iloc[::-1]]
            ),
            fill="toself",
            fillcolor="rgba(5, 150, 105, 0.12)",
            line=dict(color="rgba(255,255,255,0)"),
            hoverinfo="skip",
            name="Olası Satış Aralığı",
            showlegend=True,
        )
    )

    fig.add_trace(
        go.Scatter(
            x=history_df["date"],
            y=history_df["units_sold"],
            mode="lines",
            name="Günlük Gerçekleşen Satış",
            line=dict(color="#CBD5E1", width=1.4),
            hovertemplate="%{x|%d %b %Y}<br>Satış: <b>%{y:.0f} adet</b><extra></extra>",
        )
    )

    fig.add_trace(
        go.Scatter(
            x=history_df["date"],
            y=history_df["rolling_7d_avg"],
            mode="lines",
            name="Haftalık Satış Ortalaması",
            line=dict(color="#0F172A", width=2.2),
            hovertemplate="%{x|%d %b %Y}<br>Haftalık Ort.: <b>%{y:.2f} adet/gün</b><extra></extra>",
        )
    )

    last_hist_date = history_df["date"].iloc[-1]
    last_hist_val = float(history_df["rolling_7d_avg"].iloc[-1])
    forecast_x = pd.concat(
        [pd.Series([last_hist_date]), forecast_df["date"]], ignore_index=True
    )
    forecast_y = pd.concat(
        [pd.Series([last_hist_val]), forecast_df["forecast_units"]], ignore_index=True
    )

    sim_label = (
        f"30 Günlük Satış Tahmini ({demand_change_pct:+d}%)"
        if demand_change_pct != 0
        else "30 Günlük Satış Tahmini"
    )
    fig.add_trace(
        go.Scatter(
            x=forecast_x,
            y=forecast_y,
            mode="lines+markers",
            name=sim_label,
            line=dict(color="#059669", width=2.5, dash="dash"),
            marker=dict(size=4),
            hovertemplate="%{x|%d %b %Y}<br>Tahmin: <b>%{y:.2f} adet/gün</b><extra></extra>",
        )
    )

    split_x = last_hist_date.strftime("%Y-%m-%d")
    fig.add_shape(
        type="line",
        x0=split_x,
        x1=split_x,
        y0=0,
        y1=1,
        yref="paper",
        line=dict(color="#D97706", width=1.6, dash="dot"),
    )
    fig.add_annotation(
        x=split_x,
        y=0.97,
        yref="paper",
        text="Tahmin Başlangıcı",
        showarrow=False,
        xanchor="left",
        yanchor="top",
        xshift=6,
        font=dict(size=11, color="#D97706"),
        bgcolor="#FFFBEB",
        borderpad=4,
    )

    fig.update_layout(
        height=390,
        margin=dict(l=16, r=16, t=48, b=16),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Inter, sans-serif", color="#0F172A"),
        hovermode="x unified",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.04,
            xanchor="left",
            x=0,
        ),
        xaxis=dict(
            title="Tarih",
            showgrid=True,
            gridcolor="#F1F5F9",
            linecolor="#E2E8F0",
        ),
        yaxis=dict(
            title="Günlük Satış (Adet)",
            rangemode="tozero",
            showgrid=True,
            gridcolor="#F1F5F9",
            linecolor="#E2E8F0",
        ),
    )

    st.plotly_chart(fig, width="stretch", theme=None)


def build_sankey_figure(plan: dict[str, Any]) -> go.Figure:
    """Build a Plotly Sankey Diagram tracing dead-stock cash into profitable critical orders."""
    source_df: pd.DataFrame = plan["source_df"]
    target_df: pd.DataFrame = plan["target_df"]

    labels: list[str] = []
    node_colors: list[str] = []
    node_index: dict[str, int] = {}

    def add_node(label: str, color: str) -> int:
        if label not in node_index:
            node_index[label] = len(labels)
            labels.append(label)
            node_colors.append(color)
        return node_index[label]

    sources: list[int] = []
    targets: list[int] = []
    values: list[float] = []
    link_colors: list[str] = []

    pool_idx = add_node("Kurtarılabilir Nakit Havuzu", "#D97706")

    src_active = source_df[source_df["recoverable_cash"] > 0]
    top_src = src_active.head(6)
    for _, row in top_src.iterrows():
        lbl = f"Eritilecek: {str(row['product_name'])[:26]}"
        s_idx = add_node(lbl, "#DC2626")
        sources.append(s_idx)
        targets.append(pool_idx)
        values.append(float(row["recoverable_cash"]))
        link_colors.append("rgba(217, 119, 6, 0.22)")

    if len(src_active) > 6:
        rest_cash = float(src_active.iloc[6:]["recoverable_cash"].sum())
        if rest_cash > 0:
            s_idx = add_node(
                f"Diğer Yavaş/Ölü Ürünler ({len(src_active) - 6} ürün)",
                "#EF4444",
            )
            sources.append(s_idx)
            targets.append(pool_idx)
            values.append(rest_cash)
            link_colors.append("rgba(217, 119, 6, 0.18)")

    tgt_funded = target_df[target_df["allocated_budget"] > 0]
    profit_idx = add_node("30 Günlük Ek Brüt Kâr", "#059669")

    top_tgt = tgt_funded.head(6)
    for _, row in top_tgt.iterrows():
        lbl = f"Sipariş: {str(row['product_name'])[:26]}"
        t_idx = add_node(lbl, "#0F172A")
        sources.append(pool_idx)
        targets.append(t_idx)
        values.append(float(row["allocated_budget"]))
        link_colors.append("rgba(15, 23, 42, 0.14)")

        if float(row["funded_gross_profit"]) > 0:
            sources.append(t_idx)
            targets.append(profit_idx)
            values.append(float(row["funded_gross_profit"]))
            link_colors.append("rgba(5, 150, 105, 0.24)")

    if len(tgt_funded) > 6:
        rest_budget = float(tgt_funded.iloc[6:]["allocated_budget"].sum())
        rest_profit = float(tgt_funded.iloc[6:]["funded_gross_profit"].sum())
        if rest_budget > 0:
            t_idx = add_node(
                f"Diğer Acil Siparişler ({len(tgt_funded) - 6} ürün)",
                "#334155",
            )
            sources.append(pool_idx)
            targets.append(t_idx)
            values.append(rest_budget)
            link_colors.append("rgba(15, 23, 42, 0.12)")
            if rest_profit > 0:
                sources.append(t_idx)
                targets.append(profit_idx)
                values.append(rest_profit)
                link_colors.append("rgba(5, 150, 105, 0.20)")

    unused_cash = float(plan.get("unused_cash", 0.0))
    if unused_cash > 0:
        u_idx = add_node("Serbest Kalan Nakit", "#94A3B8")
        sources.append(pool_idx)
        targets.append(u_idx)
        values.append(unused_cash)
        link_colors.append("rgba(148, 163, 184, 0.24)")

    fig = go.Figure(
        data=[
            go.Sankey(
                arrangement="snap",
                node=dict(
                    pad=18,
                    thickness=18,
                    line=dict(color="#E2E8F0", width=0.8),
                    label=labels,
                    color=node_colors,
                    hovertemplate="%{label}<br>Toplam Akış: <b>₺%{value:,.0f}</b><extra></extra>",
                ),
                link=dict(
                    source=sources,
                    target=targets,
                    value=values,
                    color=link_colors,
                    hovertemplate="%{source.label} → %{target.label}<br>Tutar: <b>₺%{value:,.0f}</b><extra></extra>",
                ),
            )
        ]
    )
    fig.update_layout(
        title="Sermaye Akışı (Eritilecek Stok → Nakit Havuzu → Acil Siparişler → Ek Kâr)",
        height=430,
        margin=dict(l=16, r=16, t=48, b=16),
        paper_bgcolor="#FFFFFF",
        font=dict(family="Inter, sans-serif", size=12, color="#0F172A"),
    )
    return fig


def build_waterfall_figure(plan: dict[str, Any]) -> go.Figure:
    """Build a Plotly Waterfall chart bridging dead capital to post-reallocation profit."""
    dead_cap = float(plan["total_dead_capital"])
    disc_loss = float(plan["total_liquidation_discount_loss"])
    recoverable = float(plan["total_recoverable_cash"])
    extra_profit = float(plan["net_additional_gross_profit_30d"])
    final_value = recoverable + extra_profit

    x_labels = [
        "Ölü Stok Bağlı Para",
        "İndirim Farkı",
        "Kurtarılabilir Nakit",
        "30G Ek Brüt Kâr",
        "Toplam Değer Etkisi",
    ]
    measures = ["relative", "relative", "total", "relative", "total"]
    y_vals = [dead_cap, -disc_loss, recoverable, extra_profit, final_value]
    text_vals = [
        format_try(dead_cap),
        f"-{format_try(disc_loss)}" if disc_loss > 0 else "₺0",
        format_try(recoverable),
        f"+{format_try(extra_profit)}",
        format_try(final_value),
    ]

    fig = go.Figure(
        go.Waterfall(
            name="Nakit Köprüsü",
            orientation="v",
            measure=measures,
            x=x_labels,
            y=y_vals,
            text=text_vals,
            textposition="outside",
            connector=dict(line=dict(color="#CBD5E1", width=1.5)),
            increasing=dict(marker=dict(color="#059669")),
            decreasing=dict(marker=dict(color="#DC2626")),
            totals=dict(marker=dict(color="#0F172A")),
            hovertemplate="%{x}<br>Tutar: <b>₺%{y:,.0f}</b><extra></extra>",
        )
    )
    fig.update_layout(
        title="Nakit ve Kâr Köprüsü (Tasfiye İndirimi → Nakit Havuzu → 30 Günlük Ek Kâr)",
        height=410,
        margin=dict(l=16, r=16, t=54, b=24),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Inter, sans-serif", color="#0F172A"),
        yaxis=dict(
            title="Tutar (TL)",
            showgrid=True,
            gridcolor="#F1F5F9",
            linecolor="#E2E8F0",
        ),
        xaxis=dict(linecolor="#E2E8F0"),
        showlegend=False,
    )
    return fig


def _reset_upload_state(file_id: str, raw_df: pd.DataFrame) -> None:
    """Initialize session state for a newly uploaded file and auto-detect columns."""
    detected = auto_detect_columns(raw_df.columns)
    st.session_state["uploaded_file_id"] = file_id
    st.session_state["raw_uploaded_df"] = raw_df
    st.session_state["init_mapping"] = detected
    st.session_state["init_defaults"] = dict(DEFAULT_FIELD_VALUES)
    st.session_state["mapper_version"] = st.session_state.get("mapper_version", 0) + 1
    st.session_state["mapping_confirmed"] = False
    st.session_state["mapper_expander_open"] = True
    st.session_state["confirmed_df"] = None
    st.session_state["confirmed_report"] = None
    st.session_state["applied_template_id"] = None
    st.session_state["template_warnings"] = []
    st.session_state["liquidation_discount_pct"] = 30


def _clear_upload_state() -> None:
    """Reset uploaded file session state when user removes the uploaded file."""
    for key in (
        "uploaded_file_id",
        "raw_uploaded_df",
        "init_mapping",
        "init_defaults",
        "mapping_confirmed",
        "mapper_expander_open",
        "confirmed_df",
        "confirmed_report",
        "applied_template_id",
        "template_warnings",
    ):
        st.session_state.pop(key, None)


def render_column_mapper_panel(file_id: str, raw_df: pd.DataFrame) -> None:
    """Render the interactive Column Mapper & Data Validation expander."""
    file_columns = [str(col) for col in raw_df.columns]
    is_expanded = st.session_state.get("mapper_expander_open", True)

    with st.expander("Sütun Eşleştirme ve Veri Doğrulama", expanded=is_expanded):
        st.caption(
            "Yüklediğiniz dosyadaki sütunlar otomatik olarak algılandı. "
            "Eksik veya farklı isimlendirilmiş alanları düzenleyip varsayılan değerleri belirleyebilirsiniz."
        )

        tpl_col1, tpl_col2 = st.columns([1.2, 1.8])
        with tpl_col2:
            tpl_file = st.file_uploader(
                "Kayıtlı Şablon Yükle (JSON)",
                type=["json"],
                key=f"tpl_uploader_{file_id}",
                help="Daha önce kaydettiğiniz sütun eşleştirme JSON dosyasını yükleyin.",
            )
            if tpl_file is not None:
                tpl_id = f"{tpl_file.name}:{tpl_file.size}"
                if st.session_state.get("applied_template_id") != tpl_id:
                    try:
                        tpl_mapping, tpl_defaults, tpl_warnings = import_mapping_template(
                            tpl_file.getvalue(), file_columns
                        )
                        st.session_state["init_mapping"] = tpl_mapping
                        st.session_state["init_defaults"] = tpl_defaults
                        st.session_state["mapper_version"] = (
                            st.session_state.get("mapper_version", 0) + 1
                        )
                        st.session_state["applied_template_id"] = tpl_id
                        st.session_state["template_warnings"] = tpl_warnings
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

        for warn in st.session_state.get("template_warnings", []):
            st.warning(warn)

        ver = st.session_state.get("mapper_version", 0)
        init_mapping: dict[str, str | None] = st.session_state.get(
            "init_mapping", auto_detect_columns(file_columns)
        )
        init_defaults: dict[str, Any] = st.session_state.get(
            "init_defaults", dict(DEFAULT_FIELD_VALUES)
        )

        current_mapping: dict[str, str | None] = {}
        current_defaults: dict[str, Any] = dict(init_defaults)

        st.markdown("#### Zorunlu Alanlar")
        req_options = [UNSELECTED_SENTINEL] + file_columns
        for spec in FIELD_SPECS:
            if not spec.required:
                continue
            col_left, col_right = st.columns([1.2, 1.8])
            with col_left:
                st.markdown(f"**{spec.label}** (`{spec.key}`) :red[*]")
                st.caption(spec.description)
            with col_right:
                preselected = init_mapping.get(spec.key)
                default_idx = (
                    req_options.index(preselected)
                    if preselected in file_columns
                    else 0
                )
                chosen = st.selectbox(
                    spec.label,
                    options=req_options,
                    index=default_idx,
                    key=f"map_col_{spec.key}_{ver}",
                    label_visibility="collapsed",
                )
                current_mapping[spec.key] = (
                    None if chosen == UNSELECTED_SENTINEL else chosen
                )

        st.markdown("#### Opsiyonel Alanlar ve Varsayılan Değerler")
        opt_options = [MISSING_COLUMN_SENTINEL] + file_columns
        for spec in FIELD_SPECS:
            if spec.required:
                continue
            col_left, col_mid, col_right = st.columns([1.15, 1.15, 1.0])
            with col_left:
                st.markdown(f"**{spec.label}** (`{spec.key}`)")
                st.caption(spec.description)
            with col_mid:
                preselected = init_mapping.get(spec.key)
                default_idx = (
                    opt_options.index(preselected)
                    if preselected in file_columns
                    else 0
                )
                chosen = st.selectbox(
                    spec.label,
                    options=opt_options,
                    index=default_idx,
                    key=f"map_col_{spec.key}_{ver}",
                    label_visibility="collapsed",
                )
                mapped_val = None if chosen == MISSING_COLUMN_SENTINEL else chosen
                current_mapping[spec.key] = mapped_val

            with col_right:
                if mapped_val is None:
                    if spec.key == "unit_cost":
                        current_defaults["unit_cost"] = st.number_input(
                            "Varsayılan Birim Maliyet (TL)",
                            min_value=0.0,
                            value=float(init_defaults.get("unit_cost", 100.0)),
                            step=10.0,
                            key=f"default_val_unit_cost_{ver}",
                        )
                    elif spec.key == "selling_price":
                        current_defaults["selling_price"] = st.number_input(
                            "Varsayılan Satış Fiyatı (TL)",
                            min_value=0.0,
                            value=float(init_defaults.get("selling_price", 150.0)),
                            step=10.0,
                            key=f"default_val_selling_price_{ver}",
                        )
                    elif spec.key == "lead_time_days":
                        current_defaults["lead_time_days"] = st.number_input(
                            "Varsayılan Tedarik Süresi (Gün)",
                            min_value=1,
                            max_value=365,
                            value=int(init_defaults.get("lead_time_days", 7)),
                            step=1,
                            key=f"default_val_lead_time_days_{ver}",
                        )
                    elif spec.key == "category":
                        current_defaults["category"] = st.text_input(
                            "Varsayılan Kategori",
                            value=str(init_defaults.get("category", "Genel")),
                            key=f"default_val_category_{ver}",
                        )
                    elif spec.key == "product_name":
                        st.caption("Otomatik olarak ürün kodu kopyalanır.")
                else:
                    st.caption(f"Kaynak sütun: `{mapped_val}`")

        template_json = export_mapping_template(current_mapping, current_defaults)
        with tpl_col1:
            st.write("")
            st.download_button(
                label="Eşleştirme Şablonunu İndir (JSON)",
                data=template_json.encode("utf-8"),
                file_name="stockthat_sutun_sablonu.json",
                mime="application/json",
                type="secondary",
            )

        mapping_errors = validate_mapping(current_mapping, file_columns)
        for err in mapping_errors:
            st.error(err)

        st.markdown("#### Canlı Veri Önizlemesi (İlk 5 Satır)")
        if not mapping_errors:
            try:
                preview_df, _ = process_mapped_data(
                    raw_df.head(15), current_mapping, current_defaults
                )
                st.dataframe(preview_df.head(5), width="stretch", hide_index=True)
            except DataValidationError:
                st.dataframe(raw_df.head(5), width="stretch", hide_index=True)
        else:
            st.caption("Zorunlu alanlar seçilince dönüştürülmüş önizleme burada görünür:")
            st.dataframe(raw_df.head(5), width="stretch", hide_index=True)

        if st.button(
            "Eşleştirmeyi Onayla ve Analizi Başlat",
            type="primary",
            disabled=bool(mapping_errors),
        ):
            try:
                clean_df, report = process_mapped_data(
                    raw_df, current_mapping, current_defaults
                )
                st.session_state["confirmed_df"] = clean_df
                st.session_state["confirmed_report"] = report
                st.session_state["mapping_confirmed"] = True
                st.session_state["mapper_expander_open"] = False
                st.session_state["liquidation_discount_pct"] = 30
                st.rerun()
            except DataValidationError as exc:
                st.error(f"Veri Doğrulama Hatası: {exc}")


def render_detailed_raw_table(
    summary_df: pd.DataFrame,
    selected_categories: list[str],
    demand_change_pct: int,
    plan: dict[str, Any],
) -> None:
    """Render passive metrics, clear dead-stock definition breakdown, and full raw table."""
    cat_df = summary_df[summary_df["category"].isin(selected_categories)].copy()

    total_stock_cost = float(cat_df["stock_value_cost"].sum())
    expected_30d_revenue = float(cat_df["expected_30d_revenue"].sum())
    zero_sale_45d_df = cat_df[cat_df["status"] == "Ölü Stok Riski"]
    zero_sale_45d_capital = float(zero_sale_45d_df["dead_stock_capital"].sum())
    slow_overstock_count = int(
        ((cat_df["dead_capital"] > 0) & (cat_df["status"] != "Ölü Stok Riski")).sum()
    )

    m1, m2, m3 = st.columns(3)
    m1.metric(
        "Toplam Stok Maliyeti (TL)",
        format_try(total_stock_cost),
        f"{format_int_tr(len(cat_df))} ürün",
    )
    m2.metric("Tahmini 30 Günlük Ciro Beklentisi", format_try(expected_30d_revenue))
    m3.metric(
        "45+ Gün Hiç Satmayan Ürün Sermayesi",
        format_try(zero_sale_45d_capital),
        f"{format_int_tr(len(zero_sale_45d_df))} ürün (sıfır satış)",
        delta_color="off",
    )

    st.info(
        f"**Ölü stok kapsam farkı:**  \n"
        f"• **45+ Gün Hiç Satmayan Ürünler ({format_int_tr(len(zero_sale_45d_df))} ürün — {format_try(zero_sale_45d_capital)}):** "
        f"Son 45 günde hiç satışı olmayan hareketsiz ürünlerdir.  \n"
        f"• **Yavaş Dönen + Fazla Stoklu Tüm Tasfiye Adayları ({format_int_tr(len(plan['source_df']))} ürün — {format_try(plan['total_dead_capital'])}):** "
        f"Yukarıdaki {format_int_tr(len(zero_sale_45d_df))} ürüne ek olarak elinde 120 günden fazla stoğu birikmiş "
        f"{format_int_tr(slow_overstock_count)} fazla stoklu ürünü de nakit havuzuna dahil eder."
    )

    all_statuses = sorted(
        cat_df["status"].unique().tolist(),
        key=lambda s: STATUS_ORDER.get(s, 99),
    )
    selected_statuses = st.multiselect(
        "Detaylı Tablo Durum Filtresi",
        options=all_statuses,
        default=all_statuses,
        key="raw_table_status_filter",
    )

    detail_df = cat_df[cat_df["status"].isin(selected_statuses)].copy()
    display_columns = {
        "sku": "SKU",
        "product_name": "Ürün Adı",
        "category": "Kategori",
        "status": "Durum",
        "current_stock": "Mevcut Stok",
        "daily_avg_sales": "Günlük Ort. Satış",
        "safety_stock": "Emniyet Stoğu",
        "reorder_point": "ROP (Sipariş Noktası)",
        "days_of_inventory": "Stok Ömrü (Gün)",
        "lead_time_days": "Tedarik Süresi (Gün)",
        "suggested_order_qty": "Önerilen Sipariş",
        "suggested_order_cost": "Sipariş Maliyeti (TL)",
        "stock_value_cost": "Stok Değeri (TL)",
    }
    table_df = detail_df[list(display_columns.keys())].rename(columns=display_columns)

    styler = table_df.style.map(
        lambda v: STATUS_STYLES.get(str(v), ""), subset=["Durum"]
    )
    st.dataframe(
        styler,
        width="stretch",
        hide_index=True,
        height=360,
        column_config={
            "Mevcut Stok": st.column_config.NumberColumn("Mevcut Stok", format="%d"),
            "Günlük Ort. Satış": st.column_config.NumberColumn(
                "Günlük Ort. Satış", format="%.2f"
            ),
            "Emniyet Stoğu": st.column_config.NumberColumn(
                "Emniyet Stoğu", format="%.1f"
            ),
            "ROP (Sipariş Noktası)": st.column_config.NumberColumn(
                "ROP (Sipariş Noktası)", format="%.1f"
            ),
            "Stok Ömrü (Gün)": st.column_config.NumberColumn(
                "Stok Ömrü (Gün)", format="%.1f"
            ),
            "Tedarik Süresi (Gün)": st.column_config.NumberColumn(
                "Tedarik Süresi (Gün)", format="%d"
            ),
            "Önerilen Sipariş": st.column_config.NumberColumn(
                "Önerilen Sipariş", format="%d"
            ),
            "Sipariş Maliyeti (TL)": st.column_config.NumberColumn(
                "Sipariş Maliyeti (TL)", format="₺ %,.0f"
            ),
            "Stok Değeri (TL)": st.column_config.NumberColumn(
                "Stok Değeri (TL)", format="₺ %,.0f"
            ),
        },
    )

    csv_bytes = table_df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        label="Tüm Detaylı Listeyi İndir (CSV)",
        data=csv_bytes,
        file_name=f"stockthat_tum_detaylar_{demand_change_pct:+d}pct.csv",
        mime="text/csv",
        type="secondary",
    )


def main() -> None:
    st.set_page_config(
        page_title="StockThat — Stok ve Nakit Yönetimi",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    inject_custom_css()

    # Initialize session state controls cleanly before header popovers
    st.session_state.setdefault("demand_change_pct", 0)
    st.session_state.setdefault("liquidation_discount_pct", 30)

    # --- Top Bar: Brand on Left, Upload & Filters Popovers on Right ---
    brand_col, upload_col, filter_col = st.columns([2.8, 0.65, 0.75], vertical_alignment="center")
    with brand_col:
        st.markdown(
            """
            <div>
                <h1 class="brand-title">StockThat</h1>
                <p class="brand-subtitle">Hangi ürüne hemen sipariş vereceğinizi ve biriken stoktan nasıl nakit çıkaracağınızı tek bakışta görün.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with upload_col:
        with st.popover("Veri Yükle", width="stretch", type="secondary"):
            uploaded_file = st.file_uploader(
                "Satış Verisi Yükle (CSV veya Excel)",
                type=["csv", "xlsx", "xls"],
                help=(
                    "Farklı Türkçe veya İngilizce sütun isimlerine sahip CSV ya da Excel dosyaları "
                    "yükleyebilirsiniz; sütun eşleştirme ekranı otomatik açılır."
                ),
            )
            with st.expander("Beklenen Standart Şema", expanded=False):
                st.code(", ".join(REQUIRED_COLUMNS), language="text")

    # --- Load Data or Trigger Column Mapper ---
    if uploaded_file is not None:
        file_id = f"{uploaded_file.name}:{uploaded_file.size}"
        if st.session_state.get("uploaded_file_id") != file_id:
            try:
                loaded_raw = read_raw_dataframe(uploaded_file)
            except DataValidationError as exc:
                st.error(f"Dosya Okuma Hatası: {exc}")
                st.stop()
            except Exception as exc:  # noqa: BLE001
                st.error(f"Dosya yüklenirken beklenmeyen bir hata oluştu: {exc}")
                st.stop()
            _reset_upload_state(file_id, loaded_raw)

        uploaded_raw_df = st.session_state["raw_uploaded_df"]
        render_column_mapper_panel(file_id, uploaded_raw_df)

        if not st.session_state.get("mapping_confirmed", False):
            with filter_col:
                with st.popover("Veri ve Filtreler", width="stretch", type="secondary"):
                    st.caption(
                        f"Yüklenen dosya: **{uploaded_file.name}** ({format_int_tr(len(uploaded_raw_df))} ham satır). "
                        "Analiz için sütun eşleştirmesini onaylayın."
                    )
            st.info(
                "Analizi başlatmak için yukarıdaki **Sütun Eşleştirme ve Veri Doğrulama** "
                "panelini kontrol edip **Eşleştirmeyi Onayla ve Analizi Başlat** butonuna tıklayın."
            )
            st.stop()

        raw_df = st.session_state["confirmed_df"]
        report = st.session_state["confirmed_report"]
        data_source_label = uploaded_file.name
    else:
        _clear_upload_state()
        try:
            if not SAMPLE_DATA_PATH.exists():
                st.error(
                    f"Örnek veri dosyası bulunamadı: `{SAMPLE_DATA_PATH}`. "
                    "Lütfen terminalde `python data/generate_sample.py` komutunu çalıştırın."
                )
                st.stop()
            raw_df, report = load_sample_cached(
                str(SAMPLE_DATA_PATH), SAMPLE_DATA_PATH.stat().st_mtime
            )
            data_source_label = "data/sample_sales.csv (Örnek Veri)"
        except DataValidationError as exc:
            st.error(f"Veri Doğrulama Hatası: {exc}")
            st.stop()
        except Exception as exc:  # noqa: BLE001
            st.error(f"Veri işlenirken beklenmeyen bir hata oluştu: {exc}")
            st.stop()

    # Read current demand scenario & render "Veri ve Filtreler" popover on the top bar
    demand_change_pct = int(st.session_state.get("demand_change_pct", 0))
    summary_base = analyze_inventory(raw_df, demand_change_pct=float(demand_change_pct))
    all_categories = sorted(summary_base["category"].unique().tolist())

    with filter_col:
        with st.popover("Veri ve Filtreler", width="stretch", type="secondary"):
            st.caption(
                f"**Aktif Kaynak:** {data_source_label}  \n"
                f"**Ürün:** {format_int_tr(report['sku_count'])} • "
                f"**Kayıt:** {format_int_tr(report['rows_clean'])} • "
                f"**Aralık:** {report['date_min'].strftime('%d.%m.%Y')} – {report['date_max'].strftime('%d.%m.%Y')}"
            )
            st.slider(
                "Talep Artış Senaryosu (%)",
                min_value=-30,
                max_value=100,
                step=5,
                key="demand_change_pct",
                help="Kampanya veya sezonluk talep artışı/düşüşü durumunda sipariş adetlerini ve kârı günceller.",
            )
            selected_categories = st.multiselect(
                "Kategori Filtresi",
                options=all_categories,
                default=all_categories,
                placeholder="Kategori seçin...",
            )
            if report["warnings"]:
                with st.expander("Veri Temizleme Notları", expanded=False):
                    for warn in report["warnings"]:
                        st.warning(warn)

    # Re-read demand slider in case user changed it inside the popover
    effective_demand_pct = int(st.session_state.get("demand_change_pct", 0))
    summary_df = (
        analyze_inventory(raw_df, demand_change_pct=float(effective_demand_pct))
        if effective_demand_pct != demand_change_pct
        else summary_base
    )

    opt_df = summary_df[summary_df["category"].isin(selected_categories)].copy()
    if opt_df.empty:
        st.warning("Seçilen kategorilere uygun ürün bulunamadı. Lütfen 'Veri ve Filtreler' menüsünden kategori seçin.")
        st.stop()

    if effective_demand_pct != 0:
        direction = "artış" if effective_demand_pct > 0 else "düşüş"
        st.markdown(
            f'<div class="scenario-band"><b>Aktif Talep Senaryosu:</b> '
            f"Satış hızında <b>{effective_demand_pct:+d}%</b> ({direction}) uygulanıyor. "
            f"Sipariş adetleri ve kâr tahminleri güncellendi.</div>",
            unsafe_allow_html=True,
        )

    liquidation_discount_pct = int(
        st.session_state.get("liquidation_discount_pct", 30)
    )
    plan = generate_reallocation_plan(
        opt_df, liquidation_discount_pct=float(liquidation_discount_pct)
    )
    source_df: pd.DataFrame = plan["source_df"]

    # --- Executive Summary Band ---
    st.markdown(
        f'<div class="summary-band">'
        f"Stoksuz kalma riski yüzünden yaklaşık <b>{format_int_tr(plan['total_stockout_profit_loss_30d'])} TL</b> kâr kaçabilir. "
        f"Ölü stoktan <b>{format_int_tr(plan['total_recoverable_cash'])} TL</b> nakit kurtararak tahmini "
        f"<b>{format_int_tr(plan['net_additional_gross_profit_30d'])} TL</b> ek brüt kâr üretebilirsiniz."
        f"</div>",
        unsafe_allow_html=True,
    )

    # --- 3 White Polaris-Style KPI Cards ---
    zero_sale_45d_count = int((opt_df["status"] == "Ölü Stok Riski").sum())
    slow_overstock_count = max(0, len(source_df) - zero_sale_45d_count)
    risk_sku_count = int((opt_df["stockout_profit_loss_30d"] > 0).sum())

    k1, k2, k3 = st.columns(3)
    with k1:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-top">
                    <span class="kpi-label">Stoksuz Kalırsan Kaçacak Kâr</span>
                    <span class="kpi-pill pill-risk">Risk</span>
                </div>
                <div class="kpi-value">{format_try(plan['total_stockout_profit_loss_30d'])}</div>
                <div class="kpi-sub">Önümüzdeki 30 günde stoğu yetmeyecek {format_int_tr(risk_sku_count)} üründen beklenen kayıp</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k2:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-top">
                    <span class="kpi-label">Ölü Stoktan Çıkacak Nakit</span>
                    <span class="kpi-pill pill-warn">Kurtarma</span>
                </div>
                <div class="kpi-value">{format_try(plan['total_recoverable_cash'])}</div>
                <div class="kpi-sub">{format_int_tr(len(source_df))} tasfiye adayı ({format_int_tr(zero_sale_45d_count)} hiç satmayan, {format_int_tr(slow_overstock_count)} fazla stok) • Bağlı: {format_try(plan['total_dead_capital'])}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k3:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-top">
                    <span class="kpi-label">Sermaye Kaydırma Sonrası Ek Kâr</span>
                    <span class="kpi-pill pill-profit">Getiri %{plan['roi_pct']:.1f}</span>
                </div>
                <div class="kpi-value">{format_try(plan['net_additional_gross_profit_30d'])}</div>
                <div class="kpi-sub">Kurtarılan nakitle {format_int_tr(plan['funded_sku_count'])} ürüne {format_int_tr(plan['funded_units_total'])} adet sipariş</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # --- Section 1: "Hemen Sipariş Ver" White Card ---
    st.markdown('<div class="section-spacer"></div>', unsafe_allow_html=True)
    urgent_df = opt_df[opt_df["status"] == "Kritik (Acil Sipariş)"].copy()

    csv_export_cols = {
        "sku": "SKU",
        "product_name": "Ürün Adı",
        "category": "Kategori",
        "status": "Durum",
        "current_stock": "Mevcut Stok",
        "daily_avg_sales": "Günlük Ort. Satış",
        "safety_stock": "Emniyet Stoğu",
        "reorder_point": "ROP (Sipariş Noktası)",
        "days_of_inventory": "Stok Ömrü (Gün)",
        "lead_time_days": "Tedarik Süresi (Gün)",
        "suggested_order_qty": "Önerilen Sipariş",
        "suggested_order_cost": "Sipariş Maliyeti (TL)",
        "stock_value_cost": "Stok Değeri (TL)",
    }
    full_csv_df = urgent_df[list(csv_export_cols.keys())].rename(columns=csv_export_cols)

    with st.container(border=True):
        h_left, h_right = st.columns([4.0, 1.0], vertical_alignment="center")
        with h_left:
            st.markdown(
                '<p class="section-title">Hemen Sipariş Ver</p>'
                '<p class="section-desc">Stoğu bitmek üzere olan acil ürünler. Sağlıklı ürünler ekranı sade tutmak için gizlenmiştir.</p>',
                unsafe_allow_html=True,
            )
        with h_right:
            _, btn_wrap = st.columns([0.2, 1.0])
            with btn_wrap:
                st.download_button(
                    label="CSV İndir",
                    data=full_csv_df.to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"stockthat_acil_siparis_listesi_{effective_demand_pct:+d}pct.csv",
                    mime="text/csv",
                    type="secondary",
                    width="stretch",
                )

        if urgent_df.empty:
            st.success("Şu an acil sipariş gerektiren ürün bulunmuyor.")
        else:
            urgent_view = urgent_df[
                [
                    "product_name",
                    "days_of_inventory",
                    "suggested_order_qty",
                    "suggested_order_cost",
                ]
            ].copy()
            urgent_view["Durum"] = urgent_view["days_of_inventory"].apply(
                lambda d: "Çok Acil" if d <= 2.0 else "Acil Sipariş"
            )
            urgent_view = urgent_view.rename(
                columns={
                    "product_name": "Ürün Adı",
                    "days_of_inventory": "Kaç Günlük Stok Kaldı?",
                    "suggested_order_qty": "Önerilen Sipariş Adedi",
                    "suggested_order_cost": "Sipariş Maliyeti (TL)",
                }
            )

            def style_urgent_badge(val: object) -> str:
                return STATUS_STYLES.get(str(val), "")

            st.markdown('<div style="height: 0.45rem;"></div>', unsafe_allow_html=True)
            urgent_styler = urgent_view.style.map(style_urgent_badge, subset=["Durum"])
            st.dataframe(
                urgent_styler,
                width="stretch",
                hide_index=True,
                height=min(430, 40 + len(urgent_view) * 35),
                column_config={
                    "Ürün Adı": st.column_config.TextColumn("Ürün Adı", width=300),
                    "Kaç Günlük Stok Kaldı?": st.column_config.NumberColumn(
                        "Kaç Günlük Stok Kaldı?", format="%.1f gün", width=175
                    ),
                    "Önerilen Sipariş Adedi": st.column_config.NumberColumn(
                        "Önerilen Sipariş Adedi", format="%,d adet", width=175
                    ),
                    "Sipariş Maliyeti (TL)": st.column_config.NumberColumn(
                        "Sipariş Maliyeti (TL)", format="₺ %,.0f", width=160
                    ),
                    "Durum": st.column_config.TextColumn("Durum", width=120),
                },
            )

    # --- Section 2: "İndirimle Erit" White Card ---
    st.markdown('<div class="section-spacer"></div>', unsafe_allow_html=True)
    with st.container(border=True):
        l_left, l_right = st.columns([4.0, 1.0], vertical_alignment="center")
        with l_left:
            st.markdown(
                '<p class="section-title">İndirimle Erit (Ölü ve Fazla Stoklar)</p>'
                '<p class="section-desc">45+ gündür hiç satmayan veya elinde 120 günden fazla stoğu birikmiş tüm tasfiye adayı ürünler.</p>',
                unsafe_allow_html=True,
            )
        with l_right:
            _, ex_wrap = st.columns([0.2, 1.0])
            with ex_wrap:
                excel_bytes = export_executive_report_excel(plan)
                st.download_button(
                    label="Excel İndir",
                    data=excel_bytes,
                    file_name=f"stockthat_yonetici_ozet_raporu_iskonto_{liquidation_discount_pct}pct.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="secondary",
                    width="stretch",
                )

        st.slider(
            "Ölü Stok Tasfiye İndirim Oranı (%)",
            min_value=10,
            max_value=70,
            step=5,
            key="liquidation_discount_pct",
            help="Etiket fiyatına uygulanan indirim arttıkça kampanya fiyatı düşer; üstteki kurtarılacak nakit ve ek kâr güncellenir.",
        )

        if source_df.empty:
            st.success("Seçili kategorilerde eritilmesi gereken ölü veya aşırı yavaş stok bulunmuyor.")
        else:
            liq_view = source_df[
                [
                    "product_name",
                    "dead_capital",
                    "liquidation_price",
                    "recoverable_cash",
                ]
            ].rename(
                columns={
                    "product_name": "Ürün Adı",
                    "dead_capital": "Bağlı Para (TL)",
                    "liquidation_price": "Önerilen Kampanya Fiyatı",
                    "recoverable_cash": "Kurtarılacak Nakit (TL)",
                }
            )

            def style_recoverable_cash(_val: object) -> str:
                return "background-color: #ECFDF5; color: #059669; font-weight: 600;"

            st.markdown('<div style="height: 0.35rem;"></div>', unsafe_allow_html=True)
            liq_styler = liq_view.style.map(
                style_recoverable_cash, subset=["Kurtarılacak Nakit (TL)"]
            )
            st.dataframe(
                liq_styler,
                width="stretch",
                hide_index=True,
                height=min(430, 40 + len(liq_view) * 35),
                column_config={
                    "Ürün Adı": st.column_config.TextColumn("Ürün Adı", width=320),
                    "Bağlı Para (TL)": st.column_config.NumberColumn(
                        "Bağlı Para (TL)", format="₺ %,.0f", width=185
                    ),
                    "Önerilen Kampanya Fiyatı": st.column_config.NumberColumn(
                        "Önerilen Kampanya Fiyatı", format="₺ %,.2f", width=205
                    ),
                    "Kurtarılacak Nakit (TL)": st.column_config.NumberColumn(
                        "Kurtarılacak Nakit (TL)", format="₺ %,.0f", width=185
                    ),
                },
            )

    # --- Section 3: Collapsible Secondary Charts & Details ---
    st.markdown('<div class="section-spacer"></div>', unsafe_allow_html=True)
    with st.expander("Sermaye Akış Şemasını Gör (Sankey)", expanded=False):
        has_sankey_flow = (
            plan["total_recoverable_cash"] > 0 and plan["total_allocated_budget"] > 0
        )
        chart_options = (
            ["Sermaye Akışı (Sankey)", "Nakit Köprüsü (Şelale)"]
            if has_sankey_flow
            else ["Nakit Köprüsü (Şelale)"]
        )
        selected_flow_chart = st.radio(
            "Grafik Görünümü",
            options=chart_options,
            horizontal=True,
            label_visibility="collapsed",
        )
        if selected_flow_chart == "Sermaye Akışı (Sankey)" and has_sankey_flow:
            st.plotly_chart(build_sankey_figure(plan), width="stretch", theme=None)
        else:
            st.plotly_chart(build_waterfall_figure(plan), width="stretch", theme=None)

    with st.expander("Detaylı Ürün Grafiği ve Kategori Dağılımını Gör", expanded=False):
        sku_options = opt_df["sku"].tolist()
        sku_labels = {
            row["sku"]: f"{row['product_name']} ({row['status']})"
            for _, row in opt_df.iterrows()
        }
        selected_sku = st.selectbox(
            "İncelenecek Ürünü Seçin",
            options=sku_options,
            index=0,
            format_func=lambda s: sku_labels.get(s, s),
        )
        sku_row = opt_df[opt_df["sku"] == selected_sku].iloc[0]

        p_cols = st.columns(4)
        p_cols[0].metric("Mevcut Stok", f"{format_int_tr(sku_row['current_stock'])} adet")
        p_cols[1].metric("Günlük Satış Hızı", f"{sku_row['daily_avg_sales']:.2f} adet/gün")
        p_cols[2].metric(
            "Kaç Günlük Stok Kaldı?",
            "999+ gün"
            if sku_row["days_of_inventory"] >= 999
            else f"{sku_row['days_of_inventory']:.1f} gün",
        )
        p_cols[3].metric(
            "Önerilen Sipariş", f"{format_int_tr(sku_row['suggested_order_qty'])} adet"
        )

        render_sku_forecast_chart(
            raw_df=raw_df,
            sku_row=sku_row,
            demand_change_pct=effective_demand_pct,
        )

        cat_col1, cat_col2 = st.columns(2)
        with cat_col1:
            status_counts = (
                opt_df.groupby("status", as_index=False)["sku"]
                .count()
                .rename(columns={"sku": "Ürün Sayısı", "status": "Durum"})
            )
            color_map = {
                "Kritik (Acil Sipariş)": "#DC2626",
                "Ölü Stok Riski": "#D97706",
                "Fazla Stok": "#64748B",
                "Sağlıklı": "#059669",
            }
            fig_status = go.Figure(
                data=[
                    go.Bar(
                        x=status_counts["Durum"],
                        y=status_counts["Ürün Sayısı"],
                        marker_color=[
                            color_map.get(s, "#64748B") for s in status_counts["Durum"]
                        ],
                        text=status_counts["Ürün Sayısı"],
                        textposition="auto",
                    )
                ]
            )
            fig_status.update_layout(
                title="Ürünlerin Stok Durumu Dağılımı",
                height=300,
                margin=dict(l=16, r=16, t=40, b=16),
                paper_bgcolor="#FFFFFF",
                plot_bgcolor="#FFFFFF",
                font=dict(family="Inter, sans-serif", color="#0F172A"),
                yaxis=dict(showgrid=True, gridcolor="#F1F5F9", linecolor="#E2E8F0"),
                xaxis=dict(linecolor="#E2E8F0"),
            )
            st.plotly_chart(fig_status, width="stretch", theme=None)

        with cat_col2:
            cat_summary = (
                opt_df.groupby("category", as_index=False)
                .agg(
                    stock_value_cost=("stock_value_cost", "sum"),
                    dead_capital=("dead_capital", "sum"),
                )
                .sort_values("stock_value_cost", ascending=False)
            )
            fig_cat = go.Figure()
            fig_cat.add_trace(
                go.Bar(
                    name="Toplam Stok Maliyeti",
                    x=cat_summary["category"],
                    y=cat_summary["stock_value_cost"],
                    marker_color="#0F172A",
                )
            )
            fig_cat.add_trace(
                go.Bar(
                    name="Tasfiye Adayı Bağlı Para",
                    x=cat_summary["category"],
                    y=cat_summary["dead_capital"],
                    marker_color="#D97706",
                )
            )
            fig_cat.update_layout(
                title="Kategori Bazlı Stok ve Tasfiye Sermayesi (TL)",
                barmode="group",
                height=300,
                margin=dict(l=16, r=16, t=40, b=16),
                paper_bgcolor="#FFFFFF",
                plot_bgcolor="#FFFFFF",
                font=dict(family="Inter, sans-serif", color="#0F172A"),
                yaxis=dict(showgrid=True, gridcolor="#F1F5F9", linecolor="#E2E8F0"),
                xaxis=dict(linecolor="#E2E8F0"),
            )
            st.plotly_chart(fig_cat, width="stretch", theme=None)

    with st.expander("Ham Tablo ve Tüm Hesap Detaylarını Gör", expanded=False):
        render_detailed_raw_table(
            summary_df=summary_df,
            selected_categories=selected_categories,
            demand_change_pct=effective_demand_pct,
            plan=plan,
        )


if __name__ == "__main__":
    main()
