"""StockThat inventory forecasting, column mapping, and capital optimization engine."""

from .forecaster import analyze_inventory, generate_sku_forecast_series
from .mapper import (
    DEFAULT_FIELD_VALUES,
    FIELD_SPECS,
    OPTIONAL_FIELDS,
    REQUIRED_FIELDS,
    auto_detect_columns,
    export_mapping_template,
    import_mapping_template,
    validate_mapping,
)
from .optimizer import export_executive_report_excel, generate_reallocation_plan
from .processor import (
    DataValidationError,
    clean_numeric_series,
    load_and_validate_data,
    parse_dates_flexible,
    process_mapped_data,
    read_raw_dataframe,
)

__all__ = [
    "DEFAULT_FIELD_VALUES",
    "DataValidationError",
    "FIELD_SPECS",
    "OPTIONAL_FIELDS",
    "REQUIRED_FIELDS",
    "analyze_inventory",
    "auto_detect_columns",
    "clean_numeric_series",
    "export_executive_report_excel",
    "export_mapping_template",
    "generate_reallocation_plan",
    "generate_sku_forecast_series",
    "import_mapping_template",
    "load_and_validate_data",
    "parse_dates_flexible",
    "process_mapped_data",
    "read_raw_dataframe",
    "validate_mapping",
]
