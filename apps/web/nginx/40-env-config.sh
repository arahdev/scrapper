#!/bin/sh
set -eu

envsubst '$VITE_API_BASE_URL $VITE_LEAFLET_TILE_URL $VITE_LEAFLET_TILE_ATTRIBUTION' \
  < /usr/share/nginx/html/env-config.js.template \
  > /usr/share/nginx/html/env-config.js
