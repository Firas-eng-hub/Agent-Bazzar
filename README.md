# AgentBazaar

AI buyer agents negotiate with the seller agents of 3 fixed shops; deals settle through an escrow saga.
Design: `../docs/ARCHITECTURE.md` · foundations and rules: `docs/`.

## Status
**M1 (skeleton) done:** gateway, wallet-service and catalog-service run locally with Dapr sidecars.

| Service | Port | Dapr HTTP | Endpoints |
|---------|------|-----------|-----------|
| gateway | 8000 | 3500 | `POST /auth/login`, `GET /wallet` (JWT), `GET /shops`, `/listings`, `/listings/{id}`, `/agents` |
| wallet-service | 8001 | 3501 | `POST /auth/verify` (internal), `GET /wallets/{userId}` |
| catalog-service | 8002 | 3502 | `GET /shops`, `/listings?category=&maxPrice=&q=`, `/listings/{id}`, `/agents?category=` |

Every service also has `GET /health` and OpenAPI docs at `/docs`.

## Local dev
Prerequisites: Docker, the Dapr CLI with `dapr init` done (it provides Redis on :6379, placement, scheduler, Zipkin on :9411), and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --all-packages --all-groups                 # one venv for the whole workspace
docker compose -f docker-compose.dev.yml up -d      # Postgres (:5433), Mailpit (:8025)
dapr run -f .                                       # all services + sidecars (see dapr.yaml)

curl -s -X POST localhost:8000/auth/login -H 'content-type: application/json' \
  -d '{"email":"buyer@agentbazaar.local","password":"demo1234"}'
curl -s localhost:8000/wallet -H "Authorization: Bearer <accessToken>"
```
Stop with Ctrl-C (or `dapr stop -f .`). Traces: http://localhost:9411.
Demo users: `buyer@agentbazaar.local` (5000 TND) and `buyer2@agentbazaar.local` (2000 TND); the dev password is in `dapr.yaml`.

## Checks (from a service folder, e.g. `services/wallet-service/`)
```bash
uv run ruff check . && uv run ruff format --check .
uv run pytest
uv run mypy app          # wallet-service (strict)
```
Image: `docker build -f services/<name>/Dockerfile -t agentbazaar/<name> .` (from this folder).

## Layout
- `libs/common/`: shared Pydantic schemas (money, catalog, wallet, negotiation message, mandate) and the Dapr invoke helper
- `services/<name>/app/`: `main.py` (wiring) · `api/` · `domain/` (pure logic) · `adapters/` (DB, Dapr) · `config.py`
- `dapr/`: sidecar config and components (pubsub, statestore)
- `deploy/compose/`: dev Postgres init (one DB and role per service)

Money is `Decimal` with 3 decimals (1 TND = 1000 millimes) and travels as a JSON string (`"1350.000"`).
