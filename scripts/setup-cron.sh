#!/bin/bash
#
# CertifyPro Cron Setup Script
#
# Sets up automated daily backups via cron
#
# Usage: sudo ./scripts/setup-cron.sh
#

set -euo pipefail

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

log() {
    echo -e "${GREEN}[$(date '+%Y-%m-%d %H:%M:%S')]${NC} $1"
}

warn() {
    echo -e "${YELLOW}[$(date '+%Y-%m-%d %H:%M:%S')] WARN:${NC} $1"
}

error() {
    echo -e "${RED}[$(date '+%Y-%m-%d %H:%M:%S')] ERROR:${NC} $1" >&2
}

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    error "This script must be run as root (use sudo)"
    exit 1
fi

# Get the directory where CertifyPro is installed
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CERTIFYPRO_DIR="$(dirname "$SCRIPT_DIR")"

log "CertifyPro directory: $CERTIFYPRO_DIR"

# Ask for backup schedule
echo ""
echo "Select backup schedule:"
echo "1) Daily at 2:00 AM (recommended)"
echo "2) Daily at 3:00 AM"
echo "3) Every 12 hours (2:00 AM and 2:00 PM)"
echo "4) Custom (you'll enter cron expression)"
read -p "Enter choice (1-4): " -r SCHEDULE_CHOICE

case $SCHEDULE_CHOICE in
    1)
        CRON_SCHEDULE="0 2 * * *"
        SCHEDULE_DESC="Daily at 2:00 AM"
        ;;
    2)
        CRON_SCHEDULE="0 3 * * *"
        SCHEDULE_DESC="Daily at 3:00 AM"
        ;;
    3)
        CRON_SCHEDULE="0 2,14 * * *"
        SCHEDULE_DESC="Every 12 hours (2:00 AM and 2:00 PM)"
        ;;
    4)
        read -p "Enter cron expression (e.g., '0 2 * * *'): " -r CRON_SCHEDULE
        SCHEDULE_DESC="Custom: $CRON_SCHEDULE"
        ;;
    *)
        error "Invalid choice"
        exit 1
        ;;
esac

log "Selected schedule: $SCHEDULE_DESC"

# Ask for the user to run backups as
read -p "Enter username to run backups as (default: certifypro): " -r BACKUP_USER
BACKUP_USER="${BACKUP_USER:-certifypro}"

# Check if user exists
if ! id "$BACKUP_USER" >/dev/null 2>&1; then
    warn "User $BACKUP_USER does not exist"
    read -p "Create user $BACKUP_USER? (yes/no): " -r
    if [[ $REPLY =~ ^[Yy][Ee][Ss]$ ]]; then
        useradd -r -s /bin/bash -d "$CERTIFYPRO_DIR" "$BACKUP_USER"
        log "User $BACKUP_USER created"
    else
        error "User $BACKUP_USER must exist to run backups"
        exit 1
    fi
fi

# Ensure backup script is executable
chmod +x "${CERTIFYPRO_DIR}/scripts/backup.sh"
chmod +x "${CERTIFYPRO_DIR}/scripts/restore.sh"

# Create log directory
LOG_DIR="/var/log/certifypro"
mkdir -p "$LOG_DIR"
chown "$BACKUP_USER:$BACKUP_USER" "$LOG_DIR"
log "Log directory created: $LOG_DIR"

# Create environment file for cron
ENV_FILE="/etc/certifypro/backup.env"
mkdir -p "$(dirname "$ENV_FILE")"

log "Creating environment file: $ENV_FILE"
cat > "$ENV_FILE" <<EOF
# CertifyPro Backup Environment Variables
# This file is sourced by the backup cron job

# Backup directory (where backups are stored locally)
BACKUP_DIR=/var/backups/certifypro

# Retention (how many days to keep backups locally)
RETENTION_DAYS=7

# CertifyPro data directory
CERTIFYPRO_DATA_DIR=${CERTIFYPRO_DIR}/data

# Database URL (PostgreSQL)
# DATABASE_URL=postgresql://user:password@host/dbname

# Storage backend (local or r2)
STORAGE_BACKEND=local

# R2 Configuration (for uploading backups to cloud)
# R2_ENDPOINT=https://[account-id].r2.cloudflarestorage.com
# R2_BUCKET_NAME=certifypro-backups
# R2_ACCESS_KEY_ID=your-key
# R2_SECRET_ACCESS_KEY=your-secret
EOF

chmod 600 "$ENV_FILE"
log "Environment file created (please edit with your credentials)"

# Create backup directory
BACKUP_DIR="/var/backups/certifypro"
mkdir -p "$BACKUP_DIR"
chown "$BACKUP_USER:$BACKUP_USER" "$BACKUP_DIR"
log "Backup directory created: $BACKUP_DIR"

# Add cron job
CRON_COMMAND="$CRON_SCHEDULE . $ENV_FILE && ${CERTIFYPRO_DIR}/scripts/backup.sh >> ${LOG_DIR}/backup.log 2>&1"
CRON_FILE="/etc/cron.d/certifypro-backup"

log "Creating cron job: $CRON_FILE"
cat > "$CRON_FILE" <<EOF
# CertifyPro Automated Backup
# Schedule: $SCHEDULE_DESC
# User: $BACKUP_USER
# Log: ${LOG_DIR}/backup.log

SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin

$CRON_SCHEDULE $BACKUP_USER . $ENV_FILE && ${CERTIFYPRO_DIR}/scripts/backup.sh >> ${LOG_DIR}/backup.log 2>&1
EOF

chmod 644 "$CRON_FILE"
log "Cron job created"

# Reload cron
if command -v systemctl >/dev/null 2>&1; then
    systemctl reload cron || systemctl reload crond || true
else
    service cron reload || service crond reload || true
fi

log "Cron service reloaded"

# Test backup (ask first)
echo ""
read -p "Run a test backup now? (yes/no): " -r
if [[ $REPLY =~ ^[Yy][Ee][Ss]$ ]]; then
    log "Running test backup..."
    sudo -u "$BACKUP_USER" bash -c ". $ENV_FILE && ${CERTIFYPRO_DIR}/scripts/backup.sh"
else
    log "Skipping test backup"
fi

echo ""
log "Setup complete!"
echo ""
echo "Configuration:"
echo "  Schedule: $SCHEDULE_DESC"
echo "  User: $BACKUP_USER"
echo "  Backup directory: $BACKUP_DIR"
echo "  Log file: ${LOG_DIR}/backup.log"
echo "  Environment file: $ENV_FILE"
echo ""
echo "Next steps:"
echo "1. Edit $ENV_FILE with your database and R2 credentials"
echo "2. Test backup: sudo -u $BACKUP_USER ${CERTIFYPRO_DIR}/scripts/backup.sh"
echo "3. Monitor logs: tail -f ${LOG_DIR}/backup.log"
echo "4. List backups: ls -lh $BACKUP_DIR"
echo ""
echo "To restore a backup:"
echo "  sudo -u $BACKUP_USER ${CERTIFYPRO_DIR}/scripts/restore.sh <backup_name>"
echo ""

exit 0
