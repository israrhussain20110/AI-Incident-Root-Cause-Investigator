# ADR-002: Hybrid Deterministic + LLM Scoring

**Status:** Accepted
**Date:** 2026-02-15
**Decision Makers:** Engineering Team

## Context

Root cause analysis requires confidence scores to rank hypotheses. We needed to decide how these scores are produced.

### Options Considered

1. **LLM-only scoring:** Let the LLM assign confidence scores in its response.
2. **Deterministic-only scoring:** Use rule-based heuristics (temporal proximity, deployment correlation, error frequency) to score candidates.
3. **Hybrid approach:** Deterministic scores as the foundation, LLM enhances with contextual reasoning.

## Decision

We chose the **hybrid approach** — deterministic correlation runs first and always, LLM enhancement is optional.

## Rationale

### Why Not LLM-Only?

| Problem | Impact |
|---------|--------|
| Inconsistent calibration | Same evidence → different scores across runs |
| Hallucinated confidence | LLM might report 0.95 with insufficient evidence |
| Single point of failure | API outage = no analysis at all |
| Cost at scale | Every analysis requires paid API calls |

### Why Not Deterministic-Only?

| Limitation | Impact |
|------------|--------|
| No semantic understanding | Can't interpret log messages or commit descriptions |
| Fixed rule set | Novel failure modes aren't captured by static rules |
| No narrative explanation | Scores without human-readable reasoning |

### The Hybrid Design

```
Layer 1 — Deterministic (ALWAYS runs)
├── Temporal proximity scoring (commit ↔ alert timing)
├── Error frequency spike detection
├── Config change detection (file pattern matching)
├── Service dependency correlation
└── Output: ranked candidates with transparent score breakdowns

Layer 2 — LLM Enhancement (OPTIONAL, graceful degradation)
├── Semantic analysis of log messages
├── Commit diff interpretation
├── Cross-signal narrative reasoning
├── RAG context from past incidents
└── Output: enhanced hypotheses with evidence chains + auto-fix snippets
```

### Scoring Formula

```
Final Score = Deterministic Base Score + (LLM Confidence Boost × 0.3)

Where Deterministic Base Score =
    deployment_proximity   × 30  (commit within ±30 min of alert)
  + error_spike            × 25  (log frequency anomaly)
  + config_change          × 20  (config files in changed files)
  + service_dependency     × 15  (service name match)
  + historical_similarity  × 10  (RAG similarity score)
```

## Consequences

- **Positive:** System always produces results, even without LLM
- **Positive:** Deterministic scores are reproducible and auditable
- **Positive:** LLM adds semantic depth without being a single point of failure
- **Negative:** Two scoring systems increase implementation complexity
- **Negative:** Score calibration between layers requires tuning
- **Mitigation:** Confidence source is tagged (`rule-based` vs `ai-enhanced`) for transparency
