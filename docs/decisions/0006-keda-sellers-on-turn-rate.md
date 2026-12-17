# ADR 0006: KEDA scales the seller agents on the rate of negotiation turns (Prometheus), not on stream lag

- **Status:** accepted (2026-12-17, after the step 13.3 load test: medina 1 → 2 → 1 pods, other shops unchanged)
- **Date:** 2026-12-17
- **Changes:** ARCHITECTURE §9.6 ("KEDA scales seller-agents on Redis Stream lag"), §9.4 (an Ansible `keda` role)

## Context
The plan was to scale the seller agents on Redis Stream lag. The code does not fit that plan:
- the **sellers read no stream**: the negotiation actor calls them directly (service invocation) for each turn;
- the only stream with real work, `intent.created`, is read by buyer-agent, whose handler **starts a workflow and
  acknowledges at once**. Its lag stays at 0 under load (`XINFO GROUPS intent.created` → lag 0, pending 0), so a
  stream-lag trigger would never fire;
- Dapr's sidecars expose no "work in progress" gauge for workflows, only counters.
The sidecar of each seller does count the turns it receives:
`dapr_runtime_service_invocation_req_recv_total{app_id="seller-…", src_app_id="negotiation-service"}`, and
Prometheus already scrapes it (ADR 0005). The sellers keep no state between turns, so extra replicas are safe.

## Decision
- KEDA is installed by **Argo CD** from the upstream chart (`deploy/gitops/apps/keda.yaml`, pinned 2.21.2).
- Each seller deployment gets a **ScaledObject**: 1 → 3 replicas, **Prometheus trigger** on
  `sum(rate(dapr_runtime_service_invocation_req_recv_total{app_id="<seller>"}[1m]))`: more buyers → more turns per
  second → more replicas of that shop's agent. Never scaled to 0 (a call to a seller must always find a pod).
- The seller Deployments no longer set `replicas` (KEDA's HPA owns it; Argo CD would otherwise reset it).

## Alternatives considered
- **Redis Stream lag (the plan):** never fires, see above.
- **CPU-based HPA:** needs metrics-server (disabled in this k3s), and a seller's time is spent waiting for the LLM, not
  on CPU.
- **Scaling buyer-agent:** its work is long workflows spread by Dapr placement; there is no clean demand signal.
- **KEDA HTTP add-on (scale to 0):** one more proxy in the call path, and Dapr invocation does not go through it.

## Consequences
- `+` Scaling is driven by business demand (turns), visible on the Grafana dashboard.
- `+` Reuses Prometheus; KEDA itself adds 3 small pods.
- `−` The real bottleneck is the LLM's rate limit (Groq free tier): more seller pods do not make Groq faster. The
  scaling shows the mechanism; throughput is capped by the LLM quota.
- `−` A Prometheus outage freezes scaling at the current replica count (KEDA keeps the last value).
