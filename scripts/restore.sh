#!/bin/bash
#
# CertifyPro Restore Script
#
# Restores a backup created by backup.sh
#
# Usage: ./scripts/restore.sh <backup_name>
# Example: ./scripts/restore.sh certifypro_backup_20261209_020000
#

set -euo pipefail

# Configuration
BACKUP_DIR="${BACKUP_DIR:-/tmp/certifypro-backups}"
CERTIFYPRO_DATA_DIR="${CERTIFYPRO_DATA_DIR:-./data}"
DATABASE_URL="${DATABASE_URL:-}"
R2_ENDPOINT="${R2_ENDPOINT:-}"
R2_BUCKET_NAME="${R2_BUCKET_NAME:-certifypro-backups}"
R2_ACCESS_KEY_ID="${R2_ACCESS_KEY_ID:-}"
R2_SECRET_ACCESS_KEY="${R2_SECRET_ACCESS_KEY:-}"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log() {
    echo -e "${GREEN}[$(date '+%Y-%m-%d %H:%M:%S')]${NC} $1"
}

error() {
    echo -e "${RED}[$(date '+%Y-%m-%d %H:%M:%S')] ERROR:${NC} $1" >&2
}

warn() {
    echo -e "${YELLOW}[$(date '+%Y-%m-%d %H:%M:%S')] WARN:${NC} $1"
}

# Check if backup name provided
if [ $# -eq 0 ]; then
    error "Usage: $0 <backup_name>"
    echo ""
    echo "Available backups:"
    if [ -d "$BACKUP_DIR" ]; then
        ls -1 "$BACKUP_DIR" | grep "certifypro_backup_" | sed 's/_manifest.txt//' | sort -u
    else
        echo "  (no backups found in $BACKUP_DIR)"
    fi
    echo ""
    echo "To list backups from R2:"
    echo "  aws s3 ls s3://${R2_BUCKET_NAME}/backups/ --endpoint-url $R2_ENDPOINT"
    exit 1
fi

BACKUP_NAME="$1"
log "Restoring backup: $BACKUP_NAME"

# Check if backup exists locally
MANIFEST_FILE="${BACKUP_DIR}/${BACKUP_NAME}_manifest.txt"
if [ ! -f "$MANIFEST_FILE" ]; then
    log "Backup not found locally, attempting to download from R2..."
    
    if [ -n "$R2_ENDPOINT" ] && command -v aws >/dev/null 2>&1; then
        export AWS_ACCESS_KEY_ID="$R2_ACCESS_KEY_ID"
        export AWS_SECRET_ACCESS_KEY="$R2_SECRET_ACCESS_KEY"
        
        mkdir -p "$BACKUP_DIR"
        cd "$BACKUP_DIR"
        
        log "Downloading backup files from R2..."
        aws s3 sync "s3://${R2_BUCKET_NAME}/backups/" . \
            --endpoint-url "$R2_ENDPOINT" \
            --exclude "*" \
            --include "${BACKUP_NAME}*"
        
        if [ ! -f "$MANIFEST_FILE" ]; then
            error "Backup not found in R2: $BACKUP_NAME"
            exit 1
        fi
        
        log "Backup downloaded from R2"
    else
        error "Backup not found locally and R2 not configured"
        exit 1
    fi
fi

cd "$BACKUP_DIR"

# Show manifest
log "Backup manifest:"
cat "$MANIFEST_FILE"
echo ""

# Confirm restore
echo -e "${YELLOW}WARNING: This will overwrite your current database and files!${NC}"
read -p "Are you sure you want to restore this backup? (yes/no): " -r
echo
if [[ ! $REPLY =~ ^[Yy][Ee][Ss]$ ]]; then
    log "Restore cancelled"
    exit 0
fi

# 1. Restore database
DB_DUMP_FILE="${BACKUP_NAME}_database.sql.gz"
SQLITE_FILE="${BACKUP_NAME}_sqlite.db.gz"

if [ -f "$DB_DUMP_FILE" ]; then
    log "Restoring PostgreSQL database..."
    
    if [ -z "$DATABASE_URL" ]; then
        error "DATABASE_URL not set, cannot restore PostgreSQL backup"
        exit 1
    fi
    
    if ! command -v psql >/dev/null 2>&1; then
        error "psql not found. Install postgresql-client."
        exit 1
    fi
    
    # Drop existing database and recreate
    warn "Dropping and recreating database..."
    gunzip -c "$DB_DUMP_FILE" | psql "$DATABASE_URL"
    
    log "Database restored successfully"
    
elif [ -f "$SQLITE_FILE" ]; then
    log "Restoring SQLite database..."
    
    # Backup current database
    if [ -f "${CERTIFYPRO_DATA_DIR}/certificates.db" ]; then
        mv "${CERTIFYPRO_DATA_DIR}/certificates.db" "${CERTIFYPRO_DATA_DIR}/certificates.db.bak"
        log "Current database backed up to certificates.db.bak"
    fi
    
    gunzip -c "$SQLITE_FILE" > "${CERTIFYPRO_DATA_DIR}/certificates.db"
    log "SQLite database restored"
else
    warn "No database backup found in this backup set"
fi

# 2. Restore storage files
STORAGE_TAR="${BACKUP_NAME}_storage.tar.gz"
if [ -f "$STORAGE_TAR" ]; then
    log "Restoring local storage files..."
    
    # Backup current storage
    if [ -d "${CERTIFYPRO_DATA_DIR}/storage" ]; then
        mv "${CERTIFYPRO_DATA_DIR}/storage" "${CERTIFYPRO_DATA_DIR}/storage.bak"
        log "Current storage backed up to storage.bak"
    fi
    
    mkdir -p "$CERTIFYPRO_DATA_DIR"
    tar -xzf "$STORAGE_TAR" -C "$CERTIFYPRO_DATA_DIR"
    log "Storage files restored"
else
    log "No storage files in this backup (R2 storage or not backed up)"
fi

# 3. Restore templates
TEMPLATES_TAR="${BACKUP_NAME}_templates.tar.gz"
if [ -f "$TEMPLATES_TAR" ]; then
    log "Restoring custom templates..."
    
    # Backup current templates
    if [ -d "${CERTIFYPRO_DATA_DIR}/templates" ]; then
        mv "${CERTIFYPRO_DATA_DIR}/templates" "${CERTIFYPRO_DATA_DIR}/templates.bak"
        log "Current templates backed up to templates.bak"
    fi
    
    tar -xzf "$TEMPLATES_TAR" -C "$CERTIFYPRO_DATA_DIR"
    log "Templates restored"
else
    log "No custom templates in this backup"
fi

log "Restore completed successfully!"
log ""
log "Next steps:"
log "1. Restart the application: systemctl restart certifypro"
log "2. Verify data integrity: check /health and /ready endpoints"
log "3. Test certificate generation and email sending"
log ""
log "Backup copies of replaced files are in ${CERTIFYPRO_DATA_DIR}/*.bak"

exit 0
