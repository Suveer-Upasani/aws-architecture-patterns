# AWS Observability Architecture: Unified OpenTelemetry (ADOT) Metrics, Traces & Alerting

![AWS Observability Architecture: Unified OpenTelemetry (ADOT) Metrics, Traces & Alerting](./digram.png)

## Problem Statement

Operating microservices across ECS Fargate and AWS Lambda with fragmented, vendor-specific telemetry SDKs slows incident triage and creates instrumentation lock-in:
- **Siloed signals**: Metrics, distributed traces, and structured logs live in separate consoles without a correlated single-pane view during production outages.
- **Vendor SDK lock-in**: Embedding proprietary APM agents directly inside application code forces code changes whenever telemetry backends evolve.
- **High-cardinality and p99 blind spots**: Basic container metrics lack PromQL dimensionality and end-to-end distributed trace context (`trace_id`) across async service hops.

Standardizing on **OpenTelemetry (OTLP)** via **AWS Distro for OpenTelemetry (ADOT)** decouples application instrumentation from backends while routing metrics, traces, and logs into **Amazon Managed Prometheus**, **AWS X-Ray & App Signals**, and **Amazon CloudWatch**, unified inside **Amazon Managed Grafana**.

## End-to-End Flow

Inside **AWS Region (`ap-south-1`)**:

1. **Workloads & OTLP Collector**:
   - **ECS Fargate** (`Microservices + SDK`) and **AWS Lambda** (`ADOT Lambda Layer`) emit vendor-neutral **OTLP** telemetry.
   - **ADOT Collector** (`Batch & Fanout (gRPC / HTTP)`) batches telemetry in memory and fans out each signal to its specialized AWS backend.
2. **Three-Pillar Telemetry Backends**:
   - **Metrics** → **Amazon Managed Prometheus (`AMP`)**: Stores high-cardinality Prometheus metrics queried via **PromQL**.
   - **Traces** → **AWS X-Ray & App Signals**: Captures distributed traces, service maps, and `p99` latency breakdowns.
   - **Logs** → **Amazon CloudWatch**: Ingests structured JSON logs (correlated by `trace_id`) and evaluates **5xx Metric Alarms**.
3. **Visualization & Incident Alerting**:
   - **Amazon Managed Grafana** (`Unified Single-Pane Dashboards`) federates **PromQL** (`AMP`), **Trace API** (`X-Ray`), and **Log Insights** (`CloudWatch`) for **Ops & Dev Teams** authenticated via **SSO / SigV4**.
   - **Amazon SNS** (`prod-observability-alerts`) receives **5xx Alarm** notifications from CloudWatch and delivers **Webhook / SMS** pages to **SRE / On-Call** (`Slack / PagerDuty`).

```text
ECS Fargate (SDK) ──(OTLP)──┐
                            ▼
AWS Lambda (ADOT) ──(OTLP)──▶ ADOT Collector (gRPC / HTTP Batch & Fanout)
                                 │            │              │
                            (Metrics)     (Traces)         (Logs)
                                 ▼            ▼              ▼
                              Amazon       AWS X-Ray       Amazon
                             Managed      & App Signals  CloudWatch
                            Prometheus                       │
                                 │            │         ┌────┴───────────┐
                            (PromQL)     (Trace API) (Log Insights) (5xx Alarm)
                                 ▼            ▼         ▼                ▼
                              Amazon Managed Grafana               Amazon SNS
                                 │                           (prod-observability-alerts)
                            (SSO / SigV4)                                │
                                 ▼                                (Webhook / SMS)
                         Ops & Dev Teams ◀───────────────────────────────┘
                       (Slack / PagerDuty & Live Dashboards)
```

## Production Hardening & Observability Guardrails

- **Correlated Telemetry Context (`trace_id` Injection)**:
  - Inject OpenTelemetry `trace_id` and `span_id` into every structured CloudWatch log entry so engineers can pivot directly from a Grafana PromQL spike or CloudWatch Logs Insights query straight to the offending X-Ray trace.
- **Tail/Head Sampling & Cardinality Control**:
  - Configure ADOT Collector batch processors, memory limiters, and head/probabilistic trace sampling rules to keep X-Ray and AMP ingestion costs predictable under traffic bursts.
  - Drop unbounded high-cardinality labels (such as raw user IDs or full request paths) at the collector before remote-writing to AMP.
- **Least-Privilege IAM & SigV4 Authentication**:
  - Grant the ADOT sidecar/task role scoped write permissions (`aps:RemoteWrite`, `xray:PutTraceSegments`, `logs:PutLogEvents`) and authenticate Amazon Managed Grafana to AWS data sources via **IAM Identity Center (SSO)** and **SigV4**.

## Key Trade-Offs

| Decision | Choice Made | Alternative | Trade-Off & Rationale |
| :--- | :--- | :--- | :--- |
| **Telemetry Pipeline** | **ADOT Collector** (OTLP sidecar / Lambda layer) | Native CloudWatch EMF + proprietary APM agents | **Trade-off**: Adds minor sidecar memory/CPU overhead (~64–128 MB per task) and multi-service ingestion costs across AMP, X-Ray, and CloudWatch. **Gain**: Zero vendor lock-in via standard OTLP instrumentation and unified three-pillar correlation in Grafana. |
| **Metrics Backend** | **Amazon Managed Prometheus (AMP)** | CloudWatch Custom Metrics only | **Trade-off**: Requires managing Prometheus remote-write ingestion and PromQL workspaces. **Gain**: Native PromQL querying and substantially lower cost for high-cardinality container/microservice metrics. |
| **Visualization Layer** | **Amazon Managed Grafana** | Separate CloudWatch, X-Ray, and Prometheus UIs | **Trade-off**: Additional managed workspace cost per active editor/viewer. **Gain**: Single-pane dashboards correlating PromQL metrics, X-Ray traces, and CloudWatch Logs Insights with SSO access control. |
