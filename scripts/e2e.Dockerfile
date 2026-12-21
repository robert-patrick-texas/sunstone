# The image Sunstone's browser tests run in (docs/DEVELOPMENT.md, "Testing").
# scripts/e2e.py builds it from the repository root, then runs the tests in a
# container of it with no network but its own loopback:
#
#     docker build -f scripts/e2e.Dockerfile -t sunstone-e2e .
#     docker run --rm --init --network=none sunstone-e2e
#
# Every step that needs the network comes before the source: Python and the
# backend's locked packages, the web packages, and Chromium. The last step
# runs again after each change to the source. It builds the web UI with no
# network, so it adds no network interface to the host.
#
# uv and Node.js take the same pins as packaging/Dockerfile.
# scripts/test_e2e.py checks that they match.

# uv 0.14.0, pinned by image digest.
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

# Node.js 26.15.1, frontend/.node-version, pinned by image digest.
FROM node:26.15.1-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e AS node

# The locked web packages, in a stage of their own.
FROM node AS web
WORKDIR /work
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc frontend/
RUN npm --prefix frontend ci --ignore-scripts --no-audit --no-fund

FROM ubuntu:26.04
# uv fetches Python over HTTPS. Node's binary needs libatomic. The backend
# reads time zones from tzdata, as the package does.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ca-certificates libatomic1 tzdata \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /uvx /usr/local/bin/
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && node --version && npm --version

# Chromium, from the pinned Playwright: first the system libraries it needs,
# which apt installs as root, then the browser, in the test account's cache.
COPY --from=web /work/frontend/node_modules/playwright-core /opt/playwright-core
RUN node /opt/playwright-core/cli.js install-deps chromium \
    && rm -rf /var/lib/apt/lists/*
# The tests run as the image's unprivileged account.
RUN install -d -o ubuntu -g ubuntu /work
USER ubuntu
RUN node /opt/playwright-core/cli.js install --only-shell chromium

WORKDIR /work
ENV UV_LINK_MODE=copy \
    UV_PYTHON_PREFERENCE=only-managed \
    UV_COMPILE_BYTECODE=0 \
    npm_config_update_notifier=false

# Python, the backend's locked packages, and the backend itself. The backend
# is installed editable over an empty package: it reads its source from
# backend/src, which the copy of the tree below fills.
COPY --chown=ubuntu:ubuntu VERSION ./
COPY --chown=ubuntu:ubuntu backend/pyproject.toml backend/uv.lock backend/.python-version backend/
RUN mkdir -p backend/src/sunstone \
    && touch backend/src/sunstone/__init__.py \
    && cd backend \
    && uv sync --locked --no-dev

COPY --from=web --chown=ubuntu:ubuntu /work/frontend/node_modules frontend/node_modules
COPY --chown=ubuntu:ubuntu . .
RUN --network=none npm --prefix frontend run build

# Nothing syncs at a start, so the tests need no network.
ENV UV_NO_SYNC=1
WORKDIR /work/frontend
CMD ["npx", "playwright", "test"]
