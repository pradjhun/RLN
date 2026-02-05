# AWS Deployment Guide

## Architecture Options

### Option 1: ECS Fargate (Recommended)
Best for: Production workloads with auto-scaling

```
[ALB] → [ECS Fargate] → [Bedrock]
              ↓
           [EFS]
```

**Estimated Cost:** ~$30-50/month (low traffic)

### Option 2: App Runner
Best for: Simple deployments, minimal config

```
[App Runner] → [Bedrock]
```

**Estimated Cost:** ~$25/month (low traffic)

### Option 3: EKS
Best for: Kubernetes-native teams, complex orchestration

---

## Quick Start: ECS Fargate

### Prerequisites
- AWS CLI configured
- Docker installed
- IAM permissions for ECS, ECR, Bedrock

### Step 1: Create IAM Role

```bash
# Create task role
aws iam create-role \
    --role-name questionPaperGeneratorRole \
    --assume-role-policy-document '{
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Principal": {"Service": "ecs-tasks.amazonaws.com"},
            "Action": "sts:AssumeRole"
        }]
    }'

# Attach Bedrock policy
aws iam put-role-policy \
    --role-name questionPaperGeneratorRole \
    --policy-name BedrockAccess \
    --policy-document file://deploy/iam-policy.json
```

### Step 2: Create EFS (for persistent storage)

```bash
# Create file system
aws efs create-file-system \
    --performance-mode generalPurpose \
    --throughput-mode bursting \
    --tags Key=Name,Value=question-paper-data

# Note the FileSystemId for task definition
```

### Step 3: Create ECS Cluster

```bash
aws ecs create-cluster --cluster-name question-paper-cluster
```

### Step 4: Deploy

```bash
chmod +x deploy/deploy.sh
./deploy/deploy.sh
```

---

## Quick Start: App Runner

### Step 1: Create App Runner Service

```bash
aws apprunner create-service \
    --service-name question-paper-generator \
    --source-configuration '{
        "ImageRepository": {
            "ImageIdentifier": "ACCOUNT_ID.dkr.ecr.REGION.amazonaws.com/question-paper-generator:latest",
            "ImageRepositoryType": "ECR",
            "ImageConfiguration": {
                "Port": "8000",
                "RuntimeEnvironmentVariables": {
                    "AWS_REGION": "us-east-1"
                }
            }
        },
        "AutoDeploymentsEnabled": true
    }' \
    --instance-configuration '{
        "Cpu": "1024",
        "Memory": "2048",
        "InstanceRoleArn": "arn:aws:iam::ACCOUNT_ID:role/questionPaperGeneratorRole"
    }'
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check |
| POST | `/books/upload` | Upload book (multipart) |
| GET | `/books` | List books |
| GET | `/books/{id}` | Get book details |
| DELETE | `/books/{id}` | Delete book |
| POST | `/generate` | Start async generation |
| GET | `/generate/{job_id}` | Get job status |
| POST | `/generate/sync` | Sync generation |

---

## Example API Usage

### Upload a book
```bash
curl -X POST "https://your-api.com/books/upload" \
    -F "file=@textbook.pdf" \
    -F "title=Machine Learning Fundamentals"
```

### Generate questions
```bash
curl -X POST "https://your-api.com/generate/sync" \
    -H "Content-Type: application/json" \
    -d '{
        "book_id": "abc123",
        "chapter_ids": ["ch1", "ch2"],
        "question_count": 10,
        "difficulty": "medium",
        "question_types": ["multiple_choice", "short_answer"]
    }'
```

---

## Cost Optimization

1. **Use Fargate Spot** for non-critical workloads (70% savings)
2. **Scale to zero** with App Runner during idle periods
3. **Use Nova Lite** instead of Nova Pro for simple content
4. **Cache generated questions** to avoid regeneration

---

## Security Best Practices

1. Enable VPC endpoints for Bedrock (no internet egress)
2. Use Secrets Manager for any API keys
3. Enable CloudTrail for audit logging
4. Use WAF with API Gateway/ALB
5. Enable encryption at rest (EFS, logs)
