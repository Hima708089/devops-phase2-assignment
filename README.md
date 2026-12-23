# DevOps Phase 2: Docker, Docker Compose and NGINX

Name: ________

## Overview and environment
A small notes application (frontend, backend API, PostgreSQL) run in Docker containers, managed with Docker Compose and exposed only through an NGINX container with HTTPS.

| Item | Value |
| --- | --- |
| OS | Ubuntu (laptop, Wi-Fi network) |
| Docker | 29.1.3, Compose 2.40.3 |
| Domain | `app.company.test` (hosts-file entry `127.0.0.1 app.company.test`) |
| Entry points | http://app.company.test:8080 (redirects), https://app.company.test:8443 |
| Images | `hims97/phase2-backend:1.0`, `hims97/phase2-frontend:1.0` on Docker Hub |

Ports 8080 and 8443 are used because the Phase 1 NGINX on this machine already uses 80 and 443.

## Architecture
See [documentation/architecture.md](documentation/architecture.md).

```
Browser -> NGINX container -> web_net -> frontend :3000
                                      -> backend  :5000 -> db_net (internal) -> PostgreSQL :5432 -> volume
```

## Dockerfiles and images
- `backend/Dockerfile`: multi-stage (dependencies, then a small runtime image), runs as the non-root `node` user, health check on `/health`. 200 MB.
- `frontend/Dockerfile`: `nginx-unprivileged` serving static files on port 3000, non-root (uid 101), health check on `/healthz`. 73.7 MB. A build stage was not needed for static files.
- `.dockerignore` files exclude `node_modules`, `.env`, `.git` and documents.
- No secret is in an image: the backend exits if `DB_PASSWORD` is missing.

## Networking and volumes
See [documentation/docker-networking.md](documentation/docker-networking.md). Custom bridge networks, Docker DNS (the backend connects to `db` by name), a named volume for PostgreSQL, and no published ports except NGINX.

## Docker Compose
`docker/docker-compose.yml` defines nginx, frontend, backend and db, with two networks (`web_net`, internal `db_net`), health checks, restart policies and start order (`depends_on: service_healthy`). Settings come from `docker/.env`; `docker/.env.example` is the template.

## NGINX and HTTPS
See [documentation/ssl-setup.md](documentation/ssl-setup.md). `nginx/nginx.conf` is the main file and `nginx/configurations/app.conf` holds the site: HTTP to HTTPS redirect, `/` to the frontend, `/api/` to the backend, forwarded client headers, separate access and error logs, custom 502/503 page, security headers, request limits, an IP allowlist on `/api/whoami`, and hidden server version.

## Commands
```bash
./scripts/deployment.sh validate        # check the compose file
./scripts/deployment.sh up              # build and start everything
./scripts/deployment.sh status          # container status
./scripts/deployment.sh logs backend    # recent logs of one service
./scripts/deployment.sh update-backend  # rebuild and restart only the backend
./scripts/deployment.sh down            # stop and remove containers (volume is kept)
```

## Reproduce and test
```bash
git clone https://github.com/Hima708089/devops-phase2-assignment.git
cd devops-phase2-assignment
cp docker/.env.example docker/.env            # then edit DB_PASSWORD
echo '127.0.0.1 app.company.test' | sudo tee -a /etc/hosts
mkdir -p nginx/certs
openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
  -keyout nginx/certs/app.key -out nginx/certs/app.crt \
  -subj "/CN=app.company.test" -addext "subjectAltName=DNS:app.company.test"
chmod 600 nginx/certs/app.key
./scripts/deployment.sh up
```
Then:
```bash
curl -sI http://app.company.test:8080/                 # 301
curl -skI https://app.company.test:8443/               # 200 and security headers
curl -sk https://app.company.test:8443/api/health      # {"status":"ok","database":"connected"}
```

## Issues and troubleshooting
All failures, investigations, root causes and fixes are in [documentation/troubleshooting.md](documentation/troubleshooting.md).

## Evidence
Screenshots are in [screenshots/docker](screenshots/docker), [screenshots/compose](screenshots/compose) and [screenshots/nginx](screenshots/nginx).

## Limitations
- The certificate is self-signed, so browsers show a warning.
- The allowlist uses the Docker gateway address (this laptop); on a server it would use an office or VPN address.
- The redirect port 8443 is set in `app.conf` for this lab; on standard ports use `https://$host$request_uri`.
- Docker Hub repositories are used for the images; the database password is a lab value in an untracked `.env`.

## About the evidence images
The terminal images in `screenshots/` show the real output of the commands printed at the top of each image, captured on my laptop and rendered to PNG (the host name and time are in each footer). The failure-test images (`compose/11` and `compose/12`) show output I saved while running those tests. The certificate warning, the application page and the Docker Hub page are real browser screenshots.
