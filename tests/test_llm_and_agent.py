"""Tests for OpenRouter config, LLMClient, TokenBudgetManager, IncidentSummarizer, and RCAAgent."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from config import Settings
from services.token_budget import TokenBudgetManager


def test_openrouter_settings_auto_detection():
    s = Settings(
        _env_file=None,
        openrouter_api_key="sk-or-test-123",
        llm_api_key=None,
    )
    assert s.is_openrouter is True
    assert s.effective_llm_provider == "openrouter"
    assert s.effective_llm_api_key == "sk-or-test-123"
    assert s.effective_llm_base_url == "https://openrouter.ai/api/v1"
    assert s.effective_llm_model == "openai/gpt-4o-mini"
    assert s.llm_available is True


def test_openrouter_custom_model_override():
    s = Settings(
        _env_file=None,
        llm_provider="openrouter",
        openrouter_api_key="sk-or-test-123",
        llm_model="anthropic/claude-3.5-sonnet",
    )
    assert s.is_openrouter is True
    assert s.effective_llm_model == "anthropic/claude-3.5-sonnet"


def test_token_budget_accumulates_usage():
    budget = TokenBudgetManager(max_budget=8000)
    budget.record_usage(1000, 200)
    budget.record_usage(500, 100)

    assert budget.tokens_used == 1800
    assert budget.remaining == 6200
    assert budget.cost_estimate > 0


@pytest.mark.asyncio
async def test_incident_summarizer_calls_llm_and_stores(db, sample_incident):
    from models.incident import Incident
    from services.incident_summarizer import IncidentSummarizer
    from sqlalchemy import select

    incident_id = sample_incident["incident_id"]
    res = await db.execute(select(Incident).where(Incident.id == incident_id))
    inc = res.scalar_one()
    inc.fix_applied = "Increased max_connections to 100"
    await db.flush()

    mock_embed = MagicMock()
    mock_embed.embed_single_async = AsyncMock(return_value=[0.1, 0.2, 0.3])

    mock_vs = MagicMock()
    mock_vs.add_documents = AsyncMock()

    summarizer = IncidentSummarizer(mock_embed, mock_vs)
    summarizer.llm = MagicMock()
    summarizer.llm.complete_json = AsyncMock(return_value={
        "summary": "DB pool exhaustion after config change.",
        "root_cause": "max_connections reduced to 10",
        "affected_services": ["auth-service"],
        "detection_method": "Prometheus HighDBLatency alert",
        "resolution": "Increased max_connections to 100",
        "lessons_learned": ["Add pool load test"],
        "tags": ["postgres", "connection-pool"],
    })

    postmortem = await summarizer.summarize_and_store(db, incident_id)

    assert postmortem["root_cause"] == "max_connections reduced to 10"
    summarizer.llm.complete_json.assert_awaited_once()
    call_kwargs = summarizer.llm.complete_json.call_args.kwargs
    assert "messages" in call_kwargs
    assert len(call_kwargs["messages"]) == 2
    mock_vs.add_documents.assert_awaited_once()


@pytest.mark.asyncio
async def test_rca_agent_react_loop_and_tools(db, sample_incident):
    from services.correlation_engine import CorrelationEngine
    from services.rca_agent import RCAAgent
    from services.timeline_builder import TimelineBuilder

    incident_id = sample_incident["incident_id"]
    timeline = await TimelineBuilder().build_timeline(db, incident_id)
    candidates = await CorrelationEngine().correlate(db, incident_id, timeline)

    mock_rag = MagicMock()
    mock_rag.retrieve_context = AsyncMock(return_value={})
    mock_rag.format_context_for_prompt = MagicMock(return_value="No additional context.")

    budget = TokenBudgetManager(max_budget=8000)
    agent = RCAAgent(mock_rag, budget)

    # First call invokes query_alerts tool, second returns final hypotheses
    agent.llm = MagicMock()
    agent.llm.complete_json = AsyncMock(side_effect=[
        {"action": "query_alerts", "kwargs": {}},
        {
            "hypotheses": [
                {
                    "rank": 1,
                    "title": "Commit a1b2c3d4 reduced DB max_connections",
                    "description": "Reducing max_connections to 10 exhausted the pool.",
                    "confidence_score": 0.92,
                    "supporting_evidence": ["Commit a1b2c3d4", "HighDBLatency alert"],
                    "evidence_breakdown": {"deployment_proximity": 20},
                    "why_not_reason": None,
                    "suggested_fix": "Revert commit a1b2c3d4",
                    "auto_fix_snippet": "git revert a1b2c3d4",
                }
            ]
        },
    ])

    streamed = []

    async def _cb(payload: dict):
        streamed.append(payload)

    hypotheses = await agent.generate_hypotheses(
        db, incident_id, timeline, candidates, stream_callback=_cb
    )

    assert len(hypotheses) == 1
    assert hypotheses[0].llm_enhanced is True
    assert hypotheses[0].confidence_source == "ai-enhanced"
    assert hypotheses[0].deterministic_score > 0
    assert any(s.get("type") == "tool_call" and s.get("tool") == "query_alerts" for s in streamed)
    assert agent.last_degraded is False
