# Build stage: Vite production build
FROM node:22-alpine AS build

WORKDIR /app

COPY frontend/package*.json ./
# shortcut: npm install when no lockfile, add a lockfile to make builds reproducible
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi

COPY frontend/ ./
RUN npm run build

# Serve stage: nginx serves dist and proxies /api to the backend
FROM nginx:alpine

# nginx fills ${PORT} and ${BACKEND_URL} into this template at start (defaults suit docker compose; Railway sets its own)
COPY frontend/nginx.conf.template /etc/nginx/templates/default.conf.template
ENV PORT=3000 BACKEND_URL=http://backend:8000 RESOLVER=127.0.0.11
# warn-level error log: no startup notices in `docker compose up` output
RUN sed -i 's|^error_log .*|error_log /dev/stderr warn;|' /etc/nginx/nginx.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 3000
