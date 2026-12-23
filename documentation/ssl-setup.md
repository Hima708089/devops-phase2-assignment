# HTTPS and security

## Certificate (lab, self-signed)
```bash
mkdir -p nginx/certs
openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
  -keyout nginx/certs/app.key -out nginx/certs/app.crt \
  -subj "/CN=app.company.test" -addext "subjectAltName=DNS:app.company.test"
chmod 600 nginx/certs/app.key
```
The certificate folder is mounted read-only into NGINX (`../nginx/certs:/etc/nginx/certs:ro`). `nginx/certs/` and `docker/.env` are listed in `.gitignore`, and the key is not in any image.

## Settings (nginx/configurations/app.conf)
| Requirement | Setting |
| --- | --- |
| HTTPS | `listen 443 ssl`, TLS 1.2 and 1.3 |
| Redirect | port 80 returns 301 to https://app.company.test:8443 |
| Headers | nosniff, X-Frame-Options DENY, Referrer-Policy, Permissions-Policy, HSTS (max-age=300 in the lab) |
| Hide information | `server_tokens off` |
| Limits | `client_max_body_size 1m`, 15 s body and header timeouts |
| Allowlist | `/api/whoami` allows only 172.30.0.1 (the Docker gateway, i.e. this laptop) |

## Test results
| Test | Result |
| --- | --- |
| HTTP request | 301 to https://app.company.test:8443/ |
| HTTPS request | 200, `Server: nginx` with no version, five security headers |
| curl without trusting the certificate | exit code 60, HTTP 000 |
| curl with `--cacert nginx/certs/app.crt` | 200 |
| /api/whoami from the laptop | 200 |
| /api/whoami from another container | 403 |
| 2 MB upload | 413 |

## Browser warning
Chrome showed `NET::ERR_CERT_AUTHORITY_INVALID`: the certificate is self-signed, so no trusted authority vouches for it. For production, use a certificate from a trusted authority (for example Let's Encrypt, which needs a real public domain).

## Validate and roll back
1. Back up: `cp nginx/configurations/app.conf ~/app.conf.good`
2. Change the file, then validate: `docker compose -f docker/docker-compose.yml exec nginx nginx -t`
3. Apply only if valid: `... exec nginx nginx -s reload`
4. Check with curl. If it fails, restore the backup, run `nginx -t` and reload again.

Reload is graceful: wait a few seconds before testing. If a reload fails, NGINX keeps serving the old configuration; a container restart would not be safe in that case.
