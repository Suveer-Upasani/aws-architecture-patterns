# Event-Driven Fan-Out & Resilience Pipeline (SNS + SQS + DLQ)

![Event-Driven Fan-Out & Resilience Pipeline (SNS + SQS + DLQ)](./digram.png)

## Problem Statement

Handling order ingestion (`POST /orders`) synchronously across downstream fulfillment and customer notification services creates brittle failure coupling:
- **Cascading latency and timeouts**: Waiting for both database persistence and email delivery inside a single request path ties API latency to the slowest downstream dependency.
- **No independent scaling or fault isolation**: A burst in traffic or a transient failure in email delivery (`Amazon SES`) can stall or fail core order persistence (`Amazon DynamoDB`).
- **Poison-pill retry loops**: Malformed payloads or deterministic worker bugs can consume concurrency indefinitely without a redrive boundary.

Introducing an **SNS-to-SQS fan-out** decouples synchronous `202 Accepted` ingestion from asynchronous execution, isolates consumer failures, and routes unrecoverable messages to a **Dead-Letter Queue (DLQ)**.

## End-to-End Flow

Inside **AWS Region (`ap-south-1`)**:

1. **Sync Request**: A **Client App** submits `POST /orders` to **Amazon API Gateway** (`Sync Ingestion / 202 Ack`).
2. **Publish**: **API Gateway** publishes the order event to **Amazon SNS** (`Order Events Fan-Out`) and immediately returns `202 Accepted` to the client.
3. **Fan-Out**: **Amazon SNS** fans out a copy of the message in parallel to two isolated **Amazon SQS** queues:
   - **Fulfillment Queue** (`Amazon SQS`) for order persistence.
   - **Notification Queue** (`Amazon SQS`) for customer confirmation receipts.
4. **Poll**: Independent **AWS Lambda** consumers poll their respective queues via Event Source Mapping:
   - **Order Worker** (`AWS Lambda`) polls the **Fulfillment Queue**.
   - **Receipt Worker** (`AWS Lambda`) polls the **Notification Queue**.
5. **Downstream Actions & Redrive**:
   - **Order Persistence**: **Order Worker** writes order records and idempotency keys to **Amazon DynamoDB** (`Orders + Idempotency`).
   - **Order Confirmation**: **Receipt Worker** triggers customer confirmation emails through **Amazon SES** (`Order Confirmation`).
   - **Poison-Pill Isolation (`Redrive (3 Fails)`)**: If a message in the **Fulfillment Queue** fails processing 3 times (`maxReceiveCount = 3`), SQS redrives it to the **SQS Dead-Letter Queue** so healthy messages continue flowing.

```text
Client App ──(1. Sync Request)──▶ API Gateway (202 Ack)
                                       │
                                  (2. Publish)
                                       ▼
                                   Amazon SNS
                        ┌──────────────┴──────────────┐ (3. Fan-Out)
                        ▼                             ▼
             SQS (Fulfillment Queue)       SQS (Notification Queue)
                │               │                     │
      (Redrive: 3 Fails)    (4. Poll)             (4. Poll)
                ▼               ▼                     ▼
             SQS DLQ      Lambda (Order)        Lambda (Receipt)
                                │                     │
                           (5. Write)                 ▼
                                ▼                 Amazon SES
                            DynamoDB         (Order Confirmation)
```

## Production Hardening

- **Idempotent Consumers (`DynamoDB`)**:
  - Standard **SQS** queues provide *at-least-once* delivery, so workers can occasionally receive duplicate messages.
  - The **Order Worker** enforces conditional writes in **Amazon DynamoDB** (e.g., `attribute_not_exists(orderId)` or an idempotency token) to guarantee duplicate deliveries never create duplicate orders or corrupt state.
- **Poison-Pill Isolation & Replay (`SQS DLQ`)**:
  - Setting `maxReceiveCount = 3` prevents failing payloads from blocking queue throughput or causing infinite Lambda retry spend.
  - Pair the **SQS Dead-Letter Queue** with a CloudWatch alarm on `ApproximateNumberOfMessagesVisible > 0` and selective SQS DLQ redrive back to the main queue once a bug is patched.
- **Partial Batch Failure Reporting & Visibility Tuning**:
  - Enable `ReportBatchItemFailures` on Lambda Event Source Mappings so only failed records in a batch are retried or redriven.
  - Set each queue's `VisibilityTimeout` to at least **6x the Lambda function timeout** to avoid premature message re-delivery while a worker is still executing.

## Key Trade-Offs

| Decision | Choice Made | Alternative | Trade-Off & Rationale |
| :--- | :--- | :--- | :--- |
| **Response Semantics** | Async `202 Accepted` at API Gateway via SNS + SQS | Synchronous `200 OK` after DynamoDB write and SES send | **Trade-off**: Clients do not receive final fulfillment/email confirmation in the initial HTTP response and must query order status or wait for receipt. **Gain**: Predictable low ingestion latency, burst absorption, and decoupled downstream retries. |
| **SNS + SQS Fan-Out** | Dedicated SQS queue per consumer domain | Direct SNS-to-Lambda subscriptions or single shared queue | **Trade-off**: Additional queue/IAM/DLQ resources to manage per subscriber. **Gain**: Independent consumer scaling, per-service backpressure buffering, and isolated retry/DLQ policies between Fulfillment and Notification workers. |
| **Delivery Guarantee** | Standard SQS + DynamoDB idempotency | SQS FIFO queue | **Trade-off**: Requires explicit consumer idempotency logic for at-least-once, best-effort ordering. **Gain**: Virtually unlimited throughput without FIFO partition-key bottlenecks or per-message-group serialization delays. |
