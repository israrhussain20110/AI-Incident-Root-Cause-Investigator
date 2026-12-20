"""
Evaluation runner — executes benchmarks through the full pipeline
and computes accuracy metrics.
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import datetime

from eval.benchmarks import BENCHMARKS
from eval.metrics import EvalResult, EvalSummary


async def run_evaluation() -> EvalSummary:
    """Run all benchmarks and compute metrics."""
    from database import async_session_factory, init_db, engine
    from models.incident import Incident, IncidentSeverity, IncidentStatus
    from models.hypothesis import RootCauseHypothesis
    from services.log_parser import LogParser
    from models.log_entry import LogEntry
    from models.git_commit import GitCommit
    from models.alert import MonitoringAlert
    from services.log_clusterer import LogClusterer
    from services.timeline_builder import TimelineBuilder
    from services.correlation_engine import CorrelationEngine
    from services.rca_agent import RCAAgent
    from services.rag_service import RAGService
    from services.embedding_service import EmbeddingService
    from services.vector_store import get_vector_store
    from services.token_budget import TokenBudgetManager
    from sqlalchemy import select, delete

    # Initialize DB
    await init_db()

    summary = EvalSummary()
    log_parser = LogParser()

    for benchmark in BENCHMARKS:
        print(f"\n{'='*60}")
        print(f"Running benchmark: {benchmark['name']}")
        print(f"{'='*60}")

        async with async_session_factory() as db:
            try:
                # Create incident
                severity_map = {"P1": IncidentSeverity.P1, "P2": IncidentSeverity.P2,
                                "P3": IncidentSeverity.P3, "P4": IncidentSeverity.P4}
                incident = Incident(
                    title=benchmark["name"],
                    description=benchmark["description"],
                    severity=severity_map.get(benchmark["severity"], IncidentSeverity.P3),
                )
                db.add(incident)
                await db.flush()
                await db.refresh(incident)

                # Ingest logs
                for i, line in enumerate(benchmark["logs"]):
                    parsed = log_parser.parse_line(line)
                    entry = LogEntry(
                        incident_id=incident.id,
                        raw_text=line,
                        line_number=i + 1,
                        timestamp=parsed.get("timestamp"),
                        level=parsed.get("level"),
                        source=parsed.get("source"),
                        parsed_message=parsed.get("message"),
                    )
                    db.add(entry)

                # Ingest commits
                for c in benchmark["commits"]:
                    commit = GitCommit(
                        incident_id=incident.id,
                        sha=c["sha"],
                        author=c["author"],
                        message=c["message"],
                        timestamp=datetime.fromisoformat(c["timestamp"].replace("Z", "+00:00")),
                        files_changed=json.dumps(c.get("files_changed")),
                        diff_summary=c.get("diff_summary"),
                    )
                    db.add(commit)

                # Ingest alerts
                for a in benchmark["alerts"]:
                    alert = MonitoringAlert(
                        incident_id=incident.id,
                        alert_name=a["alert_name"],
                        severity=a["severity"],
                        source=a["source"],
                        timestamp=datetime.fromisoformat(a["timestamp"].replace("Z", "+00:00")),
                        description=a.get("description"),
                        metric_value=a.get("metric_value"),
                        metric_name=a.get("metric_name"),
                    )
                    db.add(alert)

                await db.flush()

                # Run analysis pipeline
                clusterer = LogClusterer()
                clusters = await clusterer.cluster_logs(db, incident.id)

                builder = TimelineBuilder()
                timeline = await builder.build_timeline(db, incident.id)

                # Embeddings + vector store
                embedding_svc = EmbeddingService()
                vector_store = get_vector_store()
                await embedding_svc.embed_incident_data(db, incident.id, clusters, vector_store)

                # Correlation
                corr_engine = CorrelationEngine()
                candidates = await corr_engine.correlate(db, incident.id, timeline)

                # RCA Agent
                budget = TokenBudgetManager()
                rag = RAGService(vector_store, embedding_svc)
                agent = RCAAgent(rag, budget)
                hypotheses = await agent.generate_hypotheses(db, incident.id, timeline, candidates)

                # Evaluate
                ground_truth = benchmark["ground_truth"]
                result = EvalResult(benchmark_name=benchmark["name"],
                                    ground_truth_cause=ground_truth["root_cause"])
                result.hypotheses_count = len(hypotheses)

                if hypotheses:
                    result.top1_confidence = hypotheses[0].confidence_score

                gt_cause = ground_truth["root_cause"].lower()
                gt_sha = ground_truth.get("causal_commit_sha", "").lower()

                for i, h in enumerate(hypotheses[:3]):
                    title_lower = h.title.lower()
                    desc_lower = h.description.lower()
                    match = (
                        gt_cause in title_lower
                        or gt_cause in desc_lower
                        or (gt_sha and gt_sha[:7] in title_lower)
                        or (gt_sha and gt_sha[:7] in desc_lower)
                    )
                    if match:
                        result.top3_match = True
                        if i == 0:
                            result.top1_match = True

                # Real evidence grounding validation against ingested benchmark records
                valid_tokens: set[str] = set()
                for c in benchmark["commits"]:
                    valid_tokens.add(c["sha"][:7].lower())
                    valid_tokens.add(c["sha"][:8].lower())
                    valid_tokens.add(c["sha"].lower())
                    valid_tokens.add(c["message"].lower()[:40])
                for a in benchmark["alerts"]:
                    valid_tokens.add(a["alert_name"].lower())
                    valid_tokens.add(a["source"].lower())
                for line in benchmark["logs"]:
                    valid_tokens.add(line.lower()[:40])

                # Also accept UUIDs of stored ORM objects referenced by deterministic engine
                for model_rows in (
                    (await db.execute(select(GitCommit.id).where(GitCommit.incident_id == incident.id))).all(),
                    (await db.execute(select(MonitoringAlert.id).where(MonitoringAlert.incident_id == incident.id))).all(),
                    (await db.execute(select(LogEntry.id).where(LogEntry.incident_id == incident.id))).all(),
                ):
                    for row in model_rows:
                        valid_tokens.add(str(row[0]).lower())
                for evt in timeline:
                    valid_tokens.add(str(evt.id).lower())

                for h in hypotheses:
                    if h.supporting_evidence:
                        try:
                            evidence = json.loads(h.supporting_evidence)
                            for item in evidence:
                                result.evidence_citations_total += 1
                                text_item = str(item).lower()
                                is_grounded = any(tok and tok in text_item for tok in valid_tokens)
                                if is_grounded:
                                    result.evidence_citations_valid += 1
                                else:
                                    result.hallucination_count += 1
                        except json.JSONDecodeError:
                            pass

                summary.results.append(result)

                status = "✓" if result.top1_match else ("◐" if result.top3_match else "✗")
                print(f"  {status} Top-1 match: {result.top1_match}, Top-3 match: {result.top3_match}")
                print(f"  Hypotheses: {result.hypotheses_count}, Top-1 confidence: {result.top1_confidence:.2f}")

                # Cleanup
                await db.delete(incident)
                await db.commit()

            except Exception as e:
                print(f"  ✗ Failed: {e}")
                await db.rollback()
                summary.results.append(
                    EvalResult(benchmark_name=benchmark["name"],
                              ground_truth_cause=ground_truth.get("root_cause", "unknown"))
                )

    summary.compute()
    print(f"\n{'='*60}")
    print("EVALUATION SUMMARY")
    print(f"{'='*60}")
    for k, v in summary.to_dict().items():
        print(f"  {k}: {v}")

    return summary


if __name__ == "__main__":
    asyncio.run(run_evaluation())
