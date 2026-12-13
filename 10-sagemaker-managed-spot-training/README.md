# AWS ML FinOps: Cutting GPU Training Costs up to 70% with SageMaker Managed Spot Training

![AWS ML FinOps: Cutting GPU Training Costs up to 70% with SageMaker Managed Spot Training](./digram.png)

## Problem Statement

Training deep learning and fine-tuning workloads on On-Demand GPU instances inflates ML infrastructure bills and suffers from slow startup overhead:
- **High On-Demand GPU rates**: Running `ml.g5.2xlarge` On-Demand instances (`~$1.515/hr`) for multi-hour asynchronous training jobs drives avoidable compute spend.
- **Data staging bottlenecks**: Downloading multi-gigabyte datasets onto local EBS volumes in File Mode delays GPU utilization while still incurring instance billing.
- **Fragile manual Spot orchestration**: Raw EC2 Spot scripts require custom capacity-rebalance handlers, manual checkpoint syncing, and retry loops to avoid losing hours of training progress upon interruption.

**Amazon SageMaker Managed Spot Training** (`use_spot_instances=True`) automates Spot provisioning, S3 checkpoint synchronization, and replacement-node resumption, cutting GPU compute costs by up to **70%** (`~$1.515/hr → ~$0.45/hr` on `ml.g5.2xlarge`) while billing only for active training seconds.

## End-to-End Flow

Inside **AWS Region (`ap-south-1`)**:

1. **Stream Shards**: **Training Dataset (S3)** streams data shards directly into the **SageMaker Training Job** (`use_spot_instances=True`) via **Fast File Mode**, eliminating upfront EBS copy wait times.
2. **Provision Spot**: SageMaker provisions **Managed Spot GPU (`ml.g5`)** instances at up to ~70% off On-Demand pricing.
3. **Sync Checkpoints**: During training, weights and optimizer state are saved every N steps and continuously synced to the **Checkpoint Bucket (S3)** (`Epoch Weights & State`).
4. **Spot Reclaimed → Auto-Replace**: If AWS reclaims Spot capacity, SageMaker pauses the job, tracks elapsed runtime, and automatically provisions a **Replacement Spot GPU** (`Auto-Resumed Node`) once capacity returns.
5. **Resume Last Epoch**: The replacement GPU mounts the latest saved checkpoint from **Checkpoint Bucket (S3)** and resumes training from the last persisted step/epoch.
6. **Save Model**: Upon completion, SageMaker packages the trained weights and outputs `model.tar.gz` to **Model Artifacts (S3)**.

```text
Training Dataset (S3) ──(1. Stream Shards, Fast File Mode)──▶ SageMaker Training Job (use_spot_instances=True)
                                                                       │
                                                              (2. Provision Spot)
                                                                       ▼
Checkpoint Bucket (S3) ◀──────(3. Sync Checkpoints)──────── Managed Spot GPU (ml.g5, ~$0.45/hr)
        │                                                              │
        │                                              (4. Spot Reclaimed → Auto-Replace)
        │                                                              ▼
        └──────────────(5. Resume Last Epoch)──────────────▶ Replacement Spot GPU ──(6. Save Model)──▶ Model Artifacts (S3)
```

## Production Hardening & Reliability Guardrails

- **Wait-Window Sizing (`max_wait >= 2x max_run`)**:
  - Always set `max_wait` to at least **2x `max_run`** in the SageMaker Estimator configuration so Spot interruptions do not prematurely terminate the job before replacement capacity is acquired.
  - SageMaker bills strictly for active training seconds (`BillableTimeInSeconds`), not the time spent waiting for Spot capacity.
- **Frequent Checkpointing (`/opt/ml/checkpoints`)**:
  - Persist model weights, optimizer state, and LR scheduler state every N steps/epochs to `/opt/ml/checkpoints`, which SageMaker syncs asynchronously to `checkpoint_s3_uri`.
- **Fast File Mode Streaming**:
  - Configure input channels with `input_mode="FastFile"` so GPUs start training immediately against S3 objects without paying for oversized EBS volumes or dataset download latency.
- **Observability (`CloudWatch`)**:
  - Emit training loss, GPU utilization, and checkpoint sync metrics to **Amazon CloudWatch** to detect stalled runs or frequent preemption regions.

## Key Trade-Offs

| Decision | Choice Made | Alternative | Trade-Off & Rationale |
| :--- | :--- | :--- | :--- |
| **Compute Tier** | SageMaker **Managed Spot** (`use_spot_instances=True`) | On-Demand SageMaker Training | **Trade-off**: Total wall-clock completion time varies during regional Spot capacity shortages. **Gain**: Up to **~70% GPU compute savings** (`~$1.515/hr → ~$0.45/hr` on `ml.g5.2xlarge`) with zero billing during wait periods; ideal for asynchronous training, unsuitable for strict real-time retraining SLAs. |
| **Data Ingestion** | **Fast File Mode** streaming from S3 | Standard File Mode (full EBS download) | **Trade-off**: Requires sequential/sharded read patterns (e.g., WebDataset/TFRecord/Parquet) for peak throughput. **Gain**: Zero upfront EBS staging delay and smaller root/EBS volume footprint. |
| **Fault Tolerance** | Step/epoch S3 checkpointing (`max_wait >= 2x max_run`) | In-memory training without checkpoints | **Trade-off**: Minor periodic I/O overhead to `/opt/ml/checkpoints` and S3 storage cost for intermediate checkpoints. **Gain**: Automatic resumption from the last saved epoch across Spot preemptions instead of restarting from scratch. |
