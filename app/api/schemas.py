"""Pydantic schemas for structured query plans, API requests, and responses."""

from enum import Enum
from typing import Any, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, Field


class AggregationType(str, Enum):
    COUNT = "COUNT"
    SUM = "SUM"
    AVG = "AVG"
    MIN = "MIN"
    MAX = "MAX"
    COUNT_DISTINCT = "COUNT_DISTINCT"


class FilterOperator(str, Enum):
    EQUALS = "="
    NOT_EQUALS = "!="
    GREATER_THAN = ">"
    GREATER_OR_EQUAL = ">="
    LESS_THAN = "<"
    LESS_OR_EQUAL = "<="
    IN = "IN"
    ILIKE = "ILIKE"
    BETWEEN = "BETWEEN"


class SortDirection(str, Enum):
    ASC = "ASC"
    DESC = "DESC"


class MetricSpec(BaseModel):
    aggregation: AggregationType
    column: str
    alias: Optional[str] = None


class FilterSpec(BaseModel):
    column: str
    operator: FilterOperator
    value: Any
    second_value: Optional[Any] = None  # For BETWEEN operator


class OrderBySpec(BaseModel):
    column: str
    direction: SortDirection = SortDirection.DESC


class QueryPlan(BaseModel):
    """Allowlisted structured analytical query plan."""
    table_or_view: str = Field(default="deals", description="Target database table or view")
    metrics: List[MetricSpec] = Field(default_factory=list, description="Aggregations to compute")
    dimensions: List[str] = Field(default_factory=list, description="Columns to GROUP BY")
    filters: List[FilterSpec] = Field(default_factory=list, description="WHERE filters")
    order_by: List[OrderBySpec] = Field(default_factory=list, description="ORDER BY sorting")
    limit: Optional[int] = Field(default=None, ge=1, le=1000, description="Row limit")
    distinct: bool = Field(default=False, description="Whether to apply SELECT DISTINCT")
    select_columns: List[str] = Field(default_factory=list, description="Direct columns to SELECT when not aggregating")


class AnswerStatus(str, Enum):
    SUCCESS = "success"
    NO_DATA = "no_data"
    AMBIGUOUS = "ambiguous"
    UNSUPPORTED = "unsupported"
    ERROR = "error"


class QueryResult(BaseModel):
    columns: List[str]
    rows: List[List[Any]]
    row_count: int
    execution_time_ms: float
    sql: str
    params: List[Any]


class EvidenceMetadata(BaseModel):
    source_table: str
    period: Optional[str] = None
    applied_filters: Dict[str, Any] = Field(default_factory=dict)
    aggregation_type: Optional[str] = None
    grouping_dimension: Optional[str] = None
    matching_records: int = 0
    query_execution_time_ms: float = 0.0
    sql_executed: Optional[str] = None
    sample_transaction_ids: List[str] = Field(default_factory=list)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=500, description="Question in Uzbek or Russian")


class AskResponse(BaseModel):
    status: AnswerStatus
    language: str
    answer: str
    verified: bool
    evidence: Optional[EvidenceMetadata] = None
    query_result: Optional[QueryResult] = None
    clarification_options: Optional[List[str]] = None
