# ADR 0005: Observability as built: Jaeger without a Collector, Prometheus + Grafana in the app chart

- **Status:** accepted
- **Date:** 2026-12-17
- **Changes:** ARCHITECTURE §9.1 (an `observability` namespace), §9.4 (an Ansible `observability` role), §9.5
  ("Dapr → OTel Collector → Jaeger", Loki + Alloy)

## Context
ARCHITECTURE planned a separate `observability` namespace installed by an Ansible role, with an OpenTelemetry
Collector in front of Jaeger and Loki for logs. M5 steps 11-12 built observability on a VM with ~2.4 GB free RAM
(before the VM was resized to 11 GB) and a disk close to 80 %, deployed by Argo CD from git since M4.

## Decision
- **Traces:** each Dapr sidecar exports OTLP gRPC **directly to Jaeger v2** (all-in-one, in-memory store). No Collector.
- **Metrics:** one **Prometheus** (no operator, no Alertmanager, no node-exporter) scrapes the Dapr sidecars' metrics
  port and keeps only the metric families the dashboard uses. Dapr's HTTP metrics run with
  `increasedCardinality: false` (no URL path label holding ids).
- **Dashboards:** **Grafana**, anonymous read-only, data sources and dashboards provisioned from files in git.
- All three are templates of the **app's Helm chart**, in the `agentbazaar` namespace, deployed by Argo CD.
- **Logs:** no Loki for now (`kubectl logs` is enough for one VM); revisit if M6 needs log search in Grafana.

## Alternatives considered
- **OTel Collector between Dapr and Jaeger:** useful for sampling, batching, several back-ends. With one back-end
  and sampling done by Dapr it is one more pod to run and configure for nothing.
- **kube-prometheus-stack:** operator, Alertmanager, node-exporter, kube-state-metrics, many dashboards: ~1 GB RAM
  and CRDs, mostly unused here.
- **Separate namespace + Ansible role:** a second way to deploy things next to Argo CD; the chart keeps one source
  of truth and one sync for the whole app.

## Consequences
- `+` Three small pods (~0.5 GB with Grafana); everything versioned in git and restored by a sync.
- `+` A dashboard fix is a commit (the UI cannot edit it).
- `−` Traces live in memory (lost when Jaeger restarts), Prometheus keeps 24 h on an emptyDir: fine for a demo,
  not for production.
- `−` Platform tools share the app's namespace and release: deleting the app deletes its dashboards too.
