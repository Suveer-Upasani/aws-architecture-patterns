# Stateless Flask S3 File Uploader Architecture (Docker + boto3 + IAM Least Privilege + Presigned URLs)

![Stateless Flask S3 File Uploader Architecture (Docker + boto3 + IAM Least Privilege + Presigned URLs)](./digram.png)

## Problem Statement

Building file upload and download workflows inside containerized web services often fails in production due to stateful storage, credential sprawl, and worker saturation:
- **Container local disk coupling**: Writing uploaded files to local container disk breaks horizontal scaling across ECS Fargate tasks or EC2 instances and loses data on task replacement.
- **Static AWS access keys**: Embedding `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` inside `.env` files or container images creates high-severity credential leakage risks.
- **Proxied download bottlenecks**: Streaming S3 objects back through Gunicorn/Flask workers ties up application threads and doubles egress bandwidth through compute.

This pattern implements a **stateless Python (`boto3`) container** backed by a **least-privilege IAM Task Role** (`uploads/*`), direct memory streaming (`upload_fileobj` with `AES256`), `list_objects_v2` pagination, and **HTTP 302 presigned GET redirects** directly to a private **Amazon S3** bucket.

## End-to-End Flow

Inside **AWS Region (`ap-south-1`)**:

1. **Client Ingress (`1. POST / GET`)**: A **Browser Client** (`Multipart Upload / GET`) sends requests to the **Stateless Compute Layer** running **Flask + Gunicorn** (`Python 3.12 Container`) on ECS Fargate or EC2 Docker.
2. **Streamed Upload (`2. Stream + AES256`)**:
   - The Flask route validates file extension (`ALLOWED_EXTENSIONS`) and payload size (`MAX_CONTENT_LENGTH`).
   - `S3StorageService` (`boto3 + botocore` configured with `SigV4`, `adaptive` retries up to 4 attempts, and explicit connect/read timeouts) calls `upload_fileobj()` to stream the upload directly from memory into **Amazon S3** (`Block Public Access ON`) under `uploads/<uuid8>_<secure_filename>` with `ServerSideEncryption="AES256"`.
   - Temporary credentials are resolved automatically via **STS Creds** from the **IAM Task Role** (zero static AWS keys).
3. **Paginated Listing**: `GET /` invokes `client.get_paginator("list_objects_v2")` scoped to `uploads/` so object listings never truncate past 1,000 keys.
4. **Presigned Download Redirect (`3. Presigned 302`)**: `GET /download/<object_key>` validates the `uploads/` prefix, signs a **300-second SigV4 presigned GET URL** locally (no AWS network round-trip), and returns an **HTTP 302** redirect so the browser downloads bytes directly from S3.

```text
Browser Client ──(1. POST / GET)──▶ Flask + Gunicorn (Python 3.12 Container)
                                         │        │
                                  (STS Creds)  (boto3 + botocore: adaptive retries + SigV4)
                                         ▼        │
                                   IAM Task Role  ├──(2. Stream + AES256)──▶ Amazon S3 (Private, uploads/*)
                                [PutObject/GetObject] │
                                                  └──(3. Presigned 302)───▶ Time-Limited GET URL (300s)
```

## Reference Implementation

The runnable sample application is located in [`./flask-s3-uploader/`](./flask-s3-uploader/):
- [`app/main.py`](./flask-s3-uploader/app/main.py) — Flask routes (`/`, `/download/<path:object_key>`, `/health`), extension/size validation, and 413 handling.
- [`app/s3_service.py`](./flask-s3-uploader/app/s3_service.py) — `S3StorageService` encapsulating `upload_fileobj`, `list_objects_v2` pagination, SigV4 presigned URLs, and `botocore` adaptive retries.
- [`iam/s3-uploader-policy.json`](./flask-s3-uploader/iam/s3-uploader-policy.json) — Least-privilege IAM policy scoped to `uploads/*`.
- [`Dockerfile`](./flask-s3-uploader/Dockerfile) — Multi-worker `gunicorn` container running as non-root `appuser` on Python 3.12-slim.

## Production Hardening & Security Guarantees

- **Zero Static AWS Credentials**: `boto3.client("s3")` relies exclusively on the `botocore` default credential chain (ECS Task Role / EC2 Instance Profile / local AWS CLI session), eliminating long-lived IAM user keys.
- **Least-Privilege IAM & App-Layer Prefix Enforcement**: `iam/s3-uploader-policy.json` restricts `s3:PutObject` and `s3:GetObject` to `arn:aws:s3:::YOUR_BUCKET_NAME/uploads/*` and `s3:ListBucket` to `uploads` / `uploads/*`; `/download/<path:object_key>` enforces the same `uploads/` prefix and rejects path traversal (`..`).
- **Private S3 Bucket + SSE-S3 Encryption**: Keep S3 **Block Public Access** enabled on the bucket; all objects are encrypted at rest (`AES256`) and prefixed with an 8-character random UUID to prevent filename collisions and hot-partitioning.
- **Resilient SDK Defaults**: `botocore.config.Config` enforces `signature_version="s3v4"`, `retries={"max_attempts": 4, "mode": "adaptive"}`, `connect_timeout=3`, and `read_timeout=10` to prevent hung worker threads.

## Key Trade-Offs

| Decision | Choice Made | Alternative | Trade-Off & Rationale |
| :--- | :--- | :--- | :--- |
| **Upload Path** | Proxy multipart uploads through Flask (`upload_fileobj`) | Direct browser-to-S3 **Presigned POST** | **Trade-off**: Consumes container memory/worker capacity during upload and limits practical file size (default `10 MB`). **Gain**: Enforces server-side extension/size validation, filename sanitization, and `AES256` headers before touching S3. For multi-GB uploads, switch uploads to presigned POST. |
| **Download Path** | Local SigV4 **Presigned GET URL** (`HTTP 302`, 300s TTL) | Stream S3 bytes back through Flask | **Trade-off**: Presigned URLs are shareable until expiry (300s). **Gain**: Zero AWS API call to sign, keeps the S3 bucket completely private, and offloads 100% of download egress bandwidth from Gunicorn to S3. |
| **Container State** | Stateless memory streaming (`upload_fileobj`) | Write uploads to `/tmp` before `upload_file` | **Trade-off**: Very large concurrent uploads must be bounded via `MAX_CONTENT_LENGTH`. **Gain**: Eliminates disk cleanup bugs, ephemeral storage exhaustion, and multi-task state inconsistency. |
