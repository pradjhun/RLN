#!/bin/bash
# Deploy Question Paper Generator to AWS ECS

set -e

# Configuration
AWS_REGION="${AWS_REGION:-us-east-1}"
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ECR_REPO="question-paper-generator"
ECS_CLUSTER="question-paper-cluster"
ECS_SERVICE="question-paper-service"
IMAGE_TAG="${IMAGE_TAG:-latest}"

echo "=== Deploying Question Paper Generator ==="
echo "Region: $AWS_REGION"
echo "Account: $AWS_ACCOUNT_ID"

# Step 1: Create ECR repository if not exists
echo "Creating ECR repository..."
aws ecr describe-repositories --repository-names $ECR_REPO 2>/dev/null || \
    aws ecr create-repository --repository-name $ECR_REPO --region $AWS_REGION

# Step 2: Login to ECR
echo "Logging into ECR..."
aws ecr get-login-password --region $AWS_REGION | \
    docker login --username AWS --password-stdin $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com

# Step 3: Build and push Docker image
echo "Building Docker image..."
docker build -t $ECR_REPO:$IMAGE_TAG .

echo "Tagging image..."
docker tag $ECR_REPO:$IMAGE_TAG $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$ECR_REPO:$IMAGE_TAG

echo "Pushing to ECR..."
docker push $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$ECR_REPO:$IMAGE_TAG

# Step 4: Update task definition
echo "Updating task definition..."
sed -e "s/ACCOUNT_ID/$AWS_ACCOUNT_ID/g" \
    -e "s/REGION/$AWS_REGION/g" \
    deploy/ecs-task-definition.json > /tmp/task-def.json

aws ecs register-task-definition --cli-input-json file:///tmp/task-def.json

# Step 5: Update ECS service
echo "Updating ECS service..."
aws ecs update-service \
    --cluster $ECS_CLUSTER \
    --service $ECS_SERVICE \
    --task-definition question-paper-generator \
    --force-new-deployment

echo "=== Deployment initiated ==="
echo "Monitor at: https://$AWS_REGION.console.aws.amazon.com/ecs/home?region=$AWS_REGION#/clusters/$ECS_CLUSTER/services/$ECS_SERVICE"
