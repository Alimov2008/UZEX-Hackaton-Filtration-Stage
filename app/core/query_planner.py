"""UZEX Query Planner.

Validates that structured query plans conform strictly to the allowlisted
database schema and analytical capabilities, rejecting unsupported operations.
"""

from typing import Dict, List, Set
from app.api.schemas import (
    AggregationType,
    FilterOperator,
    MetricSpec,
    OrderBySpec,
    QueryPlan,
)


class ValidationError(Exception):
    pass


class QueryPlanner:
    """Validates query plans against an explicit allowlist."""

    ALLOWED_TABLES: Set[str] = {
        "deals",
        "v_active_deals",
        "v_deals_enriched",
        "contracts",
        "participants",
        "brokers",
        "usd_rates",
    }

    TABLE_COLUMNS: Dict[str, Set[str]] = {
        "deals": {
            "deal_id", "deal_date", "deal_year", "deal_month", "deal_time",
            "trading_type", "quantity_lots", "lot_size", "unit", "volume_units",
            "deal_amount", "currency", "usd_rate", "amount_uzs",
            "start_price", "unit_price", "contract_id", "product_name",
            "region", "contract_type", "contract_form", "deal_status",
            "seller_inn", "buyer_inn", "seller_broker", "buyer_broker",
            "payment_date", "delivery_date", "delivered_lots"
        },
        "v_active_deals": {
            "deal_id", "deal_date", "deal_year", "deal_month", "deal_time",
            "trading_type", "quantity_lots", "lot_size", "unit", "volume_units",
            "deal_amount", "currency", "usd_rate", "amount_uzs",
            "start_price", "unit_price", "contract_id", "product_name",
            "region", "contract_type", "contract_form", "deal_status",
            "seller_inn", "buyer_inn", "seller_broker", "buyer_broker",
            "payment_date", "delivery_date", "delivered_lots"
        },
        "v_deals_enriched": {
            "deal_id", "deal_date", "deal_year", "deal_month", "deal_time",
            "trading_type", "quantity_lots", "lot_size", "unit", "volume_units",
            "deal_amount", "currency", "usd_rate", "amount_uzs",
            "start_price", "unit_price", "contract_id", "product_name",
            "region", "contract_type", "contract_form", "deal_status",
            "seller_inn", "buyer_inn", "seller_broker", "buyer_broker",
            "payment_date", "delivery_date", "delivered_lots",
            "seller_name", "seller_company_region", "buyer_name", "buyer_company_region",
            "seller_broker_name", "buyer_broker_name",
            "product_category", "product_industry", "product_group"
        },
        "contracts": {
            "contract_id", "product_name", "brand", "size", "grade",
            "product_type", "product_class", "tnved_code", "product_group",
            "category", "industry", "unit", "lot_size", "currency",
            "base_price", "deposit_pct", "delivery_basis", "packaging",
            "region", "warehouse_address", "trading_type", "contract_type",
            "contract_form", "payment_deadline_days", "delivery_deadline_days",
            "seller_inn", "reg_date", "valid_until"
        },
        "participants": {
            "inn", "name", "region", "activity_type", "role", "vat_payer"
        },
        "brokers": {
            "broker_code", "broker_name", "inn", "region"
        },
        "usd_rates": {
            "rate_date", "usd_rate"
        }
    }

    NUMERIC_COLUMNS: Set[str] = {
        "quantity_lots", "lot_size", "volume_units", "deal_amount",
        "usd_rate", "amount_uzs", "start_price", "unit_price",
        "delivered_lots", "base_price", "deposit_pct",
        "payment_deadline_days", "delivery_deadline_days"
    }

    @classmethod
    def validate_plan(cls, plan: QueryPlan) -> None:
        """Validates all aspects of a query plan, raising ValidationError on any violation."""
        if plan.table_or_view not in cls.ALLOWED_TABLES:
            raise ValidationError(f"Target table or view '{plan.table_or_view}' is not in allowlist.")

        allowed_cols = cls.TABLE_COLUMNS[plan.table_or_view]

        # Validate direct select columns
        for col in plan.select_columns:
            if col != "*" and col not in allowed_cols:
                raise ValidationError(f"Column '{col}' is not allowed for table '{plan.table_or_view}'.")

        # Validate dimensions (group by)
        for dim in plan.dimensions:
            if dim not in allowed_cols:
                raise ValidationError(f"Dimension '{dim}' is not valid for table '{plan.table_or_view}'.")

        # Validate metrics
        for m in plan.metrics:
            if m.column != "*" and m.column not in allowed_cols:
                raise ValidationError(f"Metric column '{m.column}' is not valid for table '{plan.table_or_view}'.")

            if m.aggregation in {AggregationType.SUM, AggregationType.AVG}:
                if m.column not in cls.NUMERIC_COLUMNS:
                    raise ValidationError(
                        f"Cannot compute {m.aggregation.value} on non-numeric column '{m.column}'."
                    )

        # Validate filters
        for f in plan.filters:
            if f.column not in allowed_cols:
                raise ValidationError(f"Filter column '{f.column}' is not valid for table '{plan.table_or_view}'.")
            if f.operator == FilterOperator.BETWEEN and f.second_value is None:
                raise ValidationError(f"BETWEEN filter on '{f.column}' requires second_value.")

        # Validate order by
        valid_order_targets = set(plan.dimensions) | set(allowed_cols)
        for m in plan.metrics:
            if m.alias:
                valid_order_targets.add(m.alias)
            valid_order_targets.add(f"{m.aggregation.value}_{m.column}")

        for o in plan.order_by:
            if o.column not in valid_order_targets and o.column not in allowed_cols:
                # Allow ordering by metric expression or alias
                valid_metric_aliases = {m.alias for m in plan.metrics if m.alias}
                if o.column not in valid_metric_aliases:
                    raise ValidationError(f"Order by column '{o.column}' is not a valid projection or column.")
