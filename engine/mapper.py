"""Smart column auto-detection, schema definitions, and mapping template utilities."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Iterable


MISSING_COLUMN_SENTINEL = "Dosyada Yok (Varsayılan Kullan)"
UNSELECTED_SENTINEL = "— Seçiniz —"


@dataclass(frozen=True)
class FieldSpec:
    """Metadata and matching rules for a standard StockThat schema column."""

    key: str
    label: str
    required: bool
    keywords: tuple[str, ...]
    default_value: Any = None
    description: str = ""


FIELD_SPECS: tuple[FieldSpec, ...] = (
    FieldSpec(
        key="date",
        label="Satış Tarihi",
        required=True,
        keywords=("tarih", "date", "islem_tarihi", "siparis_tarihi", "gun", "zaman"),
        description="Satış veya işlem tarihini içeren sütun.",
    ),
    FieldSpec(
        key="sku",
        label="Stok Kodu / Barkod",
        required=True,
        keywords=("sku", "barkod", "stok_kodu", "urun_kodu", "kod", "barcode", "item_code"),
        description="Ürünü tekil olarak tanımlayan SKU veya barkod sütunu.",
    ),
    FieldSpec(
        key="units_sold",
        label="Satış Adedi",
        required=True,
        keywords=("adet", "miktar", "satis", "units", "qty", "quantity", "satilan"),
        description="İlgili satırda satılan ürün adedi.",
    ),
    FieldSpec(
        key="current_stock",
        label="Mevcut Stok",
        required=True,
        keywords=("stok", "kalan", "mevcut", "stock", "inventory", "bakiye", "depo"),
        description="Ürünün depodaki güncel stok miktarı.",
    ),
    FieldSpec(
        key="product_name",
        label="Ürün Adı",
        required=False,
        keywords=(
            "urun_adi",
            "ürün başlığı",
            "urun basligi",
            "başlık",
            "baslik",
            "isim",
            "ad",
            "product",
            "name",
            "aciklama",
            "title",
        ),
        default_value=None,
        description="Yoksa otomatik olarak SKU kodu kopyalanır.",
    ),
    FieldSpec(
        key="category",
        label="Kategori",
        required=False,
        keywords=("kategori", "grup", "category", "departman", "sinif"),
        default_value="Genel",
        description="Yoksa varsayılan olarak 'Genel' atanır.",
    ),
    FieldSpec(
        key="unit_cost",
        label="Birim Maliyet (TL)",
        required=False,
        keywords=("maliyet", "alis", "cost", "birim_maliyet", "alis_fiyati"),
        default_value=100.0,
        description="Yoksa belirlenen varsayılan birim maliyet kullanılır.",
    ),
    FieldSpec(
        key="selling_price",
        label="Satış Fiyatı (TL)",
        required=False,
        keywords=("fiyat", "satis_fiyati", "price", "tutar", "etiket"),
        default_value=150.0,
        description="Yoksa belirlenen varsayılan satış fiyatı kullanılır.",
    ),
    FieldSpec(
        key="lead_time_days",
        label="Tedarik Süresi (Gün)",
        required=False,
        keywords=("tedarik", "termin", "lead", "teslimat", "gun_suresi"),
        default_value=7,
        description="Yoksa belirlenen varsayılan tedarik süresi (gün) kullanılır.",
    ),
)

FIELD_SPEC_MAP: dict[str, FieldSpec] = {spec.key: spec for spec in FIELD_SPECS}
REQUIRED_FIELDS: tuple[str, ...] = tuple(spec.key for spec in FIELD_SPECS if spec.required)
OPTIONAL_FIELDS: tuple[str, ...] = tuple(spec.key for spec in FIELD_SPECS if not spec.required)
STANDARD_COLUMNS: tuple[str, ...] = tuple(spec.key for spec in FIELD_SPECS)

DEFAULT_FIELD_VALUES: dict[str, Any] = {
    "category": "Genel",
    "unit_cost": 100.0,
    "selling_price": 150.0,
    "lead_time_days": 7,
}

_TURKISH_CHAR_MAP = str.maketrans(
    {
        "ı": "i",
        "İ": "i",
        "I": "i",
        "ş": "s",
        "Ş": "s",
        "ğ": "g",
        "Ğ": "g",
        "ü": "u",
        "Ü": "u",
        "ö": "o",
        "Ö": "o",
        "ç": "c",
        "Ç": "c",
    }
)


def normalize_column_name(name: str) -> str:
    """Normalize a column header by transliterating Turkish chars and snake-casing."""
    text = str(name).strip().translate(_TURKISH_CHAR_MAP).lower()
    # Strip combining marks (e.g. if İ decomposed into i + combining dot)
    text = text.replace("\u0307", "")
    text = re.sub(r"[^a-z0-9]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text


def _score_column_for_field(norm_col: str, spec: FieldSpec) -> int:
    """Return a match confidence score (>0 means candidate match, 0 means no match)."""
    if not norm_col:
        return 0

    norm_field = normalize_column_name(spec.key)
    tokens = set(norm_col.split("_"))

    best_score = 0
    if norm_col == norm_field:
        best_score = max(best_score, 120)

    for kw in spec.keywords:
        norm_kw = normalize_column_name(kw)
        if not norm_kw:
            continue

        if norm_col == norm_kw:
            best_score = max(best_score, 110 + len(norm_kw))
        elif "_" in norm_kw:
            # Multi-word keyword boundary match (e.g. islem_tarihi inside son_islem_tarihi)
            if f"_{norm_kw}_" in f"_{norm_col}_":
                best_score = max(best_score, 85 + len(norm_kw))
        elif norm_kw in tokens:
            best_score = max(best_score, 75 + len(norm_kw))
        elif len(norm_kw) >= 4 and norm_kw in norm_col:
            best_score = max(best_score, 45 + len(norm_kw))

    return best_score


def auto_detect_columns(columns: Iterable[str]) -> dict[str, str | None]:
    """
    Automatically match uploaded dataframe columns to standard StockThat fields.

    Guarantees that each source column is assigned to at most one standard field.
    """
    raw_columns = [str(col) for col in columns]
    normalized_pairs = [(col, normalize_column_name(col)) for col in raw_columns]

    candidates: list[tuple[int, int, str, str]] = []
    for field_idx, spec in enumerate(FIELD_SPECS):
        for orig_col, norm_col in normalized_pairs:
            score = _score_column_for_field(norm_col, spec)
            if score > 0:
                # Required fields win ties via lower field_idx (negative for descending sort)
                candidates.append((score, -field_idx, spec.key, orig_col))

    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)

    mapping: dict[str, str | None] = {spec.key: None for spec in FIELD_SPECS}
    used_columns: set[str] = set()

    for _score, _neg_idx, field_key, orig_col in candidates:
        if mapping[field_key] is None and orig_col not in used_columns:
            mapping[field_key] = orig_col
            used_columns.add(orig_col)

    return mapping


def validate_mapping(
    mapping: dict[str, str | None],
    available_columns: Iterable[str] | None = None,
) -> list[str]:
    """Return a list of Turkish validation error messages for an incomplete/conflicting mapping."""
    errors: list[str] = []
    avail_set = set(str(c) for c in available_columns) if available_columns is not None else None

    for field_key in REQUIRED_FIELDS:
        spec = FIELD_SPEC_MAP[field_key]
        chosen = mapping.get(field_key)
        if not chosen:
            errors.append(f"Zorunlu alan eşleştirilmedi: **{spec.label}** (`{field_key}`).")
        elif avail_set is not None and chosen not in avail_set:
            errors.append(
                f"**{spec.label}** için seçilen `{chosen}` sütunu dosyada bulunamadı."
            )

    seen_cols: dict[str, str] = {}
    for spec in FIELD_SPECS:
        chosen = mapping.get(spec.key)
        if not chosen:
            continue
        if avail_set is not None and chosen not in avail_set:
            errors.append(
                f"**{spec.label}** için seçilen `{chosen}` sütunu dosyada bulunamadı."
            )
        if chosen in seen_cols:
            other_label = FIELD_SPEC_MAP[seen_cols[chosen]].label
            errors.append(
                f"`{chosen}` sütunu birden fazla alana atanmış ({other_label} ve {spec.label})."
            )
        else:
            seen_cols[chosen] = spec.key

    return errors


def export_mapping_template(
    mapping: dict[str, str | None],
    defaults: dict[str, Any],
) -> str:
    """Serialize column mapping and optional default values into a JSON template string."""
    payload = {
        "version": 1,
        "mapping": {spec.key: mapping.get(spec.key) for spec in FIELD_SPECS},
        "defaults": {
            "category": str(defaults.get("category", DEFAULT_FIELD_VALUES["category"])),
            "unit_cost": float(defaults.get("unit_cost", DEFAULT_FIELD_VALUES["unit_cost"])),
            "selling_price": float(
                defaults.get("selling_price", DEFAULT_FIELD_VALUES["selling_price"])
            ),
            "lead_time_days": int(
                defaults.get("lead_time_days", DEFAULT_FIELD_VALUES["lead_time_days"])
            ),
        },
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def import_mapping_template(
    raw_content: str | bytes,
    available_columns: Iterable[str],
) -> tuple[dict[str, str | None], dict[str, Any], list[str]]:
    """
    Parse a saved JSON mapping template and align it with the current file's columns.

    Returns `(mapping, defaults, warnings)`.
    """
    if isinstance(raw_content, bytes):
        text = raw_content.decode("utf-8-sig")
    else:
        text = raw_content

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Geçersiz JSON şablon dosyası: {exc}") from exc

    if not isinstance(data, dict) or "mapping" not in data:
        raise ValueError("Şablon dosyası beklenen `mapping` yapısını içermiyor.")

    avail_set = set(str(c) for c in available_columns)
    raw_mapping = data.get("mapping", {})
    raw_defaults = data.get("defaults", {})

    mapping: dict[str, str | None] = {spec.key: None for spec in FIELD_SPECS}
    warnings: list[str] = []
    used_cols: set[str] = set()

    for spec in FIELD_SPECS:
        col_name = raw_mapping.get(spec.key)
        if col_name is None or col_name == "":
            continue
        col_str = str(col_name)
        if col_str not in avail_set:
            warnings.append(
                f"Şablondaki `{col_str}` sütunu ({spec.label}) yüklenen dosyada bulunamadı."
            )
            continue
        if col_str in used_cols:
            warnings.append(
                f"Şablondaki `{col_str}` sütunu birden fazla alana atanmış, tekrar atlandı."
            )
            continue
        mapping[spec.key] = col_str
        used_cols.add(col_str)

    defaults: dict[str, Any] = {
        "category": str(raw_defaults.get("category") or DEFAULT_FIELD_VALUES["category"]),
        "unit_cost": float(
            raw_defaults.get("unit_cost", DEFAULT_FIELD_VALUES["unit_cost"])
        ),
        "selling_price": float(
            raw_defaults.get("selling_price", DEFAULT_FIELD_VALUES["selling_price"])
        ),
        "lead_time_days": int(
            raw_defaults.get("lead_time_days", DEFAULT_FIELD_VALUES["lead_time_days"])
        ),
    }

    return mapping, defaults, warnings
