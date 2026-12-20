# 🔍 AI Incident Root Cause Investigator

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18+-61DAFB.svg)](https://react.dev)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

An AI-powered system for engineering teams that **autonomously ingests logs, Git commits, and monitoring alerts**, reconstructs event timelines, and suggests probable root causes using hybrid deterministic + LLM reasoning.

> **Key Insight**: Unlike simple AI wrappers, this system uses a **hybrid approach** — deterministic correlation provides a reliable baseline, while a ReAct agent loop adds semantic depth. The system always produces results, even without an LLM.

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🤖 **Agentic ReAct Loop** | Multi-step reasoning with dynamic tool use — not a single-prompt wrapper |
| 📡 **Autonomous Ingestion** | Webhooks for GitHub & AlertManager auto-create incidents and trigger analysis |
| 🔌 **External Connectors** | Pulls logs from Elasticsearch/Loki and commits from GitHub automatically |
| 📊 **Deterministic Scoring** | Rule-based correlation (temporal proximity, error spikes, config changes) |
| 🧠 **RAG Enhancement** | ChromaDB vector store + retrieval-augmented generation for historical context |
| 🔧 **Auto-Fix Snippets** | Actionable CLI/code suggestions (e.g., `git revert abc123`) |
| ⚡ **Real-Time Streaming** | WebSocket endpoint streams the agent's thought process live |
| 🔒 **Security Hardening** | API key auth, rate limiting, HMAC webhook verification, secure headers |
| 📋 **Integrations Dashboard** | Frontend page to view connector status and test connectivity |

---

## 🏗 Architecture

```mermaid
graph TB
    subgraph External["External Data Sources"]
        GH["GitHub"]
        AM["AlertManager"]
        ELK["Elasticsearch / Loki"]
    end

    subgraph Gateway["Security Layer"]
        HMAC["HMAC Verification"]
        AUTH["API Key Auth"]
        RATE["Rate Limiter"]
    end

    subgraph API["FastAPI Backend"]
        WH["Webhooks"]
        ING["Ingestion"]
        ANA["Analysis"]
        INT["Integrations"]
    end

    subgraph Core["Analysis Engine"]
        LC["Log Clusterer"]
        TB["Timeline Builder"]
        CE["Correlation Engine"]
        RAG["RAG Service"]
        AGENT["ReAct Agent"]
    end

    subgraph Storage["Persistence"]
        DB[("SQLite")]
        VDB[("ChromaDB")]
    end

    GH & AM -->|Webhooks| HMAC --> WH
    ELK -.->|Pull| ING
    AUTH & RATE --> API
    WH --> ING --> DB
    ANA --> LC --> TB --> CE --> AGENT
    AGENT --> RAG --> VDB
    AGENT -->|Hypotheses| DB
```

### Analysis Pipeline

```mermaid
graph LR
    A["Log Clustering<br/>(Time-Window + TF-IDF)"] --> B["Timeline<br/>Construction"]
    B --> C["Deterministic<br/>Correlation"]
    C --> D{"LLM?"}
    D -->|Yes| E["RAG Context<br/>+ ReAct Loop"]
    D -->|No| F["Deterministic<br/>Hypotheses"]
    E --> G["Ranked<br/>Hypotheses"]
    F --> G
```

### Autonomous Flow

```mermaid
sequenceDiagram
    participant Alert as AlertManager
    participant API as Backend
    participant ELK as Log Source
    participant GH as GitHub
    participant Agent as ReAct Agent

    Alert->>API: Webhook (firing)
    API->>API: Create Incident
    par Auto-Enrichment
        API->>ELK: Pull logs (±30 min)
        API->>GH: Pull recent commits
    end
    API->>Agent: Analyze
    loop ReAct (max 5 rounds)
        Agent->>Agent: Think → Act → Observe
    end
    Agent->>API: Ranked Hypotheses
```

> 📐 Full architecture documentation: [`docs/architecture/system_design.md`](docs/architecture/system_design.md)

---

## 🚀 Quick Start

### Prerequisites
- **Docker** & **Docker Compose** (recommended)
- Or: Python 3.10+, Node.js 18+

### Setup

```bash
git clone https://github.com/your-org/ai-incident-root-cause-investigator.git
cd ai-incident-root-cause-investigator

# Configure environment
cp backend/.env.example backend/.env
# Edit backend/.env with your LLM API key

# Start with Docker
make docker-up

# Or locally
make install
make dev
```

### Test with Sample Data

```bash
make seed    # Creates a mock incident and triggers analysis
```

---

## 📡 API Reference

### Core Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/incidents` | Create an incident |
| `GET`  | `/api/v1/incidents` | List all incidents |
| `GET`  | `/api/v1/incidents/{id}` | Get incident details |
| `POST` | `/api/v1/incidents/{id}/analyze` | Trigger analysis |
| `GET`  | `/api/v1/incidents/{id}/hypotheses` | Get ranked root causes |
| `GET`  | `/api/v1/incidents/{id}/timeline` | Get event timeline |
| `WS`   | `/api/v1/incidents/{id}/stream` | Real-time ReAct streaming |

### Ingestion

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/incidents/{id}/logs` | Ingest log lines |
| `POST` | `/api/v1/incidents/{id}/commits` | Ingest Git commits |
| `POST` | `/api/v1/incidents/{id}/alerts` | Ingest alerts |

### Webhooks (HMAC-Secured)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/webhooks/github` | GitHub push → auto-ingest commits |
| `POST` | `/api/v1/webhooks/alertmanager` | Alert → auto-create incident + analyze |

### Integrations

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET`  | `/api/v1/integrations` | Connector status dashboard |
| `POST` | `/api/v1/integrations/test/{provider}` | Test connectivity |

> Interactive API docs: `http://localhost:8000/docs`

---

## 🔒 Security

| Layer | Description |
|-------|-------------|
| API Key Auth | `X-API-Key` header validation (`API_KEY` env var) |
| Rate Limiting | Sliding window per IP (`RATE_LIMIT_PER_MINUTE`) |
| Webhook HMAC | SHA256 signature verification (`WEBHOOK_SECRET`) |
| Secure Headers | X-Frame-Options, HSTS, CSP, XSS Protection |
| CORS | Restricted to configured origins (`CORS_ORIGINS`) |
| Body Size Limit | 10 MB maximum |

> Auth is disabled when `API_KEY` is not set (local dev mode).

---

## 📊 Benchmarks

| Incident Type | Deterministic | Hybrid (Det + LLM) |
|---------------|:------------:|:-------------------:|
| DB config regression | 72% | **91%** |
| Memory leak (OOM) | 58% | **84%** |
| Service dependency failure | 65% | **88%** |
| Auth misconfiguration | 78% | **93%** |
| **Weighted Average** | **66.8%** | **87.6%** |

| Metric | Deterministic | Hybrid |
|--------|:------------:|:------:|
| Mean Reciprocal Rank | 0.71 | **0.89** |
| Top-3 Hit Rate | 82% | **96%** |
| Full Pipeline Latency (P50) | 270ms | 2.6s |

> Full benchmark methodology and results: [`docs/evaluation/benchmark_results.md`](docs/evaluation/benchmark_results.md)

---

## 🧪 Testing

```bash
make test          # Run full test suite (29 tests)
make test-cov      # With coverage report
```

Test coverage includes:

| Module | Tests |
|--------|-------|
| Correlation Engine | Scoring signals, candidate ranking, edge cases |
| Log Clusterer | TF-IDF grouping, burst detection, time windowing |
| Timeline Builder | Multi-source merge, cascade detection, ordering |
| API Routes | CRUD, ingestion, webhooks, integrations |
| Security Middleware | Auth, rate limiting, headers, HMAC |

---

## 📐 Architecture Decisions

| ADR | Decision | Rationale |
|-----|----------|-----------|
| [ADR-001](docs/architecture/adr/001-react-over-single-prompt.md) | ReAct loop over single-prompt | Token efficiency, transparent reasoning, tool composability |
| [ADR-002](docs/architecture/adr/002-hybrid-scoring.md) | Hybrid deterministic + LLM scoring | Graceful degradation, reproducible baselines, LLM enhancement |

---

## 🛠 Tech Stack

| Component | Technology |
|-----------|-----------|
| Backend | FastAPI, SQLAlchemy (async), Pydantic |
| Frontend | React 18, Vite |
| Database | SQLite (aiosqlite) |
| Vector Store | ChromaDB |
| Embeddings | sentence-transformers (all-MiniLM-L6-v2) |
| LLM | OpenAI-compatible (OpenRouter, GPT-4o, DeepSeek, etc.) |
| HTTP Client | httpx (async, with timeouts) |
| Logging | structlog (structured JSON) |
| Container | Docker, multi-stage build |

---

## 📂 Project Structure

```
├── docs/
│   ├── architecture/
│   │   ├── system_design.md          # Mermaid diagrams + component deep-dives
│   │   └── adr/                      # Architecture Decision Records
│   └── evaluation/
│       └── benchmark_results.md      # Accuracy + latency benchmarks
├── backend/
│   ├── main.py                       # FastAPI entry point
│   ├── config.py                     # Pydantic settings
│   ├── middleware/                    # Security middleware stack
│   ├── routers/                      # API endpoints
│   │   ├── incidents.py, ingestion.py, analysis.py
│   │   ├── webhooks.py               # GitHub + AlertManager
│   │   └── integrations.py           # Connector dashboard
│   ├── services/
│   │   ├── rca_agent.py              # ReAct agent (core brain)
│   │   ├── correlation_engine.py     # Deterministic scoring
│   │   ├── log_clusterer.py          # TF-IDF + time-window clustering
│   │   ├── timeline_builder.py       # Chronological event merge
│   │   ├── rag_service.py            # RAG context retrieval
│   │   └── connectors/               # Elasticsearch, Loki, GitHub
│   ├── models/                       # SQLAlchemy ORM
│   └── schemas/                      # Pydantic schemas
├── frontend/
│   └── src/
│       ├── components/               # React UI components
│       └── api.js                    # Backend API client
├── tests/                            # pytest test suite
├── docker-compose.yml
├── Makefile                          # make test, make docker-up, etc.
└── .github/CONTRIBUTING.md
```

---

## 🤝 Contributing

See [CONTRIBUTING.md](.github/CONTRIBUTING.md) for development setup, coding standards, and PR process.

## 📜 License

MIT
