# Keyless CI/CD Deployments with GitHub Actions and AWS OIDC

![Keyless CI/CD Deployments with GitHub Actions and AWS OIDC](./digram.png)

## Problem Statement

Authenticating GitHub Actions deployment pipelines to AWS using long-lived IAM user access keys (`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`) introduces high-severity operational and security risks:
- **Static secret sprawl**: Long-lived IAM keys stored in repository secrets never expire automatically, require manual rotation, and can grant persistent access if leaked.
- **Weak workflow attribution**: Shared IAM user credentials obscure which GitHub repository, branch, or workflow run performed a production deployment in **AWS CloudTrail**.
- **Over-permissive blast radius**: Static deployment keys are often shared across branches and environments rather than scoped tightly per branch or release tag.

Using **OpenID Connect (OIDC)** federation between **GitHub Actions** and an **AWS IAM OIDC Provider** replaces static secrets with short-lived **AWS STS** credentials (`AssumeRoleWithWebIdentity`) scoped to exact repository/branch claims and audited end-to-end in CloudTrail.

## End-to-End Flow

Inside **GitHub Environment** and **AWS Region (`us-east-1`)**:

1. **Git Push Event**: A **Software Developer** (`Source Contributor`) pushes code, triggering the **GitHub Actions Runner** (`CI/CD Orchestrator`).
2. **Present OIDC JWT**: With `permissions: id-token: write`, the runner requests a short-lived signed OIDC JWT from GitHub and presents it to the **IAM OIDC Provider** (`token.actions.githubusercontent.com`).
3. **AssumeRoleWithWebIdentity**: IAM verifies the JWT signature and trust policy conditions (`sub`, `aud`) and issues temporary STS credentials for the **CI/CD Deployment IAM Role** (`Federated AssumeRole Target`).
4. **Upload Artifacts**: The runner uploads deployment bundles to the **Application S3 Bucket** (`Artifact Storage`) using the temporary STS token.
5. **Update Function Code**: The runner updates the **Application Lambda** (`Serverless Workload`, `Multi-AZ`) from the deployed artifact.
6. **SSE-KMS Encryption**: Deployment artifacts in S3 are encrypted at rest using the customer-managed **Deployment KMS Key**.
7. **Audit STS API Event**: **AWS CloudTrail** (`Security Audit Trail`) records `AssumeRoleWithWebIdentity` alongside the caller's GitHub session identity.
8. **Execution Telemetry**: **Application Lambda** emits operational logs and metrics to **CloudWatch Logs and Metrics**.

```text
Software Developer ──(1. Git Push Event)──▶ GitHub Actions Runner
                                                  │        │        │
                                 (2. Present OIDC JWT)     │        │
                                                  ▼        │        │
IAM OIDC Provider ──(3. AssumeRoleWithWebIdentity)──▶ CI/CD IAM Role│
         │                                                 │        │
  (7. Audit STS API Event)                                 ▼        │
         ▼                                          AWS CloudTrail  │
                                                                    │
         ┌──(4. Upload Artifacts)───────────────────────────────────┘
         ▼
Application S3 Bucket ──(6. SSE-KMS Encryption)──▶ Deployment KMS Key
         │
         └──(5. Update Function Code)──▶ Application Lambda ──(8. Execution Telemetry)──▶ CloudWatch
```

## Production Hardening & Security Guarantees

- **Strict `sub` & `aud` Trust Policy Scoping**:
  - Always restrict `token.actions.githubusercontent.com:aud` to `sts.amazonaws.com` and constrain `token.actions.githubusercontent.com:sub` using `StringLike` / `StringEquals` to your exact organization, repository, and protected branch (e.g., `repo:Suveer-Upasani/aws-architecture-patterns:ref:refs/heads/main`)—never allow `repo:org/*` or unpinned wildcards across forks.
- **Short-Lived STS Credentials & Session Attribution**:
  - Limit `MaxSessionDuration` on the **CI/CD Deployment IAM Role** (e.g., 15–60 minutes) and configure `aws-actions/configure-aws-credentials` with a descriptive `role-session-name` so **AWS CloudTrail** links every S3 upload and Lambda update directly to a specific GitHub run ID.
- **SSE-KMS & Least-Privilege Role Boundaries**:
  - Scope the deployment role strictly to the target S3 prefix (`s3:PutObject`), KMS key (`kms:GenerateDataKey`, `kms:Encrypt` via S3), and Lambda function ARN (`lambda:UpdateFunctionCode`).

### Example IAM OIDC Trust Policy Condition

```json
{
  "Effect": "Allow",
  "Principal": {
    "Federated": "arn:aws:iam::ACCOUNT_ID:oidc-provider/token.actions.githubusercontent.com"
  },
  "Action": "sts:AssumeRoleWithWebIdentity",
  "Condition": {
    "StringEquals": {
      "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
      "token.actions.githubusercontent.com:sub": "repo:Suveer-Upasani/<repo-name>:ref:refs/heads/main"
    }
  }
}
```

## Key Trade-Offs

| Decision | Choice Made | Alternative | Trade-Off & Rationale |
| :--- | :--- | :--- | :--- |
| **CI/CD Authentication** | **GitHub OIDC Federation** + `AssumeRoleWithWebIdentity` | Long-lived IAM User access keys in GitHub Secrets | **Trade-off**: Requires initial IAM OIDC Identity Provider setup and careful `sub` claim trust-policy scoping. **Gain**: Zero static AWS credentials, automatic token expiry (minutes), branch-level least privilege, and per-run CloudTrail attribution. |
| **Artifact Encryption** | Customer-managed **Deployment KMS Key** (`SSE-KMS`) | Default `SSE-S3` (`AES256`) | **Trade-off**: Minor KMS API request cost and explicit `kms:GenerateDataKey` permissions needed for both CI/CD role and Lambda deployment. **Gain**: Independent key rotation, CloudTrail KMS audit events, and fine-grained key policy revocation. |
| **Deployment Runner** | External **GitHub Actions Runner** authenticating over OIDC | Self-hosted **AWS CodePipeline / CodeBuild** inside VPC | **Trade-off**: Public internet ingress for S3/Lambda control-plane API calls (mitigated by STS + TLS + strict IAM conditions). **Gain**: Keeps CI/CD orchestration next to source PR checks without managing AWS build projects or runner fleets. |
