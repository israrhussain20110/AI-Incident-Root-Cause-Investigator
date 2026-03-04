"""Analysis router — triggers NLP pipeline + RCA engine, returns status."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.incident import Incident, IncidentStatus
from models.hypothesis import RootCauseHypothesis
from schemas.hypothesis import (
    AnalysisResponse,
    AnalysisStatusResponse,
    HypothesisResponse,
    TimelineEvent,
)
from services.task_queue import task_queue

router = APIRouter(prefix="/incidents/{incident_id}", tags=["analysis"])


@router.post("/analyze", response_model=AnalysisResponse, status_code=202)
async def trigger_analysis(
    incident_id: str,
    db: AsyncSession = Depends(get_db),
) -> AnalysisResponse:
    """
    Trigger the full analysis pipeline:
    1. Parse & cluster logs
    2. Build temporal timeline
    3. Generate embeddings
    4. Run deterministic correlation
    5. (If LLM available) Run RAG + LLM narrative
    6. Store ranked hypotheses
    """
    result = await db.execute(
        select(Incident).where(Incident.id == incident_id)
    )
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(404, f"Incident {incident_id} not found")

    # Update status
    incident.status = IncidentStatus.INVESTIGATING
    await db.flush()

    # Submit to background queue
    task_id = task_queue.submit(_run_analysis, incident_id)

    return AnalysisResponse(
        task_id=task_id,
        status="queued",
        incident_id=incident_id,
        message="Analysis pipeline queued. Poll /tasks/{task_id} for status.",
    )


@router.get("/hypotheses", response_model=list[HypothesisResponse])
async def get_hypotheses(
    incident_id: str,
    db: AsyncSession = Depends(get_db),
) -> list[HypothesisResponse]:
    """Return ranked root cause hypotheses for an incident."""
    result = await db.execute(
        select(RootCauseHypothesis)
        .where(RootCauseHypothesis.incident_id == incident_id)
        .order_by(RootCauseHypothesis.rank)
    )
    hypotheses = result.scalars().all()
    return [HypothesisResponse.model_validate(h) for h in hypotheses]


@router.get("/timeline", response_model=list[TimelineEvent])
async def get_timeline(
    incident_id: str,
    db: AsyncSession = Depends(get_db),
) -> list[TimelineEvent]:
    """Return the merged chronological timeline for an incident."""
    from services.timeline_builder import TimelineBuilder

    builder = TimelineBuilder()
    events = await builder.build_timeline(db, incident_id)
    return events


async def _run_analysis(incident_id: str) -> dict:
    """Full analysis pipeline — runs in background."""
    from database import async_session_factory
    from services.log_clusterer import LogClusterer
    from services.timeline_builder import TimelineBuilder
    from services.embedding_service import EmbeddingService
    from services.vector_store import get_vector_store
    from services.correlation_engine import CorrelationEngine
    from services.rag_service import RAGService
    from services.rca_agent import RCAAgent
    from services.token_budget import TokenBudgetManager
    from config import settings

    async with async_session_factory() as db:
        try:
            # Step 1: Cluster logs
            clusterer = LogClusterer()
            clusters = await clusterer.cluster_logs(db, incident_id)

            # Step 2: Build timeline
            builder = TimelineBuilder()
            timeline = await builder.build_timeline(db, incident_id)

            # Step 3: Generate embeddings & store in vector DB
            embedding_svc = EmbeddingService()
            vector_store = get_vector_store()
            await embedding_svc.embed_incident_data(
                db, incident_id, clusters, vector_store
            )

            # Step 4: Deterministic correlation
            corr_engine = CorrelationEngine()
            candidates = await corr_engine.correlate(db, incident_id, timeline)

            # Step 5: RAG + LLM enhancement (with graceful degradation)
            budget = TokenBudgetManager()
            rag = RAGService(vector_store, embedding_svc)
            agent = RCAAgent(rag, budget)

            hypotheses = await agent.generate_hypotheses(
                db, incident_id, timeline, candidates
            )

            # Step 6: Store hypotheses
            # Clear old hypotheses first
            from models.hypothesis import RootCauseHypothesis
            from sqlalchemy import delete

            await db.execute(
                delete(RootCauseHypothesis).where(
                    RootCauseHypothesis.incident_id == incident_id
                )
            )

            for h in hypotheses:
                db.add(h)

            # Update incident status
            result = await db.execute(
                select(Incident).where(Incident.id == incident_id)
            )
            incident = result.scalar_one()
            incident.status = IncidentStatus.ANALYZED

            await db.commit()
            return {
                "hypotheses_count": len(hypotheses),
                "clusters": len(clusters),
                "timeline_events": len(timeline),
            }

        except Exception as e:
            await db.rollback()
            # Update status to indicate failure
            async with async_session_factory() as db2:
                result = await db2.execute(
                    select(Incident).where(Incident.id == incident_id)
                )
                incident = result.scalar_one_or_none()
                if incident:
                    incident.status = IncidentStatus.OPEN
                    await db2.commit()
            raise
