# Scaling Architecture for 5000 Concurrent Users

## Executive Summary

To support 5000 concurrent users, the application needs significant architectural changes:
- Replace in-memory storage with distributed systems
- Add message queuing for async processing
- Implement caching to reduce LLM calls
- Enable horizontal auto-scaling
- Add proper monitoring and rate limiting

## Current vs Target Architecture

| Component | Current | Target (5000 users) |
|-----------|---------|---------------------|
| Compute | 1 ECS Task (2 vCPU) | 10-50 ECS Tasks (auto-scaling) |
| Job Storage | In-memory dict | DynamoDB |
| Book Metadata | Local JSON files | DynamoDB |
| Book Content | S3 + Local cache | S3 only (no local) |
| Caching | None | ElastiCache Redis |
| Queue | None | SQS for async jobs |
| CDN | None | CloudFront |
| Rate Limiting | None | API Gateway + WAF |

## Estimated AWS Costs (Monthly)

| Service | Configuration | Est. Cost |
|---------|--------------|-----------|
| ECS Fargate | 20 tasks avg (2 vCPU, 4GB) | $800-1200 |
| DynamoDB | On-demand, ~10M requests | $50-100 |
| ElastiCache Redis | cache.r6g.large | $200-300 |
| SQS | ~5M messages | $5-10 |
| S3 | 100GB + requests | $20-50 |
| ALB | + data transfer | $50-100 |
| CloudFront | 1TB transfer | $100-150 |
| Bedrock (Nova Pro) | ~500K requests | $2000-5000 |
| **Total** | | **$3,200-7,000/month** |

## Code Modifications Required

### 1. Replace In-Memory Job Storage with DynamoDB

```python
# src/storage/job_store.py (NEW FILE)
import boto3
from datetime import datetime
from typing import Optional, Dict, Any

class DynamoDBJobStore:
    """DynamoDB-backed job storage for distributed systems."""
    
    def __init__(self, table_name: str = "question-paper-jobs"):
        self.table_name = table_name
        self.dynamodb = boto3.resource('dynamodb')
        self.table = self.dynamodb.Table(table_name)
    
    def create_job(self, job_id: str, user_id: str, book_id: str, 
                   params: dict) -> dict:
        """Create a new job in DynamoDB."""
        item = {
            'job_id': job_id,
            'user_id': user_id,
            'book_id': book_id,
            'params': params,
            'status': 'pending',
            'progress': 0.0,
            'created_at': datetime.utcnow().isoformat(),
            'updated_at': datetime.utcnow().isoformat(),
            'ttl': int((datetime.utcnow().timestamp()) + 86400 * 7)  # 7 days
        }
        self.table.put_item(Item=item)
        return item
    
    def update_job(self, job_id: str, status: str, progress: float,
                   result: Optional[dict] = None, error: Optional[str] = None):
        """Update job status and progress."""
        update_expr = "SET #status = :status, progress = :progress, updated_at = :updated"
        expr_values = {
            ':status': status,
            ':progress': progress,
            ':updated': datetime.utcnow().isoformat()
        }
        expr_names = {'#status': 'status'}
        
        if result:
            update_expr += ", #result = :result"
            expr_values[':result'] = result
            expr_names['#result'] = 'result'
        
        if error:
            update_expr += ", error = :error"
            expr_values[':error'] = error
        
        self.table.update_item(
            Key={'job_id': job_id},
            UpdateExpression=update_expr,
            ExpressionAttributeValues=expr_values,
            ExpressionAttributeNames=expr_names
        )
    
    def get_job(self, job_id: str) -> Optional[dict]:
        """Get job by ID."""
        response = self.table.get_item(Key={'job_id': job_id})
        return response.get('Item')
    
    def list_user_jobs(self, user_id: str, limit: int = 20) -> list:
        """List jobs for a user."""
        response = self.table.query(
            IndexName='user-id-index',
            KeyConditionExpression='user_id = :uid',
            ExpressionAttributeValues={':uid': user_id},
            Limit=limit,
            ScanIndexForward=False  # Newest first
        )
        return response.get('Items', [])
```

### 2. Add Redis Caching for LLM Responses

```python
# src/utils/cache.py (NEW FILE)
import redis
import json
import hashlib
from typing import Optional, Any

class RedisCache:
    """Redis cache for LLM responses and frequently accessed data."""
    
    def __init__(self, host: str = "localhost", port: int = 6379):
        self.redis = redis.Redis(
            host=host, 
            port=port, 
            decode_responses=True,
            socket_connect_timeout=5
        )
    
    def _hash_key(self, prefix: str, content: str) -> str:
        """Create a hash key for content."""
        content_hash = hashlib.sha256(content.encode()).hexdigest()[:16]
        return f"{prefix}:{content_hash}"
    
    def get_concepts(self, chunk_content: str) -> Optional[list]:
        """Get cached concepts for a chunk."""
        key = self._hash_key("concepts", chunk_content)
        data = self.redis.get(key)
        return json.loads(data) if data else None
    
    def set_concepts(self, chunk_content: str, concepts: list, ttl: int = 86400):
        """Cache concepts for a chunk (24 hour TTL)."""
        key = self._hash_key("concepts", chunk_content)
        self.redis.setex(key, ttl, json.dumps(concepts))
    
    def get_questions(self, concept_hash: str, qtype: str, difficulty: str) -> Optional[list]:
        """Get cached questions for a concept."""
        key = f"questions:{concept_hash}:{qtype}:{difficulty}"
        data = self.redis.get(key)
        return json.loads(data) if data else None
    
    def set_questions(self, concept_hash: str, qtype: str, difficulty: str, 
                      questions: list, ttl: int = 3600):
        """Cache questions (1 hour TTL - shorter for variety)."""
        key = f"questions:{concept_hash}:{qtype}:{difficulty}"
        self.redis.setex(key, ttl, json.dumps(questions))
    
    def get_chapters(self, book_id: str) -> Optional[list]:
        """Get cached chapter detection results."""
        key = f"chapters:{book_id}"
        data = self.redis.get(key)
        return json.loads(data) if data else None
    
    def set_chapters(self, book_id: str, chapters: list, ttl: int = 86400):
        """Cache chapter detection (24 hour TTL)."""
        key = f"chapters:{book_id}"
        self.redis.setex(key, ttl, json.dumps(chapters))
```

### 3. Add SQS Queue for Async Processing

```python
# src/utils/queue.py (NEW FILE)
import boto3
import json
from typing import Optional

class SQSQueue:
    """SQS queue for async job processing."""
    
    def __init__(self, queue_url: str):
        self.sqs = boto3.client('sqs')
        self.queue_url = queue_url
    
    def enqueue_job(self, job_id: str, book_id: str, chapter_ids: list,
                    params: dict, user_id: str) -> str:
        """Add a job to the queue."""
        message = {
            'job_id': job_id,
            'book_id': book_id,
            'chapter_ids': chapter_ids,
            'params': params,
            'user_id': user_id
        }
        response = self.sqs.send_message(
            QueueUrl=self.queue_url,
            MessageBody=json.dumps(message),
            MessageGroupId=user_id,  # FIFO queue - process user jobs in order
            MessageDeduplicationId=job_id
        )
        return response['MessageId']
    
    def receive_jobs(self, max_messages: int = 10, wait_time: int = 20) -> list:
        """Receive jobs from queue (long polling)."""
        response = self.sqs.receive_message(
            QueueUrl=self.queue_url,
            MaxNumberOfMessages=max_messages,
            WaitTimeSeconds=wait_time,
            AttributeNames=['All']
        )
        return response.get('Messages', [])
    
    def delete_message(self, receipt_handle: str):
        """Delete processed message from queue."""
        self.sqs.delete_message(
            QueueUrl=self.queue_url,
            ReceiptHandle=receipt_handle
        )
```

### 4. Updated API with Rate Limiting and Async Processing

```python
# src/api/main.py (MODIFIED)
import os
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter
from slowapi.util import get_remote_address

# Rate limiting
limiter = Limiter(key_func=get_remote_address)
app = FastAPI()
app.state.limiter = limiter

# Environment-based configuration
REDIS_HOST = os.environ.get("REDIS_HOST", "localhost")
DYNAMODB_TABLE = os.environ.get("DYNAMODB_TABLE", "question-paper-jobs")
SQS_QUEUE_URL = os.environ.get("SQS_QUEUE_URL", "")

# Initialize distributed services
from src.storage.job_store import DynamoDBJobStore
from src.utils.cache import RedisCache
from src.utils.queue import SQSQueue

job_store = DynamoDBJobStore(table_name=DYNAMODB_TABLE)
cache = RedisCache(host=REDIS_HOST)
queue = SQSQueue(queue_url=SQS_QUEUE_URL) if SQS_QUEUE_URL else None

@app.post("/generate")
@limiter.limit("10/minute")  # Rate limit: 10 requests per minute per IP
async def generate_questions(request: Request, gen_request: GenerateRequest):
    """Queue a question generation job."""
    job_id = str(uuid.uuid4())
    
    # Create job in DynamoDB
    job_store.create_job(
        job_id=job_id,
        user_id=gen_request.user_id or "default",
        book_id=gen_request.book_id,
        params=gen_request.dict()
    )
    
    # Queue for async processing
    if queue:
        queue.enqueue_job(
            job_id=job_id,
            book_id=gen_request.book_id,
            chapter_ids=gen_request.chapter_ids,
            params=gen_request.dict(),
            user_id=gen_request.user_id or "default"
        )
    
    return {"job_id": job_id, "status": "queued"}

@app.get("/generate/{job_id}")
@limiter.limit("60/minute")
async def get_job_status(request: Request, job_id: str):
    """Get job status from DynamoDB."""
    job = job_store.get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job
```

### 5. Worker Process for Queue Processing

```python
# src/worker.py (NEW FILE)
"""Background worker for processing generation jobs from SQS."""
import os
import json
import logging
from src.utils.queue import SQSQueue
from src.storage.job_store import DynamoDBJobStore
from src.application.generation_orchestrator import GenerationOrchestrator
from src.models.question import GenerationParams

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def process_job(message: dict, job_store: DynamoDBJobStore, 
                orchestrator: GenerationOrchestrator):
    """Process a single job from the queue."""
    body = json.loads(message['Body'])
    job_id = body['job_id']
    
    try:
        # Update status to processing
        job_store.update_job(job_id, status='processing', progress=0.1)
        
        # Build params
        params = GenerationParams(
            difficulty_levels=[body['params'].get('difficulty', 'medium')],
            question_types=body['params'].get('question_types', ['multiple_choice']),
            total_count=body['params'].get('question_count', 10)
        )
        
        # Generate questions
        def progress_callback(progress):
            job_store.update_job(job_id, status='processing', progress=progress)
        
        paper = orchestrator.generate_question_paper(
            book_id=body['book_id'],
            chapter_ids=body['chapter_ids'],
            params=params,
            progress_callback=progress_callback
        )
        
        # Update with result
        job_store.update_job(
            job_id, 
            status='completed', 
            progress=1.0,
            result={'total_questions': paper.metadata.total_questions}
        )
        
    except Exception as e:
        logger.error(f"Job {job_id} failed: {e}")
        job_store.update_job(job_id, status='failed', progress=0, error=str(e))

def main():
    """Main worker loop."""
    queue_url = os.environ.get("SQS_QUEUE_URL")
    queue = SQSQueue(queue_url)
    job_store = DynamoDBJobStore()
    orchestrator = GenerationOrchestrator()
    
    logger.info("Worker started, polling for jobs...")
    
    while True:
        messages = queue.receive_jobs(max_messages=1, wait_time=20)
        
        for message in messages:
            logger.info(f"Processing message: {message['MessageId']}")
            process_job(message, job_store, orchestrator)
            queue.delete_message(message['ReceiptHandle'])

if __name__ == "__main__":
    main()
```

## Infrastructure as Code (Terraform)

```hcl
# infrastructure/main.tf

# DynamoDB Table for Jobs
resource "aws_dynamodb_table" "jobs" {
  name           = "question-paper-jobs"
  billing_mode   = "PAY_PER_REQUEST"
  hash_key       = "job_id"
  
  attribute {
    name = "job_id"
    type = "S"
  }
  
  attribute {
    name = "user_id"
    type = "S"
  }
  
  global_secondary_index {
    name            = "user-id-index"
    hash_key        = "user_id"
    projection_type = "ALL"
  }
  
  ttl {
    attribute_name = "ttl"
    enabled        = true
  }
}

# ElastiCache Redis
resource "aws_elasticache_cluster" "cache" {
  cluster_id           = "question-paper-cache"
  engine               = "redis"
  node_type            = "cache.r6g.large"
  num_cache_nodes      = 1
  parameter_group_name = "default.redis7"
  port                 = 6379
  security_group_ids   = [aws_security_group.redis.id]
  subnet_group_name    = aws_elasticache_subnet_group.main.name
}

# SQS FIFO Queue
resource "aws_sqs_queue" "jobs" {
  name                        = "question-paper-jobs.fifo"
  fifo_queue                  = true
  content_based_deduplication = false
  visibility_timeout_seconds  = 300  # 5 minutes for processing
  message_retention_seconds   = 86400  # 1 day
}

# ECS Auto Scaling
resource "aws_appautoscaling_target" "ecs" {
  max_capacity       = 50
  min_capacity       = 5
  resource_id        = "service/${aws_ecs_cluster.main.name}/${aws_ecs_service.api.name}"
  scalable_dimension = "ecs:service:DesiredCount"
  service_namespace  = "ecs"
}

resource "aws_appautoscaling_policy" "cpu" {
  name               = "cpu-scaling"
  policy_type        = "TargetTrackingScaling"
  resource_id        = aws_appautoscaling_target.ecs.resource_id
  scalable_dimension = aws_appautoscaling_target.ecs.scalable_dimension
  service_namespace  = aws_appautoscaling_target.ecs.service_namespace

  target_tracking_scaling_policy_configuration {
    predefined_metric_specification {
      predefined_metric_type = "ECSServiceAverageCPUUtilization"
    }
    target_value       = 70.0
    scale_in_cooldown  = 300
    scale_out_cooldown = 60
  }
}
```

## Bedrock Rate Limits & Throttling

AWS Bedrock has rate limits that will be the main bottleneck:

| Model | Requests/min | Tokens/min |
|-------|-------------|------------|
| Nova Pro | 100-1000 | 100K-1M |

For 5000 users generating 10 questions each:
- ~15,000 LLM calls needed
- At 500 req/min = 30 minutes to process all

**Solutions:**
1. **Request quota increase** from AWS
2. **Aggressive caching** - same content = cached response
3. **Batch processing** - combine similar requests
4. **Multiple regions** - distribute across us-east-1, us-west-2

## Monitoring & Alerts

```yaml
# CloudWatch Alarms
- ECS CPU > 80% for 5 min → Scale out
- SQS Queue depth > 1000 → Alert
- DynamoDB throttling → Alert
- Bedrock 429 errors > 10/min → Alert
- API 5xx errors > 1% → Alert
```

## Migration Steps

1. **Phase 1: Database** (Week 1)
   - Deploy DynamoDB tables
   - Migrate job storage
   - Test with existing traffic

2. **Phase 2: Caching** (Week 2)
   - Deploy ElastiCache Redis
   - Add caching to LLM calls
   - Monitor cache hit rates

3. **Phase 3: Queue** (Week 3)
   - Deploy SQS queue
   - Deploy worker containers
   - Switch to async processing

4. **Phase 4: Auto-scaling** (Week 4)
   - Configure ECS auto-scaling
   - Load test with 5000 users
   - Tune scaling policies

## Summary

The key changes for 5000 concurrent users:

1. **DynamoDB** for job/user storage (replaces in-memory dict)
2. **Redis** for caching LLM responses (reduces API calls by 50-80%)
3. **SQS** for async job processing (prevents request blocking)
4. **ECS Auto-scaling** (5-50 tasks based on load)
5. **Rate limiting** (protect against abuse)
6. **CloudFront CDN** (cache static assets, reduce latency)

Total estimated cost: **$3,200-7,000/month** depending on usage patterns.
