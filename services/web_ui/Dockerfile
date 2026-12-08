# ==============================================================================
# ProvenanceHub Web UI - Production Multi-Stage Dockerfile
# Air-Gapped Compliant, Static React 19 Frontend + Hardened Nginx
# ==============================================================================

# ------------------------------------------------------------------------------
# Stage 1: Build React Assets
# ------------------------------------------------------------------------------
FROM node:22-alpine AS builder

WORKDIR /app

# Copy dependency specifications
COPY package*.json ./

# Clean installation of dependencies
RUN npm ci

# Copy frontend source code
COPY . ./

# Build production bundle
RUN npm run build

# ------------------------------------------------------------------------------
# Stage 2: Minimal Nginx Runtime
# ------------------------------------------------------------------------------
FROM nginx:1.27-alpine-slim AS runner

LABEL maintainer="ProvenanceHub Infrastructure Team" \
      org.opencontainers.image.title="ProvenanceHub Web UI" \
      org.opencontainers.image.description="Hardened Nginx container serving ProvenanceHub Web Console" \
      org.opencontainers.image.version="1.0.0"

# Remove default nginx static files and config
RUN rm -rf /usr/share/nginx/html/* /etc/nginx/conf.d/default.conf

# Copy production static assets from builder stage
COPY --from=builder /app/dist /usr/share/nginx/html

# Copy custom Nginx configuration
COPY nginx.conf /etc/nginx/nginx.conf

# Ensure nginx cache and run directories are writable
RUN touch /tmp/nginx.pid && \
    chown -R nginx:nginx /tmp/nginx.pid /var/cache/nginx /var/log/nginx /usr/share/nginx/html

EXPOSE 80

# Switch to non-root nginx user
USER nginx

# Health check against internal /healthz endpoint
HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=3 \
    CMD wget -q -O /dev/null http://localhost:80/healthz || exit 1

CMD ["nginx", "-g", "daemon off;"]
