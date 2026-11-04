"""Main question processing pipeline — orchestrates all components.

Flow:
  question → language detection → LLM analysis → entity resolution
           → query plan validation → SQL execution → answer validation
           → evidence building → response generation
"""

import time
from typing import Any, Dict, Optional
from app.api.schemas import AnswerStatus, AskResponse, AskRequest, QueryPlan
from app.core.answer_validator import AnswerValidator
from app.core.entity_resolver import EntityResolver
from app.core.intent_classifier import build_query_plan_from_llm, build_fallback_plan
from app.core.language_detector import detect_language, extract_year
from app.core.query_executor import QueryExecutor, QueryExecutionError
from app.core.response_generator import ResponseGenerator
from app.data.database import DatabaseManager
from app.llm.client import analyze_question


class QuestionProcessor:
    """Main pipeline coordinator for processing natural-language questions."""

    def __init__(self, db: Optional[DatabaseManager] = None):
        self.db = db or DatabaseManager(read_only=True)
        self.executor = QueryExecutor(db=self.db)
        self.resolver = EntityResolver(db=self.db)

    def process(self, question: str) -> AskResponse:
        """Process a question end-to-end and return a verified AskResponse."""
        t_start = time.perf_counter()

        # 1. Detect language
        language = detect_language(question)

        # 2. Try LLM-based analysis first
        llm_data = analyze_question(question)
        query_plan: Optional[QueryPlan] = None

        if llm_data.get("intent") not in (None, "unsupported", ""):
            # Use LLM-detected language if confident
            if llm_data.get("language") in ("uz", "ru", "en"):
                language = llm_data["language"]

            # Try resolving entity mentions
            entity_resolution = self._resolve_entities(llm_data)
            if entity_resolution.get("unresolved"):
                return ResponseGenerator.generate(
                    question=question,
                    language=language,
                    status=AnswerStatus.NO_DATA,
                    result=None,
                    evidence=None,
                    entity_resolution=entity_resolution,
                    refusal_reason=f"Entity not found in database: {entity_resolution['unresolved']}",
                )
            if entity_resolution.get("ambiguous"):
                return ResponseGenerator.generate(
                    question=question,
                    language=language,
                    status=AnswerStatus.AMBIGUOUS,
                    result=None,
                    evidence=None,
                    entity_resolution=entity_resolution,
                )

            # Inject resolved entity filters into LLM data
            self._inject_entity_filters(llm_data, entity_resolution)

            query_plan = build_query_plan_from_llm(llm_data, question)

        # 3. Fallback to heuristic rule-based plan
        if query_plan is None:
            query_plan = build_fallback_plan(question)
            entity_resolution = {}
            llm_data = {}

        # 4. If no plan can be built, return unsupported
        if query_plan is None:
            return ResponseGenerator.generate(
                question=question,
                language=language,
                status=AnswerStatus.UNSUPPORTED,
                result=None,
                evidence=None,
            )

        # 5. Execute the query
        try:
            result = self.executor.execute_plan(query_plan)
        except QueryExecutionError as exc:
            return ResponseGenerator.generate(
                question=question,
                language=language,
                status=AnswerStatus.ERROR,
                result=None,
                evidence=None,
                refusal_reason=str(exc),
            )

        # 6. Validate the result
        plan_dict = query_plan.model_dump()
        status, reason = AnswerValidator.validate(result, question, plan_dict, entity_resolution or {})

        # 7. Build evidence metadata
        evidence = AnswerValidator.build_evidence(result, plan_dict, entity_resolution)

        # 8. Generate response
        return ResponseGenerator.generate(
            question=question,
            language=language,
            status=status,
            result=result,
            evidence=evidence,
            entity_resolution=entity_resolution,
            refusal_reason=reason,
        )

    def _resolve_entities(self, llm_data: Dict[str, Any]) -> Dict[str, Any]:
        """Resolves entity mentions from LLM analysis against the database."""
        mentions = llm_data.get("entity_mentions", {})
        resolution = {}

        # Participant name resolution
        if mentions.get("participant_name"):
            best, candidates = self.resolver.resolve_participant(mentions["participant_name"])
            if candidates and not best:
                resolution["ambiguous"] = True
                resolution["candidates"] = [{"display": c.display, "value": c.value} for c in candidates]
            elif not candidates:
                resolution["unresolved"] = mentions["participant_name"]
            else:
                resolution["participant_inn"] = best.value
                resolution["participant_name"] = best.display

        # Product name resolution
        if mentions.get("product_name"):
            best_product, product_candidates = self.resolver.resolve_product(mentions["product_name"])
            if product_candidates and not best_product:
                if not resolution.get("ambiguous"):
                    resolution["ambiguous"] = True
                    resolution["candidates"] = [{"display": n} for n in product_candidates]
            elif not product_candidates:
                resolution["unresolved"] = mentions["product_name"]
            else:
                resolution["product_name"] = best_product

        # Broker name resolution
        if mentions.get("broker_name"):
            best_broker, broker_candidates = self.resolver.resolve_broker(mentions["broker_name"])
            if broker_candidates and not best_broker:
                if not resolution.get("ambiguous"):
                    resolution["ambiguous"] = True
                    resolution["candidates"] = [{"display": c.display} for c in broker_candidates]
            elif not broker_candidates:
                resolution["unresolved"] = mentions["broker_name"]
            else:
                resolution["broker_code"] = best_broker.value
                resolution["broker_name"] = best_broker.display

        # Contract ID
        if mentions.get("contract_id"):
            contract = self.resolver.resolve_contract(mentions["contract_id"])
            if not contract:
                resolution["unresolved"] = mentions["contract_id"]
            else:
                resolution["contract_id"] = contract["contract_id"]

        # Deal ID
        if mentions.get("deal_id"):
            deal = self.resolver.resolve_deal(mentions["deal_id"])
            if not deal:
                resolution["unresolved"] = mentions["deal_id"]
            else:
                resolution["deal_id"] = deal["deal_id"]

        return resolution

    def _inject_entity_filters(self, llm_data: Dict[str, Any], entity_resolution: Dict[str, Any]):
        """Adds resolved entity values as exact filters in the LLM data."""
        if not entity_resolution:
            return
        filters = llm_data.setdefault("filters", [])

        if entity_resolution.get("participant_inn"):
            # Remove old participant_name ILIKE filters and replace with exact INN match
            filters[:] = [
                f for f in filters
                if not (f.get("column") in ("seller_name", "buyer_name", "seller_inn", "buyer_inn")
                        and "participant" in str(f.get("value", "")).lower())
            ]
            # Add both seller and buyer INN filters (using IN approach via table selection)
            # This requires using v_deals_enriched and filter by name
            if llm_data.get("table_or_view") not in ("v_deals_enriched", "participants"):
                llm_data["table_or_view"] = "v_deals_enriched"
            filters.append({
                "column": "seller_name",
                "operator": "=",
                "value": entity_resolution["participant_name"]
            })

        if entity_resolution.get("product_name"):
            filters.append({
                "column": "product_name",
                "operator": "=",
                "value": entity_resolution["product_name"]
            })

        if entity_resolution.get("broker_code"):
            filters.append({
                "column": "seller_broker",
                "operator": "=",
                "value": entity_resolution["broker_code"]
            })
