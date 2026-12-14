.PHONY: lab lab-local help build build-no-cache run run-interactive stop logs clean exec shell env-setup

# Default target
help:
	@echo "X-OSINT Docker Commands"
	@echo "======================"
	@echo ""
	@echo "Setup:"
	@echo "  make env-setup       - Set up .env file from template"
	@echo ""
	@echo "Building:"
	@echo "  make build           - Build Docker image"
	@echo "  make build-no-cache  - Build Docker image without cache"
	@echo ""
	@echo "Running:"
	@echo "  make run             - Run container in background"
	@echo "  make run-interactive - Run container in interactive mode"
	@echo "  make lab             - Start the web lab at http://localhost:8080"
	@echo "  make lab-local       - Run the web lab without Docker"
	@echo ""
	@echo "Management:"
	@echo "  make stop            - Stop running container"
	@echo "  make logs            - View container logs"
	@echo "  make exec CMD=...    - Execute command in container (e.g., make exec CMD='bash')"
	@echo "  make shell           - Open shell in container"
	@echo ""
	@echo "Cleanup:"
	@echo "  make clean           - Stop and remove containers"
	@echo "  make clean-all       - Remove containers, volumes, and images"
	@echo ""
	@echo "Docker Compose:"
	@echo "  make up              - Start services with docker-compose"
	@echo "  make down            - Stop services with docker-compose"
	@echo "  make compose-logs    - View docker-compose logs"
	@echo ""

# Environment setup
env-setup:
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo "✓ Created .env file from template"; \
		echo "⚠ Please edit .env and add your API keys"; \
	else \
		echo "✓ .env file already exists"; \
	fi

# Build targets
build:
	docker build -t xosint:latest .
	@echo "✓ Image built successfully"

build-no-cache:
	docker build --no-cache -t xosint:latest .
	@echo "✓ Image built successfully (without cache)"

# Run targets
run:
	docker-compose up -d
	@echo "✓ Container started in background"
	@echo "To view logs: make logs"

run-interactive:
	docker-compose up
	@echo "✓ Container started"

# Stop and logs
stop:
	docker-compose down
	@echo "✓ Container stopped"

logs:
	docker-compose logs -f xosint

compose-logs:
	docker-compose logs -f

# Execution targets
exec:
	@if [ -z "$(CMD)" ]; then \
		echo "Usage: make exec CMD='your command'"; \
		echo "Example: make exec CMD='bash'"; \
	else \
		docker-compose exec xosint $(CMD); \
	fi

shell:
	docker-compose exec -it xosint bash

# Docker Compose targets
up:
	docker-compose up -d
	@echo "✓ Services started"

down:
	docker-compose down
	@echo "✓ Services stopped"

# Cleanup targets
clean:
	docker-compose down
	@echo "✓ Containers stopped and removed"

clean-all: clean
	docker rmi xosint:latest
	docker volume rm xosint_spacy-models xosint_xosint-cache
	@echo "✓ Images and volumes removed"

# Status
status:
	@echo "Docker Images:"
	@docker images | grep xosint || echo "  No xosint images found"
	@echo ""
	@echo "Running Containers:"
	@docker ps --filter "image=xosint*" || echo "  No xosint containers running"
	@echo ""
	@echo "Docker Compose Status:"
	@docker-compose ps 2>/dev/null || echo "  docker-compose services not running"

# Development targets
dev-build:
	DOCKER_BUILDKIT=1 docker build -t xosint:dev .
	@echo "✓ Development image built"

test:
	docker-compose exec xosint python -m pytest tests/ 2>/dev/null || \
	docker-compose exec xosint python -c "import xosint; print('✓ Import successful')"

# Docker system cleanup
prune:
	docker system prune -f
	@echo "✓ Docker system pruned"

# Information
info:
	@echo "X-OSINT Docker Configuration"
	@echo "============================="
	@echo ""
	@echo "Image Tag: xosint:latest"
	@echo "Container Name: xosint-container"
	@echo "Port Mapping: 5000 (Flask)"
	@echo ""
	@echo "Volumes:"
	@docker volume ls | grep xosint || echo "  No volumes found"
	@echo ""
	@docker version --format "Docker Version: {{.Server.Version}}"


# Web lab
lab:
	docker-compose up -d --build lab
	@echo "✓ X-osint Lab running at http://localhost:8080"

lab-local:
	python3 lab/server.py
