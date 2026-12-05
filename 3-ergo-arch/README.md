# AI-Powered DevOps Incident Investigation Chatbot — Multi-Region Architecture

![AI-Powered DevOps Incident Investigation Chatbot — Multi-Region Architecture](./digram.drawio.png)

## Problem Statement

Manual incident triage across logs, recent commits, and CI builds slows mean time to resolution (MTTR) during production outages:
- **Context fragmentation**: Engineers must manually correlate spikes in CloudWatch logs/metrics with recent GitHub diffs and CodeBuild failures across multiple dashboards.
- **Unsafe autonomous remediation**: Granting an LLM direct, unbounded API access to production tooling risks unreviewed mutations or privilege escalation.
- **Regional single points of failure**: Single-region incident tooling becomes unavailable precisely when a regional outage occurs.

This architecture pairs an active-active multi-region ingress layer with **Amazon Bedrock AgentCore** and a **Controlled Tool Access Boundary** (`AgentCore Gateway`), automating root-cause investigation while enforcing human-in-the-loop approval before any remediation is applied.

## End-to-End Flow

1. **Query**: A **Developer** submits an incident prompt (e.g., *"Investigate why the payment API is returning HTTP 500 errors."*) to **Amazon Route 53**.
2. **Active-Active Routing**: **Route 53** (Latency Routing + Health Checks) directs the request to the healthiest, lowest-latency regional **API Gateway** endpoint in **Region 1 (`ap-south-1`, Mumbai)** or **Region 2 (`us-east-1`, N. Virginia)**.
3. **Ingestion**: The regional **API Gateway** invokes **AWS Lambda** (`Starts Investigation`) inside the regional VPC.
4. **Orchestration**: **AWS Lambda** starts an investigation session in **AgentCore Harness** (`Agent Orchestration`) inside **Amazon Bedrock AgentCore**.
5. **Reasoning Loop**: **AgentCore Harness** iterates with **Bedrock Ergo 1.0** (`Foundation Model`) to plan diagnostic steps and synthesize findings.
6. **Controlled Tool Execution**: **AgentCore Harness** invokes external diagnostics solely through **AgentCore Gateway** (`Controlled Tool Access Boundary`), querying **Amazon CloudWatch** (logs, metrics, and alarms), **GitHub** (commits and code diffs), **AWS CodeBuild** (diagnostic and fix tests), and writing persisted artifacts to **Amazon S3** (`Investigation Reports`).
7. **Results Synthesis**: **AgentCore Harness** compiles the root cause, supporting evidence, and proposed remediation into a structured **Chatbot Response** (flagging `Fix (Approval Required)` before any change is executed).
8. **Delivery**: The structured response is returned to the **Developer** for review and explicit approval.

```text
Developer ──(1. Query)──▶ Route 53 (Latency + Health Checks)
                             │
            ┌────────────────┴────────────────┐ (2. Active-Active)
            ▼                                 ▼
   Region 1: ap-south-1              Region 2: us-east-1
   API Gateway ──(3)──▶ Lambda       API Gateway ──(3)──▶ Lambda
                           │                                 │
                          (4)                               (4)
                           ▼                                 ▼
                  AgentCore Harness ◀──(5. Reason)──▶ Bedrock Ergo 1.0
                           │
                       (6. Tools)
                           ▼
                   AgentCore Gateway ◀──(Cross-Region shared state)──▶ AgentCore Gateway (R2)
                           │
         ┌─────────────────┼─────────────────┬─────────────────┐
         ▼                 ▼                 ▼                 ▼
    CloudWatch          GitHub           CodeBuild            S3
 (Logs/Alarms)     (Commits/Diffs)    (Fix/Diag Tests)     (Reports)
```

## Production Hardening & Security Guarantees

- **Controlled Tool Access Boundary (`AgentCore Gateway`)**:
  - The orchestrator (`AgentCore Harness`) and model (`Bedrock Ergo 1.0`) never hold raw credentials or direct network paths to external tooling.
  - All tool calls pass through **AgentCore Gateway**, enabling centralized schema validation, least-privilege IAM scoping, rate limiting, and audit logging.
- **Human-in-the-Loop Remediation Gate**:
  - Diagnostic tools (`CloudWatch`, `GitHub` diffs, `CodeBuild` test runs) execute automatically, while state-mutating fixes (e.g., reverting config or updating environment variables) require explicit developer approval (`Fix (Approval Required)`).
- **Multi-Region Active-Active Resilience**:
  - Identical VPC stacks across `ap-south-1` (Mumbai) and `us-east-1` (N. Virginia), each structured across Availability Zone A and Availability Zone B, allow **Route 53** health checks to fail over traffic automatically if a region degrades.
  - **Cross-Region shared state** is explicitly configured between the regional AgentCore environments rather than implicitly replicated, ensuring deterministic session continuity across regions.

## Key Trade-Offs

| Decision | Choice Made | Alternative | Trade-Off & Rationale |
| :--- | :--- | :--- | :--- |
| **Multi-Region Topology** | Active-active across `ap-south-1` and `us-east-1` via Route 53 | Single-region deployment or passive warm standby | **Trade-off**: Higher baseline complexity and cross-region state synchronization overhead. **Gain**: Low-latency global access and continued incident-response availability during a full regional outage. |
| **Tool Access Pattern** | Centralized `AgentCore Gateway` boundary | Direct tool SDK calls inside Lambda or agent code | **Trade-off**: Adds a policy/gateway hop per tool invocation. **Gain**: Enforces strict least-privilege boundaries, input/output guardrails, and uniform auditing across AWS and third-party tools (`GitHub`). |
| **Remediation Execution** | Human approval required for fixes | Fully autonomous auto-remediation | **Trade-off**: Keeps a human in the loop for final fix execution, adding seconds/minutes to MTTR. **Gain**: Eliminates blast radius from hallucinated or misdiagnosed production config changes. |
