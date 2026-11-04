"""UZEX Data Cleaning and Normalization Layer.

Safe parsing of Uzbek/Russian formatted numbers, dates, INN identifiers,
currencies, and volume/price calculation rules as specified in the official README.
"""

from datetime import datetime
import re
from typing import Any, Optional, Union
import numpy as np
import pandas as pd


def clean_numeric_str(val: Any) -> Optional[float]:
    """Cleans numeric strings with spaces, non-breaking spaces, or commas into float."""
    if val is None or pd.isna(val):
        return None
    if isinstance(val, (int, float)):
        return float(val) if not np.isnan(val) else None

    s = str(val).strip()
    if not s:
        return None

    # Replace non-breaking spaces and regular spaces
    s = s.replace("\xa0", "").replace(" ", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def clean_int_str(val: Any) -> Optional[int]:
    """Cleans integers, handling potential float strings or spaces."""
    num = clean_numeric_str(val)
    if num is None:
        return None
    return int(round(num))


def clean_date_str(val: Any) -> Optional[str]:
    """Parses DD.MM.YYYY dates into ISO format YYYY-MM-DD.

    Returns None for invalid/missing dates.
    """
    if val is None or pd.isna(val):
        return None
    s = str(val).strip()
    if not s:
        return None

    # Try standard DD.MM.YYYY
    parts = s.split(".")
    if len(parts) == 3:
        try:
            day, month, year = int(parts[0]), int(parts[1]), int(parts[2])
            return f"{year:04d}-{month:02d}-{day:02d}"
        except (ValueError, TypeError):
            pass

    # Fallback to pd.to_datetime
    try:
        dt = pd.to_datetime(s, dayfirst=True, errors="coerce")
        if pd.notna(dt):
            return dt.strftime("%Y-%m-%d")
    except Exception:
        pass
    return None


def clean_inn_str(val: Any) -> Optional[str]:
    """Normalizes 9-digit INN / STIR numbers as clean 9-character strings."""
    if val is None or pd.isna(val):
        return None
    s = str(val).strip()
    # Remove any decimal or float artifacts like '123456789.0'
    if "." in s:
        s = s.split(".")[0]
    # Digits only
    digits = re.sub(r"\D", "", s)
    if not digits:
        return None
    if len(digits) < 9:
        digits = digits.zfill(9)
    return digits[:9]


def clean_text_str(val: Any) -> Optional[str]:
    """Cleans and trims text strings."""
    if val is None or pd.isna(val):
        return None
    s = str(val).strip()
    if not s:
        return None
    # Normalize multiple whitespace characters
    return re.sub(r"\s+", " ", s)


class DataCleaner:
    """Orchestrates cleaning of individual tables."""

    @staticmethod
    def clean_brokers(df: pd.DataFrame) -> pd.DataFrame:
        cleaned = pd.DataFrame()
        cleaned["broker_code"] = df["Код брокера"].astype(str).str.strip()
        cleaned["broker_name"] = df["Наименование"].apply(clean_text_str)
        cleaned["inn"] = df["ИНН"].apply(clean_inn_str)
        cleaned["region"] = df["Регион"].apply(clean_text_str)
        return cleaned

    @staticmethod
    def clean_participants(df: pd.DataFrame) -> pd.DataFrame:
        cleaned = pd.DataFrame()
        cleaned["inn"] = df["ИНН"].apply(clean_inn_str)
        cleaned["name"] = df["Наименование"].apply(clean_text_str)
        cleaned["region"] = df["Регион"].apply(clean_text_str)
        cleaned["activity_type"] = df["Вид деятельности"].apply(clean_text_str)
        cleaned["role"] = df["Роль"].apply(clean_text_str)
        cleaned["vat_payer"] = df["Плательщик НДС"].apply(
            lambda x: True if str(x).strip().lower() in ["да", "yes", "true", "1"] else False
        )
        return cleaned

    @staticmethod
    def clean_usd_rates(df: pd.DataFrame) -> pd.DataFrame:
        cleaned = pd.DataFrame()
        cleaned["rate_date"] = df["Дата"].apply(clean_date_str)
        cleaned["usd_rate"] = df["Курс"].apply(clean_numeric_str)
        return cleaned.dropna(subset=["rate_date", "usd_rate"])

    @staticmethod
    def clean_contracts(df: pd.DataFrame) -> pd.DataFrame:
        cleaned = pd.DataFrame()
        cleaned["contract_id"] = df["Номер контракта"].astype(str).str.strip()
        cleaned["product_name"] = df["Наименование продукта"].apply(clean_text_str)
        cleaned["brand"] = df["Марка товара"].apply(clean_text_str) if "Марка товара" in df.columns else None
        cleaned["size"] = df["Размер товара"].apply(clean_text_str) if "Размер товара" in df.columns else None
        cleaned["grade"] = df["Сорт товара"].apply(clean_text_str) if "Сорт товара" in df.columns else None
        cleaned["product_type"] = df["Тип товара"].apply(clean_text_str) if "Тип товара" in df.columns else None
        cleaned["product_class"] = df["Класс товара"].apply(clean_text_str) if "Класс товара" in df.columns else None
        cleaned["tnved_code"] = df["Код ТН ВЭД"].astype(str).str.strip() if "Код ТН ВЭД" in df.columns else None
        cleaned["product_group"] = df["Группа товара"].apply(clean_text_str) if "Группа товара" in df.columns else None
        cleaned["category"] = df["Категория товара"].apply(clean_text_str) if "Категория товара" in df.columns else None
        cleaned["industry"] = df["Отрасль промышленности"].apply(clean_text_str) if "Отрасль промышленности" in df.columns else None
        cleaned["unit"] = df["Единица измерения"].apply(clean_text_str)
        cleaned["lot_size"] = df["Лот"].apply(clean_numeric_str)
        cleaned["currency"] = df["Валюта"].apply(clean_text_str)
        cleaned["base_price"] = df["Базисная цена"].apply(clean_numeric_str)
        cleaned["deposit_pct"] = df["Сумма залога"].apply(clean_numeric_str) if "Сумма залога" in df.columns else None
        cleaned["delivery_basis"] = df["Базис поставки"].apply(clean_text_str) if "Базис поставки" in df.columns else None
        cleaned["packaging"] = df["Упаковка"].apply(clean_text_str) if "Упаковка" in df.columns else None
        cleaned["region"] = df["Регион"].apply(clean_text_str)
        cleaned["warehouse_address"] = df["Адрес склада"].apply(clean_text_str) if "Адрес склада" in df.columns else None
        cleaned["trading_type"] = df["Тип торгов"].apply(clean_text_str)
        cleaned["contract_type"] = df["Тип контракта"].apply(clean_text_str)
        cleaned["contract_form"] = df["Форма контракта"].apply(clean_text_str)
        cleaned["payment_deadline_days"] = df["Срок оплаты"].apply(clean_int_str) if "Срок оплаты" in df.columns else None
        cleaned["delivery_deadline_days"] = df["Срок поставки"].apply(clean_int_str) if "Срок поставки" in df.columns else None
        cleaned["seller_inn"] = df["ИНН продавца"].apply(clean_inn_str)
        cleaned["reg_date"] = df["Дата регистрации"].apply(clean_date_str) if "Дата регистрации" in df.columns else None
        cleaned["valid_until"] = df["Действует до"].apply(clean_date_str) if "Действует до" in df.columns else None
        return cleaned

    @staticmethod
    def clean_deals(df: pd.DataFrame) -> pd.DataFrame:
        cleaned = pd.DataFrame()
        cleaned["deal_id"] = df["Номер сделки"].astype(str).str.strip()
        cleaned["deal_date"] = df["Дата сделки"].apply(clean_date_str)
        cleaned["deal_time"] = df["Время сделки"].astype(str).str.strip()
        cleaned["trading_type"] = df["Тип торгов"].apply(clean_text_str)
        cleaned["quantity_lots"] = df["Количество"].apply(clean_numeric_str)
        cleaned["deal_amount"] = df["Сумма сделки"].apply(clean_numeric_str)
        cleaned["start_price"] = df["Стартовая цена"].apply(clean_numeric_str)
        cleaned["contract_id"] = df["Номер контракта"].astype(str).str.strip()
        cleaned["product_name"] = df["Наименование товара"].apply(clean_text_str)
        cleaned["lot_size"] = df["Лот"].apply(clean_numeric_str)
        cleaned["unit"] = df["Единица измерения"].apply(clean_text_str)
        cleaned["region"] = df["Регион"].apply(clean_text_str)
        cleaned["contract_type"] = df["Тип контракта"].apply(clean_text_str)
        cleaned["contract_form"] = df["Форма контракта"].apply(clean_text_str)
        cleaned["deal_status"] = df["Состояние сделки"].apply(clean_text_str)
        cleaned["seller_inn"] = df["ИНН продавца"].apply(clean_inn_str)
        cleaned["buyer_inn"] = df["ИНН покупателя"].apply(clean_inn_str)
        cleaned["seller_broker"] = df["Брокер продавца"].astype(str).str.strip()
        cleaned["buyer_broker"] = df["Брокер покупателя"].astype(str).str.strip()
        cleaned["payment_date"] = df["Дата оплаты"].apply(clean_date_str)
        cleaned["delivery_date"] = df["Дата поставки"].apply(clean_date_str)
        cleaned["delivered_lots"] = df["Поставлено"].apply(clean_numeric_str)

        # Computed fields according to UZEX formula
        # Volume in units = quantity_lots * lot_size
        cleaned["volume_units"] = cleaned["quantity_lots"] * cleaned["lot_size"]
        # Unit price = deal_amount / (quantity_lots * lot_size)
        cleaned["unit_price"] = np.where(
            cleaned["volume_units"] > 0,
            cleaned["deal_amount"] / cleaned["volume_units"],
            np.nan
        )
        return cleaned
