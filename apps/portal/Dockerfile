FROM nginx:1.27.5-alpine@sha256:65645c7bb6a0661892a8b03b89d0743208a18dd2f3f17a54ef4b76fb8e2f2a10

COPY apps/portal/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY apps/portal/nginx/40-env-config.sh /docker-entrypoint.d/40-env-config.sh
COPY apps/portal/nginx/env-config.js.template /usr/share/nginx/html/env-config.js.template
COPY apps/portal/index.html /usr/share/nginx/html/index.html
COPY apps/portal/env-config.js /usr/share/nginx/html/env-config.js
COPY apps/portal/styles.css /usr/share/nginx/html/styles.css
COPY apps/portal/script.js /usr/share/nginx/html/script.js

RUN chmod +x /docker-entrypoint.d/40-env-config.sh

EXPOSE 80
