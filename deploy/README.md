# Deployment Layout

Deployment assets live under `deploy/` as the primary home for Compose-based runtime setup.

## Files

- `compose/docker-compose.yml`: shared multi-service stack
- `compose/docker-compose.dev.yml`: development override
- `compose/docker-compose.prod.yml`: production web override
- `env/api.env`: backend API runtime variables
- `env/web.env`: frontend runtime variables
- `env/instagram-worker.env`: Instagram worker runtime variables

PostgreSQL lokal sudah dipindahkan ke stack `infra/`, jadi `scraping_data` sekarang hanya
memakai database shared melalui external Docker network `infra_shared_network`.

## Usage

Start infra first:

```bash
cd ../infra
docker compose \
  -f compose/docker-compose.yml \
  -f compose/docker-compose.dev.yml \
  up -d
```

Development:

```bash
cd ../scraping_data
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.dev.yml \
  up --build -d
```

Production-like:

```bash
cd ../scraping_data
docker compose \
  -f deploy/compose/docker-compose.yml \
  -f deploy/compose/docker-compose.prod.yml \
  up --build -d
```

For production-like runs, copy each `*.env.example` into the matching `*.env` file and replace secrets or hostnames before starting the stack.

Database host for app services should point to `infra-postgres`, for example:

```env
DATABASE_URL=postgresql://scraping_data_user:replace-with-a-strong-password@infra-postgres:5432/scraping_data
```

The `web` service now builds static assets with `npm run build` and serves them with Nginx. Runtime API URL is injected from `deploy/env/web.env`, so you can change `VITE_API_BASE_URL` without rebuilding application code.

Security notes:

- `AUTH_JWT_SECRET` must be replaced before the API starts. Placeholder secrets now fail fast at startup.
- `API_CORS_ALLOWED_ORIGINS` must list explicit frontend origins. Wildcard `*` is rejected.
- Refresh tokens are issued via `HttpOnly` cookie settings controlled by `AUTH_REFRESH_COOKIE_*`.
- Login throttling is controlled by `AUTH_LOGIN_MAX_FAILURES`, `AUTH_LOGIN_WINDOW_MINUTES`, and `AUTH_LOGIN_LOCKOUT_MINUTES`.
