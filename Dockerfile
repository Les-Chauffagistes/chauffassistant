FROM node:22-bookworm-slim AS zigbee-deps
WORKDIR /app/zigbee
COPY zigbee/package.json zigbee/package-lock.json ./
RUN npm ci --omit=dev

FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates libudev1 libstdc++6 libatomic1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 1000 --create-home app \
    && mkdir -p /app/state && chown app:app /app/state
WORKDIR /app
COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY backend /tmp/backend
RUN pip install --no-cache-dir --no-deps /tmp/backend && rm -rf /tmp/backend
COPY --from=zigbee-deps /usr/local/bin/node /usr/local/bin/node
COPY --from=zigbee-deps /app/zigbee/node_modules ./zigbee/node_modules
COPY zigbee/package.json zigbee/bridge.mjs zigbee/protocol.mjs ./zigbee/
COPY --chmod=755 scripts/server /server
ARG VERSION=dev
ARG REVISION=unknown
ENV VERSION=$VERSION REVISION=$REVISION PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    HTTP_ADDR=:8080 STATE_DIR=/app/state/preferences ZIGBEE_DATA_DIR=/app/state/zigbee ZIGBEE_SCRIPT=/app/zigbee/bridge.mjs
USER app
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 CMD ["/server", "--healthcheck"]
ENTRYPOINT ["/server"]
