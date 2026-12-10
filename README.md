# AWS Architecture Patterns

This repository documents production-grade AWS cloud architectures with editable `.drawio` source files and high-resolution reference diagrams. Each pattern details system data flows, failure modes, operational hardening, and scaling or cost trade-offs.

## Architecture Index

| Pattern | Core AWS Services | Key Architectural Focus |
| :--- | :--- | :--- |
| [01-event-driven-image-processing](./01-event-driven-image-processing/) | S3, SQS (Main + DLQ), Lambda, DynamoDB, CloudWatch, SNS | Burst absorption, decoupling, idempotent processing, poison-pill isolation |
| [02-three-tier-aws-vpc](./02-three-tier-aws-vpc/) | Route 53, CloudFront, AWS WAF, VPC, ALB, EC2, Amazon RDS | Network segmentation, chained Security Groups, Multi-AZ synchronous failover |
| [03-ergo-arch](./03-ergo-arch/) | Route 53, API Gateway, Lambda, Amazon Bedrock AgentCore, CloudWatch, CodeBuild, S3 | Active-active multi-region routing, controlled tool access boundary, human-approved remediation |
| [04-event-driven-fanout-dlq](./04-event-driven-fanout-dlq/) | API Gateway, SNS, SQS (Main + DLQ), Lambda, DynamoDB, Amazon SES | Sync `202` ingestion, SNS-to-SQS fan-out, poison-pill DLQ isolation, idempotent writes |
| [05-cloudfront-s3-oac](./05-cloudfront-s3-oac/) | Route 53, AWS WAF, CloudFront (OAC), S3, API Gateway, Lambda | Anycast edge caching, WAF L7 filtering, SigV4 OAC private S3 origin, `/api/*` routing |
| [06-aws-cicd-blue-green](./06-aws-cicd-blue-green/) | CodePipeline, CodeBuild, Snyk, ECR, CodeDeploy, ECS Fargate, ALB, CloudWatch | Shift-left CVE gate, immutable SHA tags, Blue/Green cutover, 5xx auto-rollback |
| [07-ecs-scaling](./07-ecs-scaling/) | ALB, ECS Fargate (On-Demand + Spot), CloudWatch, AAS, EventBridge Scheduler, Compute Optimizer | Capacity provider (`Base 2 / 1:4`), 63% FinOps savings, 20s target tracking, off-hours scaling |

## How to Use

- **View Diagrams**: Each pattern directory contains a rendered `.png` diagram embedded directly at the top of its `README.md` for quick review on GitHub.
- **Edit Source Files**: Open any `.drawio` file in [diagrams.net](https://app.diagrams.net/) or the draw.io desktop client to inspect layers, modify components, or adapt the topology to your own workloads.

---

Maintained by [Suveer Upasani](https://suveer.dev) ([GitHub](https://github.com/Suveer-Upasani/aws-architecture-patterns)).

