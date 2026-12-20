"""Analysis router — triggers NLP pipeline + RCA engine, feedback, and WebSocket stream."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import async_session_factory, get_db
from middleware.metrics import metrics_registry
from models.hypothesis import RootCauseHypothesis
from models.incident import Incident, IncidentStatus
from schemas.hypothesis import (
    AnalysisResponse,
    HypothesisFeedbackRequest,
    HypothesisResponse,
    TimelineEvent,
)
from services.task_queue import TaskStatus, task_queue

router = APIRouter(prefix="/incidents/{incident_id}", tags=["analysis"])

# Track active analysis tasks per incident to avoid overlapping runs
_active_analysis_tasks: dict[str, str] = {}


class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, list[WebSocket]] = {}

    async def connect(self, ws: WebSocket, incident_id: str):
        await ws.accept()
        self.active_connections.setdefault(incident_id, []).append(ws)

    def disconnect(self, ws: WebSocket, incident_id: str):
        conns = self.active_connections.get(incident_id)
        if not conns:
            return
        if ws in conns:
            conns.remove(ws)
        if not conns:
            self.active_connections.pop(incident_id, None)

    async def broadcast(self, incident_id: str, message: dict):
        conns = list(self.active_connections.get(incident_id, []))
        dead: list[WebSocket] = []
        for connection in conns:
            try:
                await connection.send_json(message)
            except Exception:
                dead.append(connection)
        for ws in dead:
            self.disconnect(ws, incident_id)


manager = ConnectionManager()


@router.post("/analyze", response_model=AnalysisResponse, status_code=202)
async def trigger_analysis(
    incident_id: str,
    db: AsyncSession = Depends(get_db),
) -> AnalysisResponse:
    """
    Trigger the full analysis pipeline:
    1. Cluster logs
    2. Build temporal timeline
    3. Generate embeddings
    4. Run deterministic correlation
    5. (If LLM available) Run RAG + ReAct agent
    6. Store ranked hypotheses
    """
    result = await db.execute(
        select(Incident).where(Incident.id == incident_id)
    )
    incident = result.scalar_one_or_none()
    if not incident:
        raise HTTPException(404, f"Incident {incident_id} not found")

    # Guard against concurrent overlapping runs on the same incident
    existing_task_id = _active_analysis_tasks.get(incident_id)
    if existing_task_id:
        info = task_queue.get_status(existing_task_id)
        if info and info.status in (TaskStatus.QUEUED, TaskStatus.PROCESSING):
            raise HTTPException(
                409,
                f"Analysis already in progress for incident {incident_id} (task {existing_task_id})",
            )

    incident.status = IncidentStatus.INVESTIGATING
    await db.flush()

    task_id = task_queue.submit(_run_analysis, incident_id)
    _active_analysis_tasks[incident_id] = task_id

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


@router.post("/hypotheses/{hypothesis_id}/feedback", response_model=HypothesisResponse)
async def submit_hypothesis_feedback(
    incident_id: str,
    hypothesis_id: str,
    payload: HypothesisFeedbackRequest,
    db: AsyncSession = Depends(get_db),
) -> HypothesisResponse:
    """Record engineer feedback on a hypothesis (confirmed / incorrect / false_positive)."""
    result = await db.execute(
        select(RootCauseHypothesis).where(
            RootCauseHypothesis.id == hypothesis_id,
            RootCauseHypothesis.incident_id == incident_id,
        )
    )
    hyp = result.scalar_one_or_none()
    if not hyp:
        raise HTTPException(404, f"Hypothesis {hypothesis_id} not found")

    hyp.feedback_status = payload.status
    hyp.feedback_note = payload.note
    hyp.feedback_at = datetime.now(timezone.utc)

    # If confirmed as root cause, record fix_applied on the incident if empty
    if payload.status == "confirmed":
        inc_res = await db.execute(select(Incident).where(Incident.id == incident_id))
        inc = inc_res.scalar_one_or_none()
        if inc and not inc.fix_applied:
            inc.fix_applied = hyp.suggested_fix or hyp.title

    await db.flush()
    await db.refresh(hyp)
    return HypothesisResponse.model_validate(hyp)


@router.get("/timeline", response_model=list[TimelineEvent])
async def get_timeline(
    incident_id: str,
    db: AsyncSession = Depends(get_db),
) -> list[TimelineEvent]:
    """Return the merged chronological timeline for an incident."""
    from services.timeline_builder import TimelineBuilder

    builder = TimelineBuilder()
    return await builder.build_timeline(db, incident_id)


@router.websocket("/stream")
async def websocket_stream(websocket: WebSocket, incident_id: str):
    """Real-time streaming of ReAct loop observations and tool calls."""
    from middleware import verify_websocket_api_key

    if not await verify_websocket_api_key(websocket):
        return

    await manager.connect(websocket, incident_id)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, incident_id)


async def _run_analysis(incident_id: str) -> dict:
    """Full analysis pipeline — runs in background."""
    from sqlalchemy import delete

    from services.correlation_engine import CorrelationEngine
    from services.embedding_service import EmbeddingService
    from services.log_clusterer import LogClusterer
    from services.notifier import send_slack_notification
    from services.rag_service import RAGService
    from services.rca_agent import RCAAgent
    from services.timeline_builder import TimelineBuilder
    from services.token_budget import TokenBudgetManager
    from services.vector_store import get_vector_store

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
            severity_val = (
                incident.severity.value
                if hasattr(incident.severity, "value")
                else str(incident.severity)
            )

            await db.commit()
            budget_summary = budget.get_summary()
            metrics_registry.record_analysis(degraded=agent.last_degraded)

            if hypotheses:
                await send_slack_notification(
                    title=incident.title,
                    summary=f"RCA complete ({len(hypotheses)} hypotheses, {'rule-based' if agent.last_degraded else 'AI-enhanced'}).",
                    severity=severity_val,
                    top_hypothesis=hypotheses[0].title,
                )

            return {
                "hypotheses_count": len(hypotheses),
                "clusters": len(clusters),
                "timeline_events": len(timeline),
                "tokens_used": budget_summary["tokens_used"],
                "cost_estimate": budget_summary["cost_estimate_usd"],
                "degraded": agent.last_degraded,
            }

        except Exception:
            await db.rollback()
            async with async_session_factory() as db2:
                result = await db2.execute(
                    select(Incident).where(Incident.id == incident_id)
                )
                incident = result.scalar_one_or_none()
                if incident:
                    incident.status = IncidentStatus.OPEN
                    await db2.commit()
            raise
        finally:
            _active_analysis_tasks.pop(incident_id, None)
