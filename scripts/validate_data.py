"""Validates raw data files against structural and numerical invariants."""

import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.data.schema_inspector import SchemaInspector


def validate():
    raw_dir = Path("data/raw/uzex_spot_data")
    assert raw_dir.exists(), f"Missing {raw_dir}"

    inspector = SchemaInspector(str(raw_dir))
    reports = inspector.inspect_all()

    # Check that all expected tables are present
    expected_tables = {
        "brokers": 120,
        "contracts": 6616,
        "participants": 14392,
        "usd_rates": 1765,
        "deals_2022": 84299,
        "deals_2023": 93985,
        "deals_2024": 106647,
        "deals_2025": 115763,
        "deals_2026": 99306,
    }

    print("Checking expected row counts...")
    total_deals = 0
    for tbl, expected_rows in expected_tables.items():
        assert tbl in reports, f"Missing table {tbl}"
        actual = reports[tbl].row_count
        assert actual == expected_rows, f"Table {tbl} row mismatch: expected {expected_rows}, got {actual}"
        print(f"  [OK] {tbl}: {actual:,} rows")
        if tbl.startswith("deals_"):
            total_deals += actual

    assert total_deals == 500000, f"Expected 500,000 total deals, got {total_deals}"
    print(f"  [OK] Total deals: {total_deals:,} (matches specification)")

    # Check relationships
    rels = inspector.check_relationships()
    for fname, metrics in rels["deals_integrity"].items():
        assert metrics["unmatched_contract_ids"] == 0, f"Unmatched contracts in {fname}"
        assert metrics["unmatched_seller_inns"] == 0, f"Unmatched seller INNs in {fname}"
        assert metrics["unmatched_buyer_inns"] == 0, f"Unmatched buyer INNs in {fname}"
        assert metrics["unmatched_seller_brokers"] == 0, f"Unmatched seller brokers in {fname}"
        assert metrics["unmatched_buyer_brokers"] == 0, f"Unmatched buyer brokers in {fname}"
        assert metrics["unmatched_usd_dates"] == 0, f"Unmatched USD dates in {fname}"

    print("  [OK] All foreign key relationships verified with 100% integrity!")
    print("\nALL DATA VALIDATIONS PASSED.")


if __name__ == "__main__":
    validate()
