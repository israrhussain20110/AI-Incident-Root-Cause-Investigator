# ADR-001: ReAct Agent Loop Over Single-Prompt LLM

**Status:** Accepted
**Date:** 2026-02-15
**Decision Makers:** Engineering Team

## Context

When designing the LLM-powered analysis component, we had two architectural options:

1. **Single-prompt approach:** Send all incident data (logs, commits, alerts) in one large prompt and ask the LLM to produce final hypotheses in a single pass.
2. **ReAct agent loop:** The LLM iteratively reasons through the problem, dynamically invoking tools to gather evidence, and refines its analysis over multiple rounds.

## Decision

We chose the **ReAct (Reasoning + Acting) agent loop** with dynamic tool use.

## Rationale

### Against Single-Prompt

| Concern | Impact |
|---------|--------|
| Token budget overflow | Real incidents can have 10K+ log lines — exceeds context limits |
| Shallow reasoning | Single pass cannot explore multiple hypotheses deeply |
| No evidence verification | LLM may hallucinate correlations without data access |
| Opaque process | Users see only the final answer, not the reasoning chain |

### For ReAct

| Benefit | Detail |
|---------|--------|
| **Selective data retrieval** | Agent queries only relevant logs/commits via tools, staying within token limits |
| **Iterative refinement** | Each round narrows the hypothesis space based on new observations |
| **Transparent reasoning** | Thought → Action → Observation steps are streamed live via WebSocket |
| **Tool composability** | New tools (e.g., metrics query) can be added without changing the agent core |
| **Graceful degradation** | If LLM fails at any round, deterministic hypotheses are already available |

### Implementation

```
Round 1: Thought → "I see a deployment near the alert. Let me check the commit."
         Action → query_commits(incident_id)
         Observation → "Commit abc123 reduced max_connections from 100 to 10"

Round 2: Thought → "This config change likely caused connection pool exhaustion."
         Action → get_correlation_scores(incident_id)
         Observation → "deployment_proximity: 30, config_change: 20"

Round 3: Thought → "High correlation. Let me check log patterns for confirmation."
         Action → query_logs(keywords=["connection", "timeout"])
         Observation → "147 log entries with 'connection timeout' in the window"

Final:   ANSWER → Hypothesis with 0.92 confidence, evidence chain, auto-fix snippet
```

## Consequences

- **Positive:** Higher quality hypotheses with transparent, verifiable reasoning
- **Positive:** Token-efficient — only fetches data the agent deems relevant
- **Negative:** Slower than single-prompt (3–5 LLM calls vs 1)
- **Negative:** More complex implementation (tool registry, loop control, error handling)
- **Mitigation:** Max 5 rounds with deterministic fallback ensures bounded latency

## References

- Yao et al., "ReAct: Synergizing Reasoning and Acting in Language Models" (2023)
- Shinn et al., "Reflexion: Language Agents with Verbal Reinforcement Learning" (2023)
