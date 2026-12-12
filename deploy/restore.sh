#!/usr/bin/env bash
# Restores MongoDB from a backup made by backup.sh.
# THIS REPLACES ALL CURRENT DATABASE CONTENT.
#
#   bash deploy/restore.sh deploy/backups/mongo-2027-01-05_020000.gz
#
# Encrypted backups (.gpg) must be decrypted first:  gpg --decrypt FILE.gpg > FILE
# Optional settings: PROJECT (default avr_prod), COMPOSE_FILE (default docker-compose.prod.yml),
# CONFIRM=yes to skip the question (for scripted drills).
#
# Practise this on a staging server BEFORE you need it. A backup you have never restored is
# only a hope.
set -euo pipefail
cd "$(dirname "$0")/.."

PROJECT="${PROJECT:-avr_prod}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
FILE="${1:?Usage: bash deploy/restore.sh deploy/backups/mongo-YYYY-MM-DD_HHMMSS.gz}"

if [ ! -s "$FILE" ]; then
  echo "ERROR: $FILE does not exist or is empty." >&2
  exit 1
fi
case "$FILE" in
  *.gpg) echo "ERROR: decrypt first:  gpg --decrypt $FILE > ${FILE%.gpg}" >&2; exit 1 ;;
esac

if [ "${CONFIRM:-}" != "yes" ]; then
  read -r -p "This will REPLACE all data in MongoDB (project $PROJECT) with $FILE. Type 'restore' to continue: " answer
  if [ "$answer" != "restore" ]; then
    echo "Cancelled. Nothing was changed."
    exit 1
  fi
fi

docker compose -p "$PROJECT" -f "$COMPOSE_FILE" exec -T mongodb sh -c \
  'mongorestore --archive --gzip --drop -u "$MONGO_INITDB_ROOT_USERNAME" -p "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin' \
  < "$FILE"

echo "Restore finished. Check:  curl https://YOUR_DOMAIN/health"
echo "If uploaded documents no longer answer questions, re-index them with the reprocess endpoint."
