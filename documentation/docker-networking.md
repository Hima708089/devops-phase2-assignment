# Docker networking and storage

## Custom bridge network (manual stage)
`docker network create p2-net` gave subnet 172.21.0.0/16. Containers: p2-db 172.21.0.2, p2-backend 172.21.0.3, p2-frontend 172.21.0.4.

## DNS
Inside `p2-net`, Docker's DNS (127.0.0.11) resolved both `db` (a network alias) and `p2-db` to 172.21.0.2. The backend connects to the host name `db`, never to an IP.

On the **default bridge**, `nslookup p2-db` asked the host's DNS server (192.168.29.1) and returned NXDOMAIN: container names work only on user-defined networks.

## Disconnecting a container
`docker network disconnect p2-net p2-db`: `nslookup db` returned SERVFAIL, `/api/health` returned 503, the backend kept running. `docker network connect --alias db p2-net p2-db` restored it (the alias must be given again).

## Backend starts before the database
With the database stopped and the backend restarted, `/health` stayed `alive` and `/api/health` returned 503. The backend logged `waiting for database` every 3 seconds and logged `database ready` after the database started. It does not crash.

## Bridge versus host
Bridge: the container has its own private address and ports must be published. Host: the container shares the laptop's network, with no isolation and no port mapping. This project uses bridge networks.

## Persistence
A note saved through the API survived `docker rm -f p2-db` and a new container using the same volume `p2-pgdata`. The data lives in the volume, not in the container. After `docker compose down` and `up`, both notes were still present in `p2app_pgdata`.

## Exposure
`docker port p2-db` printed nothing: no host port is published. In Compose, `docker compose ps` shows a host port only for nginx (`0.0.0.0:8080->80/tcp`). From the nginx container, `wget http://db:5432` failed with `bad address 'db:5432'`, because the database is on `db_net` only.

## Client IP
Through the published port, requests from this laptop reach the backend with `X-Real-IP` set to the Docker gateway (for example 172.22.0.1), not the laptop's own address. This is how Docker presents local connections to published ports.
