# Phishing Multimodal Detection Platform

A full-stack platform for detecting phishing websites from four complementary signals: the URL, the page text, a rendered screenshot, and page metadata. Suspicious URLs are collected in an isolated browser sandbox, scored by a PyTorch model, and routed to a human review workflow when the result is uncertain or reported.

Built as a final-year engineering project at Tek-Up.

Repository: [github.com/MedBenDakkoum/phovexia-phishing-detection](https://github.com/MedBenDakkoum/phovexia-phishing-detection)

## Overview

Phishing Multimodal is a Django + React application organized as a layered modular monolith. The REST API validates and queues each scan, a Celery worker drives the collection and inference pipeline, and a FastAPI + Playwright collector captures the page without exposing the host network or the database.

The detection model combines four branches with a fusion network:

| Branch | Input | Architecture |
| --- | --- | --- |
| URL | Raw URL string | Character-level CNN |
| Page text | Extracted HTML text | DistilBERT |
| Screenshot | Full-page render | MobileNetV2 |
| Metadata | SSL, TLD, domain and subdomain signals | Small MLP |
| Fusion | Branch outputs | Fusion MLP |

The platform returns a score, a verdict (`phishing`, `legitimate`, or `uncertain`), and the per-modality probabilities so an analyst can see which signal drove the decision. Brand rules can also override the model when a protected brand is involved.

## Key Features

- **Multimodal detection** - URL, HTML text, screenshot, and metadata are evaluated independently and fused into a single score.
- **Asynchronous scan pipeline** - Redis and Celery decouple submission from collection and inference; scans expose progress, partial results, and failure reasons.
- **Isolated collection** - Playwright runs in a dedicated container with a read-only filesystem, dropped capabilities, memory/time limits, and no route to PostgreSQL or Redis.
- **SSRF protection** - Private, loopback, link-local, and other forbidden addresses are refused, including forbidden redirect hops and DNS-rebinding attempts.
- **Human review** - Analysts can inspect the evidence, add notes, request a rescan, confirm or reject a verdict, and notify the reporting user.
- **Brand protection and blocklist** - Protected brands, official-homepage rules, lookalike detection, and a shared blocklist with CSV export.
- **Role-based access control** - JWT authentication with `end_user`, `analyst`, and `admin` roles; registration always creates an `end_user`.
- **Administration and audit** - User and role management, model version activation/rollback, detection thresholds, quotas, API keys, health checks, and an immutable audit log.
- **Automation and email** - Signed webhooks for n8n workflows plus a local Mailpit inbox for development.
- **Quality gates** - pytest on SQLite and PostgreSQL, coverage, ruff, bandit, pip-audit, OpenAPI validation, and a Docker image build in GitHub Actions.

## Architecture

```text
Browser (React SPA)
        |
        v
nginx :8080  --->  Django REST API  --->  PostgreSQL 16
                        |      |
                        |      +----------->  Redis 7
                        |                        |
                        |                        v
                        |                 Celery worker / beat
                        |                   |            |
                        |                   v            v
                        |             collector      inference
                        |          (FastAPI +       (FastAPI +
                        |           Playwright)      PyTorch CPU)
                        |                   |
                        |                   v
                        |             public Internet
                        |
                        +----------->  audit, reporting and admin APIs
```

The collector is the only component allowed to browse untrusted pages. It lives on dedicated internal and egress networks, cannot reach the database, Redis, or the inference service, and reports each refusal with a stable reason code. The inference service runs on the internal application network only.

### Components

| Component | Responsibility |
| --- | --- |
| `web` | Django REST API, JWT authentication, scan orchestration, review and admin endpoints |
| `worker` / `beat` | Celery task execution, retries, stuck-scan recovery, scheduled maintenance |
| `collector` | Headless Chromium capture, HTML/text extraction, URL and redirect validation |
| `inference` | Model bundle loading and multimodal prediction |
| `db` | PostgreSQL 16 (SQLite is supported for local development) |
| `redis` | Celery broker and throttling/cache backend |
| `nginx` | Primary application entry point for the SPA and the API in the Docker stack |
| `n8n` / `mailpit` | Optional automation workflows and local email capture |

### Scan lifecycle

1. The user submits a URL. The API checks the URL, quota, and permissions, then queues the scan.
2. The worker sends the URL to the collector. The collector validates every hop and renders the page.
3. The worker sends the HTML, screenshot, and metadata to the inference service.
4. The fusion model returns a score and a verdict. Brand and blocklist rules may override the model.
5. The scan is marked `detected`, `under_review`, or `failed`. Uncertain or reported scans enter the analyst queue.

Scan statuses: `submitted`, `analyzing`, `detected`, `under_review`, `confirmed`, `false_positive`, `blocked`, `failed`.

## Tech Stack

| Layer | Technologies |
| --- | --- |
| Backend | Python 3.14, Django 6.1.1, Django REST Framework 3.18.2, SimpleJWT 5.5.1, drf-spectacular 0.30.0, Celery 5.6.3, Gunicorn |
| Data | PostgreSQL 16, Redis 7, SQLite for local development |
| Machine learning | PyTorch 2.11.0 (CPU), torchvision 0.26.0, Transformers 5.16.1, scikit-learn 1.6.1 |
| Collector | FastAPI, Playwright 1.64.1, BeautifulSoup 4, tldextract |
| Frontend | React 18.3.1, Vite 5.4.11, React Router 6.28, Lucide icons, Playwright 1.64.1 |
| Infrastructure | Docker Compose, nginx, Mailpit, n8n, GitHub Actions |
| Quality | pytest, pytest-django, pytest-cov, ruff, bandit, pip-audit, Locust |

## Project Structure

```text
backend/
  accounts/          Authentication, users, roles, permissions
  scans/             Scan submission, pipeline tasks, inference client
  reviews/           Analyst review queue and decisions
  blocklist/         Blocklist, protected brands, brand policy
  controlpanel/      Admin settings, model versions, dashboard, health, API keys
  emails/            Email notifications
  integrations/      n8n webhooks and automation endpoints
  audit/             Immutable audit log
  config/            Django settings, URLs, Celery configuration
  deploy/            Deployment and performance Compose overrides
  perf/              Locust load tests
  ml_artifacts/      Local model bundle location (ignored by git)
collector/           FastAPI + Playwright collection service
inference/           FastAPI + PyTorch inference service
frontend/            React SPA and Playwright end-to-end tests
ml/                  Model export, rule validation, and live evaluation scripts
deploy/              Release and deployment assets
n8n/workflows/       Importable automation workflows
.github/workflows/   CI pipeline
COMMANDS.md          Recurring project commands
```

Model weights, datasets, `.env` files, virtual environments, and generated artifacts are intentionally not committed.

## Installation and Setup

### Prerequisites

- Docker Engine with Docker Compose v2
- Python 3.14 for local backend development
- Node.js and npm for local frontend development
- No local PostgreSQL or Redis installation is required for the Docker path

### Option A - Full stack with Docker Compose (recommended)

From the `backend/` directory:

```powershell
cd backend
Copy-Item .env.example .env
Copy-Item ..\collector\collector.env.example ..\collector\collector.env
```

Edit `backend\.env` before starting:

- Set a long, random `SECRET_KEY`. It is required even in development and has no default.
- Set `INFERENCE_API_KEY` to a value shared with the inference service.
- Set `COLLECTOR_API_KEY` to the same value used in `collector\collector.env`.
- Set a non-empty `REDIS_PASSWORD` for the full Docker profile.
- Set `N8N_ENCRYPTION_KEY` before using the full profile, even if you do not start n8n: Compose interpolates the optional n8n service.

Then start the complete pipeline:

```powershell
docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml --profile full up --build -d db redis migrate web worker beat nginx inference collector
```

Create the first administrator account:

```powershell
docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml --profile full exec web python manage.py createsuperuser
```

Open:

- Application: <http://127.0.0.1:8080>
- API documentation: <http://127.0.0.1:8080/api/docs/>
- OpenAPI schema: <http://127.0.0.1:8080/api/schema/>

The Django admin is available at <http://127.0.0.1:8000/admin/> when the backend is run directly outside Docker.

To add the optional automation stack and local mail inbox:

```powershell
docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml --profile full up -d n8n mailpit
```

#### Model bundle

The trained weights and golden samples are not stored in the repository. To serve the real model, place a verified bundle in `backend/ml_artifacts` (mounted read-only as `/artifacts` in the inference container), register it with:

```powershell
docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml --profile full exec web python manage.py sync_model_version
```

Then activate the registered version from the administrator interface or API. Without an active PyTorch bundle, the platform uses its deterministic mock inference path so the application and workflows remain testable.

### Option B - Local backend and frontend

Backend:

```powershell
cd backend
python -m venv phishing_env
.\phishing_env\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Set SECRET_KEY in .env before continuing.
python manage.py migrate
python manage.py runserver
```

Frontend:

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Vite serves the SPA at <http://localhost:5173> and proxies `/api` to `VITE_BACKEND_URL` (default `http://127.0.0.1:8000`). Asynchronous scans need Redis, a Celery worker, and the collector/inference services; use the Docker stack for a complete end-to-end environment.

## Environment Variables

All secrets belong in local `.env` files and must never be committed. The checked-in examples are `backend/.env.example`, `collector/collector.env.example`, and `frontend/.env.example`.

### Backend core

| Variable | Default | Purpose |
| --- | --- | --- |
| `DJANGO_ENV` | `development` | Set `production` to enable the hardened production path |
| `DEBUG` | `False` | Local development uses `True`; production forces it off |
| `SECRET_KEY` | none | Django signing key; required, long and private |
| `ALLOWED_HOSTS` | empty | Comma-separated hostnames; required in production |
| `DB_ENGINE` | `sqlite` | Use `postgres` for PostgreSQL |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | example values | PostgreSQL connection settings |
| `REDIS_URL` | `redis://localhost:6379/0` | Celery broker and shared cache |
| `REDIS_PASSWORD` | empty (the example sets a development value) | Password for the development Redis; required by the full profile |
| `CORS_ALLOWED_ORIGINS` | empty | Comma-separated browser origins allowed to call the API |
| `CSRF_TRUSTED_ORIGINS` | empty | Comma-separated trusted origins for the Django admin |
| `SCAN_DAILY_QUOTA` | `20` | Maximum authenticated scans per user per day |
| `QUICK_CHECK_HOURLY_LIMIT` | `5` | Maximum anonymous quick checks per IP per hour |

Security flags such as `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, and `CSRF_COOKIE_SECURE` default to off so plain HTTP works locally. Enable them behind HTTPS in production.

### Service integrations

| Variable | Purpose |
| --- | --- |
| `INFERENCE_URL` | Internal inference service URL |
| `INFERENCE_API_KEY` | Shared secret for the inference API |
| `INFERENCE_TIMEOUT` | Inference request timeout in seconds |
| `COLLECTOR_URL` | Internal collector service URL |
| `COLLECTOR_API_KEY` | Shared secret for the collector; must match `collector.env` |
| `COLLECTOR_TIMEOUT` | Collector request timeout in seconds |
| `EMAIL_BACKEND` | Django email backend; use the console backend or Mailpit locally |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | SMTP settings |
| `DEFAULT_FROM_EMAIL` | Sender address for notifications and password resets |
| `N8N_ENCRYPTION_KEY` | Required by Compose whenever the full profile is parsed; used by n8n |
| `N8N_WEBHOOK_BASE_URL`, `N8N_WEBHOOK_SECRET` | Outbound automation endpoints and HMAC signing key |
| `DOCKERHUB_USERNAME`, `IMAGE_TAG` | Image overrides used by deployment files |

### Frontend and collector

| Variable | Purpose |
| --- | --- |
| `VITE_BACKEND_URL` | Backend target used by the Vite development proxy |
| `VITE_API_URL` | Optional absolute API base; leave empty to use same-origin `/api` |
| `COLLECTOR_API_KEY` | Shared secret; must match the backend value |
| `COLLECTOR_ENV` | `production` or `test`; private hosts are forbidden in production |
| `COLLECTOR_ALLOW_PRIVATE_HOSTS` | Must stay empty in production |
| `COLLECTOR_TIMEOUT_S`, `COLLECTOR_MAX_CONCURRENCY` | Collector time and concurrency limits |
| `COLLECTOR_MAX_TOTAL_BYTES`, `COLLECTOR_BROWSER_RECYCLE_EVERY` | Page-size and browser-recycling limits |

## Usage

1. Register at `/register`. Every self-service account is created as an `end_user`.
2. Submit a URL from the user dashboard. The scan runs asynchronously and appears in the user's history with its score, verdict, probabilities, and screenshot.
3. An administrator can promote an `end_user` to `analyst` or `admin`. Analysts work from the review queue and can confirm, reject, rescan, or annotate scans.
4. Users can report a verdict once per scan; the report moves eligible scans into the review queue.
5. Administrators manage users, protected brands, blocklist entries, detection settings, model versions, API keys, and the audit log.

### API examples

Anonymous quick check:

```bash
curl -X POST http://127.0.0.1:8080/api/quick-check/ \
  -H "Content-Type: application/json" \
  -d '{"url":"https://example.com"}'
```

Authenticated scan:

```bash
# Obtain access and refresh tokens
curl -X POST http://127.0.0.1:8080/api/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"analyst@example.org","password":"your-password"}'

# Submit a scan with the returned access token
curl -X POST http://127.0.0.1:8080/api/scans/ \
  -H "Authorization: Bearer <access-token>" \
  -H "Content-Type: application/json" \
  -d '{"url":"https://example.com"}'
```

The interactive API reference at `/api/docs/` documents every endpoint, permission, request body, and response schema.

## Testing

Backend tests use SQLite by default and are also run against PostgreSQL in CI.

```powershell
cd backend

# Test suite with coverage
pytest --cov

# PostgreSQL run (see .github/workflows/ci.yml for the full environment)
$env:DB_ENGINE="postgres"
$env:DB_HOST="127.0.0.1"
$env:DB_PORT="5432"
$env:DB_NAME="phishing_ci"
$env:DB_USER="phishing"
$env:DB_PASSWORD="phishing-ci"
pytest -q

# Static analysis and schema validation
ruff check .
bandit -r config accounts audit scans blocklist controlpanel -x "*/migrations/*,*/test_*.py" -ll
pip-audit
python manage.py spectacular --validate --file openapi-ci.yaml
```

Frontend:

```powershell
cd frontend
npm run build
npx playwright install
npx playwright test
```

Playwright starts the Vite server and expects a running API at `E2E_API_URL` (default `http://127.0.0.1:8080`).

Isolated service tests:

```powershell
# Collector tests
docker compose -f backend/docker-compose.yml -f collector/docker-compose.collector.yml --profile full build collector-tests
docker compose -f backend/docker-compose.yml -f collector/docker-compose.collector.yml --profile full run --rm collector-tests

# Inference tests
docker compose -f backend/docker-compose.yml --profile full build inference-tests
docker compose -f backend/docker-compose.yml --profile full run --rm inference-tests
```

Tests are tagged with the requirement they verify (`BR-xx`, `US-xx`, `ISO-6.x`). The GitHub Actions workflow runs the same quality gates on every pull request and on pushes to `main`.

## Contributing

- Create a feature branch: `feature/<topic>`.
- Use conventional commits: `feat:`, `fix:`, `test:`, `chore:`, `docs:`.
- Keep views thin; put business logic in services and permissions in dedicated classes.
- Add or update tests with every change and tag them with the relevant requirement.
- Run `ruff`, `pytest`, and the relevant service tests before opening a pull request.
- Never commit `.env` files, databases, datasets, model weights, or generated reports.
- Open a pull request for review by another team member; do not push directly to `main`.
