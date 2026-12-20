# System Architecture

> AI Incident Root Cause Investigator — a production-grade, AI-powered system that autonomously ingests operational data, reconstructs incident timelines, and generates ranked root-cause hypotheses using hybrid deterministic + LLM reasoning.

---

## High-Level Architecture

```mermaid
graph TB
    subgraph External["External Data Sources"]
        GH["GitHub<br/>Push Events"]
        AM["AlertManager<br/>Firing Alerts"]
        ELK["Elasticsearch / Loki<br/>Production Logs"]
    end

    subgraph Gateway["API Gateway Layer"]
        HMAC["HMAC Signature<br/>Verification"]
        AUTH["API Key<br/>Authentication"]
        RATE["Rate Limiter<br/>60 req/min/IP"]
        SEC["Secure Headers<br/>Middleware"]
    end

    subgraph API["FastAPI Application"]
        WH["Webhook Router"]
        ING["Ingestion Router"]
        ANA["Analysis Router"]
        INT["Integrations Router"]
        WS["WebSocket<br/>Streaming"]
    end

    subgraph Core["Core Analysis Engine"]
        LC["Log Clusterer<br/>(TF-IDF + Time Window)"]
        TB["Timeline Builder"]
        CE["Correlation Engine<br/>(Deterministic)"]
        EMB["Embedding Service<br/>(sentence-transformers)"]
        RAG["RAG Service"]
        AGENT["ReAct Agent<br/>(Multi-step LLM)"]
    end

    subgraph Connectors["External Connectors"]
        LOGC["Log Connector<br/>(ELK / Loki)"]
        GHC["GitHub Connector<br/>(REST API)"]
    end

    subgraph Storage["Persistence"]
        DB[("SQLite<br/>Incidents, Logs,<br/>Commits, Alerts,<br/>Hypotheses")]
        VDB[("ChromaDB<br/>Embeddings,<br/>RAG Store")]
    end

    subgraph Frontend["React Dashboard"]
        IL["Incident List"]
        ID["Incident Detail"]
        HYP["Hypothesis Panel"]
        TL["Timeline View"]
        INTG["Integrations Page"]
    end

    GH -->|X-Hub-Signature-256| HMAC --> WH
    AM -->|X-Webhook-Signature| HMAC
    ELK -.->|Pull| LOGC

    AUTH --> API
    RATE --> API
    SEC --> API

    WH -->|Auto-Create Incident| ING
    WH -->|Auto-Trigger| ANA
    ING --> DB
    ANA --> Core

    LC --> TB --> CE
    CE --> AGENT
    EMB --> VDB
    RAG --> VDB
    AGENT --> RAG
    AGENT -->|Hypotheses| DB

    ANA -->|Stream Steps| WS
    WS -.->|Real-time| Frontend

    LOGC --> ING
    GHC --> ING

    Frontend -->|REST API| API
```

---

## Data Flow: Autonomous Incident Analysis

```mermaid
sequenceDiagram
    participant AM as AlertManager
    participant WH as Webhook Router
    participant DB as Database
    participant LC as Log Connector
    participant GH as GitHub Connector
    participant CE as Correlation Engine
    participant RA as ReAct Agent
    participant VS as ChromaDB

    AM->>WH: POST /webhooks/alertmanager<br/>(HMAC-verified)
    WH->>DB: Create Incident (P1/P2/P3)
    WH->>DB: Store Alert

    par Parallel Enrichment
        WH->>LC: Fetch logs (±30 min window)
        LC->>DB: Ingest log entries
        WH->>GH: Fetch recent commits
        GH->>DB: Ingest commits + diffs
    end

    WH->>CE: Start Analysis Pipeline
    CE->>DB: Load logs, commits, alerts
    CE->>CE: Cluster logs (TF-IDF)
    CE->>CE: Build timeline
    CE->>CE: Score candidates (deterministic)

    CE->>RA: Candidates + timeline
    RA->>VS: Query similar past incidents (RAG)
    VS-->>RA: Context documents

    loop ReAct Loop (max 5 rounds)
        RA->>RA: Thought → Action → Observation
        RA->>DB: Use tools (query_logs, query_commits)
    end

    RA->>DB: Store ranked hypotheses
    RA-->>WH: Analysis complete
```

---

## Component Architecture

### Analysis Engine

```mermaid
graph LR
    subgraph Pipeline["Analysis Pipeline"]
        direction TB
        A["1. Log Clustering<br/>(Time-Window + TF-IDF)"] --> B["2. Timeline Construction<br/>(Chronological merge)"]
        B --> C["3. Deterministic Correlation<br/>(Rule-based scoring)"]
        C --> D{"LLM Available?"}
        D -->|Yes| E["4. RAG Context Retrieval<br/>(ChromaDB k-NN)"]
        D -->|No| F["Deterministic-Only<br/>Hypotheses"]
        E --> G["5. ReAct Agent Loop<br/>(Thought → Action → Obs)"]
        G --> H["6. Hypothesis Storage<br/>(Ranked + Evidence)"]
        F --> H
    end
```

### Scoring Signals

The deterministic correlation engine applies these rule-based signals **before** any LLM involvement:

| Signal | Weight | Description |
|--------|--------|-------------|
| `deployment_proximity` | 30 | Commit deployed within ±10 min of first error |
| `service_match` | 25 | Changed files match error/alert source |
| `config_change_detected` | 20 | Config files modified in recent commits |
| `alert_precedence` | 20 | Alert fired within 10 min before error log cluster |
| `log_burst_intensity` | 15 | Cluster frequency burst ≥ 5x average |
| `error_escalation` | 10 | Severity escalated across error log timeline |

### Security Middleware Stack

```mermaid
graph TB
    REQ["Incoming Request"] --> CORS["CORS Filter<br/>(Allowed Origins)"]
    CORS --> APIKEY["API Key Auth<br/>(X-API-Key header)"]
    APIKEY --> RATELIM["Rate Limiter<br/>(Sliding Window)"]
    RATELIM --> BODYSIZE["Body Size Limit<br/>(10 MB max)"]
    BODYSIZE --> SECHEADERS["Secure Headers<br/>(HSTS, CSP, XSS)"]
    SECHEADERS --> APP["FastAPI Router"]

    style CORS fill:#1e293b,stroke:#6366f1
    style APIKEY fill:#1e293b,stroke:#ef4444
    style RATELIM fill:#1e293b,stroke:#f59e0b
    style BODYSIZE fill:#1e293b,stroke:#3b82f6
    style SECHEADERS fill:#1e293b,stroke:#10b981
```

---

## Design Decisions

Key architectural trade-offs are documented as Architecture Decision Records:

| ADR | Decision | Status |
|-----|----------|--------|
| [ADR-001](adr/001-react-over-single-prompt.md) | Use ReAct agent loop over single-prompt LLM | Accepted |
| [ADR-002](adr/002-hybrid-scoring.md) | Hybrid deterministic + LLM scoring | Accepted |

---

## Technology Rationale

| Choice | Rationale |
|--------|-----------|
| **FastAPI** | Async-native, auto-generated OpenAPI docs, WebSocket support |
| **SQLite + aiosqlite** | Zero-config for dev, async-compatible, sufficient for single-node |
| **ChromaDB** | Embedded vector store, no external dependency, Python-native |
| **sentence-transformers** | Local embeddings, no API cost, low latency |
| **TF-IDF + Cosine** | Lightweight semantic log clustering within time windows, zero external state |
| **httpx** | Async HTTP client with timeout/retry for external connectors |
| **structlog** | Structured JSON logging, production-ready from day one |
