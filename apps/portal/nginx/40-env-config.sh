#!/bin/sh
set -eu

envsubst '$PORTAL_API_BASE_URL $GOOGLE_OAUTH_CLIENT_ID $VITE_LEAFLET_TILE_URL $VITE_LEAFLET_TILE_ATTRIBUTION' \
  < /usr/share/nginx/html/env-config.js.template \
  > /usr/share/nginx/html/env-config.js
