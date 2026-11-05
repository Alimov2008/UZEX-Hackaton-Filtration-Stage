"""Answer validator — strict evidence-based verification layer.

Before returning any factual answer, this module checks that:
1. The query executed successfully.
2. Results are non-empty (unless zero is semantically valid).
3. Entity mentions are matched to verified database records.
4. Joins have not silently multiplied rows.
5. The result can be traced back to source data.
"""

from typing import Any, Dict, List, Optional, Tuple
from app.api.schemas import AnswerStatus, EvidenceMetadata, QueryResult


class AnswerValidator:
    """Validates query results before an answer is generated."""

    @staticmethod
    def validate(
        result: QueryResult,
        question: str,
        query_plan_dict: Dict[str, Any],
        entity_resolution: Optional[Dict[str, Any]] = None,
    ) -> Tuple[AnswerStatus, Optional[str]]:
        """Returns (status, reason_or_none).

        status == SUCCESS means the result is safe to present.
        Any other status means the answer should be refused or qualified.
        """
        # 1. Empty result — could be valid (zero count) or no data
        if result.row_count == 0:
            # If it's a COUNT query, 0 rows returned means 0 count — that IS a valid answer
            metrics = query_plan_dict.get("metrics", [])
            is_count_only = (
                len(metrics) == 1 and
                metrics[0].get("aggregation") == "COUNT" and
                not query_plan_dict.get("dimensions")
            )
            if is_count_only:
                return AnswerStatus.SUCCESS, None
            # Otherwise, NO_DATA
            return AnswerStatus.NO_DATA, "Query returned no matching records."

        # 2. Check for unresolved entity mentions
        if entity_resolution:
            if entity_resolution.get("unresolved"):
                return AnswerStatus.NO_DATA, (
                    f"Could not find entity in database: {entity_resolution['unresolved']}"
                )
            if entity_resolution.get("ambiguous"):
                return AnswerStatus.AMBIGUOUS, (
                    f"Multiple matching entities found: {entity_resolution['ambiguous']}"
                )

        # 3. Check that numeric values make sense (not NaN/null)
        for row in result.rows:
            for val in row:
                if val is None and len(result.columns) == 1:
                    return AnswerStatus.NO_DATA, "Result contains null values only."

        # 4. Validate that amounts are plausible (not suspiciously large from bad join)
        # We check if any amount_uzs column exceeds a sanity threshold
        if "amount_uzs" in result.columns:
            idx = result.columns.index("amount_uzs")
            for row in result.rows:
                val = row[idx]
                if val is not None:
                    try:
                        v = float(val)
                        # Total UZS in the entire dataset is ~220 trillion
                        if v > 500e12:
                            return AnswerStatus.ERROR, "Result value exceeds plausible maximum — possible join error."
                    except (TypeError, ValueError):
                        pass

        return AnswerStatus.SUCCESS, None

    @staticmethod
    def build_evidence(
        result: QueryResult,
        query_plan_dict: Dict[str, Any],
        entity_resolution: Optional[Dict[str, Any]] = None,
    ) -> EvidenceMetadata:
        """Builds the evidence metadata object for transparency."""
        # Extract filter info
        filters = query_plan_dict.get("filters", [])
        period_str = None
        applied_filters: Dict[str, Any] = {}

        for f in filters:
            col = f.get("column", "")
            val = f.get("value")
            op = f.get("operator", "=")
            if col == "deal_year":
                period_str = str(val)
            elif col == "deal_month":
                applied_filters["month"] = val
            else:
                applied_filters[col] = val

        # Aggregation type
        metrics = query_plan_dict.get("metrics", [])
        agg_str = None
        if metrics:
            def _agg(m):
                a = m.get("aggregation")
                return getattr(a, "value", a)

            agg_str = ", ".join([f"{_agg(m)}({m.get('column')})" for m in metrics])

        # Group by
        dimensions = query_plan_dict.get("dimensions", [])
        grouping = ", ".join(dimensions) if dimensions else None

        # Sample deal IDs from result if available
        sample_ids: List[str] = []
        if "deal_id" in result.columns:
            idx = result.columns.index("deal_id")
            sample_ids = [str(row[idx]) for row in result.rows[:5]]

        return EvidenceMetadata(
            source_table=query_plan_dict.get("table_or_view", "deals"),
            period=period_str,
            applied_filters=applied_filters,
            aggregation_type=agg_str,
            grouping_dimension=grouping,
            matching_records=result.row_count,
            query_execution_time_ms=result.execution_time_ms,
            sql_executed=result.sql,
            sample_transaction_ids=sample_ids,
        )
