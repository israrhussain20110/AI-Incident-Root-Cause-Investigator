# Contributing to AI Incident Root Cause Investigator

Thank you for considering contributing! This guide covers the development setup, coding standards, and PR process.

## Development Setup

### Prerequisites
- Python 3.10+
- Node.js 18+
- Docker & Docker Compose (optional)

### Local Setup

```bash
# Clone the repo
git clone https://github.com/your-org/ai-incident-root-cause-investigator.git
cd ai-incident-root-cause-investigator

# Backend
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # Edit with your API keys

# Frontend
cd ../frontend
npm install
```

### Running

```bash
make dev           # Start both servers
# OR
make docker-up     # Use Docker
```

## Coding Standards

### Python (Backend)

- **Type hints**: Required on all function signatures and class attributes
- **Async/await**: All I/O-bound operations must be async
- **Structured logging**: Use `structlog.get_logger()`, never `print()`
- **Error handling**: Catch specific exceptions, log with context, never swallow errors
- **Naming**: `snake_case` for functions/variables, `PascalCase` for classes

### JavaScript (Frontend)

- **Functional components**: React hooks only, no class components
- **Prop types**: Use destructured props with defaults
- **API calls**: All backend communication through `src/api.js`

### Architecture Rules

1. **Routers** handle HTTP concerns (validation, status codes) — no business logic
2. **Services** contain business logic — no HTTP or database imports
3. **Models** define schema — no logic beyond computed properties
4. **Middleware** is cross-cutting — auth, rate limiting, headers
5. **Connectors** isolate external API calls — retry handling, error normalization

## Testing

```bash
make test          # Run full test suite
make test-cov      # With coverage report
```

- Place tests in `tests/` at the repo root
- Use `conftest.py` fixtures for shared setup
- Name test files `test_<module>.py`
- Each test should be independent (use in-memory DB fixture)

## Pull Request Process

1. Create a branch from `main`: `git checkout -b feature/your-feature`
2. Write code following the standards above
3. Add/update tests for your changes
4. Run `make test && make lint`
5. Open a PR with:
   - Clear title describing the change
   - Description of what and why
   - Link to any related issues
6. Address review feedback

## Architecture Decision Records

Major architectural changes should be documented as ADRs in `docs/architecture/adr/`. Use the existing ADRs as templates.
