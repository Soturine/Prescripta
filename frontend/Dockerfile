# syntax=docker/dockerfile:1.11
FROM node:24.24.0-trixie-slim@sha256:fc3d17e5f2086c620cceb5410af6a7b1e44e6e3079865fbd991101784c896fe6 AS build

ENV NPM_CONFIG_FETCH_RETRIES=4 \
    NPM_CONFIG_FETCH_RETRY_MINTIMEOUT=10000 \
    NPM_CONFIG_FETCH_RETRY_MAXTIMEOUT=60000

WORKDIR /app
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
COPY scripts/check_install_scripts.mjs scripts/install-script-policy.json /tmp/prescripta-scripts/
RUN --mount=type=cache,target=/root/.npm,sharing=locked \
    npm install --global npm@11.18.0 \
    && node /tmp/prescripta-scripts/check_install_scripts.mjs /app/package-lock.json \
    && npm ci --prefer-offline --no-audit --no-fund

COPY frontend/index.html frontend/tsconfig.json frontend/tsconfig.node.json frontend/vite.config.ts ./
COPY frontend/public ./public
COPY frontend/src ./src

ARG VITE_API_URL=http://localhost:8000/api
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

# A CSP só libera a API para a qual este build aponta.
COPY frontend/nginx.conf scripts/render_nginx_conf.mjs /tmp/prescripta-nginx/
RUN node /tmp/prescripta-nginx/render_nginx_conf.mjs /tmp/prescripta-nginx/nginx.conf /tmp/nginx.conf

# `alpine-slim` não traz os módulos xslt/image/geoip nem libxml2, que este site estático não usa.
FROM nginx:1.30.7-alpine-slim@sha256:8c950211a641ec5b23f265450517001f6bcca533666120ebe36cb4cff3d00a55

# A imagem oficial fica atrás dos pacotes corrigidos do Alpine. As versões mínimas fazem o build
# falhar, em vez de publicar silenciosamente uma imagem vulnerável.
RUN apk add --no-cache --upgrade \
    'busybox>=1.37.0-r35' 'busybox-binsh>=1.37.0-r35' 'ssl_client>=1.37.0-r35' \
    'libcrypto3>=3.5.10-r0' 'libssl3>=3.5.10-r0'

COPY --from=build /tmp/nginx.conf /etc/nginx/nginx.conf
COPY --from=build --chown=nginx:nginx /app/dist /usr/share/nginx/html

USER nginx
EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=5 \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/healthz"]

CMD ["nginx", "-g", "daemon off;"]
