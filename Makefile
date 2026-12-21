# Sunstone common tasks. `make help` lists them.

TOPOLOGY ?= data/sample/small.yaml

.PHONY: help setup dev-api dev-web dev-up dev-down dev-logs build serve test e2e bench data places api-types deb package-test outdated release-tables release-dry-run docs

help:
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

setup: ## Install backend and frontend dependencies
	cd backend && uv sync
	cd frontend && npm ci

dev-api: ## API on :8000, restarting on code or topology changes (TOPOLOGY=file)
	cd backend && uv run sunstone serve --topology ../$(TOPOLOGY) --reload

dev-web: ## Vite dev server on :5173, proxying /api to dev-api
	cd frontend && npm run dev

dev-up: ## (Re)start the dev instance in a container on 127.0.0.1:8000, rebuilt as the tree changes
	docker compose -f tools/dev-instance/compose.yaml up -d --build --force-recreate

dev-down: ## Stop the dev instance; its saved state is kept
	docker compose -f tools/dev-instance/compose.yaml down

dev-logs: ## Follow the dev instance's output
	docker compose -f tools/dev-instance/compose.yaml logs -f

build: ## Build the web UI into frontend/build
	cd frontend && npm run build

serve: build ## Serve the built UI and the API together on :8000 (TOPOLOGY=file)
	cd backend && uv run sunstone serve --topology ../$(TOPOLOGY) --web-dir ../frontend/build

test: ## Unit tests, linters, formatters, and type checks
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run ty check && uv run pytest -q
	cd backend && uv run pytest -q -p no:cacheprovider ../tools/release ../tools/release-tables ../tools/gazetteer ../scripts
	python3 scripts/build_docs.py
	cd frontend && npm run check && npm run format:check && npm test

e2e: ## Browser tests, in a container with no network (SUNSTONE_E2E_CONTAINER=0 runs them here)
	python3 scripts/e2e.py $(E2E_ARGS)

bench: build ## Time the large sample in a browser and print a table (see docs/DEVELOPMENT.md)
	cd frontend && npx playwright test --config playwright.bench.config.ts

data: ## Regenerate the mock topologies and on-call directories in data/sample
	cd backend && uv run python -m sunstone.mockgen --preset small -o ../data/sample/small.yaml \
		--oncall ../data/sample/small.oncall.yaml
	cd backend && uv run python -m sunstone.mockgen --preset large -o ../data/sample/large.yaml \
		--oncall ../data/sample/large.oncall.yaml
	cd backend && uv run python -m sunstone.mockgen --preset layers -o ../data/sample/layers.yaml \
		--oncall ../data/sample/layers.oncall.yaml

places: ## Download the Census gazetteer files and rebuild the place data Sunstone reads
	cd backend && uv run python ../tools/gazetteer/gazetteer.py

api-types: ## Regenerate the frontend's API types after changing backend models
	cd backend && uv run python -c "import json, pathlib, sunstone.api as a; \
		print(json.dumps(a.create_app(pathlib.Path('../data/sample/small.yaml')).openapi(), indent=1))" \
		> ../frontend/openapi.json
	cd frontend && npm run gen:api

deb: ## Build dist/sunstone_<version>_amd64.deb in a clean container (needs docker)
	packaging/build-deb.sh dist

package-test: ## Install, update, roll back, and remove test builds in containers (needs docker)
	packaging/package-test.sh

outdated: ## List Python and npm packages with newer releases (see docs/RELEASING.md)
	cd backend && uv tree --outdated --depth 1
	-cd frontend && npm outdated

release-tables: ## Print the Lines of Code and Versions tables for CHANGELOG.md (needs cloc)
	uv run tools/release-tables/release_tables.py

release-dry-run: ## Every release step except tag, push, and publish (see docs/RELEASING.md)
	uv run tools/release/release.py --dry-run

docs: ## Build the documentation site into _site/ and check every link and anchor
	python3 scripts/build_docs.py
