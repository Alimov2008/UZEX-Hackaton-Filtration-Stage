"""Unit and integration tests for the deterministic query engine."""

import pytest
from app.api.schemas import (
    AggregationType,
    FilterOperator,
    FilterSpec,
    MetricSpec,
    OrderBySpec,
    QueryPlan,
    SortDirection,
)
from app.core.query_executor import QueryExecutor
from app.core.query_planner import QueryPlanner, ValidationError
from app.core.sql_builder import SQLBuilder
from app.data.database import DatabaseManager


@pytest.fixture
def db():
    from app.config import DB_PATH
    from pathlib import Path
    if not Path(DB_PATH).exists():
        pytest.skip("data/uzex.duckdb not built - run scripts/ingest_data.py to enable real-data tests")
    return DatabaseManager(read_only=True)


@pytest.fixture
def executor(db):
    return QueryExecutor(db=db)


def test_allowlist_table_validation():
    # Valid table
    plan = QueryPlan(table_or_view="deals")
    QueryPlanner.validate_plan(plan)

    # Invalid table
    with pytest.raises(ValidationError):
        bad_plan = QueryPlan(table_or_view="secret_users_table")
        QueryPlanner.validate_plan(bad_plan)


def test_metric_validation_non_numeric():
    # COUNT on text is valid
    plan = QueryPlan(
        table_or_view="deals",
        metrics=[MetricSpec(aggregation=AggregationType.COUNT, column="product_name")]
    )
    QueryPlanner.validate_plan(plan)

    # SUM on text column must fail validation
    with pytest.raises(ValidationError):
        bad_plan = QueryPlan(
            table_or_view="deals",
            metrics=[MetricSpec(aggregation=AggregationType.SUM, column="product_name")]
        )
        QueryPlanner.validate_plan(bad_plan)


def test_sql_builder_parameterization():
    plan = QueryPlan(
        table_or_view="deals",
        metrics=[MetricSpec(aggregation=AggregationType.COUNT, column="*", alias="total_trades")],
        filters=[
            FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=2025),
            FilterSpec(column="deal_status", operator=FilterOperator.NOT_EQUALS, value="Аннулирован(Не оплачен)")
        ]
    )
    sql, params = SQLBuilder.build(plan)
    assert "?" in sql
    assert params == [2025, "Аннулирован(Не оплачен)"]
    assert "SELECT COUNT(*) AS total_trades" in sql
    assert "FROM deals" in sql


def test_count_trades_execution(executor):
    plan = QueryPlan(
        table_or_view="deals",
        metrics=[MetricSpec(aggregation=AggregationType.COUNT, column="*", alias="total_trades")],
        filters=[FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=2024)]
    )
    res = executor.execute_plan(plan)
    assert res.row_count == 1
    assert res.columns == ["total_trades"]
    # 2024 has 106,647 trades
    assert res.rows[0][0] == 106647
    assert res.execution_time_ms < 1000  # Should be well under 1 second


def test_top_product_by_volume(executor):
    plan = QueryPlan(
        table_or_view="deals",
        dimensions=["product_name"],
        metrics=[MetricSpec(aggregation=AggregationType.SUM, column="amount_uzs", alias="total_uzs")],
        filters=[
            FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=2025),
            FilterSpec(column="deal_status", operator=FilterOperator.NOT_EQUALS, value="Аннулирован(Не оплачен)")
        ],
        order_by=[OrderBySpec(column="total_uzs", direction=SortDirection.DESC)],
        limit=1
    )
    res = executor.execute_plan(plan)
    assert res.row_count == 1
    assert len(res.rows[0]) == 2
    product_name, volume = res.rows[0]
    assert isinstance(product_name, str)
    assert volume > 0


def test_empty_result_handling(executor):
    # Query for a nonexistent year
    plan = QueryPlan(
        table_or_view="deals",
        metrics=[MetricSpec(aggregation=AggregationType.COUNT, column="*", alias="count")],
        filters=[FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=1990)]
    )
    res = executor.execute_plan(plan)
    assert res.row_count == 1
    assert res.rows[0][0] == 0  # COUNT of non-matching rows is 0


def test_nonexistent_entity_filter(executor):
    # Search for nonexistent participant
    plan = QueryPlan(
        table_or_view="v_deals_enriched",
        dimensions=["seller_name"],
        metrics=[MetricSpec(aggregation=AggregationType.COUNT, column="*", alias="deals_cnt")],
        filters=[FilterSpec(column="seller_name", operator=FilterOperator.EQUALS, value="NONEXISTENT COMPANY XYZ")],
        limit=5
    )
    res = executor.execute_plan(plan)
    assert res.row_count == 0  # Zero rows returned for nonexistent company


def test_between_filter(executor):
    plan = QueryPlan(
        table_or_view="deals",
        metrics=[MetricSpec(aggregation=AggregationType.COUNT, column="*", alias="trades")],
        filters=[
            FilterSpec(
                column="deal_date",
                operator=FilterOperator.BETWEEN,
                value="2024-01-01",
                second_value="2024-01-31"
            )
        ]
    )
    res = executor.execute_plan(plan)
    assert res.row_count == 1
    assert res.rows[0][0] > 0
