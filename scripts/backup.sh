#!/bin/bash
#
# CertifyPro Automated Backup Script
# 
# Backs up:
# 1. PostgreSQL database (pg_dump)
# 2. Local storage files (if STORAGE_BACKEND=local)
# 3. Uploads to Cloudflare R2 (or any S3-compatible storage)
#
# Usage: ./scripts/backup.sh
# Cron: 0 2 * * * /path/to/scripts/backup.sh >> /var/log/certifypro-backup.log 2>&1
#

set -euo pipefail

# Configuration from environment or defaults
BACKUP_DIR="${BACKUP_DIR:-/tmp/certifypro-backups}"
RETENTION_DAYS="${RETENTION_DAYS:-7}"
DATABASE_URL="${DATABASE_URL:-}"
CERTIFYPRO_DATA_DIR="${CERTIFYPRO_DATA_DIR:-./data}"
R2_ENDPOINT="${R2_ENDPOINT:-}"
R2_BUCKET_NAME="${R2_BUCKET_NAME:-certifypro-backups}"
R2_ACCESS_KEY_ID="${R2_ACCESS_KEY_ID:-}"
R2_SECRET_ACCESS_KEY="${R2_SECRET_ACCESS_KEY:-}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log() {
    echo -e "${GREEN}[$(date '+%Y-%m-%d %H:%M:%S')]${NC} $1"
}

error() {
    echo -e "${RED}[$(date '+%Y-%m-%d %H:%M:%S')] ERROR:${NC} $1" >&2
}

warn() {
    echo -e "${YELLOW}[$(date '+%Y-%m-%d %H:%M:%S')] WARN:${NC} $1"
}

# Generate timestamp for backup files
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_NAME="certifypro_backup_${TIMESTAMP}"

# Create backup directory
mkdir -p "$BACKUP_DIR"
cd "$BACKUP_DIR"

log "Starting backup: $BACKUP_NAME"

# 1. Backup PostgreSQL database
if [ -n "$DATABASE_URL" ]; then
    log "Backing up PostgreSQL database..."
    
    # Extract connection details from DATABASE_URL
    # Format: postgresql://user:password@host:port/dbname
    DB_DUMP_FILE="${BACKUP_NAME}_database.sql"
    
    if command -v pg_dump >/dev/null 2>&1; then
        pg_dump "$DATABASE_URL" > "$DB_DUMP_FILE"
        gzip "$DB_DUMP_FILE"
        log "Database backed up: ${DB_DUMP_FILE}.gz ($(du -h "${DB_DUMP_FILE}.gz" | cut -f1))"
    else
        error "pg_dump not found. Install postgresql-client."
        exit 1
    fi
else
    warn "DATABASE_URL not set, skipping database backup (using SQLite?)"
    
    # Check for SQLite database
    if [ -f "${CERTIFYPRO_DATA_DIR}/certificates.db" ]; then
        log "Found SQLite database, backing up..."
        cp "${CERTIFYPRO_DATA_DIR}/certificates.db" "${BACKUP_NAME}_sqlite.db"
        gzip "${BACKUP_NAME}_sqlite.db"
        log "SQLite database backed up: ${BACKUP_NAME}_sqlite.db.gz"
    fi
fi

# 2. Backup local storage files (if using local storage)
STORAGE_BACKEND="${STORAGE_BACKEND:-local}"
if [ "$STORAGE_BACKEND" = "local" ] && [ -d "${CERTIFYPRO_DATA_DIR}/storage" ]; then
    log "Backing up local storage files..."
    STORAGE_TAR="${BACKUP_NAME}_storage.tar.gz"
    tar -czf "$STORAGE_TAR" -C "$CERTIFYPRO_DATA_DIR" storage
    log "Storage backed up: $STORAGE_TAR ($(du -h "$STORAGE_TAR" | cut -f1))"
else
    log "Storage backend is R2 or storage directory not found, skipping file backup"
fi

# 3. Backup configuration and templates
if [ -d "${CERTIFYPRO_DATA_DIR}/templates" ]; then
    log "Backing up custom templates..."
    TEMPLATES_TAR="${BACKUP_NAME}_templates.tar.gz"
    tar -czf "$TEMPLATES_TAR" -C "$CERTIFYPRO_DATA_DIR" templates
    log "Templates backed up: $TEMPLATES_TAR ($(du -h "$TEMPLATES_TAR" | cut -f1))"
fi

# 4. Create manifest file
MANIFEST_FILE="${BACKUP_NAME}_manifest.txt"
cat > "$MANIFEST_FILE" <<EOF
CertifyPro Backup Manifest
==========================
Timestamp: $(date -u '+%Y-%m-%d %H:%M:%S UTC')
Hostname: $(hostname)
Backup Name: $BACKUP_NAME

Environment:
- Storage Backend: $STORAGE_BACKEND
- Database: ${DATABASE_URL:+PostgreSQL}${DATABASE_URL:-SQLite}
- Data Directory: $CERTIFYPRO_DATA_DIR

Files in this backup:
$(ls -lh ${BACKUP_NAME}* | awk '{print $9, $5}')

Total Size: $(du -sh ${BACKUP_NAME}* | awk '{s+=$1} END {print s}')
EOF

log "Manifest created: $MANIFEST_FILE"

# 5. Upload to R2 (or any S3-compatible storage)
if [ -n "$R2_ENDPOINT" ] && [ -n "$R2_ACCESS_KEY_ID" ] && [ -n "$R2_SECRET_ACCESS_KEY" ]; then
    log "Uploading backup to R2..."
    
    # Check if AWS CLI is available
    if command -v aws >/dev/null 2>&1; then
        # Configure AWS CLI for R2
        export AWS_ACCESS_KEY_ID="$R2_ACCESS_KEY_ID"
        export AWS_SECRET_ACCESS_KEY="$R2_SECRET_ACCESS_KEY"
        
        # Upload all backup files
        for file in ${BACKUP_NAME}*; do
            log "Uploading $file..."
            aws s3 cp "$file" "s3://${R2_BUCKET_NAME}/backups/" \
                --endpoint-url "$R2_ENDPOINT" \
                --no-progress
        done
        
        log "Backup uploaded to R2: s3://${R2_BUCKET_NAME}/backups/"
    else
        error "AWS CLI not found. Install awscli to upload backups to R2."
        warn "Backups saved locally only: $BACKUP_DIR"
    fi
else
    warn "R2 credentials not configured, keeping backups locally only"
fi

# 6. Clean up old backups (keep last N days)
log "Cleaning up backups older than $RETENTION_DAYS days..."
find "$BACKUP_DIR" -name "certifypro_backup_*" -type f -mtime "+$RETENTION_DAYS" -delete
log "Old backups cleaned up"

# 7. Summary
log "Backup completed successfully!"
log "Backup location: $BACKUP_DIR"
log "Backup files:"
ls -lh "$BACKUP_DIR/${BACKUP_NAME}"* 2>/dev/null || true

# Calculate total backup size
TOTAL_SIZE=$(du -sh "$BACKUP_DIR/${BACKUP_NAME}"* 2>/dev/null | awk '{s+=$1} END {print s}')
log "Total backup size: ${TOTAL_SIZE:-0}"

exit 0
