# AWS IoT Architecture: Pharmaceutical Cold-Chain Telemetry with SQS Buffering & Excursion Alerts

![AWS IoT Architecture: Pharmaceutical Cold-Chain Telemetry with SQS Buffering & Excursion Alerts](./digram.png)

## Problem Statement

Connecting refrigerated pharmaceutical fleets directly from an IoT broker to downstream databases creates operational and compliance risks during network disruptions:
- **Fleet reconnect bursts**: When cellular-connected reefers regain connectivity after dead zones, thousands of buffered telemetry messages hit the cloud simultaneously, risking **DynamoDB** write throttling (`ProvisionedThroughputExceededException`) and **Lambda** concurrency spikes if invoked directly from IoT Rules.
- **Poison-pill telemetry**: Corrupted or malformed sensor payloads (`Invalid JSON`) can trigger infinite retry loops unless isolated cleanly.
- **Delayed excursion detection**: Cold-chain compliance requires maintaining temperatures strictly within **2°C – 8°C** and dispatching immediate alerts whenever a unit drifts out of range.

Decoupling **AWS IoT Core** from **Lambda** and **DynamoDB** through an **Amazon SQS** buffer absorbs fleet reconnect spikes, isolates malformed payloads in a **Dead-Letter Queue (DLQ)**, and drives real-time **Amazon SNS** excursion alerts.

## End-to-End Flow

### Cold-Chain Edge Fleet

- **Cold-Chain Reefers** (`Target: 2°C – 8°C`) stream **JSON Telemetry** (`device_id & facility`, `temperature_c`, `humidity_pct & door`) over mutual-auth **TLS 1.3 MQTT**.

### AWS Region (`ap-south-1`)

1. **MQTT Ingestion (`1. MQTT`)**: **AWS IoT Core** receives sensor messages on topic `coldchain/telemetry/+`.
2. **SQL Routing (`2. Route`)**: The **IoT Rules Engine** (`SQL Forward to SQS`) filters and forwards matching telemetry payloads from the MQTT topic.
3. **Queue Buffering (`3. Enqueue`)**: Payloads are enqueued into the **Amazon SQS Queue** (`Spike Buffer & Batch`), smoothing sudden fleet reconnect spikes.
4. **Batch Polling (`4. Batch Poll`)**: The **Lambda / boto3 Worker** polls SQS in batches of up to **10 messages** via Event Source Mapping; invalid JSON or repeatedly failing messages exceeding `maxReceiveCount = 3` are redriven to the **SQS Dead-Letter Queue**.
5. **Persistence & Excursion Alerting**:
   - **5A. PutItem**: Validated readings are written to **Amazon DynamoDB** (`ColdChainTelemetry`) for auditability and historical compliance queries.
   - **5B. Excursion**: Whenever `temperature_c` falls outside **2°C – 8°C** (`Temp <2°C or >8°C`), the worker publishes an immediate excursion alert to **Amazon SNS Alerts**.

```text
Cold-Chain Reefers (TLS 1.3 MQTT)
       │
   (1. MQTT)
       ▼
AWS IoT Core (coldchain/telemetry/+)
       │
   (2. Route)
       ▼
IoT Rules Engine ──(3. Enqueue)──▶ Amazon SQS Queue ──(4. Batch Poll, up to 10)──▶ Lambda / boto3 Worker
                                          │                                           │           │
                             (Invalid JSON, maxReceiveCount=3)                 (5A. PutItem) (5B. Excursion)
                                          ▼                                           ▼           ▼
                                 SQS Dead-Letter Queue                         Amazon DynamoDB   Amazon SNS Alerts
                                                                            (ColdChainTelemetry) (<2°C or >8°C)
```

## Production Hardening & Compliance Guardrails

- **Poison-Pill Isolation (`maxReceiveCount = 3` + `ReportBatchItemFailures`)**:
  - Enable `ReportBatchItemFailures` on the Lambda SQS Event Source Mapping so one malformed JSON record in a 10-message batch does not fail or re-drive healthy telemetry records.
  - Monitor DLQ depth (`ApproximateNumberOfMessagesVisible > 0`) via CloudWatch alarms so schema regressions or malfunctioning edge firmware are triaged quickly.
- **DynamoDB Idempotency & Schema Design**:
  - Use a composite key such as `device_id` (partition key) + `timestamp` / `message_id` (sort key) so *at-least-once* SQS redeliveries overwrite idempotently rather than creating duplicate excursion records.
- **Least-Privilege IoT & IAM Policies**:
  - Scope device X.509 certificates via IoT Policies strictly to `coldchain/telemetry/${iot:Connection.Thing.ThingName}` so a compromised sensor cannot spoof another reefer's `device_id`.

## Reference Implementation

The runnable Python `boto3` publisher, SQS batch worker, IAM policy, and `pytest` suite live in [`./Codebase/`](./Codebase/):
- [`telemetry/models.py`](./Codebase/telemetry/models.py) — `SensorReading` validation and `2.0°C – 8.0°C` excursion checks.
- [`telemetry/publisher.py`](./Codebase/telemetry/publisher.py) — `IoTTelemetryPublisher` (`iot-data` QoS 1 publisher with adaptive retries).
- [`telemetry/worker.py`](./Codebase/telemetry/worker.py) — `ColdChainQueueWorker` polling SQS batches, writing `Decimal` telemetry items to DynamoDB, and alerting via SNS.
- [`telemetry/cli.py`](./Codebase/telemetry/cli.py) — CLI entrypoint supporting `--mode publish` and `--mode consume`.
- [`iam/iot-worker-policy.json`](./Codebase/iam/iot-worker-policy.json) — Least-privilege IAM policy template.
- [`tests/test_worker.py`](./Codebase/tests/test_worker.py) — Offline `pytest` + `moto` unit tests.

## Key Trade-Offs

| Decision | Choice Made | Alternative | Trade-Off & Rationale |
| :--- | :--- | :--- | :--- |
| **Ingestion Buffering** | `IoT Rules Engine → SQS → Lambda` | Direct `IoT Rules Engine → Lambda` | **Trade-off**: Adds a small queueing hop (~tens of ms) before persistence and alerting. **Gain**: Absorbs massive fleet reconnect bursts without DynamoDB throttling, allows batching up to 10 records per Lambda invocation, and isolates poison pills in a DLQ. |
| **Alert Evaluation** | Evaluate `<2°C or >8°C` inside Lambda worker | Separate IoT SQL Rule straight to SNS | **Trade-off**: Alerts flow through the SQS queue path (~tens of ms hop). **Gain**: Centralizes schema validation, deduplication, and DynamoDB persistence alongside excursion alerting in one testable `boto3` worker. |
| **Queue Type** | SQS Standard Queue + composite DynamoDB key | SQS FIFO Queue | **Trade-off**: Best-effort ordering across concurrent batches; requires timestamps in payloads for out-of-order handling. **Gain**: Scales seamlessly across thousands of concurrently reporting reefers without per-MessageGroupId throughput bottlenecks. |
