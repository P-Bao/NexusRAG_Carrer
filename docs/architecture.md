# NexusRAG Architecture & Deployment Guide

## 1. System Overview

NexusRAG is a full-stack Retrieval-Augmented Generation (RAG) system containerized using Docker. The architecture breaks down into several key components collaborating through internal networking.

### Core Components

| # | Component | Role | Internal Port | Host Port |
|---|-----------|------|---------------|-----------|
| 1 | **Frontend** | Nginx serving Vite SPA + reverse proxy API | `80` | `3000` |
| 2 | **Backend** | FastAPI — ingestion, embedding, retrieval, chat | `8080` | `8080` |
| 3 | **MCP-Server** | Model Context Protocol server | `8000` | `8003` |
| 4 | **PostgreSQL** | Relational DB — metadata, chat history, workspace config | `5432` | `5433` |
| 5 | **ChromaDB** | Vector store — document embeddings, similarity search | `8000` | `8002` |
| 6 | **Ollama** *(Host)* | Local LLM engine — runs on Host, accessed via `host.docker.internal` | `11434` | `11434` |

### Data Flow

```
User → Frontend (:80) → nginx proxy → Backend (:8080)
                                          ├── PostgreSQL (:5432) — metadata, sessions
                                          ├── ChromaDB (:8000)   — vector search
                                          ├── Ollama (Host)      — LLM inference
                                          └── LightRAG (file)    — knowledge graph
MCP-Server (:8000) → Backend API (/nexus/api/v1)
```

---

## 2. Kubernetes Deployment Architecture

### 2.1 Deployment Model — Hybrid

| Layer | Where | Why |
|-------|-------|-----|
| **Stateless** (Backend, Frontend, MCP) | **K8s Deployments** | Scale, rolling updates, self-healing |
| **Stateful** (PostgreSQL, ChromaDB) | **Docker Compose on Host** | Simpler ops, direct I/O, no StatefulSet complexity |
| **LLM** (Ollama) | **Host** | GPU access, shared across services |

### 2.2 K8s Resource Map

```
nexusrag-system (namespace)
│
├── Deployments
│   ├── nexusrag-backend      — 1+ replicas, PVC mounts, ConfigMap + Secret envFrom
│   ├── nexusrag-frontend     — 1+ replicas, stateless nginx
│   └── nexusrag-mcp-server   — 1 replica, env → backend internal URL
│
├── Services
│   ├── nexusrag-backend      — ClusterIP :8080
│   ├── nexusrag-frontend     — NodePort :80 → 30000
│   ├── nexusrag-mcp-server   — ClusterIP :8000
│   └── backend (alias)       — ExternalName → nexusrag-backend (nginx compat)
│
├── External Services (Service + Endpoints → Host IP)
│   ├── nexusrag-postgres     — :5433 → Host Docker
│   ├── nexusrag-chromadb     — :8002 → Host Docker
│   └── nexusrag-ollama       — :11434 → Host (optional)
│
├── Storage
│   ├── nexusrag-backend-uploads (PVC 10Gi)
│   └── nexusrag-backend-data   (PVC 5Gi)
│
├── Config
│   ├── nexusrag-config       — ConfigMap (DATABASE_URL, CHROMA_HOST, LLM, RAG params)
│   └── nexusrag-secrets      — Secret (GOOGLE_AI_API_KEY)
│
├── Autoscaling
│   └── nexusrag-backend-hpa  — HPA (disabled by default)
│
└── Ingress (optional)
    └── nexusrag-ingress      — /nexus/api → backend, /* → frontend
```

### 2.3 Network Topology

```
                    ┌─── K8s Cluster ──────────────────────────────┐
                    │                                              │
  Internet ────► Ingress / NodePort                                │
                    │                                              │
                    │  ┌──────────┐    ┌──────────┐               │
                    ├──┤ frontend ├───►│ backend  │               │
                    │  └──────────┘    └────┬─────┘               │
                    │                       │                      │
                    │  ┌──────────┐         │                      │
                    ├──┤mcp-server├─────────┘                      │
                    │  └──────────┘                                │
                    │                                              │
                    │  ┌─── External Services (Endpoints) ────┐   │
                    │  │ nexusrag-postgres  ──┐                │   │
                    │  │ nexusrag-chromadb  ──┼── Host IP      │   │
                    │  │ nexusrag-ollama   ───┘                │   │
                    │  └───────────────────────────────────────┘   │
                    └──────────────────────────────────────────────┘
                                         │
                    ┌─── Host (Docker) ───┼────────────────────────┐
                    │  postgres:5433      │   chromadb:8002        │
                    │  ollama:11434       │                        │
                    └────────────────────────────────────────────--┘
```

### 2.4 Helm Chart Structure

```
deploy/
├── Makefile                                  # Build, deploy, manage (make deploy)
└── charts/nexusrag-stack/
    ├── Chart.yaml
    ├── values.yaml                           # Default values
    ├── values/
    │   └── production.yaml                   # Production overrides
    └── templates/
        ├── _helpers.tpl                      # Labels, selectors, image, host helpers
        ├── configmap.yaml                    # Shared ConfigMap
        ├── secret.yaml                       # Secret (imperative creation)
        ├── backend-deployment.yaml           # Backend Deployment
        ├── backend-service.yaml              # Backend Service
        ├── backend-pvc.yaml                  # PVCs (uploads + data)
        ├── backend-hpa.yaml                  # HPA (optional)
        ├── backend-alias.yaml                # ExternalName alias "backend" → nexusrag-backend
        ├── frontend-deployment.yaml          # Frontend Deployment
        ├── frontend-service.yaml             # Frontend Service (NodePort)
        ├── mcp-deployment.yaml               # MCP-Server Deployment
        ├── mcp-service.yaml                  # MCP-Server Service
        ├── external-services.yaml            # Service+Endpoints for Host DB/LLM
        └── ingress.yaml                      # Optional Ingress
```

---

## 3. Deployment Instructions

### Fast Deploy (Server environment)

If you are deploying directly onto the server where PostgreSQL and ChromaDB are already running via Docker Compose, and the `.env` file is fully configured, execute:

```bash
cd deploy

# Reads .env for K8s Secret, auto-detects HOST_IP, and deploys via Helm
make deploy
```
*Note: Ingress is disabled by default in the Helm chart. The Frontend is exposed directly via NodePort `:30000` so it can be routed by your external Nginx/Load Balancer. The Backend uses a private `ClusterIP`.*

### Full Deploy (With Image Build)

If you have updated the code and need to rebuild the Docker images before deploying:

```bash
cd deploy

# Builds images, connects to DB, creates Secret from .env, then deploys
make deploy-full
```

### Production Deploy

Deploy using the `values/production.yaml` which enables Ingress, TLS, and increases resource limits:

```bash
cd deploy
make deploy-prod
```

### Useful Commands

```bash
make pods              # List all pods in the nexusrag-system namespace
make logs-backend      # Tail backend logs
make status            # Checks the Helm release status
make upgrade           # Upgrade deployment after editing values.yaml
make uninstall         # Remove NexusRAG from K8s entirely
make db-status         # Check Docker DB status
```
