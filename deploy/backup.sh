#!/usr/bin/env bash
# Backs up MongoDB (the source of truth) and the ChromaDB volume.
# Run from anywhere:   bash deploy/backup.sh
#
# Optional settings (environment variables):
#   PROJECT               Docker Compose project name           (default: avr_prod)
#   COMPOSE_FILE          Compose file to use                   (default: docker-compose.prod.yml)
#   KEEP_DAYS             Delete backups older than this        (default: 14)
#   BACKUP_GPG_RECIPIENT  Encrypt each file for this GPG key    (default: not encrypted)
#
# Backups contain personal data (names, phone numbers, transcripts). They are created readable
# by the current user only. Copy them OFF this server, encrypted, or a server failure loses both.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."

PROJECT="${PROJECT:-avr_prod}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
KEEP_DAYS="${KEEP_DAYS:-14}"
OUT="deploy/backups"
STAMP="$(date +%F_%H%M%S)"
mkdir -p "$OUT"

dc() { docker compose -p "$PROJECT" -f "$COMPOSE_FILE" "$@"; }

protect() {  # optionally encrypt a finished backup file
  if [ -n "${BACKUP_GPG_RECIPIENT:-}" ]; then
    gpg --batch --yes --trust-model always --encrypt --recipient "$BACKUP_GPG_RECIPIENT" "$1"
    rm -f "$1"
    echo "  encrypted: $1.gpg"
  fi
}

echo "[1/3] MongoDB dump"
MONGO_FILE="$OUT/mongo-$STAMP.gz"
dc exec -T mongodb sh -c \
  'mongodump --archive --gzip -u "$MONGO_INITDB_ROOT_USERNAME" -p "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin' \
  > "$MONGO_FILE.partial"
if [ ! -s "$MONGO_FILE.partial" ]; then
  rm -f "$MONGO_FILE.partial"
  echo "ERROR: the MongoDB dump is empty. Nothing was saved." >&2
  exit 1
fi
mv "$MONGO_FILE.partial" "$MONGO_FILE"
protect "$MONGO_FILE"

echo "[2/3] ChromaDB volume (best effort: MongoDB is the source of truth, and documents can be"
echo "      re-indexed with the reprocess endpoint if this copy is ever unusable)"
CHROMA_FILE="$OUT/chroma-$STAMP.tgz"
docker run --rm --user "$(id -u):$(id -g)" \
  -v "${PROJECT}_chroma_data:/data:ro" -v "$PWD/$OUT:/out" \
  alpine:3 tar czf "/out/chroma-$STAMP.tgz" -C /data .
protect "$CHROMA_FILE"

echo "[3/3] Removing backups older than $KEEP_DAYS days"
find "$OUT" -maxdepth 1 -type f \( -name 'mongo-*' -o -name 'chroma-*' \) -mtime +"$KEEP_DAYS" -print -delete

echo "Done. Files in $OUT:"
ls -lh "$OUT"
