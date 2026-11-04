"""UZEX Data Loader.

Reads raw CSV files, applies data cleaning and normalization,
and joins exchange rates to compute standardized UZS deal amounts.
"""

from pathlib import Path
from typing import Dict, Generator, List, Optional, Tuple
import pandas as pd

from app.data.cleaner import DataCleaner


class DataLoader:
    """Loads and validates raw files into cleaned pandas DataFrames."""

    def __init__(self, raw_data_dir: str):
        self.raw_data_dir = Path(raw_data_dir)
        self.usd_rates_df: Optional[pd.DataFrame] = None

    def load_brokers(self) -> pd.DataFrame:
        path = self.raw_data_dir / "brokers.csv"
        df = pd.read_csv(path, dtype=str)
        return DataCleaner.clean_brokers(df)

    def load_participants(self) -> pd.DataFrame:
        path = self.raw_data_dir / "participants.csv"
        df = pd.read_csv(path, dtype=str)
        return DataCleaner.clean_participants(df)

    def load_usd_rates(self) -> pd.DataFrame:
        path = self.raw_data_dir / "usd_rates.csv"
        df = pd.read_csv(path, dtype=str)
        cleaned = DataCleaner.clean_usd_rates(df)
        self.usd_rates_df = cleaned
        return cleaned

    def load_contracts(self) -> pd.DataFrame:
        path = self.raw_data_dir / "contracts.csv"
        df = pd.read_csv(path, dtype=str, low_memory=False)
        return DataCleaner.clean_contracts(df)

    def load_deals_file(self, file_path: Path) -> pd.DataFrame:
        """Loads and cleans a single deals CSV file, calculating UZS amounts."""
        df = pd.read_csv(file_path, dtype=str, low_memory=False)
        cleaned = DataCleaner.clean_deals(df)

        # Ensure usd_rates are loaded
        if self.usd_rates_df is None:
            self.load_usd_rates()

        # Add currency based on contract_type: 'Экспортный' -> USD, 'Внутренний' -> UZS
        cleaned["currency"] = cleaned["contract_type"].apply(
            lambda x: "USD" if str(x).strip().lower() == "экспортный" else "UZS"
        )

        # Merge with usd_rates on deal_date == rate_date
        rates = self.usd_rates_df[["rate_date", "usd_rate"]].drop_duplicates(subset=["rate_date"])
        merged = cleaned.merge(rates, left_on="deal_date", right_on="rate_date", how="left")

        # Compute amount_uzs
        # If currency is USD, multiply deal_amount by usd_rate; if UZS, deal_amount
        is_usd = merged["currency"] == "USD"
        merged["amount_uzs"] = merged["deal_amount"].copy()
        merged.loc[is_usd, "amount_uzs"] = (
            merged.loc[is_usd, "deal_amount"] * merged.loc[is_usd, "usd_rate"]
        )

        # Drop temporary merge column
        if "rate_date" in merged.columns:
            merged = merged.drop(columns=["rate_date"])

        return merged

    def get_deals_files(self) -> List[Path]:
        return sorted(list(self.raw_data_dir.glob("deals_*.csv")))

    def load_all_deals_generator(self) -> Generator[Tuple[str, pd.DataFrame], None, None]:
        """Yields (filename, cleaned_df) for each deals CSV to manage memory smoothly."""
        for f in self.get_deals_files():
            yield f.name, self.load_deals_file(f)
