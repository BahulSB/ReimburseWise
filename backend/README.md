# ReimburseWise Backend

Minimal Stage 1 backend for ReimburseWise, built with **Python 3.12**, **FastAPI**,
**Pydantic v2**, and **Pydantic Settings**.

Stage 1 provides only:

- A minimal FastAPI application.
- `GET /api/health` for basic application health checks.
- Environment-based configuration.
- No database, migrations, AI/RAG, policy documents, or later-stage features.

## Project structure

```text
backend/
├── __init__.py          # Backend package marker
├── main.py              # FastAPI app and health endpoint
├── config.py            # Environment-based settings via Pydantic Settings
├── schemas.py           # Pydantic response schemas
├── security.py          # Reserved for later security work
├── cost_meter.py        # Reserved for later cost metering work
├── services/
│   └── __init__.py      # Business services package
├── integrations/
│   └── __init__.py      # External integrations package
├── tests/
│   ├── __init__.py
│   └── test_health.py   # Health endpoint test
├── requirements.txt     # Runtime and test dependencies
└── README.md
```

## Requirements

- Python 3.12
- A shell from the repository root (`ReimburseWise/`)

## Setup

Create and activate a virtual environment:

```bash
python3.12 -m venv backend/.venv
source backend/.venv/bin/activate
```

If the existing `backend/.venv` is being reused and `pip` is unavailable:

```bash
python -m ensurepip --upgrade
```

Install dependencies:

```bash
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
```

## Run the application

From the repository root, with the virtual environment activated:

```bash
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Useful URLs:

- Health check: <http://127.0.0.1:8000/api/health>
- Swagger UI: <http://127.0.0.1:8000/docs>
- OpenAPI schema: <http://127.0.0.1:8000/openapi.json>

Expected health response:

```json
{
  "status": "ok",
  "service": "ReimburseWise API",
  "version": "0.1.0",
  "environment": "development"
}
```

Quick check with `curl`:

```bash
curl http://127.0.0.1:8000/api/health
```

Stop the server with `Ctrl+C`.

## Run the tests

From the repository root, with dependencies installed:

```bash
python -m pytest backend/tests -v
```

## Configuration

Settings are loaded from environment variables with the `REIMBURSEWISE_` prefix.
An optional `backend/.env` file is also supported (it is ignored by Git).

| Variable | Default | Description |
| --- | --- | --- |
| `REIMBURSEWISE_APP_NAME` | `ReimburseWise API` | Service name shown in the API and health response. |
| `REIMBURSEWISE_APP_VERSION` | `0.1.0` | Application version. |
| `REIMBURSEWISE_APP_ENV` | `development` | One of `development`, `test`, `staging`, `production`. |
| `REIMBURSEWISE_DEBUG` | `false` | Enables FastAPI debug mode. |
| `REIMBURSEWISE_API_PREFIX` | `/api` | Prefix for API routes; must start with `/`. |

Example `backend/.env`:

```dotenv
REIMBURSEWISE_APP_ENV=development
REIMBURSEWISE_DEBUG=true
```

## Stage 1 scope

This stage intentionally does **not** include:

- PostgreSQL or any database connection, schema, migration, or table.
- Authentication or authorization logic.
- AI, RAG, or LLM integrations.
- Policy documents or synthetic sample data.

`security.py` and `cost_meter.py` are placeholders for later stages.
