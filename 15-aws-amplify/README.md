# AWS Amplify Gen 2: AI Powered Full Stack App Architecture

![AWS Amplify Gen 2: AI Powered Full Stack App Architecture](./digram.png)

## Problem Statement

Small engineering teams building full-stack SaaS or AI-powered MVPs often lose days manually wiring boilerplate cloud infrastructure:
- **Fragmented IaC glue**: Manually connecting Amazon Cognito user pools, AWS AppSync GraphQL resolvers, DynamoDB tables, and Lambda IAM roles in raw CloudFormation or Terraform slows initial product shipping.
- **Type drift between backend and frontend**: Keeping GraphQL schemas, database models, and React client types synchronized manually introduces runtime serialization bugs.
- **Complex local environment isolation**: Testing auth + API + Lambda changes across multiple developers without per-developer cloud sandboxes leads to shared-environment collisions.

**AWS Amplify Gen 2** replaces manual infrastructure wiring with a **TypeScript-first backend** (`amplify/auth/resource.ts`, `amplify/data/resource.ts`, `amplify/backend.ts`), generating Cognito, AppSync, DynamoDB, and Lambda automatically with end-to-end TypeScript schema inference (`generateClient<Schema>()`) and per-developer cloud sandboxes (`npx ampx sandbox`).

## End-to-End Flow

### Client & Git Workflow

- **User / Browser (`React / Next.js UI`)** renders the frontend hosted on **AWS Amplify Hosting** (`CI/CD + Global CDN`).
- **Git Repository (`GitHub Push` of `amplify/*.ts`)** triggers **3. Auto Deploy** in **AWS Amplify Hosting**, running `npx ampx pipeline-deploy` alongside the frontend build.

### AWS Cloud (Amplify Gen 2 Managed Backend)

1. **Sign In (`1. Sign In`)**: The user signs in via email authentication managed by **Amazon Cognito** (`amplify/auth/resource.ts`), receiving a JWT token.
2. **Authenticated GraphQL Request (`2. GraphQL Query`)**: The React client calls **AWS AppSync** (`amplify/data/resource.ts`) using `generateClient<Schema>()`; AppSync verifies the Cognito JWT (**JWT Verify**).
3. **Owner-Scoped CRUD (`CRUD (Note)`)**: `Note` model mutations and queries (`allow.owner()`) read and write directly to **Amazon DynamoDB** (`Note Model Table`).
4. **Custom Serverless Logic (`summarize()`)**: The `summarize` AppSync query routes authenticated calls to **AWS Lambda** (`amplify/data/summarize/handler.ts`), which optionally invokes **Amazon Bedrock** (`InvokeModel API`) for AI summarization.

```text
User / Browser (React UI) ──(1. Sign In)────────▶ Amazon Cognito (amplify/auth/resource.ts)
         │                                                │
  (2. GraphQL Query)                                 (JWT Verify)
         │                                                ▼
         └────────────────────────────────────────▶ AWS AppSync (amplify/data/resource.ts)
                                                          │
GitHub Push (amplify/*.ts) ──(3. Auto Deploy)──▶   ┌──────┴──────────────┐
         │                                  CRUD (Note)           summarize()
         ▼                                         ▼                     ▼
AWS Amplify Hosting                         Amazon DynamoDB         AWS Lambda ──(Optional)──▶ Amazon Bedrock
(CI/CD + Global CDN)                        (Owner Auth)       (summarize/handler.ts)         (InvokeModel)
```

## Reference Implementation

The complete, pushable TypeScript codebase lives in [`./codebase/`](./codebase/):
- [`amplify/auth/resource.ts`](./codebase/amplify/auth/resource.ts) — Email authentication via `defineAuth`.
- [`amplify/data/resource.ts`](./codebase/amplify/data/resource.ts) — DynamoDB `Note` model (`allow.owner()`) and custom `summarize` query wired to Lambda.
- [`amplify/data/summarize/handler.ts`](./codebase/amplify/data/summarize/handler.ts) — Type-safe Lambda resolver (`Schema['summarize']['functionHandler']`).
- [`amplify/backend.ts`](./codebase/amplify/backend.ts) — Backend definition + least-privilege `bedrock:InvokeModel` IAM policy attachment.
- [`src/App.tsx`](./codebase/src/App.tsx) & [`src/main.tsx`](./codebase/src/main.tsx) — React UI using `<Authenticator>` and `generateClient<Schema>()`.
- [`amplify.yml`](./codebase/amplify.yml) — Amplify Hosting CI/CD build spec (`ampx pipeline-deploy`).

## Production Hardening & Security Guarantees

- **Owner-Based Authorization (`allow.owner()`)**: AppSync enforces per-record `owner` claims automatically from the Cognito JWT so users can only read or mutate their own `Note` items in DynamoDB.
- **Authenticated Custom Resolver (`allow.authenticated()`)**: The `summarize` Lambda resolver rejects unauthenticated requests at AppSync before Lambda is ever invoked.
- **Least-Privilege Bedrock Policy**: `amplify/backend.ts` scopes `bedrock:InvokeModel` strictly to the target foundation model ARN rather than granting wildcard `bedrock:*` permissions.

## Key Trade-Offs

| Decision | Choice Made | Alternative | Trade-Off & Rationale |
| :--- | :--- | :--- | :--- |
| **IaC Abstraction** | **AWS Amplify Gen 2** (`defineAuth`, `defineData`, `defineFunction`) | Raw CloudFormation / Terraform + separate OpenAPI/GraphQL codegen | **Trade-off**: Less granular control over low-level resource naming out of the box (though CDK escape hatches remain available in `backend.ts`). **Gain**: Rapid MVP velocity, zero manual Cognito/AppSync glue, and automatic end-to-end TypeScript types. |
| **API Layer** | **AWS AppSync** GraphQL API (`userPool` auth) | API Gateway REST + custom Cognito authorizer | **Trade-off**: GraphQL schema learning curve if teams strictly prefer REST. **Gain**: Built-in DynamoDB CRUD resolvers, fine-grained `@auth` rules, and generated React client hooks/types. |
| **AI Invocation** | Custom Lambda handler (`summarize/handler.ts`) calling Bedrock | Calling external third-party LLM keys directly from frontend | **Trade-off**: Adds a Lambda hop (~ms) for custom queries. **Gain**: Keeps model prompts, rate controls, and IAM credentials securely server-side inside AWS. |
