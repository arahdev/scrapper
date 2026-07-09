# Deployment Layout

Deployment assets live under `deploy/` as the primary home for Compose-based runtime setup.

## Files

- `compose/docker-compose.yml`: shared multi-service stack
- `compose/docker-compose.dev.yml`: development override
- `compose/docker-compose.prod.yml`: production web override
- `env/postgres.env`: PostgreSQL runtime variables
- `env/api.env`: backend API runtime variables
- `env/web.env`: frontend runtime variables
- `env/instagram-worker.env`: Instagram worker runtime variables

## Usage

Development:

```bash
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.dev.yml \
  up --build -d
```

Production-like:

```bash
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.prod.yml \
  up --build -d
```

For production-like runs, copy each `*.env.example` into the matching `*.env` file and replace secrets or hostnames before starting the stack.

The `web` service now builds static assets with `npm run build` and serves them with Nginx. Runtime API URL is injected from `deploy/env/web.env`, so you can change `VITE_API_BASE_URL` without rebuilding application code.
