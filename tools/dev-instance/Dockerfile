# The Sunstone dev instance's image: Node.js and uv pinned as the package
# build pins them (packaging/Dockerfile), and rsync to copy the web UI's
# source. uv brings the Python that backend/.python-version names. The
# working tree is mounted at run time (compose.yaml), never copied in.

# uv 0.13.12, pinned by image digest.
FROM ghcr.io/astral-sh/uv:0.13.12@sha256:9a080616fc96583cc7014041433121eec66b0e00d255a25b4d9ba81397716fbb AS uv

# Node.js 26.14.0, frontend/.node-version, pinned by image digest.
FROM node:26.14.0-trixie-slim@sha256:0266f6c9d930c7e62881a56f737231ea23fc02b0e96703da0784a09032f71389
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends rsync \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /uvx /usr/local/bin/
# The image's node account runs everything. Its directories exist here, so the
# named volumes mounted on them start out owned by it.
RUN install -d -o node -g node /venv /work /state /home/node/.cache
COPY run.sh /usr/local/bin/sunstone-dev
USER node
ENV UV_PROJECT_ENVIRONMENT=/venv \
    UV_CACHE_DIR=/home/node/.cache/uv \
    UV_PYTHON_INSTALL_DIR=/home/node/.cache/python \
    UV_LINK_MODE=copy \
    npm_config_cache=/home/node/.cache/npm \
    npm_config_update_notifier=false
CMD ["sunstone-dev"]
