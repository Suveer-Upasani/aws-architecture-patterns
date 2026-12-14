# AWS IoT Cold-Chain Telemetry Publisher & SQS Consumer (`boto3`)

Modular Python `boto3` reference implementation for the **Pharmaceutical Cold-Chain Telemetry** architecture, featuring an edge MQTT simulator (`iot-data`), an SQS batch worker (`ColdChainQueueWorker`) writing to Amazon DynamoDB, real-time Amazon SNS excursion alerting (`<2.0°C` or `>8.0°C`), and DLQ poison-pill isolation.

## Highlights

- **Resilient `botocore` Configuration**: Uses `boto3.Session` with `retries={"max_attempts": 5, "mode": "adaptive"}` and explicit connect/read timeouts.
- **Zero Static Credentials**: Resolves credentials automatically from IAM Roles, ECS Task Roles, or your local AWS CLI profile.
- **Poison-Pill Isolation**: Malformed JSON or missing required telemetry fields are left unacknowledged in SQS so `maxReceiveCount = 3` redrives them cleanly to the Dead-Letter Queue without blocking healthy batches.
- **Least-Privilege IAM Policy**: Scoped policy provided in [`iam/iot-worker-policy.json`](./iam/iot-worker-policy.json).

## Project Layout

```text
Codebase/
├── iam/
│   └── iot-worker-policy.json
├── telemetry/
│   ├── __init__.py
│   ├── models.py          # SensorReading dataclass & 2.0°C - 8.0°C excursion rules
│   ├── publisher.py       # boto3 iot-data publisher (simulates edge reefers)
│   ├── worker.py          # boto3 SQS batch consumer -> DynamoDB + SNS alerts
│   └── cli.py             # argparse CLI (--mode publish|consume, --region)
├── tests/
│   └── test_worker.py     # pytest + moto tests (zero live AWS API calls)
├── .gitignore
└── requirements.txt
```

## Quick Start

```bash
cd 11-iot-cold-chain-queue-telemetry/Codebase
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Simulate Edge Reefer Publishing (`--mode publish`)

```bash
python -m telemetry.cli \
  --mode publish \
  --region ap-south-1 \
  --topic coldchain/telemetry/reefer \
  --count 5
```

### Run SQS Batch Worker (`--mode consume`)

```bash
python -m telemetry.cli \
  --mode consume \
  --region ap-south-1 \
  --queue-url https://sqs.ap-south-1.amazonaws.com/123456789012/coldchain-telemetry-q \
  --table-name ColdChainTelemetry \
  --topic-arn arn:aws:sns:ap-south-1:123456789012:coldchain-alerts
```

### Run Unit Tests

```bash
pytest -v tests/test_worker.py
```

## IAM Permissions

Replace `YOUR_REGION` and `YOUR_ACCOUNT_ID` in [`iam/iot-worker-policy.json`](./iam/iot-worker-policy.json) before attaching it to your execution role:
- **IoT Data Plane**: `iot:Connect` (`client/reefer-*`), `iot:Publish` (`topic/coldchain/telemetry/*`)
- **Queue & Persistence**: `sqs:ReceiveMessage`, `sqs:DeleteMessage`, `sqs:GetQueueAttributes`, `dynamodb:PutItem`, `sns:Publish`
