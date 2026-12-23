#!/usr/bin/env bash
# Usage: deployment.sh {validate|up|down|status|logs [service]|update-backend}
set -euo pipefail
cd "$(dirname "$0")/../docker"

[[ -f .env ]] || { echo ".env is missing. Run: cp .env.example .env  and edit it"; exit 1; }

case "${1:-}" in
  validate)       docker compose config -q && echo "compose file is valid" ;;
  up)             docker compose up -d --build; docker compose ps ;;
  down)           docker compose down ;;
  status)         docker compose ps ;;
  logs)           docker compose logs --tail=50 ${2:-} ;;
  update-backend) docker compose build backend; docker compose up -d --no-deps backend ;;
  *)              echo "Usage: $0 {validate|up|down|status|logs [service]|update-backend}"; exit 64 ;;
esac
