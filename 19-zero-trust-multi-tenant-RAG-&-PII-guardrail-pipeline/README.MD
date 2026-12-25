# 19. Zero-Trust Multi-Tenant RAG & PII Guardrail Pipeline

A retrieval-augmented generation (RAG) pattern for serving several tenants from one vector store. The tenant identity comes only from a verified JWT, PII is masked before retrieval, and every vector query is filtered by `tenant_id`.

## Architecture

```mermaid
flowchart LR
    U[User: prompt + JWT] -->|HTTPS| A[API Gateway<br/>verify JWT, extract tenant_id]
    A -->|1. Prompt| G[Bedrock Guardrails<br/>mask PII]
    G -->|2. Masked prompt| L[Retriever Lambda<br/>inject tenant_id filter]
    A -.->|tenant_id from verified JWT| L
    L -->|3. Filtered query| O[(OpenSearch Serverless)]
    O -->|4. Scoped chunks| B[Amazon Bedrock<br/>generate answer]
    B -.->|Audit| C[CloudWatch Logs<br/>masked audit trail]
```

The diagram shows logical data flow. In an implementation, the Lambda function would typically make the calls to Guardrails, OpenSearch and Bedrock itself.

## Components

| Service | Responsibility |
|---|---|
| Amazon API Gateway | Verifies the JWT and extracts `tenant_id` |
| Amazon Bedrock Guardrails | Masks PII in the prompt before retrieval |
| Retriever AWS Lambda | Adds a mandatory `tenant_id` filter to the vector query |
| Amazon OpenSearch Serverless | Runs the metadata-filtered vector search |
| Amazon Bedrock | Generates the answer from the tenant's chunks only |
| Amazon CloudWatch Logs | Keeps the masked audit trail |

## Request flow

1. The client sends a prompt and JWT over HTTPS.
2. API Gateway verifies the token and reads `tenant_id` from its claims.
3. Guardrails masks PII in the prompt.
4. The Lambda function builds the vector query with a `tenant_id` filter.
5. OpenSearch Serverless returns matching chunks for that tenant.
6. Bedrock generates the answer from those chunks.
7. The exchange is logged to CloudWatch in masked form.

## Security rules

- **Take `tenant_id` only from the verified JWT.** Never accept it from the request body, query string or prompt text.
- **Fail closed.** Reject the request if the claim is missing or the guardrail call fails.
- **Apply the filter in server code.** The model and the client must not be able to change or remove it.
- **Tag every chunk with `tenant_id` at ingestion.** The query filter depends on it.
- **Log masked text only.** This includes Lambda debug logs and API Gateway execution logs.

Illustrative filtered query (field names are examples):

```json
{
  "size": 5,
  "query": {
    "knn": {
      "embedding": {
        "vector": [0.01, -0.04, 0.12],
        "k": 5,
        "filter": { "term": { "tenant_id": "<from verified JWT>" } }
      }
    }
  }
}
```

## Limitations

- Metadata filtering is logical isolation: all tenants share a store, so one faulty query path can expose data. For stronger separation, consider a separate index or collection per tenant.
- The design masks PII in the prompt only. Retrieved chunks and model responses can still contain PII, so redact at ingestion or apply Guardrails to the output as well.
- Ingestion is outside the scope of this diagram.

## Trade-off

The guardrail step adds an estimated 200–400 ms of latency. It can be skipped for public documents, but should stay on for internal or multi-tenant customer data.

## Suggested tests

- A tenant A token never returns tenant B chunks.
- A `tenant_id` supplied in the request body has no effect.
- Expired or tampered tokens are rejected.
- Test PII does not appear in any log.