"""UZEX Query Executor.

Executes parameterized SQL queries safely against DuckDB in read-only mode,
capturing precise latency and structured results.
"""

import time
from typing import Any, List, Optional
from app.api.schemas import QueryPlan, QueryResult
from app.core.sql_builder import SQLBuilder
from app.data.database import DatabaseManager


class QueryExecutionError(Exception):
    pass


class QueryExecutor:
    """Executes validated query plans with execution time tracking and error safeguards."""

    def __init__(self, db: Optional[DatabaseManager] = None):
        self.db = db or DatabaseManager(read_only=True)

    def execute_plan(self, plan: QueryPlan) -> QueryResult:
        sql, params = SQLBuilder.build(plan)
        return self.execute_sql(sql, params)

    def execute_sql(self, sql: str, params: Optional[List[Any]] = None) -> QueryResult:
        params = params or []
        t0 = time.perf_counter()
        try:
            cols, rows = self.db.execute_query(sql, params)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            # Convert row tuples to list of lists for easy JSON serialization
            serializable_rows = [list(r) for r in rows]

            return QueryResult(
                columns=cols,
                rows=serializable_rows,
                row_count=len(serializable_rows),
                execution_time_ms=round(elapsed_ms, 2),
                sql=sql,
                params=params,
            )
        except Exception as e:
            raise QueryExecutionError(f"Database query execution failed: {str(e)}") from e
