.PHONY: vpn-setup vpn-status vpn-up vpn-down db-up db-down migrate check test lint db-backup
db-up:
	docker compose up -d atlas-pg
	@until docker exec atlas-pg pg_isready -U atlas -d atlas >/dev/null 2>&1; do sleep 1; done
db-down:
	docker compose stop atlas-pg
migrate: db-up
	uv run python -m atlas_engine.db migrate
lint:
	uv run ruff check . && uv run ruff format --check .
test: db-up
	uv run pytest -q
check: lint test

BACKUP_DIR ?= $(HOME)/atlas-backups
db-backup: db-up
	mkdir -p $(BACKUP_DIR)
	docker exec atlas-pg pg_dump -U atlas atlas | gzip > $(BACKUP_DIR)/atlas-$$(date +%Y%m%d-%H%M%S).sql.gz
	[ -d snapshots ] && rsync -a snapshots/ $(BACKUP_DIR)/snapshots/ || true
	@echo "backup written to $(BACKUP_DIR) (snapshots are copied, never deleted)"

install-hooks:
	ln -sf ../../scripts/pre-commit ../.git/hooks/pre-commit
vpn-up:
	@test -n "$$OPENVPN_USER" -a -n "$$OPENVPN_PASSWORD" || { echo 'set OPENVPN_USER and OPENVPN_PASSWORD in engine/.env (export them first: set -a; . ./.env)'; exit 1; }
	docker compose --profile vpn up -d vpn
vpn-down:
	docker compose --profile vpn stop vpn
vpn-setup:
	./scripts/vpn_setup.sh
vpn-status:
	@docker ps --filter name=atlas-vpn --format '{{.Names}} {{.Status}}'; curl -s -m 15 -x http://127.0.0.1:8888 https://ifconfig.co/country || echo "proxy not answering"
