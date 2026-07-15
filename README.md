# Data Quality Agent

A local-first data quality platform that connects to MySQL databases, profiles tables, runs data quality rules, uses Ollama for LLM-powered reasoning, and recursively triggers deeper quality checks.

## Architecture

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  Frontend   │────▶│   Backend   │────▶│   MySQL     │
│  (Next.js)  │     │  (FastAPI)  │     │  (metadata) │
└─────────────┘     └──────┬──────┘     └─────────────┘
                           │
                    ┌──────┴──────┐
                    │             │
              ┌─────▼─────┐ ┌─────▼─────┐
              │   Redis   │ │  Ollama   │
              │  (Celery) │ │   (LLM)   │
              └───────────┘ └───────────┘
```

## Prerequisites

- Docker & Docker Compose
- 8GB+ RAM recommended (Ollama model loading)
- Ports available: 3000, 3306, 6379, 8000, 11434

## Quick Start

### 1. Clone and start services

```bash
cd dq-agent
docker compose up --build -d
```

### 2. Pull the Ollama model

```bash
docker compose exec ollama ollama pull qwen2.5-coder
```

Supported models: `qwen2.5-coder` (default), `llama3.1`, `mistral`, `deepseek-coder`

### 3. Access the application

| Service  | URL                        |
|----------|----------------------------|
| Frontend | http://localhost:3000      |
| Backend  | http://localhost:8000      |
| API Docs | http://localhost:8000/docs |

**Default login:** `admin` / `admin123`

## Development Setup

### Backend (local)

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Start MySQL and Redis via Docker
docker compose up mysql redis ollama -d

export DATABASE_URL=mysql+pymysql://root:root@localhost:3306/dq_agent
export REDIS_URL=redis://localhost:6379/0
export OLLAMA_URL=http://localhost:11434
export SECRET_KEY=dev-secret-key

uvicorn main:app --reload --port 8000
```

### Celery worker (local)

```bash
cd backend
celery -A tasks.scan_tasks worker --loglevel=info
```

### Frontend (local)

```bash
cd frontend
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

## Usage Workflow

1. **Connections** — Add a MySQL connection and test connectivity
2. **Schema Explorer** — Discover tables/columns and profile data
3. **Rules** — Create rules manually or generate baseline rules from metadata
4. **Agent Run** — Select tables, choose scan mode (Basic/Standard/Advanced/Recursive), and execute
5. **Results** — Review pass/fail status, failure counts, and sample records
6. **Report** — View quality score, LLM summary, dimension radar chart, root causes
7. **Recommendations** — Approve/reject/execute LLM-suggested follow-up rules

### AI Workflow Agent (new — does not replace manual steps)

Open **AI Agent** in the sidebar and describe the full workflow in one prompt, e.g.:

> Run all critical quality checks on the Employees table using the Local instance connection. If the quality score is below 70, perform another recursive scan. Show me the final report.

The agent will:
1. Parse your intent (LLM + heuristics; works without Ollama)
2. Connect & test the database
3. Discover tables
4. Generate/load rules
5. Run scan(s) with threshold-based recursive logic
6. Alert on high failure rates
7. Auto-open the Results page when done

**API:** `POST /api/workflow/start`, `GET /api/workflow/sessions/{id}`, `POST /api/workflow/sessions/{id}/continue`

## Scan Modes

| Mode       | Description                                              |
|------------|----------------------------------------------------------|
| Basic      | Runs existing enabled rules only                         |
| Standard   | Existing rules + auto-generated baseline rules           |
| Advanced   | Standard + full column profiling                         |
| Recursive  | Standard + LLM follow-up checks up to max depth (1-5)    |

## Security

- JWT authentication on all API routes
- Role-based access: `admin`, `analyst`, `viewer`
- Fernet encryption for stored database passwords
- SQL validator blocks write operations (INSERT, UPDATE, DELETE, etc.)
- Query timeout (60s) and row limits enforced
- LLM runs locally via Ollama — no data leaves your environment
- Audit logging for rule changes, runs, and recommendations

## Environment Variables

| Variable            | Default                                      | Description                |
|---------------------|----------------------------------------------|----------------------------|
| DATABASE_URL        | mysql+pymysql://root:root@mysql:3306/dq_agent | Metadata database URL     |
| REDIS_URL           | redis://redis:6379/0                         | Celery broker              |
| OLLAMA_URL          | http://ollama:11434                          | Ollama API endpoint        |
| SECRET_KEY          | change-me-in-production                      | JWT signing key            |
| FERNET_KEY          | (derived from SECRET_KEY)                    | Password encryption key    |
| DEFAULT_LLM_MODEL   | qwen2.5-coder                                | Default Ollama model       |

## API Overview

All endpoints require `Authorization: Bearer <token>` except `/api/auth/login` and `/health`.

- `POST /api/connections` — Create connection
- `POST /api/connections/{id}/discover` — Scan metadata
- `POST /api/rules/generate-baseline` — Auto-generate rules
- `POST /api/agent/run` — Start quality agent run
- `GET /api/agent/runs/{id}/results` — Get rule results
- `GET /api/runs/{id}/recommendations` — Get LLM recommendations

Full API documentation at http://localhost:8000/docs when running.

## Project Structure

```
dq-agent/
├── docker-compose.yml
├── backend/
│   ├── main.py              # FastAPI entrypoint
│   ├── agent/               # Core agent engine
│   ├── api/                 # REST API routers
│   ├── models/              # SQLAlchemy ORM models
│   ├── schemas/             # Pydantic schemas
│   └── tasks/               # Celery background tasks
└── frontend/
    └── src/
        ├── pages/           # Next.js pages
        ├── components/      # React components
        └── lib/api.ts       # API client
```

## Troubleshooting

**Ollama model not found:** Run `docker compose exec ollama ollama pull qwen2.5-coder`

**MySQL connection refused:** Wait for health check — `docker compose ps` should show mysql as healthy

**Celery tasks not running:** Check worker logs — `docker compose logs worker -f`

**Frontend can't reach API:** Ensure `NEXT_PUBLIC_API_URL=http://localhost:8000` is set

## License

MIT
