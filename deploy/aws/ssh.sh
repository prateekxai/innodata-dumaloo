#!/usr/bin/env bash
# Reach the Kernle AI server that deploy.sh created.
#
#   ./deploy/aws/ssh.sh            a shell on the server
#   ./deploy/aws/ssh.sh logs       follow the app and Caddy logs
#   ./deploy/aws/ssh.sh restart    restart the containers
#   ./deploy/aws/ssh.sh <command>  run any command there
set -euo pipefail
export MSYS_NO_PATHCONV=1
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE="$HERE/.state"
NAME="${NAME:-kernle-ai}"
[ -f "$STATE/ip" ] || { echo "No server recorded in $STATE: run deploy.sh first." >&2; exit 1; }
IP="$(cat "$STATE/ip")"
OPTS=(-i "$STATE/$NAME.pem" -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$STATE/known_hosts")

case "${1:-}" in
  "")      exec ssh "${OPTS[@]}" "ubuntu@$IP" ;;
  logs)    exec ssh -t "${OPTS[@]}" "ubuntu@$IP" 'cd /opt/kernle/deploy/aws && sudo docker compose logs -f --tail 200' ;;
  restart) exec ssh "${OPTS[@]}" "ubuntu@$IP" 'cd /opt/kernle/deploy/aws && sudo docker compose restart' ;;
  *)       exec ssh "${OPTS[@]}" "ubuntu@$IP" "$@" ;;
esac
