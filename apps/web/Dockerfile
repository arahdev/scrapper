FROM node:20-alpine@sha256:fb4cd12c85ee03686f6af5362a0b0d56d50c58a04632e6c0fb8363f609372293 AS base

WORKDIR /app

COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm install

FROM base AS dev

COPY apps/web .

EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

FROM base AS build

ARG VITE_API_BASE_URL=https://api.socialintelligence.my.id
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

COPY apps/web .

RUN npm run build

FROM nginx:1.27.5-alpine@sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76fb8e2f2a10 AS production

COPY apps/web/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY apps/web/nginx/40-env-config.sh /docker-entrypoint.d/40-env-config.sh
COPY apps/web/nginx/env-config.js.template /usr/share/nginx/html/env-config.js.template
COPY --from=build /app/dist /usr/share/nginx/html

RUN chmod +x /docker-entrypoint.d/40-env-config.sh

EXPOSE 80
