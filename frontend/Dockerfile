# Prefer a host-built dist/ when present (avoids flaky npm inside some Docker Desktop setups).
# CI / clean builds still run npm ci + vite in this stage when dist/ is absent.
FROM node:22-bookworm-slim AS build
WORKDIR /app
ARG VITE_API_BASE_URL=/api/v1
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL \
    NPM_CONFIG_REGISTRY=https://registry.npmjs.org/ \
    NPM_CONFIG_FETCH_RETRIES=5 \
    NPM_CONFIG_FETCH_RETRY_MINTIMEOUT=20000 \
    NPM_CONFIG_FETCH_RETRY_MAXTIMEOUT=120000 \
    NPM_CONFIG_FETCH_TIMEOUT=600000 \
    NODE_OPTIONS=--dns-result-order=ipv4first
COPY package.json package-lock.json .npmrc ./
COPY . .
RUN if [ -f dist/index.html ]; then \
      echo "Using prebuilt frontend dist"; \
    else \
      echo "Building frontend inside Docker"; \
      npm ci --no-audit --no-fund && npm run build; \
    fi

FROM nginxinc/nginx-unprivileged:1.27-alpine
USER root
RUN apk add --no-cache curl
USER 101
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD curl -fsS http://127.0.0.1:8080/ >/dev/null || exit 1
