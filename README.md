# 🔍 AI Incident Root Cause Investigator

An AI-powered system for engineering teams that **autonomously ingests logs, Git commits, and monitoring alerts**, reconstructs event timelines, and suggests probable root causes using NLP, deterministic correlation, and RAG-enhanced LLM analysis.

---

## ✨ Key Features

| Feature | Description |
|---------|-------------|
| **Agentic ReAct Loop** | Multi-step reasoning with dynamic tool use (query logs, correlate, fetch commits) |
| **Autonomous Ingestion** | Webhook receivers for GitHub & Prometheus AlertManager auto-create incidents |
| **External Connectors** | Pulls logs from Elasticsearch/Loki and commits from GitHub automatically |
| **Deterministic Correlation** | Scores hypotheses using temporal proximity, deployment timing, and frequency |
| **RAG-Enhanced Analysis** | ChromaDB vector store + retrieval-augmented generation for context-aware reasoning |
| **Auto-Fix Snippets** | Generates actionable code/CLI suggestions (e.g., `git revert abc123`) |
| **Real-Time Streaming** | WebSocket endpoint streams the agent's thought process live |
| **Security Hardening** | API key auth, rate limiting, HMAC webhook verification, secure headers |
| **Integrations Dashboard** | Frontend page to view connector status and test connectivity |

---

## 🏗 Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         Frontend (React/Vite)                    │
│   Incident List │ Timeline │ Hypotheses │ Integrations Settings  │
└──────────────────────────┬──────────────────────────────────────┘
                           │ REST API + WebSocket
┌──────────────────────────▼──────────────────────────────────────┐
│                     FastAPI Backend                               │
│                                                                   │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────────┐    │
│  │ Webhooks │ │ Ingestion│ │ Analysis │ │  Integrations    │    │
│  │ (GitHub, │ │ (Logs,   │ │ (ReAct   │ │  (Status, Test)  │    │
│  │  Alerts) │ │  Commits,│ │  Agent)  │ │                  │    │
│  │          │ │  Alerts) │ │          │ │                  │    │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └──────────────────┘    │
│       │             │            │                                │
│  ┌────▼─────────────▼────────────▼──────────────────────────┐    │
│  │                   Service Layer                           │    │
│  │  LogClusterer │ TimelineBuilder │ CorrelationEngine       │    │
│  │  EmbeddingService │ RAGService │ RCAAgent (ReAct)         │    │
│  │  LogConnector │ GitHubConnector                           │    │
│  └────────────┬──────────────┬──────────────────────────────┘    │
│               │              │                                    │
│  ┌────────────▼──┐  ┌───────▼────────┐                           │
│  │   SQLite DB   │  │  ChromaDB      │                           │
│  │  (Incidents,  │  │  (Embeddings,  │                           │
│  │   Logs, etc.) │  │   RAG Store)   │                           │
│  └───────────────┘  └────────────────┘                           │
└──────────────────────────────────────────────────────────────────┘
```

---

## 🚀 Quick Start

### Prerequisites
- **Docker** & **Docker Compose** (recommended)
- Or: Python 3.10+, Node.js 18+

### 1. Clone & Configure

```bash
git clone https://github.com/your-org/ai-incident-root-cause-investigator.git
cd ai-incident-root-cause-investigator

# Copy and edit the environment file
cp backend/.env.example backend/.env
# Edit backend/.env with your API keys
```

### 2. Run with Docker (Recommended)

```bash
docker compose up -d --build
```

The backend runs on `http://localhost:8000` and the frontend on `http://localhost:5173`.

### 3. Run Locally (Development)

**Backend:**
```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```

### 4. Test with Mock Data

```bash
python backend/mock_test.py
```

This creates a sample incident, ingests logs/commits/alerts, and provides the incident ID for analysis.

---

## 📡 API Endpoints

### Core

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET`  | `/health` | Liveness probe |
| `GET`  | `/ready` | Readiness probe (checks DB) |
| `GET`  | `/api/v1/incidents` | List all incidents |
| `POST` | `/api/v1/incidents` | Create an incident |
| `GET`  | `/api/v1/incidents/{id}` | Get incident details |

### Ingestion

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/incidents/{id}/logs` | Ingest log lines |
| `POST` | `/api/v1/incidents/{id}/commits` | Ingest Git commits |
| `POST` | `/api/v1/incidents/{id}/alerts` | Ingest monitoring alerts |

### Analysis

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/incidents/{id}/analyze` | Trigger analysis pipeline |
| `GET`  | `/api/v1/incidents/{id}/hypotheses` | Get ranked root cause hypotheses |
| `GET`  | `/api/v1/incidents/{id}/timeline` | Get event timeline |
| `GET`  | `/api/v1/tasks/{task_id}` | Poll background task status |
| `WS`   | `/api/v1/incidents/{id}/stream` | Real-time ReAct loop streaming |

### Webhooks (Secured)

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/webhooks/github` | GitHub push events → auto-ingest commits |
| `POST` | `/api/v1/webhooks/alertmanager` | AlertManager → auto-create incident + analyze |

### Integrations

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET`  | `/api/v1/integrations` | List connector statuses |
| `POST` | `/api/v1/integrations/test/{provider}` | Test connectivity (elasticsearch, loki, github) |

---

## 🔒 Security

| Layer | Description | Config |
|-------|-------------|--------|
| **API Key Auth** | `X-API-Key` header on all requests | `API_KEY` env var |
| **Rate Limiting** | Per-IP sliding window | `RATE_LIMIT_PER_MINUTE` (default: 60) |
| **Webhook HMAC** | SHA256 signature verification | `WEBHOOK_SECRET` env var |
| **CORS** | Restricted to configured origins | `CORS_ORIGINS` (comma-separated) |
| **Secure Headers** | X-Frame-Options, CSP, HSTS | Always enabled |
| **Body Size Limit** | Max 10 MB request bodies | Always enabled |

> **Dev mode:** When `API_KEY` is not set, authentication is disabled for local development.

---

## 🔌 External Integrations

### Elasticsearch / Loki (Log Pulling)
```env
ELASTICSEARCH_URL=https://your-elk-cluster:9200
ELASTICSEARCH_TOKEN=your-bearer-token
ELASTICSEARCH_INDEX=logs-*
# OR
LOKI_URL=https://your-loki-instance:3100
LOKI_TOKEN=your-bearer-token
```

### GitHub (Commit Pulling)
```env
GITHUB_TOKEN=ghp_your-personal-access-token
GITHUB_REPOS=your-org/api-server,your-org/auth-service
```

### Prometheus AlertManager (Push)
Configure a webhook receiver in your `alertmanager.yml`:
```yaml
receivers:
  - name: irca
    webhook_configs:
      - url: https://your-irca-instance/api/v1/webhooks/alertmanager
        http_config:
          authorization:
            type: Bearer
            credentials: your-webhook-secret
```

### GitHub Webhooks (Push)
1. Go to **Repo Settings → Webhooks → Add webhook**
2. **Payload URL:** `https://your-irca-instance/api/v1/webhooks/github`
3. **Content type:** `application/json`
4. **Secret:** Your `WEBHOOK_SECRET` value
5. **Events:** Select "Just the push event"

---

## 🧪 Analysis Pipeline

When analysis is triggered (manually or via webhook), the system runs:

1. **Log Clustering** — Groups related log lines using Drain3 algorithm
2. **Timeline Construction** — Merges logs, commits, and alerts chronologically
3. **Embedding Generation** — Encodes incident data using sentence-transformers
4. **Deterministic Correlation** — Scores candidates by temporal proximity and deployment timing
5. **RAG Context Retrieval** — Queries ChromaDB for similar past incidents
6. **ReAct Agent Loop** — LLM iteratively uses tools (query logs, check commits, correlate) to form hypotheses
7. **Hypothesis Storage** — Ranked root causes saved with evidence breakdown and auto-fix snippets

---

## 🛠 Tech Stack

| Component | Technology |
|-----------|-----------|
| **Backend** | FastAPI, SQLAlchemy (async), Pydantic |
| **Frontend** | React 18, Vite |
| **Database** | SQLite (via aiosqlite) |
| **Vector Store** | ChromaDB |
| **Embeddings** | sentence-transformers (all-MiniLM-L6-v2) |
| **LLM** | OpenAI-compatible API (GPT-4o, DeepSeek, etc.) |
| **HTTP Client** | httpx (async) |
| **Logging** | structlog (JSON) |
| **Container** | Docker, multi-stage build |

---

## 📂 Project Structure

```
├── backend/
│   ├── main.py                   # FastAPI app entry point
│   ├── config.py                 # Pydantic settings
│   ├── database.py               # SQLAlchemy async engine
│   ├── models/                   # SQLAlchemy ORM models
│   ├── schemas/                  # Pydantic request/response schemas
│   ├── routers/
│   │   ├── incidents.py          # CRUD endpoints
│   │   ├── ingestion.py          # Log/commit/alert ingestion
│   │   ├── analysis.py           # Analysis pipeline + WebSocket
│   │   ├── webhooks.py           # GitHub + AlertManager receivers
│   │   └── integrations.py       # Connector status dashboard
│   ├── services/
│   │   ├── rca_agent.py          # ReAct agent with tool use
│   │   ├── correlation_engine.py # Deterministic scoring
│   │   ├── log_clusterer.py      # Drain3 log grouping
│   │   ├── timeline_builder.py   # Chronological event merge
│   │   ├── rag_service.py        # RAG context retrieval
│   │   ├── embedding_service.py  # Sentence-transformers
│   │   ├── vector_store.py       # ChromaDB wrapper
│   │   ├── llm_client.py         # OpenAI-compatible client
│   │   ├── tools.py              # ReAct tool registry
│   │   └── connectors/
│   │       ├── log_connector.py  # Elasticsearch + Loki adapter
│   │       └── github_connector.py # GitHub REST API
│   ├── middleware/
│   │   └── __init__.py           # Security middleware stack
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── api.js
│   │   ├── index.css             # Design system (dark glassmorphism)
│   │   └── components/
│   │       ├── IncidentList.jsx
│   │       ├── IncidentDetail.jsx
│   │       ├── HypothesisPanel.jsx
│   │       ├── TimelineView.jsx
│   │       ├── IngestionPanel.jsx
│   │       └── IntegrationsPage.jsx
│   └── package.json
└── docker-compose.yml
```

---

## 📜 License

MIT
