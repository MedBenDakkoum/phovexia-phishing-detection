# Frontend image: React SPA built by Vite, served by nginx as a NON-ROOT
# user, proxying /api and Django static files exactly like
# backend/deploy/nginx.conf (see nginx.conf in this folder).
#
# Stage 1 builds the static bundle; node_modules, dist and test artefacts
# never reach the runtime image (see .dockerignore).
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
# `npm ci` is reproducible: it installs exactly package-lock.json.
RUN npm ci
COPY . .
# Same-origin by default: the browser calls /api/... and nginx proxies it.
ARG VITE_API_URL=""
ENV VITE_API_URL=${VITE_API_URL}
RUN npm run build

# Stage 2: unprivileged nginx (uid 101, listens on 8080, no root master
# process). The SPA lands in the same /usr/share/nginx/html directory used
# by the local `docker cp frontend/dist/. backend-nginx-1:...` workflow.
FROM nginxinc/nginx-unprivileged:1.29-alpine AS runtime
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 8080
