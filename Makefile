.PHONY: help install lint format test infra-up infra-down gitlab-up gitlab-down gitlab-setup clean run kill seed-lineage autostart-enable autostart-disable autostart-status autostart-restart autostart-logs

help:
	@echo "Available commands:"
	@echo "  run                - Start the platform (API on :8336, Web UI on :3336)"
	@echo "  kill               - Stop the platform processes"
	@echo "  autostart-enable   - Enable systemd daemon to auto-run on Ubuntu boot"
	@echo "  autostart-disable  - Disable systemd autostart daemon"
	@echo "  autostart-status   - Check status of systemd daemon services"
	@echo "  autostart-restart  - Restart systemd daemon services"
	@echo "  autostart-logs     - View live systemd daemon logs"
	@echo "  seed-lineage       - Seed sample model with full lineage DAG & governance"
	@echo "  install            - Install package in editable mode with development dependencies"
	@echo "  lint               - Run ruff linter and mypy type checks"
	@echo "  format             - Run ruff formatter"
	@echo "  test               - Run test suite via pytest"
	@echo "  infra-up           - Start local infrastructure (Postgres, RustFS, MLflow, lakeFS)"
	@echo "  infra-down         - Stop local infrastructure"
	@echo "  gitlab-up          - Start self-hosted GitLab CE container on :8929"
	@echo "  gitlab-down        - Stop self-hosted GitLab CE container"
	@echo "  gitlab-setup       - Initialize sample repository and API token in GitLab"
	@echo "  clean              - Clean cache and temporary files"

autostart-enable:
	./scripts/setup_autostart.sh enable

autostart-disable:
	./scripts/setup_autostart.sh disable

autostart-status:
	./scripts/setup_autostart.sh status

autostart-restart:
	./scripts/setup_autostart.sh restart

autostart-logs:
	./scripts/setup_autostart.sh logs

run:
	./scripts/platform/start.sh

kill:
	./scripts/platform/stop.sh

seed-lineage:
	./scripts/dev/seed_sample_lineage.sh

install:
	uv pip install -e ".[dev]"

lint:
	ruff check .
	mypy --explicit-package-bases services/platform_api/src sdk/python/src

format:
	ruff format .

test:
	pytest

infra-up:
	docker compose -f infrastructure/docker/docker-compose.dev.yml up -d

infra-down:
	docker compose -f infrastructure/docker/docker-compose.dev.yml down

gitlab-up:
	docker compose -f infrastructure/docker/docker-compose.dev.yml up -d gitlab

gitlab-down:
	docker compose -f infrastructure/docker/docker-compose.dev.yml stop gitlab

gitlab-setup:
	python3 scripts/setup_gitlab_repo.py

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	find . -type d -name ".ruff_cache" -exec rm -rf {} +
	find . -type d -name ".mypy_cache" -exec rm -rf {} +
