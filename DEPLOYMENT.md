# Deployment Guide

This guide covers deploying the Databricks-Snowflake Connector to production.

## Quick Start (Development)

```bash
# Start all services
docker compose up -d

# View logs
docker compose logs -f

# Access the application
# - Frontend: http://localhost:3000
# - Backend API: http://localhost:3001
# - API Docs: http://localhost:3001/docs
# - Metrics: http://localhost:3001/metrics
```

## Production Checklist

### 1. Security Configuration

- [ ] **Generate Strong Secrets**
  ```bash
  # Generate JWT secret (256-bit)
  openssl rand -base64 32
  
  # Generate Fernet encryption key
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```

- [ ] **Set Environment Variables**
  ```bash
  export JWT_SECRET_KEY="<your-256-bit-secret>"
  export ENCRYPTION_KEY="<your-fernet-key>"
  export ENVIRONMENT="production"
  ```

- [ ] **Enable HTTPS**
  - Use a reverse proxy (nginx, Traefik, or cloud load balancer)
  - Obtain TLS certificates (Let's Encrypt or your CA)
  - Configure cookies with `secure=True`

- [ ] **Review CORS Settings**
  - Update `CORS_ORIGINS` to only allow your domain
  - Remove localhost from allowed origins

### 2. Database Configuration

- [ ] **Use Managed PostgreSQL**
  - AWS RDS, GCP Cloud SQL, or Azure Database for PostgreSQL
  - Enable automated backups
  - Configure connection pooling (pgBouncer)

- [ ] **Run Migrations**
  ```bash
  # SSH into production or use a migration job
  alembic upgrade head
  ```

- [ ] **Set Up Backups**
  - Daily automated backups
  - Point-in-time recovery enabled
  - Test restore procedure

### 3. Redis Configuration

- [ ] **Use Managed Redis**
  - AWS ElastiCache, GCP Memorystore, or Azure Cache
  - Enable persistence (AOF)
  - Configure memory limits

### 4. Container Configuration

- [ ] **Use Container Registry**
  ```bash
  # Build and push images
  docker build -t your-registry.com/connector-backend:v1.0.0 ./backend
  docker build -t your-registry.com/connector-frontend:v1.0.0 ./frontend
  docker push your-registry.com/connector-backend:v1.0.0
  docker push your-registry.com/connector-frontend:v1.0.0
  ```

- [ ] **Configure Resource Limits**
  ```yaml
  # docker-compose.prod.yml
  services:
    backend:
      deploy:
        resources:
          limits:
            cpus: '1'
            memory: 1G
          reservations:
            cpus: '0.5'
            memory: 512M
  ```

- [ ] **Scale Workers**
  ```bash
  docker compose up -d --scale worker=3
  ```

### 5. Observability

- [ ] **Set Up Log Aggregation**
  - Configure log shipping to CloudWatch, DataDog, or ELK
  - Set up log rotation
  - Enable JSON logging (ENVIRONMENT=production)

- [ ] **Configure Prometheus/Grafana**
  - Scrape `/metrics` endpoint
  - Set up dashboards for:
    - Sync job success rate
    - Request latency (p50, p95, p99)
    - Active users
    - Error rate

- [ ] **Set Up Alerting**
  - Sync failure rate > 10%
  - API latency p95 > 2s
  - Error rate > 1%
  - Database connection pool exhausted

### 6. Rate Limiting & Security

- [ ] **Add Rate Limiting**
  - Login endpoint: 5 attempts per minute per IP
  - API endpoints: 100 requests per minute per user

- [ ] **Enable WAF (Web Application Firewall)**
  - Block known attack patterns
  - Protect against SQL injection, XSS

- [ ] **Review Dependencies**
  ```bash
  # Check for vulnerabilities
  pip-audit
  npm audit
  ```

### 7. Infrastructure

- [ ] **Choose Deployment Platform**
  - Kubernetes (EKS, GKE, AKS)
  - AWS ECS/Fargate
  - Docker Swarm
  - Traditional VMs with Docker Compose

- [ ] **Configure Auto-scaling**
  - Scale backend based on CPU/memory
  - Scale workers based on queue depth

- [ ] **Set Up CI/CD Pipeline**
  ```yaml
  # Example GitHub Actions workflow
  on:
    push:
      branches: [main]
  
  jobs:
    deploy:
      runs-on: ubuntu-latest
      steps:
        - uses: actions/checkout@v4
        - name: Build and push
          run: |
            docker build -t $IMAGE ./backend
            docker push $IMAGE
        - name: Deploy
          run: |
            kubectl set image deployment/backend backend=$IMAGE
  ```

### 8. Pre-Launch Testing

- [ ] **Load Testing**
  ```bash
  # Using k6
  k6 run load-test.js
  
  # Using locust
  locust -f locustfile.py --headless -u 100 -r 10
  ```

- [ ] **Security Testing**
  - Run OWASP ZAP scan
  - Perform penetration testing
  - Review CORS and cookie settings

- [ ] **Backup & Recovery Test**
  - Take a backup
  - Restore to a test environment
  - Verify data integrity

## Environment Variables Reference

| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `DATABASE_URL` | PostgreSQL connection string | - | Yes |
| `REDIS_URL` | Redis connection string | `redis://localhost:6379/0` | Yes |
| `JWT_SECRET_KEY` | Secret for JWT signing | - | Yes (production) |
| `ENCRYPTION_KEY` | Fernet key for credential encryption | - | Yes (production) |
| `ENVIRONMENT` | `development` or `production` | `development` | No |
| `LOG_LEVEL` | Logging level | `INFO` | No |
| `USE_AWS_KMS` | Use AWS KMS for encryption | `false` | No |
| `AWS_KMS_KEY_ID` | KMS key ID (if using KMS) | - | If KMS enabled |
| `AWS_REGION` | AWS region (if using KMS) | `us-east-1` | If KMS enabled |

## Troubleshooting

### Backend won't start
```bash
# Check logs
docker compose logs backend

# Common issues:
# - Database not ready: Wait for healthcheck
# - Missing migrations: Run alembic upgrade head
# - Missing environment variables: Check .env file
```

### Workers not processing jobs
```bash
# Check worker logs
docker compose logs worker

# Check Redis connection
docker compose exec redis redis-cli ping

# Check queue status
docker compose exec backend python -c "from connector.worker import sync_queue; print(len(sync_queue))"
```

### Database connection issues
```bash
# Test connection
docker compose exec db psql -U postgres -d connector_db -c "SELECT 1"

# Check connection pool
docker compose exec backend python -c "from connector.database import engine; print(engine.pool.status())"
```

## Support

For issues and feature requests, please open an issue on GitHub.
