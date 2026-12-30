"""Data ingestion, flexible cleaning, and mapped schema validation utilities."""

from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Any

import pandas as pd

from .mapper import (
    DEFAULT_FIELD_VALUES,
    OPTIONAL_FIELDS,
    REQUIRED_FIELDS,
    STANDARD_COLUMNS,
    auto_detect_columns,
    validate_mapping,
)


# Backward-compatible export of full standard schema column names
REQUIRED_COLUMNS: tuple[str, ...] = STANDARD_COLUMNS


class DataValidationError(ValueError):
    """Raised when an uploaded sales dataset fails structural validation."""


def _read_csv_with_fallback(raw_bytes: bytes) -> pd.DataFrame:
    """Read CSV bytes trying common encodings and delimiter sniffing."""
    encodings = ("utf-8-sig", "utf-8", "cp1254", "latin-1")
    last_error: Exception | None = None

    for enc in encodings:
        try:
            text = raw_bytes.decode(enc)
        except UnicodeDecodeError as exc:
            last_error = exc
            continue

        sample = text[:4096]
        sep = ","
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            sep = dialect.delimiter
        except csv.Error:
            if sample.count(";") > sample.count(","):
                sep = ";"

        try:
            return pd.read_csv(io.StringIO(text), sep=sep)
        except Exception as exc:  # noqa: BLE001
            last_error = exc

    raise DataValidationError(
        f"CSV dosyası okunamadı. Lütfen dosya kodlamasını ve ayırıcı formatını kontrol edin. ({last_error})"
    )


def read_raw_dataframe(source: str | Path | Any) -> pd.DataFrame:
    """Load CSV or Excel file into a raw DataFrame with trimmed column names."""
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.exists():
            raise DataValidationError(f"Veri dosyası bulunamadı: {path}")
        suffix = path.suffix.lower()
        if suffix == ".csv":
            raw_df = _read_csv_with_fallback(path.read_bytes())
        elif suffix in (".xlsx", ".xls"):
            engine = "openpyxl" if suffix == ".xlsx" else None
            raw_df = pd.read_excel(path, engine=engine)
        else:
            raise DataValidationError(f"Desteklenmeyen dosya uzantısı: {suffix}")
    else:
        filename = getattr(source, "name", "").lower()
        if hasattr(source, "seek"):
            source.seek(0)
        raw_bytes = source.read()
        if not raw_bytes:
            raise DataValidationError("Yüklenen dosya boş.")

        if filename.endswith(".csv"):
            raw_df = _read_csv_with_fallback(raw_bytes)
        elif filename.endswith(".xlsx"):
            raw_df = pd.read_excel(io.BytesIO(raw_bytes), engine="openpyxl")
        elif filename.endswith(".xls"):
            raw_df = pd.read_excel(io.BytesIO(raw_bytes))
        else:
            raise DataValidationError(
                "Desteklenmeyen dosya formatı. Lütfen `.csv` veya `.xlsx` dosyası yükleyin."
            )

    if raw_df.empty:
        raise DataValidationError("Veri dosyası hiçbir satır içermiyor.")

    df = raw_df.copy()
    df.columns = [str(col).strip() for col in df.columns]
    return df


def _parse_single_numeric(val: object) -> float | None:
    """Parse messy currency/locale numeric string into a Python float."""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)

    text = str(val).strip()
    if not text or text.lower() in {"nan", "none", "null", "-", "n/a", "yok"}:
        return None

    # Remove currency symbols, text suffixes, and whitespace
    cleaned = re.sub(r"(?i)(try|tl|usd|eur|adet|ad\.?|pcs)", "", text)
    cleaned = re.sub(r"[₺$€£%\s\u00a0]", "", cleaned)
    # Keep only optional leading minus, digits, dots, and commas
    cleaned = re.sub(r"[^0-9.,-]", "", cleaned)
    if not cleaned or cleaned in {"-", ".", ","}:
        return None

    has_dot = "." in cleaned
    has_comma = "," in cleaned

    if has_dot and has_comma:
        # Whichever separator appears last is the decimal separator
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif has_comma:
        if cleaned.count(",") > 1:
            cleaned = cleaned.replace(",", "")
        else:
            cleaned = cleaned.replace(",", ".")
    elif has_dot:
        if cleaned.count(".") > 1:
            cleaned = cleaned.replace(".", "")

    try:
        return float(cleaned)
    except ValueError:
        return None


def clean_numeric_series(series: pd.Series) -> pd.Series:
    """Convert a Series with currency symbols and mixed separators into numeric floats."""
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_numeric(series, errors="coerce").astype(float)
    parsed = [_parse_single_numeric(v) for v in series.tolist()]
    return pd.Series(parsed, index=series.index, dtype="float64")


def parse_dates_flexible(series: pd.Series) -> pd.Series:
    """Parse dates supporting DD.MM.YYYY, DD/MM/YYYY, YYYY-MM-DD, and mixed formats."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return pd.to_datetime(series, errors="coerce").dt.normalize()

    text_series = series.astype(str).str.strip()
    text_series = text_series.replace({"": pd.NA, "nan": pd.NA, "None": pd.NA, "NaT": pd.NA})

    iso_mask = text_series.str.match(
        r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:[T\s].*)?$", na=False
    )
    parsed = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")

    if iso_mask.any():
        try:
            iso_vals = pd.to_datetime(
                text_series.loc[iso_mask],
                yearfirst=True,
                dayfirst=False,
                format="mixed",
                errors="coerce",
            )
        except (TypeError, ValueError):
            iso_vals = pd.to_datetime(
                text_series.loc[iso_mask], yearfirst=True, dayfirst=False, errors="coerce"
            )
        parsed.loc[iso_mask] = iso_vals

    non_iso_mask = ~iso_mask
    if non_iso_mask.any():
        try:
            non_iso_vals = pd.to_datetime(
                text_series.loc[non_iso_mask],
                dayfirst=True,
                format="mixed",
                errors="coerce",
            )
        except (TypeError, ValueError):
            non_iso_vals = pd.to_datetime(
                text_series.loc[non_iso_mask], dayfirst=True, errors="coerce"
            )
        parsed.loc[non_iso_mask] = non_iso_vals

    return parsed.dt.normalize()


def process_mapped_data(
    raw_df: pd.DataFrame,
    mapping: dict[str, str | None],
    defaults: dict[str, Any] | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """
    Apply a confirmed column mapping to `raw_df`, clean dirty formats, aggregate
    duplicate (date, sku) records, and return `(clean_df, validation_report)`.
    """
    if raw_df.empty:
        raise DataValidationError("Veri dosyası hiçbir satır içermiyor.")

    src = raw_df.copy()
    src.columns = [str(col).strip() for col in src.columns]

    mapping_errors = validate_mapping(mapping, src.columns)
    if mapping_errors:
        raise DataValidationError(" ".join(mapping_errors))

    eff_defaults = {**DEFAULT_FIELD_VALUES, **(defaults or {})}
    rows_raw = len(src)
    warnings: list[str] = []

    out = pd.DataFrame(index=src.index)
    for req_field in REQUIRED_FIELDS:
        out[req_field] = src[mapping[req_field]]  # type: ignore[index]

    # Parse dates and drop invalid rows
    out["date"] = parse_dates_flexible(out["date"])
    invalid_date_count = int(out["date"].isna().sum())
    if invalid_date_count > 0:
        out = out.dropna(subset=["date"])
        warnings.append(f"{invalid_date_count} satır geçersiz tarih nedeniyle temizlendi.")

    # Clean SKU
    out["sku"] = out["sku"].astype(str).str.strip()
    out.loc[out["sku"].isin(["", "nan", "None", "NaN", "<NA>"]), "sku"] = pd.NA
    missing_sku_count = int(out["sku"].isna().sum())
    if missing_sku_count > 0:
        out = out.dropna(subset=["sku"])
        warnings.append(f"{missing_sku_count} satır boş SKU / barkod nedeniyle temizlendi.")

    if out.empty:
        raise DataValidationError(
            "Tarih ve SKU doğrulamasından sonra geçerli satır kalmadı."
        )

    # Optional fields: map from source or fill with configured defaults
    for opt_field in OPTIONAL_FIELDS:
        mapped_col = mapping.get(opt_field)
        if mapped_col:
            out[opt_field] = src.loc[out.index, mapped_col]
        else:
            if opt_field == "product_name":
                out[opt_field] = out["sku"]
            elif opt_field == "category":
                cat_default = str(eff_defaults.get("category") or "Genel").strip() or "Genel"
                out[opt_field] = cat_default
            else:
                out[opt_field] = eff_defaults[opt_field]

    # Clean text columns
    out["product_name"] = (
        out["product_name"]
        .fillna(out["sku"])
        .astype(str)
        .str.strip()
        .replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})
        .fillna(out["sku"])
    )
    fallback_cat = str(eff_defaults.get("category") or "Genel").strip() or "Genel"
    out["category"] = (
        out["category"]
        .fillna(fallback_cat)
        .astype(str)
        .str.strip()
        .replace({"": fallback_cat, "nan": fallback_cat, "None": fallback_cat})
    )

    # Clean numeric columns (currencies, thousand separators, decimal commas)
    for col in ("units_sold", "current_stock", "unit_cost", "selling_price", "lead_time_days"):
        out[col] = clean_numeric_series(out[col])

    neg_sales = int((out["units_sold"] < 0).sum())
    if neg_sales > 0:
        warnings.append(f"{neg_sales} satırdaki negatif satış adedi 0 olarak düzeltildi.")
    out["units_sold"] = out["units_sold"].fillna(0.0).clip(lower=0.0)
    out["current_stock"] = out["current_stock"].fillna(0.0).clip(lower=0.0)

    default_cost = float(eff_defaults.get("unit_cost", 100.0))
    default_price = float(eff_defaults.get("selling_price", 150.0))
    out["unit_cost"] = out["unit_cost"].fillna(default_cost).clip(lower=0.0)
    out["selling_price"] = out["selling_price"].fillna(default_price).clip(lower=0.0)

    invalid_lt = int((out["lead_time_days"].isna() | (out["lead_time_days"] <= 0)).sum())
    if invalid_lt > 0:
        median_lt = out.loc[out["lead_time_days"] > 0, "lead_time_days"].median()
        fallback_lt = (
            float(median_lt)
            if pd.notna(median_lt)
            else float(eff_defaults.get("lead_time_days", 7))
        )
        out.loc[out["lead_time_days"].isna() | (out["lead_time_days"] <= 0), "lead_time_days"] = (
            fallback_lt
        )
        if mapping.get("lead_time_days"):
            warnings.append(
                f"{invalid_lt} satırdaki geçersiz tedarik süresi {int(round(fallback_lt))} gün olarak dolduruldu."
            )
    out["lead_time_days"] = out["lead_time_days"].round().clip(lower=1).astype(int)

    # Preserve intra-day order when sorting by (sku, date) so 'last' keeps the latest snapshot
    out["_row_order"] = range(len(out))
    out = out.sort_values(["sku", "date", "_row_order"], kind="mergesort")

    dup_count = int(out.duplicated(subset=["date", "sku"]).sum())
    if dup_count > 0:
        out = (
            out.groupby(["date", "sku"], as_index=False, sort=False)
            .agg(
                {
                    "product_name": "last",
                    "category": "last",
                    "units_sold": "sum",
                    "current_stock": "last",
                    "unit_cost": "last",
                    "selling_price": "last",
                    "lead_time_days": "last",
                }
            )
            .sort_values(["sku", "date"], kind="mergesort")
        )
        warnings.append(
            f"{dup_count} tekrarlanan (tarih, SKU) kaydı birleştirildi (satışlar toplandı, son stok alındı)."
        )
    else:
        out = out.drop(columns=["_row_order"])

    out = out[list(STANDARD_COLUMNS)].reset_index(drop=True)

    report: dict[str, Any] = {
        "rows_raw": rows_raw,
        "rows_clean": len(out),
        "dropped_invalid_dates": invalid_date_count,
        "dropped_missing_sku": missing_sku_count,
        "duplicate_rows_merged": dup_count,
        "sku_count": int(out["sku"].nunique()),
        "date_min": out["date"].min(),
        "date_max": out["date"].max(),
        "warnings": warnings,
    }
    return out, report


def load_and_validate_data(
    source: str | Path | Any,
    mapping: dict[str, str | None] | None = None,
    defaults: dict[str, Any] | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """
    Load a CSV/Excel file, auto-detect standard columns if `mapping` is omitted,
    and return `(clean_df, validation_report)`.
    """
    raw_df = read_raw_dataframe(source)

    if mapping is None:
        lower_map = {col.lower(): col for col in raw_df.columns}
        exact_mapping: dict[str, str | None] = {}
        for col in STANDARD_COLUMNS:
            if col in raw_df.columns:
                exact_mapping[col] = col
            elif col.lower() in lower_map:
                exact_mapping[col] = lower_map[col.lower()]
            else:
                exact_mapping[col] = None

        if all(exact_mapping.get(req) for req in REQUIRED_FIELDS):
            effective_mapping = exact_mapping
        else:
            effective_mapping = auto_detect_columns(raw_df.columns)
    else:
        effective_mapping = mapping

    return process_mapped_data(raw_df, effective_mapping, defaults=defaults)
