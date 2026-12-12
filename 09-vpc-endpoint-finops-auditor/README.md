# VPC Gateway and Interface Endpoints FinOps Auditor

Private subnet workloads in AWS routinely communicate with Amazon S3, DynamoDB, Amazon ECR, CloudWatch Logs, and AWS STS. When a VPC lacks VPC Endpoints, all of that traffic routes through a NAT Gateway and incurs roughly $0.045 per GB in data processing charges on top of hourly gateway fees.

This pattern demonstrates how to eliminate unnecessary NAT Gateway egress charges using VPC Gateway and Interface Endpoints, paired with a modular Python boto3 FinOps auditor that detects exposed VPCs across a region.

## Architecture Overview

See [`architecture.drawio`](./architecture.drawio) for the full system diagram.

1. **Private Workload Routing**
   Workloads running inside private subnets (ECS Fargate tasks, Lambda functions, or EC2 instances) initiate outbound API requests without public IP addresses.
2. **Zero Cost Gateway Endpoints (S3 and DynamoDB)**
   Prefix list routes injected into the private subnet route tables direct S3 and DynamoDB traffic straight over the AWS backbone at $0 per hour and $0 per GB.
3. **PrivateLink Interface Endpoints (ECR, CloudWatch Logs, STS)**
   Private DNS resolves service hostnames to private Elastic Network Interface IPs inside the VPC, cutting per gigabyte data processing costs by roughly 78 percent compared to NAT Gateway egress.
4. **Scoped NAT Gateway Usage**
   The NAT Gateway handles only genuine outbound public internet requests such as external package registries and third party webhooks.
5. **Automated boto3 FinOps Audit**
   The Python auditor uses paginated EC2 API calls with botocore adaptive retries to inspect every VPC, count active NAT Gateways, and flag missing S3 or DynamoDB Gateway Endpoints.

## Architectural Trade Offs

* **Gateway Endpoints:** Completely free ($0 hourly and $0 data processing) with no operational downside. Enable both S3 and DynamoDB Gateway Endpoints across every production and staging VPC.
* **Interface Endpoints:** Add fixed hourly charges per Availability Zone (roughly $7.20 per month per AZ per service). Deploy Interface Endpoints selectively for high throughput services such as ECR and CloudWatch Logs where data volume savings outweigh hourly ENI costs.

## Repository Layout

```text
09-vpc-endpoint-finops-auditor/
├── architecture.drawio
├── README.md
└── codebase/
    ├── auditor/
    │   ├── __init__.py
    │   ├── models.py
    │   ├── scanner.py
    │   └── cli.py
    ├── iam/
    │   └── auditor-readonly-policy.json
    ├── tests/
    │   └── test_scanner.py
    ├── .gitignore
    └── requirements.txt
```

## Quick Start

```bash
cd codebase
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run human readable audit in ap-south-1
python -m auditor.cli --region ap-south-1

# Export structured JSON findings
python -m auditor.cli --region ap-south-1 --json
```

## Least Privilege IAM Permissions

Attach [`codebase/iam/auditor-readonly-policy.json`](./codebase/iam/auditor-readonly-policy.json) to your IAM role or execution user. The scanner requires only three read only actions:
* `ec2:DescribeVpcs`
* `ec2:DescribeNatGateways`
* `ec2:DescribeVpcEndpoints`
