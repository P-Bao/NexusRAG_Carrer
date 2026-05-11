# NexusRAG Deployment Instructions

## Overview
This document provides step-by-step instructions for deploying the integrated NexusRAG system with Tinix-CareerPathKG, cv-module, and evaluation-module using Docker Compose.

## Prerequisites

1. **Docker** and **Docker Compose** installed
   - Docker Engine 20.10+
   - Docker Compose v2+

2. **System Requirements**
   - Minimum 4GB RAM (8GB+ recommended)
   - At least 10GB free disk space
   - Internet connection for initial model downloads

## Quick Start

### 1. Clone the Repository
```bash
# If you haven't already cloned the repository
git clone <repository-url>
cd /mnt/d/code/mock-interview/NexusRAG
```

### 2. Environment Setup
```bash
# Copy example environment file
cp .env.example .env

# Edit .env file to configure:
# - API keys for LLM services (Google Gemini, etc.)
# - MongoDB connection strings (if using external MongoDB)
# - Other service configurations
nano .env
```

### 3. Build and Start Services
```bash
# Build all Docker images and start services
docker compose up -d --build

# Or for development with live reload:
docker compose up -d
```

### 4. Verify Deployment
```bash
# Check service status
docker compose ps

# View logs
docker compose logs -f

# Test health endpoints
curl http://localhost:8080/health        # Backend health
curl http://localhost:8080/ready         # Backend readiness
curl http://localhost:3000               # Frontend (if applicable)
```

## Service Architecture

The deployment includes the following services:

| Service | Port | Description |
|---------|------|-------------|
| **PostgreSQL** | 5433 | Primary database for NexusRAG core (workspaces, documents, RAG) |
| **ChromaDB** | 8002 | Vector store for document embeddings |
| **Backend** | 8080 | Main NexusRAG API with integrated modules |
| **Frontend** | 3000 | Web interface (if built) |
| **MCP Server** | 8003 | Model Context Protocol server |

## Integrated Module Endpoints

After deployment, the following API endpoints will be available:

### Career Path Knowledge Graph
- `POST /api/v1/nexus/api/v1/career-guidance/guidance` - Get career guidance
- `POST /api/v1/nexus/api/v1/career-guidance/skill-gap` - Analyze skill gaps
- `GET /api/v1/nexus/api/v1/career-guidance/health` - Health check

### Skill Matching
- `POST /api/v1/nexus/api/v1/skill-matching/job-score` - Compute job match score
- `POST /api/v1/nexus/api/v1/skill-matching/rank-jobs` - Rank jobs for resume
- `POST /api/v1/nexus/api/v1/skill-matching/rank-resumes` - Rank resumes for job
- `GET /api/v1/nexus/api/v1/skill-matching/health` - Health check

### Job Description Summarization
- `POST /api/v1/nexus/api/v1/jd-summarization/summarize` - Summarize skills
- `GET /api/v1/nexus/api/v1/jd-summarization/health` - Health check

### Resume Evaluation
- `POST /api/v1/nexus/api/v1/resume-evaluation/evaluate` - Evaluate resume vs JD
- `GET /api/v1/nexus/api/v1/resume-evaluation/health` - Health check

### CV Analysis (existing)
- `POST /api/v1/nexus/api/v1/cv/analyze` - Analyze CV and generate questions
- `GET /api/v1/nexus/api/v1/cv/{session_id}` - Get CV analysis results
- `GET /api/v1/nexus/api/v1/cv/history/{user_id}` - Get CV history

### Interview Questions (existing)
- `GET /api/v1/nexus/api/v1/questions/{session_id}` - Get interview questions

### Evaluation (existing)
- `POST /api/v1/nexus/api/v1/evaluations` - Create interview evaluation
- `GET /api/v1/nexus/api/v1/evaluations/{session_id}` - Get evaluation results
- `GET /api/v1/nexus/api/v1/evaluations/history/{user_id}` - Get evaluation history

## Configuration

### Environment Variables (.env)
Key configuration options in `.env` file:

```
# Application Settings
APP_NAME=NexusRAG
DEBUG=false

# Database Connections
DATABASE_URL=postgresql+asyncpg://postgres:postgres@postgres:5432/nexusrag
MONGODB_ATLAS_URI=mongodb://host.docker.internal:27017  # Adjust as needed
MONGODB_DB_NAME=cv_interview_app

# Vector Store
CHROMA_HOST=chromadb
CHROMA_PORT=8000

# LLM Providers
GOOGLE_AI_API_KEY=your_google_api_key_here
OLLAMA_HOST=http://host.docker.internal:11434
OLLAMA_MODEL=gemma3:12b

# Knowledge Graph
KG_EMBEDDING_MODEL=gemini-embedding-001

# Processing Settings
NEXUSRAG_PROCESSING_TIMEOUT_MINUTES=10
NEXUSRAG_ENABLE_KG=true
```

### External Services
If you prefer to use external databases instead of the Dockerized versions:

1. **PostgreSQL**: Update `DATABASE_URL` in `.env`
2. **MongoDB**: Set `MONGODB_ATLAS_URI` and `MONGODB_DB_NAME` 
3. **ChromaDB**: Update `CHROMA_HOST` and `CHROMA_PORT`

## Troubleshooting

### Common Issues

1. **Container fails to start**
   ```bash
   # Check logs
   docker compose logs backend
   docker compose logs postgres
   docker compose logs chromadb
   
   # Check resource usage
   docker stats
   ```

2. **Database connection errors**
   - Verify PostgreSQL is healthy: `docker compose ps postgres`
   - Check network connectivity between services
   - Ensure correct credentials in `.env`

3. **Model download failures**
   - Check internet connectivity
   - Increase Docker memory allocation
   - Try manual model download: `python backend/scripts/download_models.py`

4. **Port conflicts**
   - Ensure ports 5433, 8002, 8080, 3000, 8003 are free
   - Modify `docker-compose.yml` if needed

### Health Checks
All services include health checks:
```bash
# Check specific service health
docker compose inspect --format='{{json .State.Health}}' backend
```

## Maintenance

### Stopping Services
```bash
# Stop all services
docker compose down

# Stop but preserve volumes/data
docker compose stop
```

### Data Persistence
Volumes are used for persistent storage:
- `nexusrag_postgres_data`: PostgreSQL database
- `nexusrag_chroma_data`: ChromaDB vector store
- `nexusrag_uploads`: Uploaded documents
- `nexusrag_data`: Application data (Docling images, etc.)

### Backups
```bash
# Backup PostgreSQL
docker exec nexusrag-postgres pg_dump -U postgres nexusrag > backup.sql

# To restore:
cat backup.sql | docker exec -i nexusrag-postgres psql -U postgres nexusrag
```

### Updates
```bash
# Pull latest changes (if applicable)
git pull origin main

# Rebuild and restart
docker compose up -d --build
```

## Production Considerations

### Security
1. Change default passwords in production
2. Use HTTPS termination (via Nginx or cloud load balancer)
3. Configure proper CORS origins
4. Keep Docker images updated

### Performance
1. Monitor resource usage: `docker stats`
2. Adjust container resource limits in `docker-compose.yml` if needed
3. Consider using external managed databases for scale
4. Enable caching layers as needed

### Monitoring
- Health endpoints are available for each service
- Logs can be aggregated using Docker logging drivers
- Consider adding Prometheus/Grafana for metrics

## Support
For issues or questions, refer to:
- `README.md` for general project information
- `CLAUDE.md` for development guidelines
- Individual module documentation in their respective directories

## Verifying Integration Success
After deployment, test that all integrated modules are working:

```bash
# Test Career Guidance API
curl -X POST "http://localhost:8080/nexus/api/v1/career-guidance/guidance" \
  -H "Content-Type: application/json" \
  -d '{"current_role": "Software Engineer", "current_level": "Junior", "target_role": "Tech Lead", "target_level": "Senior", "skills": ["Python", "Docker", "AWS"]}'

# Test CV Analysis (requires file upload)
# Test Evaluation
# Test Skill Matching
# etc.
```

All integrated modules should return appropriate responses or placeholder messages if external dependencies (like API keys or models) aren't fully configured.