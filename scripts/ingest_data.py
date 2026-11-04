"""UZEX Data Ingestion Pipeline.

Loads, validates, cleans, standardizes currencies, and inserts all raw CSV data
into the DuckDB analytical database (data/uzex.duckdb).
"""

import os
import sys
import time
from pathlib import Path
import pandas as pd
from tabulate import tabulate

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.data.cleaner import clean_date_str
from app.data.database import DatabaseManager
from app.data.loader import DataLoader


def ingest(db_path: str = "data/uzex.duckdb", raw_dir: str = "data/raw/uzex_spot_data"):
    print("=" * 60)
    print("UZEX AI HACKATHON 2026 — DUCKDB DATA INGESTION PIPELINE")
    print("=" * 60)

    start_time = time.time()
    db = DatabaseManager(db_path=db_path)
    loader = DataLoader(raw_data_dir=raw_dir)

    # 1. Reset / Initialize schema
    print("\n[1/5] Initializing DuckDB database schema and indexes...")
    if os.path.exists(db_path):
        os.remove(db_path)
    db.initialize_schema()
    print(f"  Initialized schema at {db_path}")

    # 2. Ingest Reference Tables
    print("\n[2/5] Loading reference tables...")
    with db.session(read_only=False) as conn:
        # Brokers
        print("  Loading brokers.csv...")
        df_brokers = loader.load_brokers()
        conn.register("df_brokers", df_brokers)
        conn.execute("INSERT INTO brokers SELECT * FROM df_brokers")
        conn.unregister("df_brokers")
        print(f"  -> Inserted {len(df_brokers):,} brokers.")

        # Participants
        print("  Loading participants.csv...")
        df_participants = loader.load_participants()
        conn.register("df_participants", df_participants)
        conn.execute("INSERT INTO participants SELECT * FROM df_participants")
        conn.unregister("df_participants")
        print(f"  -> Inserted {len(df_participants):,} participants.")

        # USD Rates
        print("  Loading usd_rates.csv...")
        df_rates = loader.load_usd_rates()
        conn.register("df_rates", df_rates)
        conn.execute("INSERT INTO usd_rates SELECT * FROM df_rates")
        conn.unregister("df_rates")
        print(f"  -> Inserted {len(df_rates):,} USD rate records.")

        # Contracts
        print("  Loading contracts.csv...")
        df_contracts = loader.load_contracts()
        conn.register("df_contracts", df_contracts)
        conn.execute("INSERT INTO contracts SELECT * FROM df_contracts")
        conn.unregister("df_contracts")
        print(f"  -> Inserted {len(df_contracts):,} contracts.")

    # 3. Stream & Ingest Deals by Year
    print("\n[3/5] Loading and enriching deals files (2022 - 2026)...")
    total_deals_loaded = 0
    with db.session(read_only=False) as conn:
        for fname, df_deals in loader.load_all_deals_generator():
            t0 = time.time()
            # Add year and month columns
            deal_dates = pd.to_datetime(df_deals["deal_date"], errors="coerce")
            df_deals["deal_year"] = deal_dates.dt.year.astype("Int64")
            df_deals["deal_month"] = deal_dates.dt.month.astype("Int64")

            # Rearrange columns to match table definition
            cols_order = [
                "deal_id", "deal_date", "deal_year", "deal_month", "deal_time",
                "trading_type", "quantity_lots", "lot_size", "unit", "volume_units",
                "deal_amount", "currency", "usd_rate", "amount_uzs",
                "start_price", "unit_price", "contract_id", "product_name",
                "region", "contract_type", "contract_form", "deal_status",
                "seller_inn", "buyer_inn", "seller_broker", "buyer_broker",
                "payment_date", "delivery_date", "delivered_lots"
            ]
            df_deals_ordered = df_deals[cols_order]

            conn.register("df_deals_chunk", df_deals_ordered)
            conn.execute("INSERT INTO deals SELECT * FROM df_deals_chunk")
            conn.unregister("df_deals_chunk")

            elapsed = time.time() - t0
            total_deals_loaded += len(df_deals_ordered)
            print(f"  -> {fname}: loaded {len(df_deals_ordered):,} deals in {elapsed:.2f}s (running total: {total_deals_loaded:,})")

    # 4. Verification & Integrity Checks
    print("\n[4/5] Verifying database records and row counts...")
    counts = db.get_table_counts()
    for tbl, cnt in counts.items():
        print(f"  {tbl}: {cnt:,} rows")

    assert counts["deals"] == 500000, f"Expected 500,000 deals, found {counts['deals']}"
    assert counts["contracts"] == 6616, f"Expected 6,616 contracts, found {counts['contracts']}"
    assert counts["participants"] == 14392, f"Expected 14,392 participants, found {counts['participants']}"
    assert counts["brokers"] == 120, f"Expected 120 brokers, found {counts['brokers']}"
    assert counts["usd_rates"] == 1765, f"Expected 1,765 usd_rates, found {counts['usd_rates']}"

    # 5. Execute 5 Real Analytical Demonstration Queries
    print("\n[5/5] Executing 5 real analytical SQL queries against DuckDB...")
    queries = [
        (
            "Query 1: Total Trading Volume (UZS) by Year",
            """
            SELECT 
                deal_year AS year,
                COUNT(*) AS trade_count,
                ROUND(SUM(amount_uzs) / 1e12, 2) AS total_volume_trillion_uzs
            FROM deals
            GROUP BY deal_year
            ORDER BY year
            """
        ),
        (
            "Query 2: Top 5 Traded Products by Total Quantity Volume in 2025",
            """
            SELECT 
                product_name,
                unit,
                ROUND(SUM(volume_units), 2) AS total_units,
                COUNT(*) AS trade_count
            FROM deals
            WHERE deal_year = 2025 AND deal_status != 'Аннулирован(Не оплачен)'
            GROUP BY product_name, unit
            ORDER BY total_units DESC
            LIMIT 5
            """
        ),
        (
            "Query 3: Top 5 Most Active Trading Participants (by Deal Count) in 2024",
            """
            SELECT 
                p.name AS participant_name,
                p.region,
                COUNT(*) AS total_deals,
                ROUND(SUM(d.amount_uzs) / 1e9, 2) AS total_turnover_billion_uzs
            FROM (
                SELECT deal_id, seller_inn AS inn, amount_uzs FROM deals WHERE deal_year = 2024
                UNION ALL
                SELECT deal_id, buyer_inn AS inn, amount_uzs FROM deals WHERE deal_year = 2024
            ) d
            JOIN participants p ON d.inn = p.inn
            GROUP BY p.name, p.region
            ORDER BY total_deals DESC
            LIMIT 5
            """
        ),
        (
            "Query 4: Average Unit Price and Spread for Top Commodity in 2025",
            """
            SELECT 
                product_name,
                unit,
                COUNT(*) AS deals_count,
                ROUND(MIN(unit_price), 2) AS min_price,
                ROUND(AVG(unit_price), 2) AS avg_price,
                ROUND(MAX(unit_price), 2) AS max_price
            FROM deals
            WHERE deal_year = 2025 AND currency = 'UZS' AND deal_status != 'Аннулирован(Не оплачен)'
            GROUP BY product_name, unit
            ORDER BY deals_count DESC
            LIMIT 3
            """
        ),
        (
            "Query 5: Deal Count Distribution by Deal Status across all 500,000 records",
            """
            SELECT 
                deal_status,
                COUNT(*) AS deal_count,
                ROUND(COUNT(*) * 100.0 / 500000, 2) AS pct_of_total,
                ROUND(SUM(amount_uzs) / 1e12, 2) AS volume_trillion_uzs
            FROM deals
            GROUP BY deal_status
            ORDER BY deal_count DESC
            """
        )
    ]

    for title, sql in queries:
        print(f"\n--- {title} ---")
        cols, rows = db.execute_query(sql)
        print(tabulate(rows, headers=cols, tablefmt="github"))

    total_time = time.time() - start_time
    print(f"\nINGESTION COMPLETED SUCCESSFULLY in {total_time:.1f}s!")

    # Write docs/database_schema.md
    generate_schema_docs()


def generate_schema_docs():
    schema_doc = """# UZEX DuckDB Analytical Database Schema

## Overview
The UZEX Intelligence engine uses an embedded, high-performance **DuckDB** database stored at `data/uzex.duckdb`.
The analytical database normalizes 500,000 transaction records spanning 2022 through 2026, contracts, participants, brokers, and daily official exchange rates.

## Tables & Columns

### 1. `deals` (500,000 rows)
Primary analytical fact table containing individual transactions.
- `deal_id` (VARCHAR, PK): Unique trade identifier.
- `deal_date` (DATE, Indexed): Date when transaction occurred.
- `deal_year` (INTEGER, Indexed): Extracted calendar year (2022-2026).
- `deal_month` (INTEGER): Extracted calendar month (1-12).
- `deal_time` (VARCHAR): Transaction timestamp (Tashkent time).
- `trading_type` (VARCHAR): Auction type (Английский аукцион, Обратный аукцион, Двусторонний аукцион).
- `quantity_lots` (DOUBLE): Number of lots traded.
- `lot_size` (DOUBLE): Measurement units per single lot.
- `unit` (VARCHAR): Physical unit of measurement (kg, ton, piece, m3, etc.).
- `volume_units` (DOUBLE): Physical volume calculated as `quantity_lots * lot_size`.
- `deal_amount` (DOUBLE): Nominal transaction amount in contract currency.
- `currency` (VARCHAR): 'UZS' for domestic contracts or 'USD' for export contracts.
- `usd_rate` (DOUBLE): Official exchange rate on `deal_date`.
- `amount_uzs` (DOUBLE): Standardized financial volume in UZS (`deal_amount * usd_rate` for USD, `deal_amount` for UZS).
- `start_price` (DOUBLE): Auction starting price per unit.
- `unit_price` (DOUBLE): Effective traded unit price (`deal_amount / volume_units`).
- `contract_id` (VARCHAR, FK -> contracts.contract_id, Indexed).
- `product_name` (VARCHAR, Indexed): Full product specification.
- `region` (VARCHAR): Warehouse region of seller.
- `contract_type` (VARCHAR): 'Внутренний' or 'Экспортный'.
- `contract_form` (VARCHAR): 'Спот', 'Форвард', or 'Фьючерс'.
- `deal_status` (VARCHAR, Indexed): Status on snapshot date (Исполнен, Оплачен, Новый, Аннулирован(Не оплачен), etc.).
- `seller_inn` (VARCHAR, FK -> participants.inn, Indexed).
- `buyer_inn` (VARCHAR, FK -> participants.inn, Indexed).
- `seller_broker` (VARCHAR, FK -> brokers.broker_code).
- `buyer_broker` (VARCHAR, FK -> brokers.broker_code).
- `payment_date` (DATE): Actual payment date (NULL if unpaid).
- `delivery_date` (DATE): Actual goods delivery date (NULL if undelivered).
- `delivered_lots` (DOUBLE): Quantity of lots physically delivered.

### 2. `contracts` (6,616 rows)
Contract master data catalog registered by commodity producers/sellers.
- `contract_id` (VARCHAR, PK): Contract number.
- `product_name` (VARCHAR): Commodity name.
- `brand` (VARCHAR): Commodity brand.
- `size` (VARCHAR): Dimensions/sizing.
- `grade` (VARCHAR): Grade/quality class.
- `product_type` (VARCHAR): Product type specification.
- `product_class` (VARCHAR): Product classification.
- `tnved_code` (VARCHAR): Harmonized System (HS / TN VED) code.
- `product_group` (VARCHAR): Broad commodity grouping.
- `category` (VARCHAR): Category of commodity.
- `industry` (VARCHAR): Sector / industry branch.
- `unit` (VARCHAR): Measurement unit.
- `lot_size` (DOUBLE): Size per lot.
- `currency` (VARCHAR): 'Узбекский сум' or 'Доллар США'.
- `base_price` (DOUBLE): Baseline catalog registration price.
- `deposit_pct` (DOUBLE): Required deposit %.
- `delivery_basis` (VARCHAR): Incoterms delivery basis (e.g., EXW, FCA, CPT).
- `packaging` (VARCHAR): Packaging specifications.
- `region` (VARCHAR): Storage region.
- `warehouse_address` (VARCHAR): Storage facility address.
- `trading_type` (VARCHAR): Trading auction format.
- `contract_type` (VARCHAR): 'Внутренний' or 'Экспортный'.
- `contract_form` (VARCHAR): 'Спот', 'Форвард', or 'Фьючерс'.
- `payment_deadline_days` (INTEGER): Payment timeline (calendar days from deal).
- `delivery_deadline_days` (INTEGER): Delivery timeline (calendar days from payment).
- `seller_inn` (VARCHAR, FK -> participants.inn).
- `reg_date` (DATE): Contract listing date.
- `valid_until` (DATE): Contract validity expiration date.

### 3. `participants` (14,392 rows)
Registered market legal entities acting as buyers or sellers.
- `inn` (VARCHAR, PK): 9-digit tax identification number.
- `name` (VARCHAR, Indexed): Registered company name.
- `region` (VARCHAR): Administrative region of registration.
- `activity_type` (VARCHAR): Economic industry activity.
- `role` (VARCHAR): Primary participant role ('Продавец' / 'Покупатель').
- `vat_payer` (BOOLEAN): VAT payer flag.

### 4. `brokers` (120 rows)
Licensed exchange brokerage firms.
- `broker_code` (VARCHAR, PK): Official exchange broker identifier.
- `broker_name` (VARCHAR): Brokerage firm legal name.
- `inn` (VARCHAR): Broker INN.
- `region` (VARCHAR): Region of broker headquarters.

### 5. `usd_rates` (1,765 rows)
Daily official exchange rates used for accurate financial conversions.
- `rate_date` (DATE, PK): Calendar date (2022-01-01 to 2026-10-31).
- `usd_rate` (DOUBLE): UZS per 1 USD.

## Views

- `v_active_deals`: Filtered subset excluding `Аннулирован(Не оплачен)` (cancelled trades).
- `v_deals_enriched`: Complete multi-table view pre-joining seller and buyer participant names, broker names, and contract metadata.
"""
    with open("docs/database_schema.md", "w", encoding="utf-8") as f:
        f.write(schema_doc)
    print("Saved docs/database_schema.md")


if __name__ == "__main__":
    ingest()
