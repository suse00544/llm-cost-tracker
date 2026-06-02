"""
Tests for llm-cost-tracker core functionality.
"""

import os
import tempfile
from pathlib import Path

import pytest

from llm_cost_tracker.pricing import get_cost, list_models, _resolve_pricing
from llm_cost_tracker.db import (
    get_connection,
    insert_call,
    query_calls,
    aggregate_costs,
    get_total_cost_this_month,
    set_budget,
    get_budget,
    reset_db,
)
from llm_cost_tracker.tracker import CostTracker


@pytest.fixture
def tmp_db():
    """Create a temporary database for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        yield db_path


@pytest.fixture
def conn(tmp_db):
    """Create a database connection for testing."""
    connection = get_connection(tmp_db)
    yield connection
    connection.close()


class TestPricing:
    """Tests for the pricing module."""

    def test_known_model_cost(self):
        """Test cost calculation for a known model."""
        cost = get_cost("gpt-4o", input_tokens=1000, output_tokens=500)
        # (1000 * 2.50 + 500 * 10.00) / 1_000_000
        expected = (1000 * 2.50 + 500 * 10.00) / 1_000_000
        assert cost == pytest.approx(expected, rel=1e-6)

    def test_unknown_model_returns_none(self):
        """Test that unknown models return None."""
        cost = get_cost("totally-fake-model", input_tokens=100, output_tokens=50)
        assert cost is None

    def test_prefix_matching(self):
        """Test that model versions are matched via prefix."""
        # "gpt-4o-2024-08-06" should match "gpt-4o"
        cost = get_cost("gpt-4o-2024-08-06", input_tokens=1000, output_tokens=500)
        expected = (1000 * 2.50 + 500 * 10.00) / 1_000_000
        assert cost == pytest.approx(expected, rel=1e-6)

    def test_anthropic_pricing(self):
        """Test Anthropic model pricing."""
        cost = get_cost("claude-sonnet-4", input_tokens=1000, output_tokens=500)
        expected = (1000 * 3.00 + 500 * 15.00) / 1_000_000
        assert cost == pytest.approx(expected, rel=1e-6)

    def test_google_pricing(self):
        """Test Google model pricing."""
        cost = get_cost("gemini-2.5-pro", input_tokens=1000, output_tokens=500)
        expected = (1000 * 1.25 + 500 * 10.00) / 1_000_000
        assert cost == pytest.approx(expected, rel=1e-6)

    def test_list_models_not_empty(self):
        """Test that model list is populated."""
        models = list_models()
        assert len(models) > 10
        assert "gpt-4o" in models
        assert "claude-sonnet-4" in models

    def test_zero_tokens(self):
        """Test with zero tokens."""
        cost = get_cost("gpt-4o", input_tokens=0, output_tokens=0)
        assert cost == 0.0


class TestDatabase:
    """Tests for database operations."""

    def test_insert_and_query(self, conn):
        """Test inserting and querying records."""
        insert_call(
            conn,
            provider="openai",
            model="gpt-4o",
            input_tokens=1000,
            output_tokens=500,
            cost_usd=0.0075,
            timestamp="2026-06-01T10:00:00",
        )

        rows = query_calls(conn)
        assert len(rows) == 1
        assert rows[0]["provider"] == "openai"
        assert rows[0]["model"] == "gpt-4o"
        assert rows[0]["input_tokens"] == 1000
        assert rows[0]["output_tokens"] == 500

    def test_query_with_date_filter(self, conn):
        """Test querying with date filters."""
        insert_call(conn, "openai", "gpt-4o", 100, 50, 0.001, timestamp="2026-05-01T10:00:00")
        insert_call(conn, "openai", "gpt-4o", 200, 100, 0.002, timestamp="2026-06-01T10:00:00")

        rows = query_calls(conn, start_date="2026-06-01")
        assert len(rows) == 1
        assert rows[0]["input_tokens"] == 200

    def test_aggregate_by_model(self, conn):
        """Test aggregation by model."""
        insert_call(conn, "openai", "gpt-4o", 100, 50, 0.001, timestamp="2026-06-01T10:00:00")
        insert_call(conn, "openai", "gpt-4o", 200, 100, 0.002, timestamp="2026-06-01T11:00:00")
        insert_call(conn, "anthropic", "claude-sonnet-4", 300, 150, 0.003, timestamp="2026-06-01T12:00:00")

        results = aggregate_costs(conn, group_by="model")
        assert len(results) == 2

        gpt_row = next(r for r in results if r["label"] == "gpt-4o")
        assert gpt_row["call_count"] == 2
        assert gpt_row["total_input_tokens"] == 300

    def test_budget(self, conn):
        """Test budget setting and retrieval."""
        set_budget(conn, monthly_limit=50.0, alert_threshold=0.8)
        budget = get_budget(conn)
        assert budget is not None
        assert budget["monthly_limit_usd"] == 50.0
        assert budget["alert_threshold"] == 0.8

    def test_reset(self, conn):
        """Test database reset."""
        insert_call(conn, "openai", "gpt-4o", 100, 50, 0.001, timestamp="2026-06-01T10:00:00")
        reset_db(conn)
        rows = query_calls(conn)
        assert len(rows) == 0


class TestTracker:
    """Tests for the CostTracker class."""

    def test_track_with_auto_cost(self, tmp_db):
        """Test tracking with automatic cost calculation."""
        tracker = CostTracker(db_path=tmp_db)
        result = tracker.track(
            provider="openai",
            model="gpt-4o",
            input_tokens=1000,
            output_tokens=500,
        )
        assert result["cost_usd"] is not None
        assert result["cost_usd"] > 0
        assert result["provider"] == "openai"
        tracker.close()

    def test_track_with_explicit_cost(self, tmp_db):
        """Test tracking with explicitly provided cost."""
        tracker = CostTracker(db_path=tmp_db)
        result = tracker.track(
            provider="openai",
            model="gpt-4o",
            input_tokens=1000,
            output_tokens=500,
            cost_usd=0.01,
        )
        assert result["cost_usd"] == 0.01
        tracker.close()

    def test_budget_warning(self, tmp_db):
        """Test that budget warnings are generated."""
        tracker = CostTracker(db_path=tmp_db)
        set_budget(tracker.conn, monthly_limit=0.001, alert_threshold=0.5)

        result = tracker.track(
            provider="openai",
            model="gpt-4o",
            input_tokens=10000,
            output_tokens=5000,
        )
        # Cost should exceed tiny budget
        assert "budget_warning" in result
        tracker.close()

    def test_unknown_model_no_cost(self, tmp_db):
        """Test tracking with unknown model (no cost calculated)."""
        tracker = CostTracker(db_path=tmp_db)
        result = tracker.track(
            provider="custom",
            model="my-custom-model",
            input_tokens=1000,
            output_tokens=500,
        )
        assert result["cost_usd"] is None
        tracker.close()

    def test_session_id(self, tmp_db):
        """Test that session_id is recorded."""
        tracker = CostTracker(db_path=tmp_db, session_id="test-session-123")
        tracker.track(
            provider="openai",
            model="gpt-4o",
            input_tokens=100,
            output_tokens=50,
        )
        rows = query_calls(tracker.conn)
        assert rows[0]["session_id"] == "test-session-123"
        tracker.close()
