# AWS FinOps Architecture: Cutting ECS Fargate Spend by 63% (Base + Spot + Off-Hours)

![AWS FinOps Architecture: Cutting ECS Fargate Spend by 63% (Base + Spot + Off-Hours)](./digram.png)

## Problem Statement

Running bursty containerized APIs on static, 24/7 On-Demand Fargate capacity leads to substantial cloud waste:
- **Over-provisioned peak capacity**: Sizing On-Demand ECS tasks for peak load leaves compute idle during normal traffic windows (`~$720/mo` for 20 baseline tasks).
- **24/7 non-production burn**: Leaving Dev and Staging ECS services running nights and weekends wastes ~70% of non-production compute hours.
- **Spot interruption risk without guardrails**: Naive adoption of `FARGATE_SPOT` across all tasks risks total service outages if Spot capacity is reclaimed simultaneously or stateful workers are terminated mid-request.

This architecture combines an **ECS Capacity Provider Strategy (`Base: 2 | Weight 1:4`)**, **20-second CloudWatch + Application Auto Scaling**, **EventBridge off-hours parking**, and **CUR + Compute Optimizer rightsizing** to cut Fargate spend by **63%** (`$720/mo → $266/mo`) while preserving a zero-Spot-risk availability floor.

## End-to-End Flow

### AWS Region (`ap-south-1`)

1. **HTTPS Ingress**: Bursty **API Traffic** enters through the **Application Load Balancer (`Application LB`)**, configured with graceful **SIGTERM Drain** (deregistration delay) across target groups.
2. **Capacity Provider Distribution (`Base 2 | Weight 1:4`)**: Inside the **Amazon ECS Cluster**, the Capacity Provider Strategy splits tasks across two launch types:
   - **2A. Base (`Weight: 1`) → `FARGATE (Base: 2)`**: Guarantees a minimum **2-task On-Demand floor** for baseline availability and stateful workers with zero Spot interruption risk (`~$72/mo`).
   - **2B. Burst (`Weight: 4`) → `FARGATE_SPOT (80%)`**: Scales stateless burst capacity (up to 18 tasks, 80% weighted share) across multiple Availability Zones at up to a 70% discount (`$720/mo → $266/mo`, `−63% savings`).

### Auto-Scaling & FinOps Governance

3. **Scale Out/In**: **CloudWatch + AAS** (Application Auto Scaling with `20s Target Tracking`) scales task counts out rapidly during traffic spikes and scales in cleanly as load subsides.
4. **Off-Hours (`−70%`)**: **EventBridge Scheduler** (`Dev/Stage 0 Tasks Nights`) scales non-production Dev/Stage ECS services down to `0` tasks overnight and on weekends.
5. **Continuous Rightsizing**: **CUR + Compute Optimizer** (`vCPU/RAM Rightsizing`) analyzes Cost and Usage Reports and historical task utilization to eliminate oversized Fargate vCPU/memory allocations.

```text
API Traffic (Bursty) ──(1. HTTPS)──▶ Application LB (SIGTERM Drain)
                                           │
                      ┌────────────────────┴────────────────────┐
               2A. Base (W:1)                           2B. Burst (W:4)
                      ▼                                         ▼
           FARGATE (Base: 2)                        FARGATE_SPOT (80%, 18 Tasks)
       [Guaranteed Floor ~$72/mo]                   [$720/mo → $266/mo (−63%)]
                                                                ▲
                                        ┌───────────────────────┼───────────────────────┐
                                  (3. Scale Out/In)     (4. Off-Hours −70%)     (Rightsizing Loop)
                                   CloudWatch + AAS    EventBridge Scheduler   CUR + Compute Optimizer
```

## Production Hardening & Reliability Guarantees

- **Graceful 2-Minute Spot Reclamation Handling**:
  - When AWS reclaims a `FARGATE_SPOT` task, ECS sends a `SIGTERM` signal 2 minutes before forced `SIGKILL`.
  - Set container `stopTimeout` (up to `120s`), align ALB target group deregistration delay under that window, and ensure containers handle `SIGTERM` to finish in-flight HTTP requests before exiting.
- **Multi-AZ Spread & Stateless Burst Tasks**:
  - Spread `FARGATE_SPOT` tasks across multiple Availability Zones and run only stateless API/worker containers on Spot so individual AZ capacity reclaims do not drop traffic or corrupt state.
- **Guaranteed On-Demand Floor**:
  - Pinning `base = 2` on `FARGATE` ensures core baseline capacity remains immune to Spot market fluctuations and avoids cold-start latency during sudden burst onset.
- **Scale-In Cooldown & Rightsizing Discipline**:
  - Use shorter scale-out cooldowns and conservative scale-in cooldowns in Application Auto Scaling to avoid task thrashing, while pairing **CUR** visibility with **Compute Optimizer** to tighten vCPU/RAM tiers without CPU throttling.

## Key Trade-Offs

| Decision | Choice Made | Alternative | Trade-Off & Rationale |
| :--- | :--- | :--- | :--- |
| **Compute Mix** | `FARGATE` (`base=2, weight=1`) + `FARGATE_SPOT` (`weight=4`) | 100% On-Demand Fargate (`24/7`) | **Trade-off**: Requires stateless burst tasks, Multi-AZ distribution, and 2-minute `SIGTERM` + ALB connection draining handling. **Gain**: 63%–70% compute cost reduction (`$720/mo → $266/mo`) while keeping a guaranteed On-Demand floor. |
| **Off-Hours Scheduling** | `EventBridge Scheduler` scaling Dev/Stage to `0` tasks nights | 24/7 idle Dev/Stage environments | **Trade-off**: First morning request/CI run waits ~30–60s for ECS task startup (or scheduled morning warm-up). **Gain**: Cuts non-production Fargate compute spend by ~70%. |
| **Scaling Responsiveness** | `20s Target Tracking` via CloudWatch + AAS | Default 60s/300s step scaling or static task count | **Trade-off**: Slightly higher CloudWatch metric/alarm granularity and more frequent scaling evaluations. **Gain**: Rapid burst absorption without keeping excess standby On-Demand tasks warm. |
