# Event-Driven Serverless Image Processing

![Event-Driven Serverless Image Processing](./diagram.png)

## Problem Statement

Direct S3-to-Lambda event triggers break down under sudden upload bursts:
- **Lambda concurrency throttling**: Rapid bursts of concurrent uploads can exhaust account or reserved concurrency, causing `429 TooManyRequestsException` errors.
- **Dropped or delayed jobs**: Once asynchronous Lambda retry windows expire, failed invocations are discarded unless explicitly routed elsewhere.
- **Tight coupling**: Directly coupling ingestion to compute leaves no durable buffer to absorb traffic spikes or downstream latency.

Introducing an SQS buffer between S3 and Lambda decouples ingestion rate from processing rate, absorbs traffic spikes durably, and isolates poison-pill payloads.

## End-to-End Flow

1. **Upload**: A user uploads a raw image to the **S3 Original Bucket**.
2. **Event Notification**: S3 emits an `s3:ObjectCreated` event notification directly to the **SQS Queue** (Image Processing Queue).
3. **Buffered Polling**: **Lambda Event Source Mapping** polls the SQS queue in controlled batches and invokes the **Image Processor** Lambda function, scaling concurrency smoothly up to configured limits without dropping queued work.
4. **Output Persistence**: On success, Lambda writes the transformed asset to the **S3 Processed Bucket** and deletes the message from the queue.
5. **Failure Redrive**: If processing fails repeatedly and exceeds `maxReceiveCount`, SQS automatically moves the message to the **SQS DLQ** (Dead-Letter Queue) for inspection and replay.

```text
User ──▶ S3 Original Bucket ──(s3:ObjectCreated)──▶ SQS Queue ──(Event Source Mapping)──▶ Lambda
                                                        │                                    │
                                               (maxReceiveCount)                             ▼
                                                        ▼                         S3 Processed Bucket
                                                     SQS DLQ
```

## Production Hardening

- **Idempotency and State Tracking (`DynamoDB`)**:
  - SQS Standard queues guarantee *at-least-once* delivery, meaning Lambda may receive duplicate events for the same object.
  - Record an idempotency key (e.g., `bucket + key + eTag` or `versionId`) in DynamoDB using a conditional write (`attribute_not_exists(pk)`) to prevent redundant image transforms and track job status (`PENDING`, `COMPLETED`, `FAILED`) without running expensive `S3 ListObjectsV2` scans.
- **DLQ Monitoring and Alerting (`CloudWatch` + `SNS`)**:
  - Configure a **CloudWatch Alarm** on the DLQ metric `ApproximateNumberOfMessagesVisible > 0` (evaluated over 1-minute periods).
  - Wire the alarm action to an **SNS Topic** so operators receive immediate alerts when poison-pill messages or upstream regressions land in the DLQ.
- **Batch and Timeout Tuning**:
  - Set the SQS `VisibilityTimeout` to at least **6x the Lambda timeout** so in-flight messages do not become visible to another worker before retries complete.
  - Enable `ReportBatchItemFailures` on the Event Source Mapping so a single bad message in a batch does not re-drive healthy records.

## Key Trade-Offs

| Decision | Choice Made | Alternative | Trade-Off & Rationale |
| :--- | :--- | :--- | :--- |
| **Execution Model** | Async queue buffering (`S3 → SQS → Lambda`) | Synchronous response (`API Gateway → Lambda`) | **Trade-off**: Clients do not receive the processed image in the upload HTTP response and must query state (DynamoDB) or listen for completion. **Gain**: Full burst absorption, zero client timeouts on large files, and durable retry semantics. |
| **Bucket Topology** | Two-bucket isolation (`Original` vs. `Processed`) | Single bucket with prefix filters (`/raw` vs. `/out`) | **Trade-off**: Slight increase in S3 bucket configuration overhead. **Gain**: Eliminates any risk of misconfigured prefix rules causing infinite recursive Lambda trigger loops, enables strict least-privilege IAM (read-only on source, write-only on destination), and supports independent S3 Lifecycle retention policies. |

