# The Sunstone dev instance's image: Node.js and uv pinned as the package
# build pins them (packaging/Dockerfile), and rsync to copy the web UI's
# source. uv brings the Python that backend/.python-version names. The
# working tree is mounted at run time (compose.yaml), never copied in.

# uv 0.14.0, pinned by image digest.
FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

# Node.js 26.15.1, frontend/.node-version, pinned by image digest.
FROM node:26.15.1-trixie-slim@sha256:a74d637856659a6f5bb7e8e815a0c9c0be1901711ae0d0279c1e8a53e8d0c27e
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
