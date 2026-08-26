# ============================================================================
#  CiCasa Web — build statico servito da nginx
# ============================================================================
FROM node:22-alpine AS build

WORKDIR /app

# Le dipendenze si installano prima del sorgente: il layer resta in cache
# finche' package.json non cambia.
COPY package.json package-lock.json* ./
RUN npm ci --no-audit --no-fund

COPY tsconfig*.json vite.config.ts tailwind.config.js postcss.config.js index.html ./
COPY public ./public
COPY src ./src

ARG VITE_APP_NAME=CiCasa
ENV VITE_APP_NAME=$VITE_APP_NAME

RUN npm run build

# ----------------------------------------------------------------------------
FROM nginx:1.27-alpine

COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

# nginx:alpine gira gia' come non-root sulla porta 80 tramite capability.
EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD wget -q --spider http://127.0.0.1/ || exit 1

CMD ["nginx", "-g", "daemon off;"]
