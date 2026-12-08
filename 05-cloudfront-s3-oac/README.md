# Static & Edge Security Architecture (Route 53 + WAF + CloudFront + S3 OAC)

![Static & Edge Security Architecture (Route 53 + WAF + CloudFront + S3 OAC)](./digram.png)

## Problem Statement

Exposing an S3 static website bucket or regional API directly to the public internet introduces security, latency, and scaling gaps:
- **Public S3 bucket exposure**: Serving static assets directly from an S3 website endpoint requires public read access, lacks native HTTPS custom-domain termination, and bypasses edge security controls.
- **Regional latency and origin load**: Serving every asset from a single region (`ap-south-1`) adds round-trip latency for distant users and drives unnecessary origin request costs.
- **Unfiltered Layer 7 attack surface**: Direct origin endpoints remain vulnerable to DDoS bursts, SQL injection, and automated bot traffic unless filtered at the edge.

Fronting both static (`Amazon S3`) and dynamic (`/api/*` via `Amazon API Gateway`) origins with **Route 53 + AWS WAF + Amazon CloudFront** and **Origin Access Control (OAC)** keeps the S3 bucket completely private while delivering sub-50ms global edge caching and unified origin routing.

## End-to-End Flow

### Global Edge Network (Anycast POPs)

1. **DNS**: An **End User** (`HTTPS Request`) resolves the custom domain via **Amazon Route 53** (`Alias DNS Resolution`) to the nearest CloudFront edge POP.
2. **Route**: Inbound HTTPS requests pass through **AWS WAF** (`DDoS & SQLi Filter`) before reaching the cache layer.
3. **Inspect**: **Amazon CloudFront** (`Edge Cache + OAC`) evaluates cache keys and path-based behaviors (`/*` vs. `/api/*`).

### AWS Region (`ap-south-1`)

4. **Origin Routing**:
   - **4A. Static (`OAC`)**: Cache misses for static assets route to **Amazon S3** (`Private Static Bucket`). CloudFront signs each origin request with **SigV4** via **Origin Access Control (OAC)**; the S3 bucket policy permits only the CloudFront service principal (`cloudfront.amazonaws.com`) scoped to the distribution ARN, blocking direct S3 URLs with `HTTP 403`.
   - **4B. `/api/*`**: Dynamic API requests are routed by path behavior to **Amazon API Gateway** (`Dynamic /api/* Origin`) with caching disabled (or short TTLs where appropriate).
5. **Invoke**: **Amazon API Gateway** invokes **AWS Lambda** (`Dynamic Compute`) to execute serverless backend logic.

```text
End User ──(1. DNS)──▶ Route 53 ──(2. Route)──▶ AWS WAF ──(3. Inspect)──▶ CloudFront (Edge Cache + OAC)
                                                                              │
                                                        ┌─────────────────────┴─────────────────────┐
                                               4A. Static (OAC)                                4B. /api/*
                                                        ▼                                           ▼
                                               Amazon S3 (Private)                         API Gateway ──(5. Invoke)──▶ AWS Lambda
                                         [SigV4 OAC Policy / Direct 403]
```

## Production Hardening & Security Guarantees

- **Zero Public S3 Exposure (`Origin Access Control`)**:
  - Enable S3 **Block Public Access** (all four settings) on the static bucket.
  - Use **OAC** (which signs requests with SigV4 and supports KMS-encrypted S3 objects and all AWS Regions) rather than legacy Origin Access Identity (OAI).
  - Restrict the S3 bucket policy with `aws:SourceArn` matching the exact CloudFront distribution ARN to prevent confused-deputy access from other distributions.
- **Edge Security & Origin Bypass Prevention**:
  - Attach managed **AWS WAF** rule groups (`AWSManagedRulesCommonRuleSet`, `AWSManagedRulesSQLiRuleSet`, and rate-based rules) directly to the CloudFront distribution so malicious traffic is dropped at Anycast POPs before hitting regional origins.
  - Lock down **API Gateway** so direct origin URLs cannot bypass CloudFront/WAF (e.g., via CloudFront custom origin header validation or WAF/authorizer checks).
- **Cache Hygiene & SPA Routing**:
  - Configure immutable long-TTL caching (`Cache-Control: max-age=31536000, immutable`) for hashed build assets and short TTLs or explicit invalidations for `index.html`.

## Key Trade-Offs

| Decision | Choice Made | Alternative | Trade-Off & Rationale |
| :--- | :--- | :--- | :--- |
| **Static Delivery & Access** | Private S3 + CloudFront **OAC** (SigV4) | Public S3 static website endpoint or legacy **OAI** | **Trade-off**: Cache invalidations propagate eventually (TTL latency) on deployments unless assets are content-hashed. **Gain**: Zero public S3 exposure, sub-50ms global Anycast delivery, origin offload, and full SSE-KMS/SigV4 compatibility (replacing legacy OAI). |
| **Unified Domain Routing** | Single CloudFront distribution routing `/*` (S3) and `/api/*` (API Gateway) | Separate `app.` and `api.` domains hitting S3 and API Gateway directly | **Trade-off**: Slightly more nuanced cache behavior configuration per path pattern. **Gain**: Same-origin requests eliminate CORS preflight overhead, and a single WAF + TLS edge protects both static and dynamic surfaces. |
| **Edge Filtering** | `AWS WAF` at CloudFront edge | Regional WAF on API Gateway only | **Trade-off**: Per-request WAF evaluation charges apply to edge traffic. **Gain**: Blocks DDoS, SQLi, and bot floods at Anycast POPs before requests ever traverse regional origins or trigger Lambda/S3 charges. |
