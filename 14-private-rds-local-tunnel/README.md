# Zero-Exposure RDS Access: Secure Local Access to Private Amazon RDS

![Zero-Exposure RDS Access: Secure Local Access to Private Amazon RDS](./digram.png)

## Problem Statement

Developers routinely need local SQL client access (`DBeaver`, `pgAdmin`, `psql`) to inspect schemas or debug queries against **Amazon RDS**, yet exposing databases publicly creates severe security risk:
- **Public database exposure**: Setting `PubliclyAccessible = True` on RDS places the database endpoint directly on the internet, exposing it to brute-force attempts, credential stuffing, and zero-day engine exploits.
- **Overly broad CIDR rules**: Opening port `5432`/`3306` to `0.0.0.0/0` or wide corporate IP ranges violates least-privilege network segmentation.

Keeping **Amazon RDS** strictly inside an isolated **Private Subnet (`10.0.2.0/24`)** with `Public Access: NO` and routing local client connections through an encrypted **SSH / AWS SSM Bastion Tunnel** provides seamless local tooling access with zero public database exposure.

## Network & Security Group Plan

Inside **AWS Region (`ap-south-1`)** and **Amazon VPC (`10.0.0.0/16`)**:

| Tier / Component | Subnet / CIDR | Route Table | Security Group Rules |
| :--- | :--- | :--- | :--- |
| **Local Environment** | Developer Machine | Local (`localhost:5433 → rds:5432`) | Localhost-only SSH/SSM port forwarding |
| **Bastion Host (`EC2 t3.micro`)** | Public Subnet (`10.0.1.0/24`) | `0.0.0.0/0 → IGW` | **Inbound**: `TCP 22` (Developer `/32` IP) / SSM<br>**Outbound**: `TCP 5432` (to `sg-rds`) |
| **Amazon RDS (`PostgreSQL / MySQL`)** | Private Subnet (`10.0.2.0/24`) | `10.0.0.0/16 → Local` | **Inbound**: `TCP 5432` (from `sg-bastion` only)<br>**Outbound**: `None` |

## End-to-End Flow

1. **Establish Encrypted Tunnel**: The developer initiates an encrypted **SSH** (or **AWS SSM**) tunnel through the **Internet Gateway (`IGW`)** to the **Bastion Host (`EC2 t3.micro`)** on port `22` (restricted to the authorized developer IP) or via SSM.
2. **Local Port Binding**: The local **DB Client** (`DBeaver` / `pgAdmin`) connects to `localhost:5433`, which maps directly to the remote RDS endpoint on port `5432`.
3. **Internal VPC Forwarding**: The Bastion Host forwards packets across the internal VPC fabric (`10.0.0.0/16 → Local`) to the **Private Amazon RDS** instance on port `5432`.

```text
Local Environment                                      AWS VPC (10.0.0.0/16) — ap-south-1
┌───────────────────────────────────┐                  ┌───────────────────────┬───────────────────────┐
│ DB Client (DBeaver / pgAdmin)     │                  │ Public (10.0.1.0/24)  │ Private (10.0.2.0/24) │
│   │                               │                  │                       │                       │
│ (2. Connect localhost:5433)       │  (1. SSH / SSM)  │                       │                       │
│   ▼                               │ ═══════════════▶ │ IGW ─▶ Bastion (EC2) ─┼──(3. TCP 5432)─────▶ Amazon RDS
│ Local Forward: 5433 -> rds:5432   │    Encrypted     │        [sg-bastion]   │   [sg-rds]            │
└───────────────────────────────────┘     Tunnel       └───────────────────────┴───────────────────────┘
```

### SSH Local Port Forwarding Command

```bash
ssh -i key.pem -N -L 5433:<rds-endpoint>:5432 ec2-user@<bastion-ip>
```

Once active, point `DBeaver` or `pgAdmin` to `Host: localhost`, `Port: 5433` with TLS enabled (`sslmode=require`).

## Key Security Guarantees

- **Zero Public Database Exposure**: RDS has `PubliclyAccessible = False` (`Public Access: NO`, Private IP only) and resides in a private subnet whose route table (`10.0.0.0/16 → Local`) has no route to the Internet Gateway.
- **Chained Security Group Isolation**: `sg-rds` accepts `TCP 5432` **exclusively** from the Security Group ID `sg-bastion` (never CIDR `0.0.0.0/0`), with outbound traffic set to `None`.
- **Single Authorized Ingress Point**: `sg-bastion` permits inbound SSH only from the developer's explicit `/32` IP (or eliminates inbound ports altogether when using AWS Systems Manager Session Manager).

## Key Trade-Offs

| Decision | SSH Bastion (`t3.micro` + Port 22) | AWS SSM Session Manager Tunneling |
| :--- | :--- | :--- |
| **Network Exposure** | Requires a public IP on the Bastion and inbound `TCP 22` locked to a `/32` developer IP. | Zero open inbound ports (`sg-bastion` has no `TCP 22` ingress) and no public IP required if VPC endpoints are present. |
| **Credential Management** | Requires managing and rotating `.pem` SSH key pairs (`ec2-user`). | Authenticated via IAM + MFA (`AWS-StartPortForwardingSessionToRemoteHost`); zero SSH keys to distribute or revoke. |
| **Setup & Cost** | Lowest setup friction with standard `ssh -L` tooling; `~$7.50/mo` for 24/7 `t3.micro` (can be stopped off-hours). | Requires SSM Agent + IAM instance profile + local `session-manager-plugin` (free SSM control plane, or VPC Endpoint hourly fee if private-only). |
