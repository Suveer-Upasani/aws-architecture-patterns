# Event-Driven Order Processing Architecture

![Architecture Diagram](digram.png)

Serverless order pipeline that accepts orders over HTTP, records their state in DynamoDB, and fans each order event out through SNS to independent SQS-backed fulfillment and email notification consumers, with dead-letter queues for messages that keep failing.

**AWS Region:** `ap-south-1`

## Architecture Overview

A client sends `POST /orders` to an API Gateway HTTP API. The Order Ingest Lambda writes the order as `PENDING` and publishes an event to the `order-events-fanout` SNS topic. SNS delivers a copy to two queues, so fulfillment and notification scale, fail and retry independently of each other.

## AWS Services Used

| Service | Category | Responsibility |
|---|---|---|
| Amazon API Gateway (HTTP API) | API | Exposes `POST /orders` and invokes the ingest function |
| AWS Lambda | Compute | Runs order ingest, fulfillment and notification |
| Amazon DynamoDB | Database | Holds order state in `orders-state` |
| Amazon SNS | Messaging | Fans out order events and carries operations alerts |
| Amazon SQS | Messaging | Buffers each consumer's work and holds failed messages in DLQs |
| Amazon SES | Messaging | Sends customer email |
| Amazon CloudWatch | Monitoring | Alarms on DLQ depth and errors |
| AWS IAM | Security | Scopes each Lambda role to the actions it needs |

## Component Responsibilities

| Component | Service | Responsibility |
|---|---|---|
| Client / Web App | External | Submits orders |
| Order Ingest Lambda | Lambda | Writes the `PENDING` record and publishes the order event |
| `order-events-fanout` | SNS | Delivers each event to both queues |
| `fulfillment-queue` | SQS | Buffers fulfillment work |
| Fulfillment Lambda | Lambda | Polls the queue and sets the order to `PROCESSING` |
| `fulfillment-dlq` | SQS | Isolates fulfillment messages after 3 failed attempts |
| `notification-queue` | SQS | Buffers notification work |
| Notification Lambda | Lambda | Polls the queue and sends email through SES |
| `notification-dlq` | SQS | Isolates notification messages after 3 failed attempts |
| `orders-state` | DynamoDB | Stores order status |
| CloudWatch Alarms | CloudWatch | Watches DLQ depth and errors |
| `order-ops-alerts` | SNS | Delivers alarm notifications to operators |

## Request and Data Flow

1. **Order submission**: the client calls `POST /orders`, and API Gateway invokes the ingest function.
2. **Persist and publish**: the function writes the order as `PENDING`, then publishes to SNS.
3. **Fan-out**: SNS copies the event to `fulfillment-queue` and `notification-queue`.
4. **Fulfillment**: the Fulfillment Lambda consumes its queue and updates the order to `PROCESSING`.
5. **Notification**: the Notification Lambda consumes its queue and sends the customer email.
6. **Failure handling**: a message that fails 3 times moves to that queue's DLQ.
7. **Alerting**: CloudWatch alarms publish to `order-ops-alerts`.

### Connections

| # | Source | Target | Label |
|---|---|---|---|
| 1 | Client / Web App | API Gateway | `POST /orders` |
| 2 | API Gateway | Order Ingest Lambda | Invoke |
| 3 | Order Ingest Lambda | DynamoDB | `PutItem` (`PENDING`) |
| 4 | Order Ingest Lambda | `order-events-fanout` | Publish |
| 5 | `order-events-fanout` | `fulfillment-queue` | Fan-out |
| 6 | `order-events-fanout` | `notification-queue` | Fan-out |
| 7 | `fulfillment-queue` | Fulfillment Lambda | Poll |
| 8 | Fulfillment Lambda | DynamoDB | `UpdateItem` (`PROCESSING`) |
| 9 | `notification-queue` | Notification Lambda | Poll |
| 10 | Notification Lambda | Amazon SES | `SendEmail` |
| 11 | `fulfillment-queue` | `fulfillment-dlq` | After 3 fails |
| 12 | `notification-queue` | `notification-dlq` | After 3 fails |
| 13 | DLQs | CloudWatch Alarms | Monitor |
| 14 | CloudWatch Alarms | `order-ops-alerts` | Alert |

## Availability and Failure Modes

- API Gateway, Lambda, SNS, SQS and DynamoDB are regional managed services that run across multiple Availability Zones.
- Queues absorb traffic bursts and hold work while a consumer is failing.
- **Duplicate delivery**: standard SQS queues deliver at least once. Use conditional writes in fulfillment and a deduplication record before sending email.
- **Partial failure at ingest**: if `PutItem` succeeds but Publish fails, the order stays `PENDING`. A transactional outbox using DynamoDB Streams closes this gap.
- **Batch retries**: enable partial batch responses so one bad message does not cause the whole batch to be retried.

## Security Considerations

- IAM roles per function: ingest (`PutItem`, Publish), fulfillment (SQS consume, `UpdateItem`), notification (SQS consume, `SendEmail`).
- Recommended: add an API authorizer, throttling and request validation in the ingest function.
- Recommended: encrypt queues, topics and the table, and restrict each queue policy to the fan-out topic.

## Design Assumptions

- Customer email does not depend on fulfillment finishing, because the two paths run in parallel.
- The SES sender identity is verified and the account has production access for unverified recipients.
- Order states after `PROCESSING` are outside this design.

## Trade-offs and Limitations

- **SNS to SQS fan-out instead of direct Lambda calls**: consumers are decoupled and retry separately, at the cost of eventual consistency and more resources to operate.
- **Choreography instead of Step Functions**: simple to extend with new subscribers, but there is no single view of an order's progress and no built-in compensation.

## Deployment Considerations

- Set each queue's visibility timeout to at least 6 times its consumer's function timeout.
- Give DLQs a longer retention period than their source queues.

## Diagram Files

- [Editable Diagram](digram.drawio)
- [Rendered Diagram](digram.png)