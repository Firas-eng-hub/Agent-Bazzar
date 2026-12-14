# Build from the agentbazaar/ root: docker build -f services/web/Dockerfile -t agentbazaar/web .
FROM node:22-alpine AS build
WORKDIR /web
COPY services/web/package.json services/web/package-lock.json ./
RUN npm ci
COPY services/web/ ./
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29-alpine
# The base image lags behind Alpine security fixes (Trivy, step 8.3: CRITICAL CVE in brotli-libs).
USER root
RUN apk upgrade --no-cache
USER 101
COPY --from=build /web/dist /usr/share/nginx/html
COPY services/web/nginx.conf.template /etc/nginx/templates/default.conf.template
ENV GATEWAY_URL=http://gateway:8000
EXPOSE 8080
