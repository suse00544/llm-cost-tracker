"""
Core tracking logic: intercept API calls, extract token usage, calculate cost, store in SQLite.
"""

import sqlite3
from datetime import datetime, timezone
from typing import Optional

from .db import get_connection, insert_call, get_total_cost_this_month, get_budget
from .pricing import get_cost


class CostTracker:
    """
    Central tracker that records LLM API call costs to a local SQLite database.
    """

    def __init__(self, db_path=None, session_id: Optional[str] = None):
        self._db_path = db_path
        self._conn: Optional[sqlite3.Connection] = None
        self.session_id = session_id

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self._conn = get_connection(self._db_path)
        return self._conn

    def track(
        self,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cost_usd: Optional[float] = None,
        metadata: Optional[str] = None,
    ) -> dict:
        """
        Record an API call.

        If cost_usd is not provided, it will be calculated from the pricing table.
        Returns a dict with the recorded data and any budget warnings.
        """
        if cost_usd is None:
            cost_usd = get_cost(model, input_tokens, output_tokens)

        row_id = insert_call(
            self.conn,
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost_usd,
            metadata=metadata,
            session_id=self.session_id,
        )

        result = {
            "id": row_id,
            "provider": provider,
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": cost_usd,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        # Check budget
        warning = self._check_budget()
        if warning:
            result["budget_warning"] = warning

        return result

    def _check_budget(self) -> Optional[str]:
        """Check if spending is approaching or has exceeded budget."""
        budget = get_budget(self.conn)
        if not budget or not budget.get("monthly_limit_usd"):
            return None

        total = get_total_cost_this_month(self.conn)
        limit = budget["monthly_limit_usd"]
        threshold = budget.get("alert_threshold", 0.8)

        if total >= limit:
            return f"BUDGET EXCEEDED: ${total:.4f} / ${limit:.2f} ({total/limit*100:.1f}%)"
        elif total >= limit * threshold:
            return f"Budget warning: ${total:.4f} / ${limit:.2f} ({total/limit*100:.1f}%)"

        return None

    def close(self):
        """Close the database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None


# Module-level singleton for convenience
_default_tracker: Optional[CostTracker] = None


def get_tracker(db_path=None, session_id: Optional[str] = None) -> CostTracker:
    """Get or create the default tracker instance."""
    global _default_tracker
    if _default_tracker is None:
        _default_tracker = CostTracker(db_path=db_path, session_id=session_id)
    return _default_tracker


def track_call(
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cost_usd: Optional[float] = None,
    metadata: Optional[str] = None,
) -> dict:
    """
    Convenience function to track a call using the default tracker.

    Example:
        from llm_cost_tracker import track_call
        track_call("openai", "gpt-4o", input_tokens=500, output_tokens=200)
    """
    tracker = get_tracker()
    return tracker.track(provider, model, input_tokens, output_tokens, cost_usd, metadata)
