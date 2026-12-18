# AWS Amplify Gen 2 AI Notes (`codebase`)

Full-stack TypeScript **AWS Amplify Gen 2** reference application combining **Amazon Cognito** email login, **AWS AppSync** GraphQL API + **Amazon DynamoDB** (`Note` model with `allow.owner()`), an **AWS Lambda** custom `summarize` query (ready for **Amazon Bedrock** `InvokeModel`), and a **React + Vite** UI.

## Project Layout

```text
codebase/
├── .gitignore
├── README.md
├── amplify.yml                    # Amplify Hosting CI/CD spec (ampx pipeline-deploy)
├── index.html
├── package.json
├── tsconfig.json
├── vite.config.ts
├── amplify/
│   ├── backend.ts                 # Registers auth + data + optional Bedrock IAM policy
│   ├── package.json               # {"type": "module"}
│   ├── auth/
│   │   └── resource.ts            # defineAuth({ loginWith: { email: true } })
│   └── data/
│       ├── resource.ts            # Note model + summarize query -> Lambda
│       └── summarize/
│           └── handler.ts         # Schema['summarize']['functionHandler']
└── src/
    ├── main.tsx                   # Amplify.configure() + React root
    ├── App.tsx                    # Authenticator + Note CRUD + client.queries.summarize()
    └── vite-env.d.ts
```

## Quick Start (Local Cloud Sandbox)

Prerequisites: **Node.js >= 20** and configured **AWS credentials** (`aws configure` or SSO profile).

```bash
cd 15-aws-amplify/codebase
npm install

# Deploy a personal cloud sandbox (Cognito + AppSync + DynamoDB + Lambda)
# Generates amplify_outputs.json locally (gitignored)
npx ampx sandbox
```

In a second terminal, start the React frontend:

```bash
cd 15-aws-amplify/codebase
npm run dev
```

## Deploying to AWS Amplify Hosting (CI/CD)

1. Push this repository to GitHub.
2. Connect the repository in the **AWS Amplify Console** and set the app root directory to `15-aws-amplify/codebase`.
3. Amplify uses [`amplify.yml`](./amplify.yml) to deploy backend resources via `npx ampx pipeline-deploy` and host the built `dist/` bundle on the global CDN.

## Enabling Amazon Bedrock in `handler.ts`

[`amplify/backend.ts`](./amplify/backend.ts) already attaches a least-privilege `bedrock:InvokeModel` IAM policy to the `summarize` Lambda role. To call Bedrock directly inside [`amplify/data/summarize/handler.ts`](./amplify/data/summarize/handler.ts), install `@aws-sdk/client-bedrock-runtime` and invoke `BedrockRuntimeClient.send(new InvokeModelCommand(...))`.
