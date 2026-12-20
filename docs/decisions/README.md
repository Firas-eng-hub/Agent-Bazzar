# Architecture Decision Records (ADRs)

One file per important decision: `NNNN-short-title.md`, with Status, Context, Decision, Consequences, Alternatives.
Never edit an accepted ADR's decision; write a new one that supersedes it.

| # | Decision | Status |
|---|----------|--------|
| 0001 | [Microservices instead of a monolith](0001-microservices.md) | accepted |
| 0002 | [Python for every backend service](0002-python-only.md) | accepted |
| 0003 | [Keep 3 fixed shops (real sellers rejected)](0003-fixed-shops.md) | accepted |
| 0004 | [Run CI on GitHub-hosted runners, not a self-hosted runner on the VM](0004-ci-github-hosted-runners.md) | accepted |
| 0005 | [Observability as built: Jaeger without a Collector, Prometheus + Grafana in the app chart](0005-observability-in-app-chart.md) | accepted |
| 0006 | [KEDA scales the seller agents on the rate of negotiation turns, not on stream lag](0006-keda-sellers-on-turn-rate.md) | accepted |
| 0007 | [Run two buyer-agent replicas, so a crash does not lose the live negotiations](0007-two-buyer-agent-replicas.md) | accepted |
| 0008 | [Meter LLM tokens as Prometheus counters in the agents, cost as a recording rule](0008-llm-usage-as-prometheus-metrics.md) | accepted |
| 0009 | [Add a Strategic negotiation mode with one market actor per purchase](0009-strategic-negotiation.md) | accepted, built and deployed |
