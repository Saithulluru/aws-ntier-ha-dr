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


![Architecture](docs/architecture.jpeg)

---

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
```mermaid
flowchart TD

%% ===== Styles (clean + sexy) =====
classDef primary fill:#FFE5E5,stroke:#FF4D4D,stroke-width:2px,color:#111;
classDef global  fill:#E8F0FF,stroke:#4D79FF,stroke-width:2px,color:#111;
classDef dr      fill:#E8FFE8,stroke:#33CC66,stroke-width:2px,color:#111;
classDef action  fill:#FFF4E6,stroke:#FFB84D,stroke-width:2px,color:#111;

%% ===== Flow =====
A["US /ready fails"]:::primary --> B["Route 53 Health Check = UNHEALTHY"]:::global

B --> C["Route 53 Failover → EU API"]:::global
B --> D["Alarm → SNS → EU DR Lambda"]:::global

D --> E["Start Step Functions (DB Promotion)"]:::dr
E --> F["Promote EU replica + wait until available"]:::action
F --> G["Update SSM: /db/writer-endpoint"]:::action

G --> H{"EU /ready OK?"}:::dr
H -- "Yes" --> I["✅ EU API serves traffic\nEU Lambda writes to EU writer"]:::dr
H -- "No" --> F
```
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
```

----
## CI/CD Workflow (GitHub → CodePipeline)

This project uses CI/CD so deployments are repeatable and safe.

Flow:
	1.	Code is pushed to GitHub (feature branch)
	2.	Pull Request is created
	3.	PR is reviewed and merged into main
	4.	CodePipeline triggers automatically
	5.	CodeBuild runs packaging + deployment buildspecs
	6.	CloudFormation creates/updates stacks in both regions

⸻

## Pipeline Stages (What each stage does)

### Stage 1 — Source (GitHub)
	•	Pulls latest code from main branch
	•	Triggers pipeline on merge/commit

### Stage 2 — Package (CodeBuild)

File used: buildspec-package.yml

What it does:
	•	Packages nested templates for both regions:
	•	packaged-primary.yaml
	•	packaged-secondary.yaml
	•	Uploads templates to the respective S3 template buckets

### Stage 3 — Deploy (CodeBuild)

File used: buildspec-deploy.yml

What it does (order matters):
	1.	Deploy Secondary first (standby)
	2.	Read outputs (secondary bucket ARN)
	3.	Deploy Primary with replication destination info
	4.	Read outputs (replication role ARN + DB ARN)
	5.	Update Secondary so its bucket policy allows replication role access

### Stage 4 — Frontend Upload (optional)

File used: buildspec-frontend.yml

What it does:
	•	Uploads index.html, app.js, style.css to S3
	•	Ensures frontend is always deployed after infra changes

Note: I initially uploaded frontend manually through the console for learning, then automated it after.

⸻

## Directory Structure

```
├── cfn/
│   ├── main-stack.yml
│   ├── vpc.yml
│   ├── rds-SCm.yml
│   ├── visitor-insert-lambda.yml
│   ├── HTTP+API-v2-stack.yaml
│   └── s3+OAC+CF-stack.yml
├── app/
│   ├── index.html
│   ├── app.js
│   └── style.css
├── buildspec-package.yml
├── buildspec-deploy.yml
└── buildspec-frontend.yml
```
⸻

## Step-by-Step Build Guide

### Step 1: Deploy baseline infra (VPC, RDS, Lambda, API)
	•	CloudFormation deploys in both regions
	•	Lambda runs in private subnets and connects to DB via security groups

### Step 2: Enable RDS cross-region replica
	•	Primary DB is created in us-east-1
	•	Cross-region replica is created in eu-west-2

### Step 3: Enable Secrets Manager replication
	•	DB secret created in primary
	•	replicated to secondary so DR Lambda can authenticate

### Step 4: Configure SSM endpoint switch parameter

Create in both regions:
	•	/db/writer-endpoint
	•	US value = US writer endpoint
	•	EU value = EU replica endpoint initially

### Step 5: Configure Route 53 Failover for API

Record: api.checksnap.info
	•	Primary record → US API Gateway custom domain + /ready health check
	•	Secondary record → EU API Gateway custom domain + /ready health check

### Step 6: Configure CloudWatch Alarm + SNS
	•	Alarm triggers when /ready fails
	•	Alarm publishes to SNS topic

### Step 7: Create EU Lambda Trigger + Step Functions
	•	SNS subscription triggers EU Lambda
	•	EU Lambda starts Step Function execution
	•	Step Function promotes DB + updates SSM endpoint

⸻

## Manual Console Steps (Learning Hands-on)

Even after CI/CD was working, I also did console steps on purpose to build confidence:

Upload Frontend to S3 (first time)
	•	Upload index.html, style.css, app.js
	•	Confirm CloudFront is serving latest version


## Create DB Table
Table used by the visitor registration flow:
```

CREATE TABLE IF NOT EXISTS VISITOR_LOG (
  ID INT NOT NULL AUTO_INCREMENT,
  CHECK_IN_TIME TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  IP_ADDRESS VARCHAR(45),
  CITY_NAME VARCHAR(100),
  STATE VARCHAR(100),
  COUNTRY VARCHAR(100),
  PRIMARY KEY (ID)
);
```
## Testing & Validation

### Test 1: Normal operation
	•	https://api.checksnap.info/ready → 200
	•	https://api.checksnap.info/register → inserts a row into MySQL

### Test 2: Simulate Primary DB failure

Temporarily block DB port 3306 from Lambda security group (US).
Confirm:
	•	/ready becomes unhealthy
	•	Route 53 routes API to EU
	•	Alarm triggers SNS
	•	EU Lambda starts Step Function
	•	EU replica promotes to writer
	•	EU /db/writer-endpoint is updated
	•	/ready returns 200 in EU and /register writes successfully

⸻

## Troubleshooting

Common issues:
	•	Lambda missing permissions:
	•	ssm:GetParameter
	•	secretsmanager:GetSecretValue
	•	Lambda cannot reach DB:
	•	DB SG must allow Lambda SG on 3306
	•	Lambda must be in private subnets inside VPC
	•	Packaging issues:
	•	TemplateURL paths mismatch
	•	CloudFront access issues:
	•	OAC bucket policy must allow CloudFront distribution to read the bucket

⸻

## Security & Governance Notes (Org/SCP/SSO)

### AWS Organization + SCP Guardrails

I set up an AWS Organization and used SCP guardrails to:
	•	restrict dangerous actions at account level
	•	keep environments isolated for billing and auditing
	•	enforce security baselines (deny public S3, deny disabling logging, etc.)

### AWS SSO (IAM Identity Center)
	•	Created SSO users and groups
	•	Built permission sets for dev account access
	•	Used permission sets to limit/enable services cleanly
	•	Improved auditability and access control compared to long-lived IAM users

⸻

## Cost Notes

Costs can come from:
	•	RDS running 24/7 + cross-region replication
	•	NAT gateways (if used)
	•	CloudFront requests
	•	Route 53 health checks
	•	Cross-region S3 replication data transfer

⸻

## Cleanup

Delete in order:
	•	CloudFront distribution
	•	API Gateway custom domains + stages
	•	Lambdas
	•	Step Functions
	•	SNS + CloudWatch alarms
	•	Route 53 health checks + failover records
	•	RDS primary + replica
	•	S3 buckets (disable replication first)
	•	VPC/NAT/EIPs
	•	CodePipeline + CodeBuild resources

⸻

## Conclusion

This project demonstrates a realistic DR architecture using AWS managed services:
	•	DNS failover with Route 53
	•	database promotion using Step Functions
	•	dynamic endpoint switching using SSM
	•	and fully event-driven automation using CloudWatch + SNS + Lambda

Feel free to open an issue or reach out if you want to discuss improvements or extensions.
