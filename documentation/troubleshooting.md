# Troubleshooting and failure simulations

All failures were created on purpose. `dc` below means `docker compose -f docker/docker-compose.yml`.

## Day 1: container exits after starting
- **What happened:** the backend image was started without `DB_PASSWORD`.
- **Symptoms:** `docker ps -a` showed `Exited (1)` one second after start.
- **Investigation:** `docker logs p2-fail` printed `FATAL: DB_PASSWORD is not set`; `docker inspect -f '{{.State.ExitCode}}'` returned 1.
- **Root cause:** the app deliberately refuses to start without its password, so no secret is baked into the image.
- **Resolution:** pass the password at run time (`-e DB_PASSWORD=...`, later through `.env`).
- **Verification:** the container became healthy.

## 1. Frontend container stopped
- **What happened:** `dc stop frontend`.
- **Symptoms:** the page returned 502 while `/api/health` still returned 200.
- **Investigation:** `dc ps -a` showed `frontend Exited (0)`; the NGINX error log said `frontend could not be resolved (2: Server failure)`.
- **Root cause:** the container was stopped, so Docker's DNS no longer had its name.
- **Resolution:** `dc start frontend`.
- **Verification:** after 15 seconds the page returned 200.

## 2. Backend returns 502 while its container is running
- **What happened:** `backend:5000` was changed to `backend:5001` in `app.conf` and NGINX was reloaded.
- **Symptoms:** `/api/health` returned 502, the frontend returned 200, and `dc ps` showed the backend `healthy`.
- **Investigation:** the NGINX error log said `connect() failed (111: Connection refused) ... upstream: http://172.30.0.3:5001`. `wget http://backend:5000/health` from the NGINX container worked.
- **Root cause:** wrong port in the proxy configuration. The backend itself was fine.
- **Resolution:** restored the backed-up `app.conf`, ran `nginx -t` and reloaded.
- **Verification:** `/api/health` returned 200.
- **Note:** a reload is graceful, so wait a moment before testing. On my first attempt the old workers were still answering.

## 3. Database data disappears
- **What happened:** a throwaway `postgres:16-alpine` container was started without a named volume. A table was created, then the container was removed and recreated.
- **Symptoms:** `ERROR: relation "t" does not exist`.
- **Investigation:** `docker inspect` showed the first container used an anonymous volume (caceea7b...) and the new one got a different one (3da856bd...).
- **Root cause:** without a named volume, each new container receives a new anonymous volume, so the old data is orphaned.
- **Resolution:** the real database mounts the named volume `p2app_pgdata`. The test container and its volumes were removed.
- **Verification:** notes in the real stack survived `docker compose down` and `up`.

## 4. NGINX cannot resolve the backend
- **What happened:** the backend container was disconnected from `p2app_web_net`.
- **Symptoms:** `/api/health` returned 502.
- **Investigation:** `nslookup backend 127.0.0.11` from NGINX returned SERVFAIL; the NGINX log said `backend could not be resolved`; `docker inspect` showed the backend only on `p2app_db_net`; `dc ps` still showed it `healthy`.
- **Root cause:** the backend was not on the network NGINX uses, even though its container was healthy.
- **Resolution:** `docker network connect --alias backend p2app_web_net <container>`.
- **Verification:** after about 12 seconds (DNS cache of 10 s) `/api/health` returned 200.

## 5. Application cannot connect to the database (credentials)
- **What happened:** `DB_PASSWORD` in `docker/.env` was changed to `wrongpass` and `docker compose up -d` was run.
- **Symptoms:** backend and db both showed `healthy`; the backend logged `waiting for database: password authentication failed for user "appuser"`; `/api/health` returned 503 and `/api/notes` returned `database unavailable`.
- **Investigation:** `pg_isready -U appuser -d appdb` reported `accepting connections`, so the database was running. Both services had received the same wrong value, yet authentication still failed.
- **Root cause:** the password in the existing volume did not change. PostgreSQL reads `POSTGRES_PASSWORD` only when it initialises an empty data directory, so the backend sent a password that the database did not expect.
- **Resolution:** restored `docker/.env` and ran `docker compose up -d`.
- **Verification:** `/api/health` returned 200 and both notes were still listed.
- **Lesson:** the container health checks passed; only the application-level check (`/api/health`) showed the fault.

## 6. Container restarts continuously (exit code and resource limit)
- **What happened:** a test container with `--memory 64m` ran a program that allocated 100 MB.
- **Symptoms:** `Restarting (137)`; `RestartCount` rose to 7 within 12 seconds; `docker logs` was empty.
- **Investigation:** `docker inspect` gave `exit=137 oomkilled=true`.
- **Root cause:** the container exceeded its memory limit and the kernel killed it (137 = 128 + signal 9). The restart policy then kept restarting it.
- **Resolution:** recreated it with `--memory 256m`.
- **Verification:** `status=running restarts=0 oomkilled=false`.

## 7. Application not reachable from outside (port mapping and firewall)
| Test container | Result |
| --- | --- |
| no published port | `000` even on 127.0.0.1 |
| `-p 127.0.0.1:8085:80` | 200 on 127.0.0.1, `000` through the LAN IP 192.168.29.79 |
| `-p 8085:80` | 200 through the LAN IP |

- **Investigation:** `docker port` showed `127.0.0.1:8085` in the second case and `0.0.0.0:8085` in the third. The service was healthy inside every container.
- **Root cause:** reachability is decided by the port mapping and the address it is bound to.
- **Firewall:** UFW is inactive on this laptop. Docker also adds its own rules for published ports, so UFW rules alone do not control them.
- **Not tested:** an AWS security group, because this is a laptop. On EC2 the security group and the host firewall must also allow the port.

## 8A. HTTPS stops working (wrong certificate path)
- **What happened:** `ssl_certificate` was changed to a file that does not exist and NGINX was restarted.
- **Symptoms:** `nginx Restarting (1)`; the site returned no response (000).
- **Investigation:** `nginx -t` and `docker compose logs nginx` both said `cannot load certificate "/etc/nginx/certs/app-missing.crt": No such file or directory`.
- **Root cause:** the configuration pointed to a missing file, so NGINX exited at start-up and Docker kept restarting it.
- **Resolution:** restored the backed-up `app.conf` and restarted.
- **Verification:** nginx `healthy` and HTTPS returned 200.
- **Note:** a restart with an invalid configuration takes the site down; a failed reload (scenario 8B) does not. That is why the configuration is validated first.

## 8B. HTTPS: certificate replaced, key does not match
- **What happened:** `app.crt` was replaced by a certificate made with a different key.
- **Symptoms:** `nginx -t` failed; the reload failed.
- **Investigation:** `SSL_CTX_use_PrivateKey ... key values mismatch`. The site still returned 200.
- **Root cause:** certificate and private key must be a matching pair. Because the reload failed, NGINX kept its previous working configuration.
- **Resolution:** restored the original `app.crt`, validated and reloaded.
- **Verification:** HTTPS returned 200.

## B1. NGINX starts before the backend is ready
- **What happened:** the backend was stopped and the NGINX container was force-recreated.
- **Symptoms:** none at start-up: NGINX was `healthy`; the frontend returned 200 and the API returned 502.
- **Investigation:** after `docker compose start backend` the API returned 200 without restarting NGINX. As a comparison, a configuration with a fixed `proxy_pass http://backend:5000` failed `nginx -t` with `host not found in upstream "backend"`.
- **Root cause (of the risk):** NGINX looks up a fixed upstream name once at start-up and refuses to start if it does not resolve, which causes a restart loop.
- **Resolution (built in):** `resolver 127.0.0.11` with `set $backend http://backend:5000` makes NGINX resolve the name at request time. `depends_on: condition: service_healthy` also orders the start.
- **Verification:** see above.

## B2. Backend recreated with a different IP address
- **What happened:** the backend was stopped and another container took its address (172.30.0.4), so the recreated backend received 172.30.0.5.
- **Symptoms:** none for users.
- **Investigation:** the IP before and after was read with `docker inspect`; `/api/health` through NGINX returned 200 after about 20 seconds.
- **Root cause (of the risk):** container IP addresses are not stable.
- **Resolution (built in):** NGINX uses the service name and re-resolves it every 10 seconds (`valid=10s`); the backend connects to `db` by name.
- **Verification:** HTTP 200 through NGINX.

## B3. Frontend container exits unexpectedly
- **What happened:** an invalid line (`bad_directive on;`) was appended to `frontend/default.conf` and the image was rebuilt.
- **Symptoms:** `frontend Restarting (1)`, restart count 8, page returned 502.
- **Investigation:** `docker compose logs frontend` showed `unknown directive "bad_directive" in /etc/nginx/conf.d/default.conf:18`; `docker inspect` gave `exit=1`.
- **Root cause:** an invalid NGINX configuration was baked into the image, so NGINX exited at start-up and the restart policy kept restarting it.
- **Resolution:** restored the file, rebuilt the image and recreated only the frontend.
- **Verification:** frontend `healthy`; the page returned 200.

## B4. Update the backend without recreating other services
- **What happened:** a log line was added to `server.js` and `./scripts/deployment.sh update-backend` was run (`docker compose build backend` then `up -d --no-deps backend`).
- **Observation:** only the backend was recreated (`Up 12 seconds`); `db`, `frontend` and `nginx` kept running. The backend log showed `version 1.1`.
- **Why it works:** `--no-deps` stops Compose from touching the services the backend depends on. The change was then reverted with the same command.


## Coverage of the scenarios in the assignment sheet
| Sheet scenario | Where |
| --- | --- |
| Frontend container stopped | 1 |
| Backend 502 while the container runs | 2 |
| Database data disappears | 3 |
| NGINX cannot resolve backend | 4 |
| Application cannot connect to database | 5 |
| Container continuously restarts | 6 (exit code 137), B3 |
| Application inaccessible externally | 7 |
| HTTPS stops working | 8A, 8B |
| PostgreSQL running but backend cannot connect | 5 |
| Backend starts before the database | docker-networking.md |
| Frontend exits unexpectedly | B3 |
| Healthy container but application not responding | 5 |
| Update only the backend | B4 |
| NGINX starts before the backend | B1 |
| Backend receives a different IP | B2 |
| Certificate warning | ssl-setup.md |
| Invalid configuration, restart loop | 8A |
| Backend unavailable while NGINX runs | 2, B1 |
| Configuration change makes the app inaccessible | 2 |
