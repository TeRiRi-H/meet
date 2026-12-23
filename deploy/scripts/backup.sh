#!/usr/bin/env bash
set -euo pipefail

# 建议在宿主机 crontab 中添加：
# 0 4 * * * /path/to/meet/deploy/scripts/backup.sh >> /var/log/penggemian-backup.log 2>&1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_DIR="$(dirname "$SCRIPT_DIR")"
BACKUP_DIR="${BACKUP_DIR:-$(dirname "$DEPLOY_DIR")/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"

mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="${BACKUP_DIR}/penggemian-${STAMP}.sql.gz"

docker compose -f "${DEPLOY_DIR}/docker-compose.yml" exec -T postgres \
    pg_dump -U penggemian -d penggemian | gzip > "$OUT_FILE"

find "$BACKUP_DIR" -name "penggemian-*.sql.gz" -type f -mtime +"$RETENTION_DAYS" -delete
echo "[$(date -u +%FT%TZ)] Backup saved: ${OUT_FILE}"
