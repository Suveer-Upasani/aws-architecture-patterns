<div align="center">

# ☁️ AWS Architecture Patterns ⚡

### Real problems. Clean diagrams. Honest trade-offs.

![Patterns](https://img.shields.io/badge/Patterns-20-FF9900?style=for-the-badge)
![AWS](https://img.shields.io/badge/Built_on-AWS-232F3E?style=for-the-badge)
![draw.io](https://img.shields.io/badge/Diagrams-draw.io-F08705?style=for-the-badge&logo=diagramsdotnet&logoColor=white)

[![Website](https://img.shields.io/badge/Website-suveer.dev-2ea44f?style=for-the-badge)](https://suveer.dev)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Connect-0A66C2?style=for-the-badge)](https://www.linkedin.com/in/suveer-k-upasani/)
[![X](https://img.shields.io/badge/Follow-@SuveerUpasani-000000?style=for-the-badge&logo=x&logoColor=white)](https://x.com/SuveerUpasani)

</div>

---

👋 **Welcome!** This repository documents production-grade AWS cloud architectures with editable `.drawio` source files and high-resolution reference diagrams. Each pattern details system data flows, failure modes, operational hardening, and scaling or cost trade-offs.

## 🧭 Pick Your Adventure

| I want to explore... | Start here |
| :--- | :--- |
| 📨 **Event-driven systems** | [Image processing](./01-event-driven-image-processing/) · [Fan-out + DLQ](./04-event-driven-fanout-dlq/) · [Saga orders](./12-step-functions-saga-order-fulfillment/) · [Order processing](./18/) · [UPI fraud detection](./20-realtime-upi-fraud-detection/) |
| 🤖 **AI and ML** | [Document processing](./17-serverless-intelligent-document-processing-and-summarization-pla/) · [Zero-trust RAG](./19-zero-trust-multi-tenant-RAG-%26-PII-guardrail-pipeline/) · [Spot training](./10-sagemaker-managed-spot-training/) |
| 🔐 **Security and networking** | [Three-tier VPC](./02-three-tier-aws-vpc/) · [CloudFront OAC](./05-cloudfront-s3-oac/) · [Private RDS tunnel](./14-private-rds-local-tunnel/) |
| 🚀 **CI/CD and scaling** | [Blue/Green](./06-aws-cicd-blue-green/) · [Keyless CI/CD](./16-keyless-ci-cd/) · [ECS scaling](./07-ecs-scaling/) |
| 💰 **Cost savings** | [VPC endpoint auditor](./09-vpc-endpoint-finops-auditor/) · [ECS with Spot](./07-ecs-scaling/) · [SageMaker Spot](./10-sagemaker-managed-spot-training/) |

## 🗂️ Architecture Index

| Pattern | Core AWS Services | Key Architectural Focus |
| :--- | :--- | :--- |
| [01-event-driven-image-processing](./01-event-driven-image-processing/) | S3, SQS (Main + DLQ), Lambda, DynamoDB, CloudWatch, SNS | Burst absorption, decoupling, idempotent processing, poison-pill isolation |
| [02-three-tier-aws-vpc](./02-three-tier-aws-vpc/) | Route 53, CloudFront, AWS WAF, VPC, ALB, EC2, Amazon RDS | Network segmentation, chained Security Groups, Multi-AZ synchronous failover |
| [03-ergo-arch](./03-ergo-arch/) | Route 53, API Gateway, Lambda, Amazon Bedrock AgentCore, CloudWatch, CodeBuild, S3 | Active-active multi-region routing, controlled tool access boundary, human-approved remediation |
| [04-event-driven-fanout-dlq](./04-event-driven-fanout-dlq/) | API Gateway, SNS, SQS (Main + DLQ), Lambda, DynamoDB, Amazon SES | Sync `202` ingestion, SNS-to-SQS fan-out, poison-pill DLQ isolation, idempotent writes |
| [05-cloudfront-s3-oac](./05-cloudfront-s3-oac/) | Route 53, AWS WAF, CloudFront (OAC), S3, API Gateway, Lambda | Anycast edge caching, WAF L7 filtering, SigV4 OAC private S3 origin, `/api/*` routing |
| [06-aws-cicd-blue-green](./06-aws-cicd-blue-green/) | CodePipeline, CodeBuild, Snyk, ECR, CodeDeploy, ECS Fargate, ALB, CloudWatch | Shift-left CVE gate, immutable SHA tags, Blue/Green cutover, 5xx auto-rollback |
| [07-ecs-scaling](./07-ecs-scaling/) | ALB, ECS Fargate (On-Demand + Spot), CloudWatch, AAS, EventBridge Scheduler, Compute Optimizer | Capacity provider (`Base 2 / 1:4`), 63% FinOps savings, 20s target tracking, off-hours scaling |
| [08-python-sdk-aws](./08-python-sdk-aws/) | Amazon S3, IAM Task Role, ECS Fargate / EC2 Docker, Flask, `boto3` | Stateless `upload_fileobj` (`AES256`), `list_objects_v2` pagination, least-privilege IAM, SigV4 presigned GET redirects |
| [09-vpc-endpoint-finops-auditor](./09-vpc-endpoint-finops-auditor/) | VPC Gateway Endpoints (S3, DynamoDB), Interface Endpoints (PrivateLink), NAT Gateway, EC2 `boto3` | Eliminating NAT egress costs, paginated `boto3` FinOps auditor, read-only IAM policy |
| [10-sagemaker-managed-spot-training](./10-sagemaker-managed-spot-training/) | Amazon SageMaker (Managed Spot), Amazon S3 (Fast File Mode + Checkpoints), CloudWatch | ~70% GPU training savings, S3 checkpoint auto-resumption, `max_wait >= 2x max_run` |
| [11-iot-cold-chain-queue-telemetry](./11-iot-cold-chain-queue-telemetry/) | AWS IoT Core, IoT Rules Engine, SQS (Main + DLQ), Lambda (`boto3`), DynamoDB, Amazon SNS | TLS 1.3 MQTT ingestion, SQS burst buffering, batch persistence, `<2°C or >8°C` excursion alerts |
| [12-step-functions-saga-order-fulfillment](./12-step-functions-saga-order-fulfillment/) | API Gateway, AWS Step Functions (Standard), Lambda, DynamoDB, Amazon EventBridge | Distributed order saga, atomic stock reservation, `Catch` compensating rollback, idempotency |
| [13-observability-arch](./13-observability-arch/) | ECS Fargate, AWS Lambda, ADOT Collector, Amazon Managed Prometheus, AWS X-Ray, CloudWatch, Amazon Managed Grafana, SNS | OTLP three-pillar fanout (metrics, traces, logs), PromQL + Trace API + Log Insights dashboards, 5xx incident alerting |
| [14-private-rds-local-tunnel](./14-private-rds-local-tunnel/) | Amazon VPC, Internet Gateway, EC2 Bastion (`t3.micro`), Amazon RDS, Security Groups | Zero public DB exposure, SSH/SSM local port forwarding (`localhost:5433 → 5432`), chained Security Groups |
| [15-aws-amplify](./15-aws-amplify/) | AWS Amplify Gen 2, Cognito, AppSync, DynamoDB, Lambda, Amazon Bedrock | TypeScript-first full-stack IaC, owner-scoped DynamoDB CRUD, Lambda custom query, end-to-end type safety |
| [16-keyless-ci-cd](./16-keyless-ci-cd/) | IAM OIDC Provider, STS (`AssumeRoleWithWebIdentity`), GitHub Actions, S3, KMS, Lambda, CloudTrail, CloudWatch | Keyless CI/CD federation, branch-scoped OIDC trust policy, SSE-KMS artifact encryption, CloudTrail auditability |
| [17-serverless-intelligent-document-processing-and-summarization-pla](./17-serverless-intelligent-document-processing-and-summarization-pla/) | End User, AWS WAF, Amazon CloudFront, Amazon API Gateway, Amazon S3, AWS Step Functions, AWS Lambda, Amazon Bedrock | Serverless Intelligent Document Processing and Summarization Platform — End-to-end serverless architecture for document ingestion, optical character parsing, generative AI summari... |
| [18-event-driven-order-processing](./18/) | API Gateway, Lambda, DynamoDB, SNS, SQS (Main + DLQ), Amazon SES, CloudWatch | `POST /orders` ingestion, order state tracking, SNS-to-SQS fan-out, DLQ alarms and ops alerts |
| [19-zero-trust-multi-tenant-RAG-&-PII-guardrail-pipeline](./19-zero-trust-multi-tenant-RAG-%26-PII-guardrail-pipeline/) | API Gateway, Amazon Bedrock Guardrails, AWS Lambda, Amazon OpenSearch Serverless, Amazon Bedrock, CloudWatch Logs | JWT-derived `tenant_id` filtering, prompt PII masking, metadata-filtered vector search, masked audit trail |
| [20-realtime-upi-fraud-detection](./20-realtime-upi-fraud-detection/) | API Gateway, Lambda, Kinesis / Kafka, Apache Flink, Redis (ElastiCache), DynamoDB, S3, SQS, SNS, OpenTelemetry, Prometheus, Grafana | Fast async webhook ACK, 60s sliding window fraud scoring, sub-ms velocity checks, risk routing & Slack/PagerDuty ops alerts |

## 🛠️ How to Use

- 👀 **View Diagrams**: Each pattern directory contains a rendered `.png` diagram embedded directly at the top of its `README.md` for quick review on GitHub.
- ✏️ **Edit Source Files**: Open any `.drawio` file in [diagrams.net](https://app.diagrams.net/) or the draw.io desktop client to inspect layers, modify components, or adapt the topology to your own workloads.

---

<div align="center">

### 🤝 Let's Connect

Maintained by [Suveer Upasani](https://suveer.dev)

[GitHub](https://github.com/Suveer-Upasani/aws-architecture-patterns) · [LinkedIn](https://www.linkedin.com/in/suveer-k-upasani/) · [X](https://x.com/SuveerUpasani)

⭐ **Found a pattern useful? Star the repo!** ⭐

</div>
