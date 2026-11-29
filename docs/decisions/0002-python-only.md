# ADR 0002: Python for every backend service

- **Status:** accepted (supersedes the Java/TypeScript split in the first design)
- **Date:** 2026-11-29

## Context
The first design used three languages: Python for the agents, Java (Spring Boot) for wallet, catalog, negotiation and escrow, and TypeScript (NestJS) for the gateway. Two developers, one 7 GB VM, and the agents (Dapr Agents) only exist in Python.

## Decision
Write all 8 backend services in **Python 3.12**:

| Service | Stack |
|---------|-------|
| gateway | FastAPI (REST + WebSocket), PyJWT |
| wallet-service | FastAPI, SQLAlchemy + asyncpg, `cryptography` (Ed25519 mandate signing) |
| catalog-service | FastAPI, SQLAlchemy + asyncpg |
| negotiation-service | FastAPI + `dapr-ext-fastapi` (Dapr actors + reminders) |
| escrow-service | `dapr-ext-workflow` (saga), FastAPI for the HTTP API |
| guardrail-service | FastAPI + OPA (Rego) |
| buyer-agent, seller-agent | `dapr-agents` |

The browser UI (`web`) stays React: it runs in the browser, where Python is not an option.

## Consequences
- `+` One toolchain (uv, ruff, pytest), one base image, one CI job template, shared models in `libs/common` (Pydantic message/mandate schemas used by every service).
- `+` Lower RAM: a FastAPI pod uses ~50–80 MB vs. ~250–400 MB for a Spring Boot JVM, which matters on a 7 GB VM.
- `+` Both students work in the same language, so either can work on any service.
- `−` Less of a "Dapr works across languages" showcase.
- `−` Python is weaker on strict typing for the money core: mitigate with Pydantic models, `mypy --strict` on wallet and escrow, and `Decimal` (never float) for amounts.
