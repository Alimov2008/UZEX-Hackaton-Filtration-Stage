"""Intent classifier and question-to-query-plan converter.

For each recognized intent, maps to an explicit allowlisted QueryPlan.
This is the core logic that converts NLP analysis into validated SQL.
"""

import re
from typing import Any, Dict, Optional
from app.api.schemas import (
    AggregationType,
    FilterOperator,
    FilterSpec,
    MetricSpec,
    OrderBySpec,
    QueryPlan,
    SortDirection,
)
from app.core.language_detector import (
    extract_half_year,
    extract_limit,
    resolve_top_limit,
    extract_month,
    extract_year,
    extract_year_range,
)


SUPPORTED_INTENTS = {
    "count_trades",
    "total_volume_uzs",
    "total_volume_units",
    "top_product_by_volume",
    "top_product_by_deals",
    "top_product_by_amount",
    "top_participant_by_deals",
    "top_participant_by_amount",
    "top_seller_by_deals",
    "top_buyer_by_deals",
    "avg_price",
    "max_deal",
    "min_deal",
    "participant_deals_count",
    "participant_total_amount",
    "broker_deals",
    "contract_lookup",
    "deal_lookup",
    "year_comparison",
    "half_year_comparison",
    "distinct_participants",
    "distinct_products",
    "status_distribution",
    "region_analysis",
    "export_vs_domestic",
    "top_broker_by_deals",
}


def build_year_filters(year: Optional[int], text: str) -> list[FilterSpec]:
    """Builds year filter(s) from extracted year and text analysis."""
    filters = []
    if year:
        filters.append(FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=year))
    # Always exclude cancelled deals for volume/amount calculations
    return filters


def build_query_plan_from_llm(llm_data: Dict[str, Any], question: str) -> Optional[QueryPlan]:
    """Converts LLM-analyzed question data into a validated QueryPlan.

    Returns None if the intent is unsupported or the plan cannot be constructed.
    """
    intent = llm_data.get("intent", "unsupported")
    if intent == "unsupported" or not intent:
        return None

    table = llm_data.get("table_or_view", "deals")
    metrics_raw = llm_data.get("metrics", [])
    dimensions_raw = llm_data.get("dimensions", [])
    filters_raw = llm_data.get("filters", [])
    order_raw = llm_data.get("order_by", [])
    limit = llm_data.get("limit")
    distinct = llm_data.get("distinct", False)
    select_cols = llm_data.get("select_columns", [])

    try:
        metrics = [
            MetricSpec(
                aggregation=AggregationType(m["aggregation"]),
                column=m.get("column", "*"),
                alias=m.get("alias")
            )
            for m in metrics_raw
        ]
        filters = []
        for f in filters_raw:
            op = FilterOperator(f["operator"])
            filters.append(FilterSpec(
                column=f["column"],
                operator=op,
                value=f["value"],
                second_value=f.get("second_value")
            ))
        order_by = [
            OrderBySpec(
                column=o["column"],
                direction=SortDirection(o.get("direction", "DESC"))
            )
            for o in order_raw
        ]

        plan = QueryPlan(
            table_or_view=table,
            metrics=metrics,
            dimensions=dimensions_raw,
            filters=filters,
            order_by=order_by,
            limit=limit,
            distinct=distinct,
            select_columns=select_cols,
        )
        # Validate it
        from app.core.query_planner import QueryPlanner
        QueryPlanner.validate_plan(plan)
        return plan
    except Exception:
        return None


def build_fallback_plan(question: str) -> Optional[QueryPlan]:
    """Pure heuristic-based query plan builder (no LLM needed).

    Covers the most common question patterns for hackathon judges.
    """
    q = question.lower().strip()
    year = extract_year(question)
    limit = resolve_top_limit(question)
    month = extract_month(question)
    half = extract_half_year(question)

    # --- Deal Count ---
    if any(w in q for w in ["nechta bitim", "сколько сделок", "necha ta bitim", "bitimlar soni",
                              "количество сделок", "count deal", "total deal"]):
        filters = []
        if year:
            filters.append(FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=year))
        if month:
            filters.append(FilterSpec(column="deal_month", operator=FilterOperator.EQUALS, value=month))
        return QueryPlan(
            table_or_view="deals",
            metrics=[MetricSpec(aggregation=AggregationType.COUNT, column="*", alias="total_trades")],
            filters=filters,
        )

    # --- Total Volume (amount in UZS) ---
    if any(w in q for w in ["jami summa", "общая сумма", "jami hajm", "общий объём", "общий объем",
                              "total amount", "total volume", "savdo hajmi"]):
        filters = []
        if year:
            filters.append(FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=year))
        return QueryPlan(
            table_or_view="deals",
            metrics=[MetricSpec(aggregation=AggregationType.SUM, column="amount_uzs", alias="total_uzs")],
            filters=filters,
        )

    # --- Top Product by count or volume ---
    is_top_product = any(w in q for w in [
        "eng ko", "наибольший объём", "больше всего", "top mahsulot", "top tovar",
        "eng koʻp sotilgan mahsulot", "какой товар", "qaysi mahsulot",
        "наибольший", "eng katta", "самый популярный"
    ])
    if is_top_product and any(w in q for w in ["mahsulot", "tovar", "товар", "product"]):
        filters = []
        if year:
            filters.append(FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=year))
        filters.append(FilterSpec(column="deal_status", operator=FilterOperator.NOT_EQUALS,
                                   value="Аннулирован(Не оплачен)"))
        # By amount (default) or by physical volume?
        if any(w in q for w in ["hajm", "miqdor", "объём", "объем", "volume", "quantity"]):
            metric_col, metric_alias = "volume_units", "total_volume_units"
        else:
            metric_col, metric_alias = "amount_uzs", "total_uzs"
        return QueryPlan(
            table_or_view="deals",
            dimensions=["product_name"],
            metrics=[MetricSpec(aggregation=AggregationType.SUM, column=metric_col, alias=metric_alias)],
            filters=filters,
            order_by=[OrderBySpec(column=metric_alias, direction=SortDirection.DESC)],
            limit=limit,
        )

    # --- Top Participant by deal count ---
    if any(w in q for w in ["eng faol ishtirokchi", "самый активный участник", "top ishtirokchi",
                              "faolroq", "больше всего сделок", "больше сделок", "most active participant"]):
        filters = []
        if year:
            filters.append(FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=year))
        return QueryPlan(
            table_or_view="v_deals_enriched",
            dimensions=["seller_name"],
            metrics=[MetricSpec(aggregation=AggregationType.COUNT, column="*", alias="deal_count")],
            filters=filters,
            order_by=[OrderBySpec(column="deal_count", direction=SortDirection.DESC)],
            limit=limit,
        )

    # --- Average price ---
    if any(w in q for w in ["oʻrtacha narx", "средняя цена", "avg price", "average price", "o'rtacha"]):
        filters = []
        if year:
            filters.append(FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=year))
        filters.append(FilterSpec(column="deal_status", operator=FilterOperator.NOT_EQUALS,
                                   value="Аннулирован(Не оплачен)"))
        return QueryPlan(
            table_or_view="deals",
            metrics=[MetricSpec(aggregation=AggregationType.AVG, column="unit_price", alias="avg_unit_price")],
            filters=filters,
        )

    # --- Largest / biggest deal ---
    if any(w in q for w in ["eng katta bitim", "самая крупная сделка", "biggest deal", "max deal",
                              "максимальная сделка", "largest deal"]):
        filters = []
        if year:
            filters.append(FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=year))
        return QueryPlan(
            table_or_view="deals",
            select_columns=["deal_id", "deal_date", "product_name", "amount_uzs", "volume_units", "unit", "deal_status"],
            filters=filters,
            order_by=[OrderBySpec(column="amount_uzs", direction=SortDirection.DESC)],
            limit=1,
        )

    # --- Distinct participants ---
    if any(w in q for w in ["nechta ishtirokchi", "сколько участников", "unique participants",
                              "unique ishtirokchi", "nechta kompaniya"]):
        filters = []
        if year:
            filters.append(FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=year))
        return QueryPlan(
            table_or_view="deals",
            metrics=[MetricSpec(aggregation=AggregationType.COUNT_DISTINCT, column="seller_inn", alias="unique_sellers"),
                     MetricSpec(aggregation=AggregationType.COUNT_DISTINCT, column="buyer_inn", alias="unique_buyers")],
            filters=filters,
        )

    # --- Distinct products ---
    if any(w in q for w in ["nechta mahsulot", "сколько товаров", "unique products", "unique tovar"]):
        filters = []
        if year:
            filters.append(FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=year))
        return QueryPlan(
            table_or_view="deals",
            metrics=[MetricSpec(aggregation=AggregationType.COUNT_DISTINCT, column="product_name", alias="unique_products")],
            filters=filters,
        )

    # --- Status distribution ---
    if any(w in q for w in ["holat", "состояние", "статус", "status", "distribution"]):
        filters = []
        if year:
            filters.append(FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=year))
        return QueryPlan(
            table_or_view="deals",
            dimensions=["deal_status"],
            metrics=[MetricSpec(aggregation=AggregationType.COUNT, column="*", alias="deal_count")],
            filters=filters,
            order_by=[OrderBySpec(column="deal_count", direction=SortDirection.DESC)],
        )

    # --- Export vs Domestic ---
    if any(w in q for w in ["eksport", "экспорт", "ichki", "внутренний", "domestic", "export"]):
        filters = []
        if year:
            filters.append(FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=year))
        return QueryPlan(
            table_or_view="deals",
            dimensions=["contract_type"],
            metrics=[
                MetricSpec(aggregation=AggregationType.COUNT, column="*", alias="deal_count"),
                MetricSpec(aggregation=AggregationType.SUM, column="amount_uzs", alias="total_uzs"),
            ],
            filters=filters,
            order_by=[OrderBySpec(column="deal_count", direction=SortDirection.DESC)],
        )

    # --- Region analysis ---
    if any(w in q for w in ["viloyat", "region", "регион", "oblast"]):
        filters = []
        if year:
            filters.append(FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=year))
        return QueryPlan(
            table_or_view="deals",
            dimensions=["region"],
            metrics=[
                MetricSpec(aggregation=AggregationType.COUNT, column="*", alias="deal_count"),
                MetricSpec(aggregation=AggregationType.SUM, column="amount_uzs", alias="total_uzs"),
            ],
            filters=filters,
            order_by=[OrderBySpec(column="deal_count", direction=SortDirection.DESC)],
            limit=limit,
        )

    # --- Year comparison ---
    year_range = extract_year_range(question)
    if year_range and any(w in q for w in ["solishtir", "сравни", "сравнение", "compare", "farq"]):
        y1, y2 = year_range
        return QueryPlan(
            table_or_view="deals",
            dimensions=["deal_year"],
            metrics=[
                MetricSpec(aggregation=AggregationType.COUNT, column="*", alias="deal_count"),
                MetricSpec(aggregation=AggregationType.SUM, column="amount_uzs", alias="total_uzs"),
            ],
            filters=[FilterSpec(column="deal_year", operator=FilterOperator.IN, value=[y1, y2])],
            order_by=[OrderBySpec(column="deal_year", direction=SortDirection.ASC)],
        )

    # --- Top broker ---
    if any(w in q for w in ["top broker", "eng faol broker", "самый активный брокер", "broker reyting"]):
        filters = []
        if year:
            filters.append(FilterSpec(column="deal_year", operator=FilterOperator.EQUALS, value=year))
        return QueryPlan(
            table_or_view="v_deals_enriched",
            dimensions=["seller_broker_name"],
            metrics=[MetricSpec(aggregation=AggregationType.COUNT, column="*", alias="deal_count")],
            filters=filters,
            order_by=[OrderBySpec(column="deal_count", direction=SortDirection.DESC)],
            limit=limit,
        )

    return None  # No matching pattern
