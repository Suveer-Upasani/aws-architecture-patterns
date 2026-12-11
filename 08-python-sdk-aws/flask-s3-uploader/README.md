# Stateless Flask S3 File Uploader (`boto3`)

A lightweight, containerized Python 3.12 Flask service that streams file uploads directly to a private Amazon S3 bucket using `boto3` and `botocore` adaptive retries, lists stored objects via `list_objects_v2` paginators, and serves time-limited SigV4 presigned download redirects.

## Architecture Highlights

- **Stateless Compute**: Streams uploaded files directly to S3 via `upload_fileobj` with `ServerSideEncryption="AES256"` so zero files touch local container storage.
- **Zero Static Credentials**: Uses `botocore`'s default credential chain (ECS Task Role, EC2 Instance Profile, or local AWS CLI session).
- **Least-Privilege IAM**: Object operations and bucket listing are scoped strictly to `uploads/*` in [`iam/s3-uploader-policy.json`](./iam/s3-uploader-policy.json).
- **Resilient `botocore` Config**: Configured with `signature_version="s3v4"`, `adaptive` retries (`max_attempts=4`), `connect_timeout=3`, and `read_timeout=10`.
- **Direct S3 Downloads**: Generates 300-second SigV4 presigned GET URLs locally and issues an `HTTP 302` redirect so S3 serves download bytes directly.

## Project Layout

```text
flask-s3-uploader/
├── Dockerfile
├── .env.example
├── requirements.txt
├── iam/
│   └── s3-uploader-policy.json
└── app/
    ├── __init__.py
    ├── main.py
    ├── s3_service.py
    └── templates/
        └── index.html
```

## Configuration

Copy `.env.example` to `.env` and populate your target bucket and secret key:

| Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `S3_BUCKET_NAME` | Yes | — | Private Amazon S3 bucket name (`Block Public Access` enabled). |
| `AWS_REGION` | No | `ap-south-1` | AWS region for the S3 client and SigV4 signing. |
| `FLASK_SECRET_KEY` | Yes (prod) | Random per process | Required when running multiple Gunicorn workers (`--workers 2`) so flash/session cookies validate across workers. |
| `MAX_UPLOAD_MB` | No | `10` | Maximum allowed upload size in megabytes (`MAX_CONTENT_LENGTH`). |

## IAM Setup

Replace `YOUR_BUCKET_NAME` in [`iam/s3-uploader-policy.json`](./iam/s3-uploader-policy.json) and attach the policy to your ECS Task Role, EC2 Instance Profile, or local development IAM role:
- Allows `s3:PutObject` and `s3:GetObject` only on `arn:aws:s3:::YOUR_BUCKET_NAME/uploads/*`.
- Allows `s3:ListBucket` on `arn:aws:s3:::YOUR_BUCKET_NAME` conditioned on `s3:prefix` matching `uploads` or `uploads/*`.

## Quick Start

### Local Python

```bash
git clone https://github.com/Suveer-Upasani/aws-architecture-patterns.git
cd aws-architecture-patterns/08-python-sdk-aws/flask-s3-uploader
cp .env.example .env
# Edit .env with your S3_BUCKET_NAME and FLASK_SECRET_KEY
pip install -r requirements.txt
python -m app.main
```

### Docker (Gunicorn)

```bash
docker build -t flask-s3-uploader .
docker run --rm -p 5000:5000 --env-file .env flask-s3-uploader
```

> Note: When running locally in Docker without an ECS Task Role or EC2 Instance Profile, pass temporary AWS credentials or mount `~/.aws` read-only rather than embedding static IAM keys in the image.

## Endpoints

| Method & Path | Behavior |
| :--- | :--- |
| `GET /` | Lists objects under `uploads/` via `list_objects_v2` paginator and renders the upload UI. |
| `POST /` | Validates file extension (`png`, `jpg`, `jpeg`, `pdf`, `txt`, `csv`) and size (`MAX_UPLOAD_MB`), then streams to S3 with `AES256`. |
| `GET /download/<path:object_key>` | Validates `uploads/` prefix, generates a 300s SigV4 presigned GET URL, and returns an `HTTP 302` redirect. |
| `GET /health` | Returns `{"status": "ok"}` (`200`) for ALB/ECS target health checks. |
