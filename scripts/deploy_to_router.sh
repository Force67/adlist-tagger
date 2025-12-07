#!/usr/bin/env bash
set -euo pipefail

# Deploy generated block/allow lists to an OpenWrt router running AdGuard Home.
# Defaults: router 192.168.8.1, user root, password read from secret.txt in repo root.
# Requires: ssh/scp. sshpass is optional (used if found and a password file is present).

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PASSWORD_FILE="${PASSWORD_FILE:-"$ROOT_DIR/secret.txt"}"
ROUTER="${ROUTER:-192.168.8.1}"
ROUTER_USER="${ROUTER_USER:-root}"
REMOTE_DIR="${REMOTE_DIR:-/www/filters}"

BLOCK_FILE="$ROOT_DIR/dist/block.txt"
ALLOW_FILE="$ROOT_DIR/dist/allow.txt"

if [[ ! -f "$BLOCK_FILE" ]]; then
  echo "Missing $BLOCK_FILE. Run scripts/rewrite_lists.py first." >&2
  exit 1
fi

if [[ ! -f "$ALLOW_FILE" ]]; then
  echo "Missing $ALLOW_FILE. Run scripts/rewrite_lists.py first." >&2
  exit 1
fi

PASSWORD=""
if [[ -f "$PASSWORD_FILE" ]]; then
  PASSWORD="$(<"$PASSWORD_FILE")"
fi

SSH_BASE=(ssh -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$ROOT_DIR/.known_hosts")
# -O forces legacy SCP (Dropbear lacks SFTP)
SCP_BASE=(scp -O -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$ROOT_DIR/.known_hosts")

if [[ -n "$PASSWORD" ]] && command -v sshpass >/dev/null 2>&1; then
  SSH_BASE=(sshpass -p "$PASSWORD" "${SSH_BASE[@]}")
  SCP_BASE=(sshpass -p "$PASSWORD" "${SCP_BASE[@]}")
else
  echo "sshpass not available or password file missing; will rely on key auth or interactive password prompt."
fi

echo "Creating remote directory $REMOTE_DIR on $ROUTER ..."
"${SSH_BASE[@]}" "$ROUTER_USER@$ROUTER" "mkdir -p '$REMOTE_DIR'"

echo "Copying block list..."
"${SCP_BASE[@]}" "$BLOCK_FILE" "$ROUTER_USER@$ROUTER:$REMOTE_DIR/block.txt"

echo "Copying allow list..."
"${SCP_BASE[@]}" "$ALLOW_FILE" "$ROUTER_USER@$ROUTER:$REMOTE_DIR/allow.txt"

WEB_PATH="${REMOTE_DIR#/www}"  # strip /www to form URL path
[[ "$WEB_PATH" == "$REMOTE_DIR" ]] && WEB_PATH="$REMOTE_DIR" # if not under /www, leave as-is

echo "Done. Use these URLs in AdGuard Home:"
echo "  Block: http://$ROUTER$WEB_PATH/block.txt"
echo "  Allow: http://$ROUTER$WEB_PATH/allow.txt"
