CHART_DIR   := charts/nexusrag-stack
RELEASE     := nexusrag
NAMESPACE   := nexusrag-system
VALUES      := $(CHART_DIR)/values.yaml
ENV_FILE    ?= ../.env
REGISTRY    ?=

HOST_IP     ?= 10.170.100.221

.PHONY: build-backend build-frontend build-mcp build-all

build-backend:
	cd .. && docker build -t nexusrag-backend:latest -f Dockerfile.backend .

build-frontend:
	cd .. && docker build -t nexusrag-frontend:latest -f Dockerfile.frontend .

build-mcp:
	cd ../mcp-server && docker build -t nexusrag-mcp-server:latest .

build-all: build-backend build-frontend build-mcp
	@echo "✅ All images built."

## --------------- Import into containerd (vanilla K8s) ---------------
.PHONY: import-backend import-frontend import-mcp import-all

import-backend:
	@echo "📦 Importing nexusrag-backend into containerd …"
	docker save nexusrag-backend:latest | sudo ctr -n k8s.io images import -
	@echo "✅ nexusrag-backend imported."

import-frontend:
	@echo "📦 Importing nexusrag-frontend into containerd …"
	docker save nexusrag-frontend:latest | sudo ctr -n k8s.io images import -
	@echo "✅ nexusrag-frontend imported."

import-mcp:
	@echo "📦 Importing nexusrag-mcp-server into containerd …"
	docker save nexusrag-mcp-server:latest | sudo ctr -n k8s.io images import -
	@echo "✅ nexusrag-mcp-server imported."

import-all: import-backend import-frontend import-mcp
	@echo "✅ All images imported into containerd."

.PHONY: push-all

push-all:
	@test -n "$(REGISTRY)" || (echo "❌ REGISTRY is not set. Usage: make push-all REGISTRY=registry.example.com/nexusrag"; exit 1)
	docker tag nexusrag-backend:latest $(REGISTRY)/nexusrag-backend:latest
	docker tag nexusrag-frontend:latest $(REGISTRY)/nexusrag-frontend:latest
	docker tag nexusrag-mcp-server:latest $(REGISTRY)/nexusrag-mcp-server:latest
	docker push $(REGISTRY)/nexusrag-backend:latest
	docker push $(REGISTRY)/nexusrag-frontend:latest
	docker push $(REGISTRY)/nexusrag-mcp-server:latest
	@echo "✅ All images pushed to $(REGISTRY)."

.PHONY: namespace
namespace:
	kubectl create namespace $(NAMESPACE) --dry-run=client -o yaml | kubectl apply -f -

.PHONY: secrets
secrets:
	@test -n "$(GOOGLE_AI_API_KEY)" || (echo "❌ GOOGLE_AI_API_KEY is not set"; exit 1)
	kubectl create secret generic nexusrag-secrets \
		--namespace=$(NAMESPACE) \
		--from-literal=GOOGLE_AI_API_KEY=$(GOOGLE_AI_API_KEY) \
		--dry-run=client -o yaml | kubectl apply -f -
	@echo "✅ Secret nexusrag-secrets created/updated."

.PHONY: secrets-from-env
secrets-from-env: namespace
	@test -f "$(ENV_FILE)" || (echo "❌ File $(ENV_FILE) not found"; exit 1)
	kubectl create secret generic nexusrag-secrets \
		--namespace=$(NAMESPACE) \
		--from-env-file=$(ENV_FILE) \
		--dry-run=client -o yaml | kubectl apply -f -
	@echo "✅ Secret nexusrag-secrets created from $(ENV_FILE)"

.PHONY: db-up db-down db-status
db-up:
	cd .. && docker compose -f docker-compose.services.yml up -d
	@echo "✅ Postgres + ChromaDB running on Host."

db-down:
	cd .. && docker compose -f docker-compose.services.yml down

db-status:
	cd .. && docker compose -f docker-compose.services.yml ps

.PHONY: lint template install upgrade uninstall status


lint:
	helm lint $(CHART_DIR) -f $(VALUES)

template:
	helm template $(RELEASE) $(CHART_DIR) \
		-f $(VALUES) \
		--set global.hostIP=$(HOST_IP) \
		--namespace $(NAMESPACE)

install: namespace
	@echo "🔍 Detected HOST_IP=$(HOST_IP)"
	helm install $(RELEASE) $(CHART_DIR) \
		-f $(VALUES) \
		--set global.hostIP=$(HOST_IP) \
		--namespace $(NAMESPACE) \
		--create-namespace

upgrade:
	helm upgrade $(RELEASE) $(CHART_DIR) \
		-f $(VALUES) \
		--set global.hostIP=$(HOST_IP) \
		--namespace $(NAMESPACE)

uninstall:
	helm uninstall $(RELEASE) --namespace $(NAMESPACE)

status:
	helm status $(RELEASE) --namespace $(NAMESPACE)

.PHONY: pods logs-backend logs-frontend

pods:
	kubectl get pods -n $(NAMESPACE) -o wide

logs-backend:
	kubectl logs -n $(NAMESPACE) -l app.kubernetes.io/name=nexusrag-backend -f --tail=100

logs-frontend:
	kubectl logs -n $(NAMESPACE) -l app.kubernetes.io/name=nexusrag-frontend -f --tail=100

.PHONY: deploy deploy-full

deploy: secrets-from-env install
	@echo ""
	@echo "🚀 NexusRAG deployed!"
	@echo "   HOST_IP  : $(HOST_IP)"
	@echo "   Frontend : https://$(HOST_IP)/nexus/"
	@echo "   Backend  : ClusterIP :8080 (internal)"
	@echo "   DB       : Docker on Host (:5433 Postgres, :8002 ChromaDB)"
	@echo ""

deploy-full: build-all import-all db-up deploy
	@echo "✅ Full deploy completed."
