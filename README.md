# PurpleShield

**Integrated Red & Blue Team validation platform.** PurpleShield links security assessment findings, detection telemetry and controlled re-tests, so you can measure whether a security control actually catches the behaviour it is meant to catch, then fix the gap and prove the fix.

> Status: **Phase 1 — foundation.** Backend: sign-in, roles, audit log, assets with scope approval and the job queue. The dashboard screens follow in the next step. See the [development plan](docs/PLAN.md).

> Scope: this is a portfolio project that runs only against an isolated local lab. It performs no exploitation, password guessing, persistence or malware execution against real networks.

## Architecture at a glance

| Component | Tech | Role |
|---|---|---|
| `web` | React, TypeScript, Vite, Tailwind, nginx | Dashboard; the only container exposed to the host (`127.0.0.1:8080`) |
| `api` | Python, FastAPI | REST API (`/api/v1`), auth, RBAC, event ingestion |
| `worker` | Python (same image as `api`) | Job queue and detection loop |
| `db` | PostgreSQL 17 | Relational data, JSONB event details, job queue |
| `lab-*` | nginx, Python | Isolated, internet-less lab targets and agents |

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · decisions: [docs/adr/](docs/adr/) · requirements: [docs/srs/](docs/srs/)

## Quick start

Requirements: Docker Desktop (Compose v2), and for local development Node.js 22+ and [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env          # then set a local password
docker compose up --build -d  # migrations run automatically before the API starts

# First administrator (prompts for a password, at least 12 characters)
docker compose exec api purpleshield create-admin admin admin@example.com
```

- Dashboard: http://127.0.0.1:8080
- API health: http://127.0.0.1:8080/api/v1/health/live and `/health/ready`
- API docs (development only): http://127.0.0.1:8080/api/docs

## Local development

```bash
# Backend
cd backend
uv sync
uv run pytest                 # database tests need PS_TEST_DATABASE_URL (see below)
uv run ruff check && uv run ruff format --check
uv run mypy
uv run lint-imports

# Frontend (dev server proxies /api to the running compose stack on :8080)
cd frontend
npm install
npm run dev
npm run lint && npm run typecheck && npm test -- --run
```

Every backend check, against a throwaway PostgreSQL, exactly as CI runs them:

```bash
docker compose -f compose.test.yaml run --rm backend-checks
docker compose -f compose.test.yaml down
```

## Repository layout

```
backend/    FastAPI app, worker, detection/validation engines, migrations, tests
frontend/   React dashboard
lab/        isolated lab targets, agents, scenarios and synthetic fixtures
rules/      versioned detection rules (YAML)
tests/e2e/  end-to-end and performance tests
docs/       architecture, plan, ADRs, requirements, test evidence
```

## Türkçe özet

PurpleShield; Red Team bulgularını, Blue Team tespitlerini ve Purple Team doğrulamasını tek platformda birleştiren bir portföy projesidir. Proje dokümanları Türkçedir: [geliştirme planı](docs/PLAN.md), [teknik mimari](docs/ARCHITECTURE.md), [mimari kararlar](docs/adr/) ve [SRS](docs/srs/).

## License

[MIT](LICENSE)
