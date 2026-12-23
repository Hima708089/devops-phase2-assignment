# Architecture

## Flow
```
Browser -> host ports 8080 (HTTP) / 8443 (HTTPS)
        -> NGINX container (80/443)
        -> web_net (172.30.0.0/24)
             -> frontend container :3000
             -> backend container  :5000
        -> db_net (internal) -> PostgreSQL container :5432 -> volume pgdata
```
Only NGINX publishes a host port. Frontend, backend and database ports are not published.

## Services
| Service | Image | Runs as | Notes |
| --- | --- | --- | --- |
| nginx | nginx:1.27-alpine | master root, workers nginx | reverse proxy, TLS, headers, logs |
| frontend | built from `nginxinc/nginx-unprivileged:1.27-alpine` (73.7 MB) | uid 101 (nginx) | static page on port 3000 |
| backend | built from `node:20-alpine`, multi-stage (200 MB, 49 MB compressed) | uid 1000 (node) | Node.js + Express + pg on port 5000 |
| db | postgres:16-alpine | postgres | data in named volume `pgdata` |

## Networks and volumes
- `web_net` (172.30.0.0/24): nginx, frontend, backend.
- `db_net` (`internal: true`): backend and db only. NGINX cannot resolve `db`.
- `pgdata`: PostgreSQL data. `nginx_logs`: NGINX logs.

## Decisions
- Host ports 80 and 443 are used by the Phase 1 NGINX, so Phase 2 uses 8080 and 8443.
- Secrets come from `docker/.env` (not committed). `DB_PASSWORD` is required; the backend exits if it is missing.
- NGINX resolves `frontend` and `backend` at request time (`resolver 127.0.0.11`), so it starts even if a backend is down and follows a recreated container's new IP.
- Container health checks: backend `/health` (liveness), frontend `/healthz`, nginx `/nginx-health`. `/api/health` also checks the database.
- Start order: db healthy, then backend, then frontend, then nginx (`depends_on: service_healthy`).

## Deployment
`scripts/deployment.sh {validate|up|down|status|logs|update-backend}` wraps the Compose commands.
