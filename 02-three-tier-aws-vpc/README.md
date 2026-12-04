# 3-Tier AWS VPC Architecture

![3-Tier AWS VPC Architecture](./diagram.png)

## Network & CIDR Plan

The architecture isolates edge routing globally outside the AWS Region and segments regional workloads inside **VPC `10.0.0.0/16`** across four dedicated subnet tiers:

| Layer / Tier | Location / CIDR | Components | Exposure |
| :--- | :--- | :--- | :--- |
| **Global Edge** | Outside Region | `Route 53 → CloudFront → AWS WAF` | Public internet-facing |
| **Public Subnet** | `10.0.10.0/24` | `IGW → External ALB` | Public (routed to IGW) |
| **Private Presentation Subnet** | `10.0.20.0/24` | `EC2 Web Servers` | Private (no public IPs) |
| **Private Business Subnet** | `10.0.30.0/24` | `Internal ALB → EC2 App Servers` | Private (no public IPs) |
| **Private Database Subnet** | `10.0.40.0/24` | `Amazon RDS Primary` → `Amazon RDS Standby` (sync one-way replication) | Private (no public IPs) |

### Traffic Path

```text
User / Device ─▶ Route 53 ─▶ CloudFront ─▶ AWS WAF
                                              │
                                              ▼
                                             IGW ─▶ External ALB (10.0.10.0/24)
                                                          │
                                                          ▼
                                                 EC2 Web Servers (10.0.20.0/24)
                                                          │
                                                          ▼
                                                   Internal ALB ─▶ EC2 App Servers (10.0.30.0/24)
                                                                          │
                                                                          ▼
                                                                 Amazon RDS Primary (10.0.40.0/24)
                                                                          │ (Sync replication)
                                                                          ▼
                                                                 Amazon RDS Standby (Passive)
```

> Note: In production Multi-AZ deployments, the public and private subnet tiers span at least two Availability Zones (e.g., `/24` slices per AZ) while preserving the same logical tier boundaries, and the passive `Amazon RDS Standby` resides in a separate AZ from the `Amazon RDS Primary`.

## Security & HA Guarantees

- **Chained Security Groups (Least-Privilege Lateral Control)**:
  - Each tier only accepts inbound traffic referencing the upstream tier's **Security Group ID** (never `0.0.0.0/0` on internal tiers):
    - `External ALB SG` ← AWS CloudFront managed prefix list on `443` (with custom origin header validation from WAF/CloudFront).
    - `Web Server SG` ← `External ALB SG` only.
    - `Internal ALB SG` ← `Web Server SG` only.
    - `App Server SG` ← `Internal ALB SG` only.
    - `RDS SG` ← `App Server SG` only on the database port (e.g., `5432` or `3306`).
- **Zero Public IPs on Compute & Data Tiers**:
  - Presentation (`10.0.20.0/24`), Business (`10.0.30.0/24`), and Database (`10.0.40.0/24`) subnets have no Internet Gateway route and disable auto-assign public IPv4 addresses, eliminating direct internet exposure.
- **Automated Multi-AZ Failover Without Split-Brain Writes**:
  - `Amazon RDS Primary` replicates writes synchronously one-way to the passive `Amazon RDS Standby`.
  - If the primary instance or its Availability Zone fails, RDS automatically promotes the Standby, fences the failed primary, and updates the database DNS endpoint—providing zero data loss (RPO = 0) and preventing dual-writer split-brain conditions.

## Key Trade-Offs

| Decision | `VPC Endpoints` (Gateway / Interface) | `NAT Gateway` |
| :--- | :--- | :--- |
| **Traffic Path** | Private traffic to AWS services (S3, DynamoDB, SSM, Secrets Manager, ECR) stays entirely on the AWS internal network. | Private subnet instances route outbound requests through a public subnet NAT Gateway to the IGW. |
| **Security Posture** | Narrowest blast radius; no internet egress path required on private route tables, and endpoint policies restrict allowed buckets/actions. | Allows general outbound internet access (e.g., third-party APIs or external package mirrors) while blocking unsolicited inbound connections. |
| **Cost & Availability** | Gateway Endpoints (S3, DynamoDB) are free; Interface Endpoints incur per-AZ hourly + per-GB charges and scale horizontally per service. | Incurs fixed hourly charges per AZ plus per-GB data processing fees; requires one NAT Gateway per AZ for full AZ fault isolation. |
| **Recommended Pattern** | Default choice when EC2 tiers only call AWS services and internal resources. | Add only when Presentation/Business EC2 instances must reach external third-party internet endpoints. |

