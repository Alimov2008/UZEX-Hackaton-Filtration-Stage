"""UZEX DuckDB Database Manager.

Provides thread-safe connections, database initialization, schema migration,
and analytical query execution capabilities.
"""

from contextlib import contextmanager
import os
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple
import duckdb

from app.config import DB_PATH


class DatabaseManager:
    """Manages the DuckDB analytical database connection and schema."""

    def __init__(self, db_path: str = DB_PATH, read_only: bool = False):
        self.db_path = Path(db_path)
        self.read_only = read_only
        self._ensure_dir()

    def _ensure_dir(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def get_connection(self, read_only: Optional[bool] = None) -> duckdb.DuckDBPyConnection:
        ro = self.read_only if read_only is None else read_only
        # If file doesn't exist yet, we can't open in read_only mode
        if not self.db_path.exists():
            ro = False
        return duckdb.connect(str(self.db_path), read_only=ro)

    @contextmanager
    def session(self, read_only: Optional[bool] = None) -> Generator[duckdb.DuckDBPyConnection, None, None]:
        conn = self.get_connection(read_only=read_only)
        try:
            yield conn
        finally:
            conn.close()

    def initialize_schema(self):
        """Creates normalized relational schema, indexes, and analytical views."""
        with self.session(read_only=False) as conn:
            conn.execute("""
            -- 1. Brokers Table
            CREATE TABLE IF NOT EXISTS brokers (
                broker_code VARCHAR PRIMARY KEY,
                broker_name VARCHAR,
                inn VARCHAR,
                region VARCHAR
            );

            -- 2. Participants Table
            CREATE TABLE IF NOT EXISTS participants (
                inn VARCHAR PRIMARY KEY,
                name VARCHAR,
                region VARCHAR,
                activity_type VARCHAR,
                role VARCHAR,
                vat_payer BOOLEAN
            );

            -- 3. USD Rates Table
            CREATE TABLE IF NOT EXISTS usd_rates (
                rate_date DATE PRIMARY KEY,
                usd_rate DOUBLE
            );

            -- 4. Contracts Table
            CREATE TABLE IF NOT EXISTS contracts (
                contract_id VARCHAR PRIMARY KEY,
                product_name VARCHAR,
                brand VARCHAR,
                size VARCHAR,
                grade VARCHAR,
                product_type VARCHAR,
                product_class VARCHAR,
                tnved_code VARCHAR,
                product_group VARCHAR,
                category VARCHAR,
                industry VARCHAR,
                unit VARCHAR,
                lot_size DOUBLE,
                currency VARCHAR,
                base_price DOUBLE,
                deposit_pct DOUBLE,
                delivery_basis VARCHAR,
                packaging VARCHAR,
                region VARCHAR,
                warehouse_address VARCHAR,
                trading_type VARCHAR,
                contract_type VARCHAR,
                contract_form VARCHAR,
                payment_deadline_days INTEGER,
                delivery_deadline_days INTEGER,
                seller_inn VARCHAR,
                reg_date DATE,
                valid_until DATE
            );

            -- 5. Deals Table
            CREATE TABLE IF NOT EXISTS deals (
                deal_id VARCHAR PRIMARY KEY,
                deal_date DATE,
                deal_year INTEGER,
                deal_month INTEGER,
                deal_time VARCHAR,
                trading_type VARCHAR,
                quantity_lots DOUBLE,
                lot_size DOUBLE,
                unit VARCHAR,
                volume_units DOUBLE,
                deal_amount DOUBLE,
                currency VARCHAR,
                usd_rate DOUBLE,
                amount_uzs DOUBLE,
                start_price DOUBLE,
                unit_price DOUBLE,
                contract_id VARCHAR,
                product_name VARCHAR,
                region VARCHAR,
                contract_type VARCHAR,
                contract_form VARCHAR,
                deal_status VARCHAR,
                seller_inn VARCHAR,
                buyer_inn VARCHAR,
                seller_broker VARCHAR,
                buyer_broker VARCHAR,
                payment_date DATE,
                delivery_date DATE,
                delivered_lots DOUBLE
            );

            -- Indexes for analytical query speed
            CREATE INDEX IF NOT EXISTS idx_deals_date ON deals(deal_date);
            CREATE INDEX IF NOT EXISTS idx_deals_year ON deals(deal_year);
            CREATE INDEX IF NOT EXISTS idx_deals_status ON deals(deal_status);
            CREATE INDEX IF NOT EXISTS idx_deals_product ON deals(product_name);
            CREATE INDEX IF NOT EXISTS idx_deals_seller ON deals(seller_inn);
            CREATE INDEX IF NOT EXISTS idx_deals_buyer ON deals(buyer_inn);
            CREATE INDEX IF NOT EXISTS idx_deals_contract ON deals(contract_id);
            CREATE INDEX IF NOT EXISTS idx_participants_name ON participants(name);

            -- Views
            -- Active deals (excluding cancelled / not paid deals)
            CREATE OR REPLACE VIEW v_active_deals AS
            SELECT * FROM deals
            WHERE deal_status != 'Аннулирован(Не оплачен)';

            -- Enriched deals view for full join queries
            CREATE OR REPLACE VIEW v_deals_enriched AS
            SELECT 
                d.*,
                p_seller.name AS seller_name,
                p_seller.region AS seller_company_region,
                p_buyer.name AS buyer_name,
                p_buyer.region AS buyer_company_region,
                b_seller.broker_name AS seller_broker_name,
                b_buyer.broker_name AS buyer_broker_name,
                c.category AS product_category,
                c.industry AS product_industry,
                c.product_group AS product_group
            FROM deals d
            LEFT JOIN participants p_seller ON d.seller_inn = p_seller.inn
            LEFT JOIN participants p_buyer ON d.buyer_inn = p_buyer.inn
            LEFT JOIN brokers b_seller ON d.seller_broker = b_seller.broker_code
            LEFT JOIN brokers b_buyer ON d.buyer_broker = b_buyer.broker_code
            LEFT JOIN contracts c ON d.contract_id = c.contract_id;
            """)

    def execute_query(
        self, sql: str, params: Optional[List[Any]] = None
    ) -> Tuple[List[str], List[Tuple[Any, ...]]]:
        """Executes a read-only parameterized query and returns column names and row tuples."""
        with self.session(read_only=True) as conn:
            rel = conn.execute(sql, params or [])
            cols = [desc[0] for desc in rel.description] if rel.description else []
            rows = rel.fetchall()
            return cols, rows

    def get_table_counts(self) -> Dict[str, int]:
        with self.session(read_only=True) as conn:
            tables = ["brokers", "participants", "usd_rates", "contracts", "deals"]
            counts = {}
            for t in tables:
                cnt = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                counts[t] = cnt
            return counts
