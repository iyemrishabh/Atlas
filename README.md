# Atlas

**Multi-LOB deployment orchestration platform for AWS.**

Atlas automates infrastructure deployment across multiple AWS accounts for multiple Lines of Business (LOBs). When a LOB registers a new account, Atlas automatically deploys all of that LOB's infrastructure components — resolving dependencies, orchestrating across environments and regions, and tracking every deployment target.

## Key Features

- **Account Registry** — LOBs register their AWS accounts via API. Only registered accounts receive deployments.
- **Component Catalog** — LOBs register their infrastructure repos (CloudFormation templates). Add, update, or retire at any time.
- **Dependency Resolution** — Automatically resolves inter-component dependencies using DAG-based topological sorting.
- **Event-Driven Onboarding** — Registering a new account triggers automatic deployment of all LOB components across all environments and regions.
- **LOB Isolation** — Each LOB's data, deployments, and API access are fully isolated. One LOB's failure cannot affect another.
- **Deployment Matrix** — Every deployment is tracked at the granular level: `component × account × environment × region`.

## Architecture

| Layer | AWS Service |
|-------|-------------|
| API | Amazon API Gateway (REST) |
| Compute | AWS Lambda |
| Workflow | AWS Step Functions |
| Events | Amazon EventBridge |
| State | Amazon DynamoDB |
| Execution | AWS CloudFormation |

## Prerequisites

Before deploying Atlas, ensure you have the following:

### AWS Account

Atlas is designed and tested using an AWS **Pay-As-You-Go** account.

#### Recommended Setup

- AWS Pay-As-You-Go Account
- AWS Organizations enabled
- IAM Identity Center enabled
- Four AWS accounts:
  - Management
  - ENG
  - TEST
  - PROD

> **Note**
> Atlas follows an enterprise multi-account architecture. Creating or joining an AWS Organization may affect Free Tier eligibility according to AWS's current policies. This project assumes a pay-as-you-go billing model.

### Estimated Cost

Atlas is designed to minimize AWS costs by using serverless services wherever possible.

Primary AWS services used include:

- AWS Organizations
- IAM Identity Center
- CloudFormation
- Lambda
- API Gateway
- EventBridge
- DynamoDB
- S3
- CloudWatch
- Systems Manager Parameter Store

For development and demonstrations, resources can be deleted after use to minimize ongoing costs.

### Cost Recommendation

Before deploying Atlas, create:

- AWS Budget ($5–$10/month)
- AWS Cost Anomaly Detection
- Billing Alerts

## Quick Start

```bash
# Install dependencies
make install-dev

# Run tests
make test

# Lint & type check
make lint
make type-check

# Run all checks
make check
```

## Project Structure

```
src/atlas/
├── models/          # Domain models (Lob, Account, Component, Deployment, etc.)
├── registry/        # LOB management, Account Registry, Component Catalog
├── api/             # API Gateway Lambda handlers
├── manifests/       # YAML manifest parser & schema validation
├── planner/         # Dependency resolver (DAG) & phase planner
├── orchestrator/    # Step Functions workflow interface
├── engine/          # CloudFormation execution engine
├── state/           # DynamoDB state management
├── events/          # EventBridge publishing & triggers
└── common/          # Exceptions, logging, config
```

## License

MIT
