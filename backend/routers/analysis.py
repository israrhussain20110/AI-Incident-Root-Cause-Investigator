"""Analysis router — triggers NLP pipeline + RCA engine, returns status."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import asyncio

from database import get_db, async_session_factory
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

class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, list[WebSocket]] = {}

    async def connect(self, ws: WebSocket, incident_id: str):
        await ws.accept()
        if incident_id not in self.active_connections:
            self.active_connections[incident_id] = []
        self.active_connections[incident_id].append(ws)

    def disconnect(self, ws: WebSocket, incident_id: str):
        if incident_id in self.active_connections and ws in self.active_connections[incident_id]:
            self.active_connections[incident_id].remove(ws)

    async def broadcast(self, incident_id: str, message: dict):
        if incident_id in self.active_connections:
            for connection in self.active_connections[incident_id]:
                try:
                    await connection.send_json(message)
                except Exception:
                    pass

manager = ConnectionManager()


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


@router.websocket("/stream")
async def websocket_stream(websocket: WebSocket, incident_id: str):
    """Real-time streaming of ReAct loop observations and tool calls."""
    from middleware import verify_websocket_api_key

    if not await verify_websocket_api_key(websocket):
        return

    await manager.connect(websocket, incident_id)
    try:
        while True:
            # Keep connection alive
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, incident_id)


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

            async def stream_cb(payload: dict):
                await manager.broadcast(incident_id, payload)

            hypotheses = await agent.generate_hypotheses(
                db, incident_id, timeline, candidates, stream_callback=stream_cb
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
            budget_summary = budget.get_summary()
            return {
                "hypotheses_count": len(hypotheses),
                "clusters": len(clusters),
                "timeline_events": len(timeline),
                "tokens_used": budget_summary["tokens_used"],
                "cost_estimate": budget_summary["cost_estimate_usd"],
                "degraded": agent.last_degraded,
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
