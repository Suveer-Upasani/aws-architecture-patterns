# DevSecOps Zero-Downtime CI/CD Architecture (CodePipeline + Snyk + ECR + ECS Blue/Green)

![DevSecOps Zero-Downtime CI/CD Architecture (CodePipeline + Snyk + ECR + ECS Blue/Green)](./digram.png)

## Problem Statement

Deploying containerized workloads with mutable tags and in-place rolling updates introduces security, downtime, and rollback risks:
- **Vulnerable artifacts reaching production**: Without an automated vulnerability gate in CI, container images with high or critical CVEs can be pushed to the registry and deployed.
- **Mutable tag drift**: Using `:latest` tags makes builds non-deterministic and complicates auditability or exact-version rollbacks.
- **Slow, risky rollbacks**: In-place rolling deployments overwrite healthy instances gradually and take minutes to roll back if a release spikes HTTP `5xx` errors.

This architecture combines a shift-left **DevSecOps Quality Gate** (`pytest` + **Snyk CVE scan**), **immutable SHA-tagged** images in **Amazon ECR**, and **AWS CodeDeploy** Blue/Green traffic shifting on **Amazon ECS Fargate** backed by **CloudWatch** automated rollback.

## End-to-End Flow

### CI Build & DevSecOps Security Gate

1. **Git Push**: A **Developer** pushes code or merges a PR (`Git Push / PR`), firing a webhook trigger in **AWS CodePipeline**.
2. **Build & Scan Gate**: **AWS CodePipeline** triggers **AWS CodeBuild** (`Tests + Docker Build`), which executes unit tests (`pytest`) and a **Snyk CVE scan**. Builds with high or critical CVEs fail fast and are blocked from proceeding.
3. **Push SHA**: Passing builds tag the Docker image with its immutable Git commit SHA and push it to **Amazon ECR** (`Immutable SHA Tags`) in **AWS Region (`ap-south-1`)**.

### AWS Region (`ap-south-1`) — Deployment & Automated Rollback

4. **Deploy**: **AWS CodeDeploy** (`Blue/Green Shift`) launches the replacement **Green (`v2`)** task set on **Amazon ECS Fargate** alongside the live **Blue (`v1`)** task set.
5. **Cutover & Traffic Routing**: The **App Load Balancer** (`Prod & Test Listeners`) exposes `Green v2` on the test listener for smoke validation, then **CodeDeploy** shifts production listener traffic (`Route Traffic`) from `Blue v1` to `Green v2`.
6. **Metrics & Auto-Rollback**: **Amazon ECS Fargate** streams telemetry (**Metrics**) to **Amazon CloudWatch** (`5xx Alarm & Rollback`). If target `5xx` errors breach the alarm threshold during cutover or the bake window, **CloudWatch** triggers **Auto-Rollback** in **CodeDeploy**, instantly returning ALB production traffic to `Blue v1`.

```text
Developer ──(1. Git Push)──▶ CodePipeline ──(2. Build)──▶ CodeBuild ──(3. Push SHA)──▶ Amazon ECR
                                                              │                             │
                                                        (Scan Gate)                    (4. Deploy)
                                                              ▼                             ▼
                                                       pytest + Snyk CVE              CodeDeploy
                                                     [Block High/Crit CVEs]                 │
                                                                                      (5. Cutover)
                                                                                            ▼
                       App Load Balancer ────────(Route Traffic)────────▶ ECS Fargate (Blue v1 / Green v2)
                              ▲                                                             │
                              │                                                         (Metrics)
                       (6. Auto-Rollback)                                                   ▼
                          CodeDeploy ◀────────────────────────────────────────────── CloudWatch (5xx Alarm)
```

## Production Hardening & Security Guarantees

- **Shift-Left CVE Enforcement (`Snyk` + `CodeBuild`)**:
  - Evaluates application dependencies and container base layers before `docker push`, preventing unpatched high/critical CVEs from ever entering **Amazon ECR**.
- **Immutable Image Provenance (`Amazon ECR`)**:
  - Enable ECR **tag immutability** and **scan-on-push** so every ECS task definition revision references an exact, auditable Git SHA digest rather than a mutable `:latest` tag.
- **Zero-Downtime Cutover & Instant Rollback (`CodeDeploy` + `ALB` + `CloudWatch`)**:
  - Pre-cutover **Test Listener** validation ensures `Green v2` passes health checks and smoke tests before serving a single production request.
  - Keeping `Blue v1` warm during the post-cutover termination wait period allows **CloudWatch** alarms (`HTTPCode_Target_5XX_Count`) to trigger instant **CodeDeploy** traffic reversal without waiting for fresh containers to boot.

## Key Trade-Offs

| Decision | Choice Made | Alternative | Trade-Off & Rationale |
| :--- | :--- | :--- | :--- |
| **Deployment Strategy** | ECS **Blue/Green** via CodeDeploy + dual ALB listeners | ECS Rolling Update (in-place) | **Trade-off**: Temporarily doubles ECS Fargate task capacity while Blue and Green overlap during deployments and adds CodeDeploy/ALB listener setup overhead. **Gain**: Zero-downtime cutovers, pre-production test listener validation, and sub-second traffic rollback via CloudWatch alarms. |
| **Artifact Versioning** | Immutable Git SHA image tags in ECR | Mutable `:latest` or environment tags (`:prod`) | **Trade-off**: Requires updating task definition revisions per commit SHA. **Gain**: Deterministic builds, clean audit trail from running container back to commit, and reliable rollbacks. |
| **Security Gating** | Blocking CI builds on high/critical Snyk CVEs | Advisory-only post-deploy ECR scanning | **Trade-off**: Can block urgent deploys if an upstream base image CVE lacks a patch (requires a documented exception path). **Gain**: Prevents known critical vulnerabilities from reaching production ECS tasks. |
