# aws-ntier-ha-dr
Design and deploy a highly available N-tier AWS application using CloudFormation, featuring a static web frontend, API Gateway, Lambda, and MySQL RDS with cross-region disaster recovery.


# N-Tier High Availability & Disaster Recovery Web Application (AWS)

This project demonstrates a **multi-region N-tier (3-tier) High Availability + Disaster Recovery architecture on AWS** with:

- **DNS failover (Route 53)**
- **CloudFront + S3 for global frontend delivery**
- **Cross-region replication**
  - **S3 CRR (static site)**
  - **RDS cross-region replica (MySQL)**
  - **Secrets Manager secret replication**
- **Automated DB promotion (via Step Functions)**
- **Dynamic DB endpoint switching (SSM Parameter Store)**
- **Event-driven orchestration (CloudWatch → SNS → Lambda → Step Functions)**
- **CI/CD automation (GitHub → CodePipeline → CodeBuild → CloudFormation)**
- **Governed AWS setup (AWS Organization + SCP guardrails + SSO + Permission Sets)**

---

## Architecture Overview

**N-tier (3-tier) layers:**
- **Presentation Tier:** CloudFront + S3 (static site)
- **Application Tier:** API Gateway + Lambda (`/register`, `/ready`)
- **Data Tier:** RDS MySQL (primary + cross-region read replica)

**Primary Region:** `us-east-1`  
**Secondary Region (DR):** `eu-west-2`

**Key idea:**  
The frontend always calls the same API domain (example):  
`https://api.checksnap.info/register`

Route 53 decides whether it resolves to:
- **Primary API Gateway (US)**
- or **Secondary API Gateway (EU)** if primary becomes unhealthy.

---

## Diagram

> Add your diagram image to the repo (example: `/docs/architecture.png`) and reference it here:

![Architecture](docs/architecture.png)

---

## Friendly Introduction (10–20 seconds)

**Goal:**  
We built this project so users can still access the website and submit requests **even if a region goes down**.

We do that by:
- hosting the frontend behind **CloudFront**
- replicating S3 + RDS + Secrets across regions
- and using **Route 53 failover + an event-driven workflow** to promote the DR database and switch endpoints automatically.

---

## Table of Contents

- [Architecture Overview](#architecture-overview)
- [Key Components](#key-components)
- [How Traffic Flows](#how-traffic-flows)
- [Health Checks Strategy](#health-checks-strategy)
- [Event-Driven Failover Workflow](#event-driven-failover-workflow)
- [CI/CD Workflow (GitHub → CodePipeline)](#cicd-workflow-github--codepipeline)
- [Pipeline Stages (What each stage does)](#pipeline-stages-what-each-stage-does)
- [Directory Structure](#directory-structure)
- [Step-by-Step Build Guide](#step-by-step-build-guide)
- [Manual Console Steps (Learning Hands-on)](#manual-console-steps-learning-hands-on)
- [Testing & Validation](#testing--validation)
- [Troubleshooting](#troubleshooting)
- [Security & Governance Notes (Org/SCP/SSO)](#security--governance-notes-orgscpsso)
- [Cost Notes](#cost-notes)
- [Cleanup](#cleanup)
- [Conclusion](#conclusion)

---

## Key Components

### Frontend / Delivery
- **CloudFront**: global edge caching, serves frontend fast worldwide
- **S3 (US + EU)**: stores the static site (`index.html`, `app.js`, `style.css`)
- **S3 Cross-Region Replication (CRR)**: keeps EU bucket synced with US bucket

### API / Compute
- **API Gateway (US + EU)**: endpoints `/register`, `/ready`
- **Lambda (US + EU)**:
  - `/register`: writes visitor check-in to MySQL
  - `/ready`: readiness check (confirms DB connectivity)

### Database / Secrets / Endpoint Switching
- **RDS MySQL**:
  - US writer (primary)
  - EU cross-region read replica (promoted during failover)
- **Secrets Manager (replicated)**:
  - stores DB username/password
  - replicated to DR region for continuity
- **SSM Parameter Store**:
  - `/db/writer-endpoint` = current active writer DB endpoint
  - Lambda reads this so it always knows where the active writer is

### Event-driven Automation
- **CloudWatch Alarm**: triggers when `/ready` fails
- **SNS Topic**: publishes the alarm event
- **EU Lambda Trigger**: starts Step Function execution in DR region
- **Step Functions (EU)**:
  - promote read replica
  - wait until available
  - update SSM writer endpoint to the new EU writer

---

## How Traffic Flows

### Normal Operation (Primary healthy)
1. User opens `www.checksnap.info`
2. CloudFront serves static site from **Primary S3 bucket**
3. `app.js` calls API: `https://api.checksnap.info/register`
4. Route 53 resolves `api.checksnap.info` → **US API Gateway**
5. US Lambda reads:
   - secret from Secrets Manager
   - endpoint from SSM `/db/writer-endpoint`
6. US Lambda writes into **US RDS writer**

---

## Health Checks Strategy

Two concepts:

### `/health` (basic)
Confirms Lambda/API is alive.

### `/ready` (real readiness)
Confirms Lambda can reach DB using:
- SSM endpoint
- Secrets Manager credentials

✅ Route 53 failover should use **/ready** because it reflects the ability to serve real write traffic.

---

## Event-Driven Failover Workflow

**When the primary region becomes unhealthy (US `/ready` fails):**

1. Route 53 health check becomes unhealthy  
2. Route 53 failover routes `api.checksnap.info` → **EU API Gateway**
3. CloudWatch Alarm triggers based on `/ready` failure
4. Alarm publishes to SNS
5. SNS triggers the DR Lambda
6. DR Lambda starts Step Functions execution
7. Step Functions:
   - Promotes EU RDS read replica → writer
   - Waits until DB is `available`
   - Updates SSM `/db/writer-endpoint` to the new EU writer endpoint

Result:
✅ API traffic is routed to EU  
✅ EU Lambda now writes to EU promoted DB  
✅ Frontend still works because S3 content already exists in EU via replication

---

## Step Functions Definition (EU)

```json
{
  "Comment": "Promote EU read replica to writer and update SSM writer endpoint",
  "StartAt": "PromoteReadReplica",
  "States": {
    "PromoteReadReplica": {
      "Type": "Task",
      "Resource": "arn:aws:states:::aws-sdk:rds:promoteReadReplica",
      "Parameters": {
        "DbInstanceIdentifier": "visitor-app-dev-mysql-replica-eu-west-2"
      },
      "ResultPath": "$.promote",
      "Next": "Wait30s"
    },
    "Wait30s": {
      "Type": "Wait",
      "Seconds": 30,
      "Next": "DescribeDB"
    },
    "DescribeDB": {
      "Type": "Task",
      "Resource": "arn:aws:states:::aws-sdk:rds:describeDBInstances",
      "Parameters": {
        "DbInstanceIdentifier": "visitor-app-dev-mysql-replica-eu-west-2"
      },
      "ResultPath": "$.db",
      "Next": "IsDBAvailable"
    },
    "IsDBAvailable": {
      "Type": "Choice",
      "Choices": [
        {
          "Variable": "$.db.DBInstances[0].DBInstanceStatus",
          "StringEquals": "available",
          "Next": "PutSSMWriterEndpoint"
        }
      ],
      "Default": "Wait30s"
    },
    "PutSSMWriterEndpoint": {
      "Type": "Task",
      "Resource": "arn:aws:states:::aws-sdk:ssm:putParameter",
      "Parameters": {
        "Name": "/db/writer-endpoint",
        "Type": "String",
        "Overwrite": true,
        "Value.$": "$.db.DBInstances[0].Endpoint.Address"
      },
      "ResultPath": "$.ssm",
      "Next": "Success"
    },
    "Success": { "Type": "Succeed" }
  }
}
