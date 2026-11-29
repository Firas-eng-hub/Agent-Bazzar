# ADR 0001: Microservices instead of a monolith

- **Status:** accepted
- **Date:** 2026-11-23

## Context
AgentBazaar mixes very different parts: LLM agents (Python, slow, bursty, many replicas), a money core (strict, must be isolated), and a web edge. The course requires Dapr, Kubernetes and CI/CD. Two developers, one 7 GB VM.

## Decision
Build 9 microservices, each owning its data, talking through Dapr (sync invocation + async pub/sub).

## Consequences
- `+` Each part scales and fails on its own; agents scale alone (KEDA); the wallet is isolated behind an ACL; an LLM outage can't crash payments.
- `+` Matches the course goals.
- `−` No shared DB transaction: payments need a saga with compensation and idempotency keys.
- `−` More to operate: tracing, per-service CI, Kubernetes, a tight RAM budget.
- `−` Harder local dev: mitigated with `docker-compose.dev.yml` and `dapr run`.

## Alternatives considered
- **Modular monolith:** simpler and faster to build, but doesn't meet the course goals and can't enforce the wallet boundary at runtime.
