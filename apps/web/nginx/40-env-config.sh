#!/bin/sh
set -eu

envsubst '$VITE_API_BASE_URL' \
  < /usr/share/nginx/html/env-config.js.template \
  > /usr/share/nginx/html/env-config.js
