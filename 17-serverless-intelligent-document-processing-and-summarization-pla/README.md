# Serverless Intelligent Document Processing and Summarization Platform

![Architecture Diagram](diagram.png)

End-to-end serverless architecture for document ingestion, optical character parsing, generative AI summarization with Amazon Bedrock, metadata persistence in DynamoDB, and asynchronous notification delivery.

**AWS Region:** `us-east-1`  
**Project ID:** `18-serverless-ocr`  
**Schema Version:** `1.0`

## Architecture Overview

> Original prompt: Create an AWS serverless document processing and summarization platform. Users upload PDFs or scanned documents through Amazon CloudFront and Amazon API Gateway to Amazon S3, triggering an AWS Step Functions workflow that extracts text with Amazon Textract, summarizes content using Amazon Bedrock, stores structured metadata in Amazon DynamoDB, notifies users through Amazon SNS, and monitors execution with CloudWatch, AWS KMS encryption, and least privilege IAM roles. Use a clean left to right layout.

### Requirements

- **[Explicit · must]** Users upload PDF or scanned documents securely through CloudFront and API Gateway to S3
- **[Explicit · must]** Orchestrate text extraction and AI summarization workflow using AWS Step Functions
- **[Explicit · must]** Perform document summarization using Amazon Bedrock foundation models
- **[Explicit · must]** Store structured metadata and summary results in Amazon DynamoDB
- **[Explicit · must]** Publish job completion notifications via Amazon SNS
- **[Explicit · must]** Implement KMS encryption, WAF protection, and least privilege IAM execution policies
- **[Explicit · must]** Capture operational logs and execution metrics using Amazon CloudWatch

## AWS Services Used

| Service | ID | Category | Responsibility | Origin |
|---|---|---|---|---|
| End User | `user` | actor | Initiates document uploads and receives processing notifications | explicit |
| AWS WAF | `waf` | security | Protects edge distribution against common web exploits and abusive traffic | inferred |
| Amazon CloudFront | `cloudfront` | edge | Provides low latency edge endpoint and SSL termination for file ingest | explicit |
| Amazon API Gateway | `api_gateway` | api | Exposes REST endpoints to generate presigned upload URLs and validate requests | explicit |
| Amazon S3 | `s3` | storage | Stores uploaded raw documents and final processing artifacts with lifecycle policies | explicit |
| AWS Step Functions | `step_functions` | compute | Orchestrates multi-step extraction, Bedrock processing, persistence, and notification states | explicit |
| AWS Lambda | `lambda` | compute | Executes document parsing and text extraction preparation tasks | inferred |
| Amazon Bedrock | `bedrock` | ai_ml | Generates concise multi-page summaries and semantic insights via foundation models | explicit |
| Amazon DynamoDB | `dynamodb` | database | Persists extracted key-value pairs, document metadata, and generated summaries | explicit |
| Amazon SNS | `sns` | messaging | Fans out processing status alerts and summary completion topics to subscribers | explicit |
| AWS KMS | `kms` | security | Manages customer managed keys for envelope encryption of S3 and DynamoDB data | explicit |
| AWS IAM | `iam` | security | Enforces least-privilege role delegation across Step Functions and Lambda execution | explicit |
| Amazon CloudWatch | `cloudwatch` | monitoring | Aggregates system execution logs, alarms on workflow failures, and tracks latency | explicit |

## Component Responsibilities

| Component | Service ID | Role | Boundary | Multi-AZ | Responsibility |
|---|---|---|---|---|---|
| Client User | `user` | Document Uploader | External | No | Transmits PDF documents and listens for processing completions |
| Ingress Web ACL | `waf` | Web Application Firewall | `aws-cloud` | Yes | Filters malicious HTTP requests and rate limits abusive traffic |
| CloudFront CDN | `cloudfront` | Edge Distribution | `aws-cloud` | Yes | Accelerates file upload routing and terminates TLS connections |
| Ingestion API Gateway | `api_gateway` | Upload Controller | `region-us-east-1` | Yes | Authenticates upload requests and coordinates presigned target endpoints |
| Documents Bucket | `s3` | Object Repository | `region-us-east-1` | Yes | Secures raw document files and stages parsed intermediate payloads |
| Document Workflow | `step_functions` | State Machine Orchestrator | `region-us-east-1` | Yes | Coordinates extraction tasks, Bedrock prompts, and conditional exception branches |
| Text Extraction Function | `lambda` | Parsing Processor | `region-us-east-1` | Yes | Parses document pages, normalizes character encoding, and chunks textual segments |
| Bedrock Models | `bedrock` | Foundation Model Service | `region-us-east-1` | Yes | Generates contextual document summaries and semantic metadata tags |
| Metadata Table | `dynamodb` | Structured Data Store | `region-us-east-1` | Yes | Indexes processing jobs, document identifiers, timestamps, and model summaries |
| Notification Topic | `sns` | PubSub Notification Bus | `region-us-east-1` | Yes | Broadcasts completion status and document summary previews to end users |
| KMS Encryption Key | `kms` | Key Management Provider | `region-us-east-1` | Yes | Performs cryptographic operations for resting data in S3 and DynamoDB |
| IAM Service Roles | `iam` | Access Controller | `region-us-east-1` | Yes | Enforces scoped resource-level access policies across state machine executions |
| CloudWatch Monitoring | `cloudwatch` | Observability Engine | `region-us-east-1` | Yes | Aggregates operational logs, performance metrics, and workflow error triggers |

## Request and Data Flow

1. **Client Document Submission** — The user initiates a document upload through CloudFront and API Gateway, writing the file payload into S3. (`comp-user, comp-waf, comp-cloudfront, comp-api-gw, comp-s3-upload`)
2. **Pipeline Trigger and Text Extraction** — S3 triggers the Step Functions state machine, which invokes the text extraction Lambda function to parse document text. (`comp-s3-upload, comp-step-functions, comp-extract-fn`)
3. **Bedrock Generative Summarization** — Step Functions passes extracted text segments to Amazon Bedrock foundation models to generate contextual summaries. (`comp-step-functions, comp-bedrock`)
4. **Persistence and Notification** — The state machine stores output summaries into DynamoDB and sends a completion alert to Amazon SNS. (`comp-step-functions, comp-dynamodb, comp-sns`)
5. **Security and Observability Governance** — KMS handles cryptographic controls, IAM enforces execution boundaries, and CloudWatch captures telemetry throughout execution. (`comp-kms, comp-iam, comp-cloudwatch`)

### Connections

| # | Source | Direction | Target | Kind | Protocol / Label |
|---|---|---|---|---|---|
| 1 | Client User | → | CloudFront CDN | `data` | HTTPS Document Upload · HTTPS |
| 2 | Ingress Web ACL | → | CloudFront CDN | `security` | WAF Inspection · Internal |
| 3 | CloudFront CDN | → | Ingestion API Gateway | `data` | Forward Upload Request · HTTPS |
| 4 | Ingestion API Gateway | → | Documents Bucket | `data` | S3 Put Object · HTTPS |
| 5 | Documents Bucket | → | Document Workflow | `event` | ObjectCreated Event · Event |
| 6 | Document Workflow | → | Text Extraction Function | `control` | Invoke Extractor · Sync Invocation |
| 7 | Text Extraction Function | → | Documents Bucket | `data` | Fetch Object Content · HTTPS |
| 8 | Document Workflow | → | Bedrock Models | `data` | Invoke Foundation Model · HTTPS |
| 9 | Document Workflow | → | Metadata Table | `data` | Put Document Record · HTTPS |
| 10 | Document Workflow | → | Notification Topic | `event` | Publish Notification · HTTPS |
| — | IAM Service Roles | → | Document Workflow | `security` | Authorize Execution · IAM Policy |
| — | KMS Encryption Key | → | Metadata Table | `security` | KMS Table Encryption · Internal |
| — | KMS Encryption Key | → | Documents Bucket | `security` | SSE-KMS Encryption · Internal |
| — | Document Workflow | → | CloudWatch Monitoring | `monitoring` | Stream Execution Logs · HTTPS |

## Network and Availability Design

### Network Boundaries

- **AWS Cloud** (aws_cloud): Global AWS cloud perimeter containing edge security and regional services
- **Region us-east-1** (region, us-east-1) inside `aws-cloud`: Primary AWS regional boundary housing serverless processing components

### Availability Considerations

- Fully managed serverless architecture scales transparently across multiple Availability Zones in the region.
- Step Functions incorporates native retries with exponential backoff on Bedrock model throttling exceptions.
- DynamoDB is configured with on-demand capacity to automatically adapt to sudden spikes in document ingestion volume.

## Security Considerations

- All S3 objects and DynamoDB records are encrypted at rest with AWS KMS customer managed keys.
- AWS WAF actively screens requests at the CloudFront distribution to block SQL injection and cross-site scripting attacks.
- Least privilege IAM execution roles ensure Step Functions and Lambda have scoped permissions restricted only to dedicated buckets and tables.

## Design Assumptions

- The platform will be deployed in the us-east-1 region where Amazon Bedrock foundation models are broadly available. *(needs review)* — Impact: Changes to other regions may require verifying Bedrock model availability.
- Individual document sizes remain below standard API and Lambda memory execution limits of 10 megabytes. *(needs review)* — Impact: Larger multi-gigabyte files require multi-part presigned S3 uploads and distributed map processing.
- SNS subscribers consume notifications through email or webhook endpoints. — Impact: Downstream systems must support HTTPS webhook or email ingest patterns.

## Trade-offs and Limitations

- **Using Step Functions Standard Workflows instead of an asynchronous event choreography exclusively via EventBridge** — Benefit: Provides end-to-end auditability, state inspection, error recovery, and simplified error handling Trade-off: Incurs minor additional state transition costs compared to purely decoupled EventBridge routing Alternative: Amazon EventBridge combined with direct Lambda-to-Lambda chains
- **Choosing fully managed serverless components over containerized ECS workers** — Benefit: Eliminates server provisioning, patching, and idle capacity overhead while enabling zero-cost idle state Trade-off: Subject to cold start latencies and strict execution timeouts Alternative: AWS ECS Fargate cluster with persistent workers

### Concerns for Review

- Large PDF documents with complex tables or scans may cause extraction latency and higher token usage in Amazon Bedrock.
- Bedrock invocation rate limits must be monitored via CloudWatch to prevent workflow execution failures under sudden batch ingest.

## Deployment Considerations

- Target AWS Region: `us-east-1`.
- Network & Account Boundaries: AWS Cloud, Region us-east-1.
- Review all recorded design assumptions before production provisioning.

## Diagram and Specification Files

- [Architecture Specification](specification.json) — Validated structured architecture source of truth.
- [Editable Diagram](diagram.drawio) — diagrams.net XML using verified AWS4 icons.
- [Rendered Diagram](diagram.png) — Exported PNG reference diagram.
- [Open in diagrams.net](https://app.diagrams.net/#create=%7B%22type%22%3A%22xml%22%2C%22compressed%22%3Atrue%2C%22data%22%3A%227V1bc6O4Ev41frRLCAz40Zd4d2qT3VScqTlzXlwyyA4bQF4h4nh%2F%2FUpCYG5JPLmBY5JUyhJCLVD3191Sq93Tpz19%2Fhj4PQgeMI08Evb0WQ9CbQD4f16LQ4e4XrhJqr%2Ffzvu2uKDPe%2FpFD4x7%2BjR4XHs%2B5k3vSMSSZmi7Hbge2lAURIMQs6QrtMGhajCmzt0VYYIcBKLgMeywmIpuFix2PZLcUhgTNAZWOiy23%2BKk1sUPnoPlmOSAIBB%2F%2BlTR5wXPVaPidPp4pEMH6xDpa3toGaukuxAFqrsFppyoj6OIV38LGfZ9T44bghlx4iD5eE2Jw5uI98KfK3TFsOMgQNT7F6mnuvYRWxMalEeWji94%2FI2iLX8LLhZv331M6NumekJ3r2ZCH5lJzYamT6IdKhbev2rkmrpxE3sujgoNGSE%2B87bFSoeEIX%2FphTpEKdkVm62JX6S65fNYqVg4yK%2FW%2FvBcdld6LlH%2FO%2FY2d6z8fCvk3G8oiUNFrwf1ufxJLgco7Uv1FN0hl%2BxyVdXXnL5sSgh78vJhRqZ8tnMMo%2Bj04PzX783eAs2Y%2Fi3dCd5dMo%2F5WAkG8mOcvibT5xQmnJXNjfjwASycUOAjz4ioKWD7dNoZfhT1d4yDiT7T%2BEfEyQrR9fFaXOFjYh5nk7GqDjzXFTdPdkL6F1vkiJ52XCh4XcQoucdT4hPKK0MSioYcZ%2FxyFQmZEgFtpMppE84%2FYK5ZcJwNVwwBPz45QdpzTFSRXkwCzOiel1WPhpF0mQqunRR3ByGwLJjU3eUEAKp2SMndJuv4WG7hbRTDvI6vonhVz1px1McoYn1N3D2FvYnFP1yiPYn52AUdH%2B0xxW4LmUGrMoNpWIY9aYYZDPNIZgANMoMTbJcOCbb9OML0ZZyZ%2Bl4CJd9l8zqMUHfQco2YmQLHmP%2FEJL3Qj%2BQcjjWw5S9z4iQzyJ9EN6zh0Bwl%2Fagb0p5zyPZ96xPkFoaU0HsCuaJ7zBwxKfylTDhr%2B17ImS1VjqDKSPx3zl%2BuPuEGhivewTOsmW9ey8cuiu6wqwilYnGJVti%2FJpHHEutnRRgjQY3cMLLNCZfDx8KfuyB4dUKxUA8vSKJomzzo2nsU45hsiSd6uXjgnUWqE65qpb0VPG6E0TJAu8gYSC75JGkCoCBOI6MiTql9kZcms0lpWoXukr%2BnvuOT2K1I0%2FjHgldMD9dyDClnQA55OOF%2FnMAU9Ib8ylSUBnBYqiiXrWKFVi2JPooV5bJVrNDK3Wsl%2Blp5gLmKSqnQPSjRB7kB8r8nRPIJ0csxfp0myQsDLAmDJrEmZIjToqpclgWQ4JGPtpG3ykSIYifmfsoDvsEJdMnaWpkR9u1WDv%2BbIyW7elUwzVIyzRJJ%2FCrCRhVQUisb1mvF5yFD6eOIvyduCl7K0kyHh6pb0XxmPoOCBQRrQLdCEx6nXDVgwDaoVzm5ayp10stKlredJ23BdPZn03r2wt0IJ33mcd7zVnHiKTyhZ980qlF5UADaxtSqHVTlrV3F3N%2Ftj%2F%2F%2F3Nv6JbOgFpJrYbkOmmvhuQrRhWYSNGsoaDUUtDoKVdjXKhSqykSBcbWuTqmU79Zq7tZKdz8N6W%2BzsuypIZYKauByLX9O2tSiOCIxdXCiNLjCierURw5XjgTiio3yelCGulVA5eEJmGgZIu%2FQ%2BmUo%2FhZuaLKo8gOvxLrl9LJpNFYD2W59zqlq1WbuUbxD4jk7WO5guWlYns10w5ieNSwLcPl8PDbE3J4YHovHp3jDZ7yfW3os4fKNbMDrSk06B7pzoBMHOmGhOswBYGyMzYrnrH2u56wZ1sVknEc%2BrQGA0GHRi9arAGEBu4oQlt0Kky3S%2B7Fc6H3ZcEvXhoXpNomde7Eh3azd9tfqbyGJENzgrdBxRLy9zlzrzLWmzTVrPNY086zNtUj%2FFTCuM1fesrKpn64THTG87a%2Fj0BE8EB0Py8KhJvR%2B7ZNd07i8YIiJ5c0r5NxxyeKf%2FqLOHebCgDhGdxDdQXTzEH1haUNrct4QzZFmeUCaxuB6aJZs6Jowj%2Fbi9Qq7lDj3LwP1JG0IZLRi1DRKz0WMYLrcmQZQiqg3GQjaYXSH0U1jNNDGtj07a4xO0aUxcLbNE8Zm%2FMhNTof11%2BHL8Hwrgi0huEhuUZtASjk2DdXXiKoQYxVv3FnRHUK3woqeWRoAZ43QPgpWLmoOoHVonDBCu%2FsQBcRdvYzPV5ghbq4i3uwWiU2Pxhc5aCwPW4kzH7NkYAtGaGc7d8jcAmSejuAwgbazReYMWxrDZgiK0QOGbp%2FSSvQxy89%2FEuatD2FTt2TrOY2by%2FFqEYuQrtLgJnHUgXMHzt3icxsWn5tccS5vEJ4WLqOt19%2Fsjoq0xVGaHeD6G%2F%2F%2FG2J4h%2FZN4%2FN3FXECuExxAfB93C1ndLjc4XIbcJmDy3KjYKI1dvNJBXB4KDgCm8dX%2Bd02cEN83PiO4NhxkpMZHS53uNwdf2gVLnsu78dj%2ByUSsctSUJcBCtEGy%2BCvtuwPmvCUoFrGf%2B%2BQgILjjhD%2FSNqCKxKKcGO5J9d0DHTElQhaeT5nDrF%2FGW5kyF0H2x1sd%2BZ0Ow4TJwjTmh3C08Lo%2B%2BCIVeg%2FrhYS%2Bxy636oVjz9w4%2Bsccgjg6qClZfzGg%2Bd2dnUH0J1d3QqAvsf7nB29jJRH3ppg6JMAa%2Bxu8FJkQpU57%2FpONQ2ENuDl329vrxfF%2FJnfc4cPczgiOky5gFB2RzYkRP7FoXYiM5xmpz4RdRQT2UJSsjsuiTw9Kpr8jRnbq0YoZqTIhhUB0C7gSJ9Uz7gO7LJQ4NAdi4SvQg78JFaTV809P%2B2blxRdcSQMP3rsf%2BJWLvNJ6afsF6jS7DHtVxT2GRE%2Bl7nbRPGnLGZXDzfK0j6HEIp8TWrP7DF9IdKTLHdsronKHps2IZSrrxKsqCTHbiWlbSlZFZ9jKZJPJkpkiG4wezbR0ytEi2IfMe%2BhOLg6QTmm75QCn3Oxk5L1o7TdL%2FVyGO21uDu3QaWDQTFXHxzZg6NT3x5FQ9e096IhwSN5IcdNj8SabIY%2BBZl2aF0HTFAA04%2FxXCb5lbpGmo%2Btw6PZlKuCmjP3A6N8Al4UrhHjOlIoO25DAOMtKAVyKHXArBdQSjvA0s8iaL0KpbKHbxKlsuxGDYPUJ2pzZy02m2v2mnUhNXNCd4i6OS0ObvA%2FMY5Yp8%2FPWp%2BXMzPWCswhiuGLCIuUlH6kV4TFEMKy0IX3Hwv9m6atOD8Z0V6nTcD7apNWyEg%2BiKdWPgqZWb6IiPBnimrOYg0HmVRMKUZMhtRLB7%2BNhtgEWpZVIyTm84aY%2BVZDzG6BeskevknRKeUsqpeeShaNs%2FAbh6ZV8uksrn7e1280Tfu9aJyC38gBq6%2FOeJVxyxxIr%2FGBw8Dh5CihLQQtcwZtKc9l0Bq%2Bm%2FXbBj8xe8xG4akmgU8tRhVPJ38RFZ%2BISp0ZbEmfEScBFFnqNhFq1k5F%2F8keIzhepcO8zGhfwWMsH9Rv1iJu8TKwCd97GXioa%2B9F41TU%2BVMpe%2ByCPq%2FLj3OOIFVU7LARxd4KkDpasef46yxgyoRlmLKG7%2B51VGiYI%2FOdaUCjCRqWBb823Lo16R1Gg2w5NBcNcIMdQs80GgB2uwe%2FCLP53CHngbPDMnaMNPPDowJeTeNU8Kkuz4EGEoBa%2BV50V8kk0C1Kd4vSr0Wt6IyWo03b%2FHDAGhqjcwIsDwW1e2jjmKMIFTIiVqKxE3dxTB%2Bx82yffhxTdj652zh7zi3TtIO19WG%2Bn22BD%2FeTP4OGNQJfF3Lvg6jWh00OHalkhIXDRx3q1nm14JX24Vt3OFqButkxts6VrXdlNQ3AD%2FdlX0%2FkVICqZuN1sbjoVw9IdhhV58N2GNVtvz7jvtrm8MPd11fTOJX1Nqd6nmDBKBZuSd51BZdkE7UQp6ypPr6YNYBTbThfkD38Say1FfO7nAdmVaIzP8CwqsalfEXDyscbLopLkXR%2BuVzS%2FNGmfC6KC9gbGT1bO3zI8sGLN%2FH0oSgmvnGkgDWlL8Utn6YPPNeVEFf4TuGQqG8VLiJVzYn%2FtCp35B48swl41An4N2diLbKRDmHluLuWHoHPn3dP2zUS7qg4A4sjCpw1ULQPnScZwzh8yE41KM4YH25sP19k2yyfwReaBU%2BYMYIsPRjnDj8zY15ijnxWMcUhtTZQSxkksw0%2Bg0F0AE6YQSLxVe0yYdsxfLEotD4BpEid2U%2FRINBuMSPINpSIzEuVFqkpI5LRJPGl%2BTbyquuhDeWOUXJB3cAnBCc1%2FwE%3D%22%7D) — Browser import link.
