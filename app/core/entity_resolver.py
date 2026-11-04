"""Entity Resolver — maps user-mentioned names to verified database entities.

Prevents hallucination by never silently picking an approximate match.
"""

from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Tuple
import re
import duckdb

from app.data.database import DatabaseManager


class EntityMatch:
    """Represents a candidate entity match from the database."""
    def __init__(self, value: str, display: str, score: float, entity_type: str):
        self.value = value        # The key value (INN, broker_code, etc.)
        self.display = display    # Human-readable display name
        self.score = score        # Similarity score 0.0–1.0
        self.entity_type = entity_type  # 'participant', 'broker', 'product', etc.

    def __repr__(self):
        return f"EntityMatch({self.entity_type}: {self.display!r}, score={self.score:.2f})"


class EntityResolver:
    """Resolves user-mentioned entity names to database-verified records."""

    # Minimum confidence to auto-select a single match
    AUTO_SELECT_THRESHOLD = 0.90
    # Minimum confidence to even consider a match
    CANDIDATE_THRESHOLD = 0.50

    def __init__(self, db: Optional[DatabaseManager] = None):
        self.db = db or DatabaseManager(read_only=True)
        self._participant_cache: Optional[List[Tuple[str, str]]] = None  # (inn, name)
        self._broker_cache: Optional[List[Tuple[str, str]]] = None       # (code, name)
        self._product_cache: Optional[List[str]] = None                   # product_name

    def _load_participants(self) -> List[Tuple[str, str]]:
        if self._participant_cache is None:
            cols, rows = self.db.execute_query("SELECT inn, name FROM participants ORDER BY name")
            self._participant_cache = [(r[0], r[1]) for r in rows if r[1]]
        return self._participant_cache

    def _load_brokers(self) -> List[Tuple[str, str]]:
        if self._broker_cache is None:
            cols, rows = self.db.execute_query("SELECT broker_code, broker_name FROM brokers ORDER BY broker_name")
            self._broker_cache = [(r[0], r[1]) for r in rows if r[1]]
        return self._broker_cache

    def _load_products(self) -> List[str]:
        if self._product_cache is None:
            cols, rows = self.db.execute_query(
                "SELECT DISTINCT product_name FROM deals WHERE product_name IS NOT NULL ORDER BY product_name"
            )
            self._product_cache = [r[0] for r in rows]
        return self._product_cache

    @staticmethod
    def _similarity(a: str, b: str) -> float:
        a_lower = a.lower().strip()
        b_lower = b.lower().strip()
        if a_lower == b_lower:
            return 1.0
        # Also check substring
        if a_lower in b_lower or b_lower in a_lower:
            return 0.85
        return SequenceMatcher(None, a_lower, b_lower).ratio()

    def resolve_participant(self, name_query: str) -> Tuple[Optional[EntityMatch], List[EntityMatch]]:
        """Returns (best_match_or_None, all_candidates).

        If only one match exceeds AUTO_SELECT_THRESHOLD, it is auto-selected.
        If multiple matches are close, all are returned for clarification.
        If no match meets CANDIDATE_THRESHOLD, (None, []) is returned.
        """
        participants = self._load_participants()
        candidates: List[EntityMatch] = []
        for inn, name in participants:
            score = self._similarity(name_query, name)
            if score >= self.CANDIDATE_THRESHOLD:
                candidates.append(EntityMatch(inn, name, score, "participant"))
        candidates.sort(key=lambda x: x.score, reverse=True)
        candidates = candidates[:5]  # Keep top 5

        if not candidates:
            return None, []
        if candidates[0].score >= self.AUTO_SELECT_THRESHOLD:
            # Only auto-select if the second candidate is significantly worse
            if len(candidates) == 1 or candidates[1].score < self.AUTO_SELECT_THRESHOLD - 0.1:
                return candidates[0], candidates
        return None, candidates  # Ambiguous or no confident match

    def resolve_broker(self, name_query: str) -> Tuple[Optional[EntityMatch], List[EntityMatch]]:
        brokers = self._load_brokers()
        candidates = []
        for code, name in brokers:
            score = self._similarity(name_query, name)
            if score >= self.CANDIDATE_THRESHOLD:
                candidates.append(EntityMatch(code, name, score, "broker"))
        candidates.sort(key=lambda x: x.score, reverse=True)
        candidates = candidates[:5]

        if not candidates:
            return None, []
        if candidates[0].score >= self.AUTO_SELECT_THRESHOLD:
            if len(candidates) == 1 or candidates[1].score < self.AUTO_SELECT_THRESHOLD - 0.1:
                return candidates[0], candidates
        return None, candidates

    def resolve_product(self, name_query: str) -> Tuple[Optional[str], List[str]]:
        """Returns (exact_product_name_or_None, candidate_names)."""
        products = self._load_products()
        candidates: List[Tuple[float, str]] = []
        for pname in products:
            score = self._similarity(name_query, pname)
            if score >= self.CANDIDATE_THRESHOLD:
                candidates.append((score, pname))
        candidates.sort(key=lambda x: x[0], reverse=True)
        top = candidates[:5]

        if not top:
            return None, []
        best_score, best_name = top[0]
        if best_score >= self.AUTO_SELECT_THRESHOLD:
            if len(top) == 1 or top[1][0] < self.AUTO_SELECT_THRESHOLD - 0.1:
                return best_name, [n for _, n in top]
        return None, [n for _, n in top]

    def resolve_inn(self, inn: str) -> Optional[str]:
        """Finds a participant name from their exact INN."""
        clean = re.sub(r"\D", "", inn)[:9]
        if len(clean) < 9:
            return None
        cols, rows = self.db.execute_query("SELECT name FROM participants WHERE inn = ?", [clean])
        if rows:
            return rows[0][0]
        return None

    def resolve_contract(self, contract_id: str) -> Optional[Dict[str, Any]]:
        """Returns contract details by contract ID or None."""
        cid = str(contract_id).strip()
        cols, rows = self.db.execute_query(
            "SELECT contract_id, product_name, currency, lot_size, unit FROM contracts WHERE contract_id = ?",
            [cid]
        )
        if rows:
            return dict(zip(cols, rows[0]))
        return None

    def resolve_deal(self, deal_id: str) -> Optional[Dict[str, Any]]:
        """Returns deal details by deal ID or None."""
        did = str(deal_id).strip()
        cols, rows = self.db.execute_query(
            """SELECT deal_id, deal_date, product_name, deal_amount, currency,
                      amount_uzs, volume_units, unit, deal_status, seller_inn, buyer_inn
               FROM deals WHERE deal_id = ?""",
            [did]
        )
        if rows:
            return dict(zip(cols, rows[0]))
        return None
