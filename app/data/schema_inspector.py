"""UZEX Dataset Schema Inspector.

Discovers real tables, column names, data types, nulls, unique values,
numeric ranges, date ranges, and candidate join relationships.
"""

from dataclasses import dataclass, field
import glob
import os
from pathlib import Path
from typing import Any, Dict, List, Optional
import pandas as pd


@dataclass
class ColumnStats:
    name: str
    dtype: str
    non_null_count: int
    null_count: int
    null_percentage: float
    unique_count: int
    sample_values: List[Any]
    min_val: Optional[Any] = None
    max_val: Optional[Any] = None


@dataclass
class TableReport:
    table_name: str
    file_path: str
    file_size_bytes: int
    row_count: int
    column_count: int
    columns: Dict[str, ColumnStats] = field(default_factory=dict)
    primary_key_candidate: Optional[str] = None
    duplicate_pk_count: int = 0
    date_ranges: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    numeric_ranges: Dict[str, Dict[str, Any]] = field(default_factory=dict)


class SchemaInspector:
    """Inspects raw dataset files without making unverified assumptions."""

    def __init__(self, raw_data_dir: str):
        self.raw_data_dir = Path(raw_data_dir)
        self.reports: Dict[str, TableReport] = {}

    def get_csv_files(self) -> List[Path]:
        return sorted(list(self.raw_data_dir.glob("*.csv")))

    def inspect_file(self, file_path: Path, sample_limit: Optional[int] = None) -> TableReport:
        table_name = file_path.stem
        file_size = file_path.stat().st_size

        # Read CSV with UTF-8
        df = pd.read_csv(file_path, nrows=sample_limit, low_memory=False, dtype=str)
        row_count = len(df)
        col_count = len(df.columns)

        report = TableReport(
            table_name=table_name,
            file_path=str(file_path),
            file_size_bytes=file_size,
            row_count=row_count,
            column_count=col_count,
        )

        for col in df.columns:
            series = df[col]
            non_null = series.dropna()
            non_null_cnt = len(non_null)
            null_cnt = len(series) - non_null_cnt
            null_pct = (null_cnt / len(series) * 100.0) if len(series) > 0 else 0.0
            unique_cnt = series.nunique()
            sample_vals = non_null.head(3).tolist()

            # Check if likely primary key candidate
            if unique_cnt == row_count and row_count > 0 and null_cnt == 0:
                if report.primary_key_candidate is None:
                    report.primary_key_candidate = col

            col_stats = ColumnStats(
                name=col,
                dtype=str(series.dtype),
                non_null_count=non_null_cnt,
                null_count=null_cnt,
                null_percentage=round(null_pct, 2),
                unique_count=unique_cnt,
                sample_values=sample_vals,
            )

            # Check for dates (DD.MM.YYYY)
            date_col = False
            if "дата" in col.lower() or "date" in col.lower() or "действует" in col.lower():
                try:
                    parsed_dates = pd.to_datetime(non_null, format="%d.%m.%Y", errors="coerce").dropna()
                    if len(parsed_dates) > 0:
                        report.date_ranges[col] = {
                            "min": parsed_dates.min().strftime("%Y-%m-%d"),
                            "max": parsed_dates.max().strftime("%Y-%m-%d"),
                            "parsed_count": len(parsed_dates),
                            "invalid_count": len(non_null) - len(parsed_dates),
                        }
                        date_col = True
                except Exception:
                    pass

            # Check for numeric columns (values with spaces or dots/commas)
            if not date_col:
                try:
                    # Clean space-separated numbers
                    cleaned_nums = (
                        non_null.str.replace(" ", "", regex=False)
                        .str.replace(",", ".", regex=False)
                    )
                    parsed_nums = pd.to_numeric(cleaned_nums, errors="coerce").dropna()
                    if len(parsed_nums) > 0.8 * len(non_null) and len(parsed_nums) > 0:
                        report.numeric_ranges[col] = {
                            "min": float(parsed_nums.min()),
                            "max": float(parsed_nums.max()),
                            "median": float(parsed_nums.median()),
                            "count": len(parsed_nums),
                        }
                except Exception:
                    pass

            report.columns[col] = col_stats

        # Check duplicates if primary key was selected
        if report.primary_key_candidate:
            pk_series = df[report.primary_key_candidate]
            report.duplicate_pk_count = int(pk_series.duplicated().sum())

        self.reports[table_name] = report
        return report

    def inspect_all(self, sample_limit: Optional[int] = None) -> Dict[str, TableReport]:
        for f in self.get_csv_files():
            self.inspect_file(f, sample_limit=sample_limit)
        return self.reports

    def check_relationships(self) -> Dict[str, Any]:
        """Validate candidate foreign key relationships between discovered tables."""
        rels = {}
        # We check relations between deals, contracts, participants, brokers, usd_rates
        # Load keys from reference tables
        contracts_path = self.raw_data_dir / "contracts.csv"
        participants_path = self.raw_data_dir / "participants.csv"
        brokers_path = self.raw_data_dir / "brokers.csv"
        rates_path = self.raw_data_dir / "usd_rates.csv"

        contract_ids = set()
        if contracts_path.exists():
            df_c = pd.read_csv(contracts_path, usecols=["Номер контракта"], dtype=str)
            contract_ids = set(df_c["Номер контракта"].dropna().str.strip())

        participant_inns = set()
        if participants_path.exists():
            df_p = pd.read_csv(participants_path, usecols=["ИНН"], dtype=str)
            participant_inns = set(df_p["ИНН"].dropna().str.strip())

        broker_codes = set()
        if brokers_path.exists():
            df_b = pd.read_csv(brokers_path, usecols=["Код брокера"], dtype=str)
            broker_codes = set(df_b["Код брокера"].dropna().str.strip())

        usd_dates = set()
        if rates_path.exists():
            df_r = pd.read_csv(rates_path, usecols=["Дата"], dtype=str)
            usd_dates = set(df_r["Дата"].dropna().str.strip())

        rels["reference_counts"] = {
            "contracts": len(contract_ids),
            "participants": len(participant_inns),
            "brokers": len(broker_codes),
            "usd_rates_dates": len(usd_dates),
        }

        # Check deals sample (or full) for FK integrity
        deals_files = sorted(list(self.raw_data_dir.glob("deals_*.csv")))
        deals_integrity = {}
        for df_file in deals_files:
            df_deals = pd.read_csv(df_file, low_memory=False, dtype=str)
            c_missing = (~df_deals["Номер контракта"].str.strip().isin(contract_ids)).sum()
            seller_missing = (~df_deals["ИНН продавца"].str.strip().isin(participant_inns)).sum()
            buyer_missing = (~df_deals["ИНН покупателя"].str.strip().isin(participant_inns)).sum()
            seller_broker_missing = (~df_deals["Брокер продавца"].str.strip().isin(broker_codes)).sum()
            buyer_broker_missing = (~df_deals["Брокер покупателя"].str.strip().isin(broker_codes)).sum()
            date_missing = (~df_deals["Дата сделки"].str.strip().isin(usd_dates)).sum()

            deals_integrity[df_file.name] = {
                "total_rows": len(df_deals),
                "unmatched_contract_ids": int(c_missing),
                "unmatched_seller_inns": int(seller_missing),
                "unmatched_buyer_inns": int(buyer_missing),
                "unmatched_seller_brokers": int(seller_broker_missing),
                "unmatched_buyer_brokers": int(buyer_broker_missing),
                "unmatched_usd_dates": int(date_missing),
            }

        rels["deals_integrity"] = deals_integrity
        return rels
