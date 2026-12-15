# AWS Serverless Architecture: Distributed Order Saga with Step Functions & Compensating Rollbacks

![AWS Serverless Architecture: Distributed Order Saga with Step Functions & Compensating Rollbacks](./digram.png)

## Problem Statement

Coordinating multi-step order fulfillment across inventory, payments, and shipping in distributed microservices cannot rely on monolithic ACID database transactions:
- **Partial failure inconsistency**: If inventory is decremented in DynamoDB and the downstream payment gateway fails, leaving stock locked causes phantom out-of-stock states unless rolled back deterministically.
- **Duplicate checkout retries**: Network timeouts or mobile client retries on `POST /orders` can trigger double inventory holds or duplicate payment charges without an idempotency boundary.
- **Opaque choreography debugging**: Pure event choreography (`EventBridge` only) scatters saga state across services, making it difficult to trace where a multi-step order failed or retry a single step cleanly.

Using an **AWS Step Functions Standard Workflow** as the central **Saga Orchestrator** ensures every forward step has an explicit `Catch` compensating rollback (`ReleaseStock`), atomic DynamoDB conditional writes, and full visual execution history.

## End-to-End Flow

Inside **AWS Region (`ap-south-1`)**:

1. **Ingress & Saga Start (`HTTPS` → `StartExecution`)**:
   - The **Checkout Client** (`Web / Mobile App`) submits `POST /orders` with an **Idempotency Key** to **Amazon API Gateway** (`REST Endpoint + Auth`).
   - API Gateway triggers `StartExecution` on the **AWS Step Functions** (`Standard Saga Workflow`).
2. **Step 1 — `ReserveInventory` (`Atomic Stock Lock`)**:
   - The Lambda worker performs a **Conditional Write** against **Amazon DynamoDB** (`Orders & Inventory State`) to lock inventory only when `available_stock >= requested_qty` and the idempotency key has not already been processed.
3. **Step 2 — `ChargePayment` (`Gateway Capture`) & Compensating Rollback**:
   - Step Functions invokes `ChargePayment` to capture funds via the payment gateway.
   - **Catch Error**: If `ChargePayment` raises a payment decline or terminal error, Step Functions routes immediately to **Compensate: ReleaseStock** (`Rollback on Failure`) to restore the reserved stock and emit a failure outcome.
4. **Step 3 — `ConfirmShipment` (`Dispatch Label`) & Event Fanout**:
   - Once payment succeeds, Step Functions invokes `ConfirmShipment` to generate the dispatch label and calls `PutEvents` on **Amazon EventBridge** (`OrderConfirmed / Failed`) for downstream notification, analytics, or warehouse consumers.

```text
Web / Mobile App (POST /orders + Idempotency Key)
       │
    (HTTPS)
       ▼
Amazon API Gateway ──(StartExecution)──▶ AWS Step Functions (Standard Saga)
                                              │
          ┌───────────────────────────────────┼───────────────────────────────────┐
       (Step 1)                            (Step 2)                            (Step 3)
          ▼                                   ▼                                   ▼
 1. ReserveInventory                 2. ChargePayment                    3. ConfirmShipment
 (Atomic Stock Lock)                 (Gateway Capture)                    (Dispatch Label)
          │                                   │                                   │
 (Conditional Write)                    (Catch Error)                        (PutEvents)
          ▼                                   ▼                                   ▼
   Amazon DynamoDB                Compensate: ReleaseStock               Amazon EventBridge
 (Orders & Inventory)              (Rollback on Failure)             (OrderConfirmed / Failed)
```

## Production Hardening & Reliability Guarantees

- **Idempotency at Every Layer**:
  - Pass a client-generated `idempotency_key` as the Step Functions execution name (preventing duplicate concurrent executions within the retention window) and enforce DynamoDB `ConditionExpression="attribute_not_exists(order_id)"` on `ReserveInventory` and `ReleaseStock` so retries never double-decrement or double-credit inventory.
- **Scoped Retries vs. Terminal Compensations**:
  - Configure exponential backoff `Retry` policies in ASL (Amazon States Language) only for transient errors (`Lambda.ServiceException`, `ProvisionedThroughputExceededException`, gateway `5xx`), while routing business errors (`PaymentDeclined`, `InsufficientStock`) straight to `Catch` → `ReleaseStock`.
- **Standard Workflow Exactly-Once Orchestration**:
  - Use **Standard Workflows** (rather than Express Workflows) for financial/order sagas to guarantee exact-once step execution history, long-running wait support, and full CloudWatch/Step Functions execution audit logs.

## Key Trade-Offs

| Decision | Choice Made | Alternative | Trade-Off & Rationale |
| :--- | :--- | :--- | :--- |
| **Saga Coordination** | Orchestration via **AWS Step Functions Standard Workflow** | Choreography via **EventBridge** events alone | **Trade-off**: Charges per state transition and adds slight workflow orchestration latency between steps. **Gain**: Visual auditability, centralized retry/backoff policies, and deterministic compensating rollbacks (`ReleaseStock`) on payment failure. |
| **Workflow Type** | Step Functions **Standard** | Step Functions **Express** | **Trade-off**: Higher per-transition cost at massive scale compared to Express. **Gain**: Exactly-once state execution semantics and 90-day built-in execution history required for financial order consistency. |
| **Inventory Locking** | DynamoDB **Conditional Write** + compensating `ReleaseStock` | Two-phase commit (`2PC`) distributed lock | **Trade-off**: Inventory is briefly in a reserved state until `ChargePayment` settles or compensates (eventual consistency). **Gain**: High throughput and availability without cross-service distributed transaction locks. |
