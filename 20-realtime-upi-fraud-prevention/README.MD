# Real-Time Fraud Detection on UPI & Payment Webhooks

## Problem Statement
Checking incoming payment webhooks synchronously inside the checkout path adds latency and risks gateway timeouts during peak traffic. Waiting for nightly batch jobs catches fraudulent activity too late to prevent losses.

## Architecture Overview
This pattern decouples **fast synchronous webhook acknowledgment** at the edge from **asynchronous, sub-second fraud scoring** behind a streaming backbone. It pairs AWS managed services with standard external components (Payment Gateway, Apache Flink, Redis, Slack/PagerDuty, and OpenTelemetry/Prometheus/Grafana).

![Real-Time Fraud Detection on UPI & Payment Webhooks](./arch.png)

## Components

| Zone | Component | Role |
| :--- | :--- | :--- |
| External | Payment Gateway (Razorpay / NPCI) | Sends HMAC-SHA256 signed webhook JSON events |
| Ingestion | Amazon API Gateway | Public HTTPS webhook endpoint with rate limiting |
| Ingestion | AWS Lambda (Fast ACK) | Verifies HMAC signature, checks idempotency, publishes to stream, returns `200 OK` in milliseconds |
| Streaming | Amazon Kinesis Data Streams / Apache Kafka (MSK) | Buffers peak UPI and sale traffic spikes |
| Processing | Apache Flink | Evaluates 60-second sliding window aggregations (rules + optional ML risk score) |
| State | Redis (ElastiCache) | Sub-millisecond velocity counters and active blocklists |
| State | Amazon DynamoDB | Idempotency keys and device fingerprints |
| Storage | Amazon S3 (Parquet) | Immutable audit trail and offline dataset for ML retraining |
| Routing | Amazon SQS + SNS | Decouples risk actions into review queues and fan-out alerts |
| Actions & Ops | Account Freeze Queue / Slack / PagerDuty | High-risk manual review workflows and real-time Risk Ops alerts |
| Observability | OpenTelemetry + Prometheus + Grafana + CloudWatch | Tracks webhook latency, Flink consumer lag, and fraud block rate |

## Data Flow
1. The payment gateway fires a signed webhook event to API Gateway.
2. Lambda verifies the HMAC signature, deduplicates via DynamoDB idempotency keys, writes the event to Kinesis/Kafka, and immediately returns `200 OK`.
3. Apache Flink consumes the stream and computes sliding window metrics (for example, transactions per VPA in 60 seconds or failed attempts per device).
4. Flink reads and updates velocity counters and blocklists in Redis while writing scored events to S3 (Parquet) for auditing and retraining.
5. Medium- and high-risk events route through SQS/SNS to an account freeze/manual review queue and trigger Slack/PagerDuty alerts for Risk Ops.

## Key Design Trade-Offs
- **Sync ACK vs. Async Scoring:** Checkout stays responsive while fraud checks run in near real time behind the stream.
- **Kinesis vs. Kafka (MSK):** Kinesis minimizes operational overhead on AWS; Kafka/MSK is better if you need multi-cloud portability or existing Kafka tooling.
- **Redis vs. DynamoDB:** Redis handles hot, sub-millisecond counters with TTLs; DynamoDB handles durable idempotency records and device metadata.

## Files
- `arch.drawio` — Editable draw.io diagram source
- `arch.png` — Exported white-background diagram image
