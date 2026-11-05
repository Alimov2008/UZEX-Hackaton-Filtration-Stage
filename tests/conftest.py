"""Shared fixtures: a tiny synthetic DuckDB with the real schema.

The real 500k-row registry is not part of the repo, so bot/formatting tests run
against synthetic rows. Numbers asserted here are the synthetic ones.
"""

import pytest

from app.data.database import DatabaseManager

CANCELLED = "Аннулирован(Не оплачен)"


@pytest.fixture(scope="session")
def synthetic_db(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "test.duckdb"
    mgr = DatabaseManager(db_path=str(path))
    mgr.initialize_schema()
    with mgr.session(read_only=False) as c:
        c.execute("INSERT INTO brokers (broker_code, broker_name) VALUES ('B1','Alfa Broker'),('B2','Beta Broker')")
        c.execute(
            "INSERT INTO participants (inn, name, region, role) VALUES "
            "('111111111','ООО Агро Плюс','Ташкент','Продавец'),"
            "('222222222','Samarqand Tekstil','Самарканд','Покупатель')"
        )
        cols = (
            "deal_id, deal_date, deal_year, deal_month, trading_type, quantity_lots, lot_size, unit, "
            "volume_units, deal_amount, currency, usd_rate, amount_uzs, unit_price, contract_id, "
            "product_name, region, contract_type, contract_form, deal_status, seller_inn, buyer_inn, "
            "seller_broker, buyer_broker"
        )
        rows = []
        for i in range(10):
            year = 2024 if i < 6 else 2025
            product = "Хлопок" if i % 2 == 0 else "Пшеница"
            status = CANCELLED if i == 9 else "Исполнен"
            amount = 1000 * (i + 1)
            rows.append(
                f"('D{i}', DATE '{year}-03-1{i % 9}', {year}, 3, 'Английский аукцион', 1, 10, 'kg', "
                f"10, {amount}, 'UZS', 1, {amount}, 100, 'C1', '{product}', 'Ташкент', "
                f"'Внутренний', 'Спот', '{status}', '111111111', '222222222', 'B1', 'B2')"
            )
        c.execute(f"INSERT INTO deals ({cols}) VALUES " + ",".join(rows))
    return DatabaseManager(db_path=str(path), read_only=True)
