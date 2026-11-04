"""UZEX SQL Builder.

Translates validated QueryPlan objects into safe parameterized DuckDB SQL.
"""

from typing import Any, List, Tuple
from app.api.schemas import (
    AggregationType,
    FilterOperator,
    QueryPlan,
)
from app.core.query_planner import QueryPlanner


class SQLBuilder:
    """Builds parameterized analytical SQL queries strictly from validated QueryPlans."""

    @classmethod
    def build(cls, plan: QueryPlan) -> Tuple[str, List[Any]]:
        # Ensure plan passes validation
        QueryPlanner.validate_plan(plan)

        params: List[Any] = []
        select_parts: List[str] = []

        # 1. Dimensions
        for dim in plan.dimensions:
            select_parts.append(dim)

        # 2. Metrics
        for m in plan.metrics:
            alias = m.alias or f"{m.aggregation.value.lower()}_{m.column}"
            if m.aggregation == AggregationType.COUNT:
                col_expr = "*" if m.column == "*" else m.column
                select_parts.append(f"COUNT({col_expr}) AS {alias}")
            elif m.aggregation == AggregationType.COUNT_DISTINCT:
                select_parts.append(f"COUNT(DISTINCT {m.column}) AS {alias}")
            elif m.aggregation == AggregationType.SUM:
                select_parts.append(f"SUM({m.column}) AS {alias}")
            elif m.aggregation == AggregationType.AVG:
                select_parts.append(f"AVG({m.column}) AS {alias}")
            elif m.aggregation == AggregationType.MIN:
                select_parts.append(f"MIN({m.column}) AS {alias}")
            elif m.aggregation == AggregationType.MAX:
                select_parts.append(f"MAX({m.column}) AS {alias}")

        # If no metrics and no dimensions, use select_columns or fallback to *
        if not select_parts:
            if plan.select_columns:
                select_parts = plan.select_columns
            else:
                select_parts = ["*"]

        distinct_keyword = "DISTINCT " if plan.distinct else ""
        sql_select = f"SELECT {distinct_keyword}{', '.join(select_parts)}"
        sql_from = f"FROM {plan.table_or_view}"

        # 3. WHERE filters
        where_clauses: List[str] = []
        for f in plan.filters:
            if f.operator == FilterOperator.BETWEEN:
                where_clauses.append(f"{f.column} BETWEEN ? AND ?")
                params.append(f.value)
                params.append(f.second_value)
            elif f.operator == FilterOperator.IN:
                if isinstance(f.value, (list, tuple, set)) and len(f.value) > 0:
                    placeholders = ", ".join(["?"] * len(f.value))
                    where_clauses.append(f"{f.column} IN ({placeholders})")
                    params.extend(list(f.value))
                else:
                    where_clauses.append(f"{f.column} = ?")
                    params.append(f.value)
            elif f.operator == FilterOperator.ILIKE:
                where_clauses.append(f"{f.column} ILIKE ?")
                params.append(f"%{f.value}%" if "%" not in str(f.value) else f.value)
            else:
                where_clauses.append(f"{f.column} {f.operator.value} ?")
                params.append(f.value)

        sql_where = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        # 4. GROUP BY
        sql_group_by = f"GROUP BY {', '.join(plan.dimensions)}" if plan.dimensions else ""

        # 5. ORDER BY
        order_parts = []
        for o in plan.order_by:
            order_parts.append(f"{o.column} {o.direction.value}")
        sql_order = f"ORDER BY {', '.join(order_parts)}" if order_parts else ""

        # 6. LIMIT
        sql_limit = f"LIMIT {plan.limit}" if plan.limit is not None else ""

        query_components = [sql_select, sql_from]
        if sql_where:
            query_components.append(sql_where)
        if sql_group_by:
            query_components.append(sql_group_by)
        if sql_order:
            query_components.append(sql_order)
        if sql_limit:
            query_components.append(sql_limit)

        full_sql = "\n".join(query_components)
        return full_sql, params
