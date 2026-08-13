FROM node:20-alpine@sha256:fb4cd12c85ee03686f6af5362a0b0d56d50c58a04632e6c0fb8363f609372293 AS base

WORKDIR /app

COPY apps/portal/package.json apps/portal/package-lock.json ./
RUN npm install

FROM base AS dev

COPY apps/portal .

EXPOSE 4173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

FROM base AS build

COPY apps/portal .

RUN npm run build

FROM nginx:1.27.5-alpine@sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76fb8e2f2a10 AS production

COPY apps/portal/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY apps/portal/nginx/40-env-config.sh /docker-entrypoint.d/40-env-config.sh
COPY apps/portal/nginx/env-config.js.template /usr/share/nginx/html/env-config.js.template
COPY apps/portal/env-config.js /usr/share/nginx/html/env-config.js
COPY --from=build /app/dist /usr/share/nginx/html

RUN chmod +x /docker-entrypoint.d/40-env-config.sh

EXPOSE 80
