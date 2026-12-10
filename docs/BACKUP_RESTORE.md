# CertifyPro Backup & Restore Guide

**Version:** 1.0  
**Last Updated:** 2026-12-09

---

## Overview

CertifyPro includes a comprehensive backup system that protects:
- PostgreSQL/SQLite database
- Local storage files (certificates, templates)
- Configuration files

Backups are compressed, uploaded to Cloudflare R2, and retained for 7 days locally.

---

## Quick Start

### 1. Run Manual Backup
```bash
cd /path/to/certifypro
./scripts/backup.sh
```

### 2. Setup Automated Daily Backups
```bash
sudo ./scripts/setup-cron.sh
# Follow the prompts to configure schedule and credentials
```

### 3. Restore from Backup
```bash
./scripts/restore.sh certifypro_backup_20261209_020000
```

---

## Backup Script (`scripts/backup.sh`)

### What Gets Backed Up

1. **Database**
   - PostgreSQL: Full pg_dump (gzipped)
   - SQLite: Copy of certificates.db (gzipped)

2. **Local Storage Files** (if `STORAGE_BACKEND=local`)
   - All files in `${CERTIFYPRO_DATA_DIR}/storage/`
   - Compressed as `tar.gz`

3. **Custom Templates**
   - All files in `${CERTIFYPRO_DATA_DIR}/templates/`
   - Compressed as `tar.gz`

4. **Manifest**
   - Backup metadata (timestamp, file sizes, checksums)

### Configuration

Environment variables (set in `.env` or cron environment):

```bash
# Backup directory (local storage)
BACKUP_DIR=/var/backups/certifypro

# Retention (days to keep local backups)
RETENTION_DAYS=7

# Database connection
DATABASE_URL=postgresql://user:password@host/dbname

# CertifyPro data directory
CERTIFYPRO_DATA_DIR=/path/to/certifypro/data

# Storage backend (determines if files are backed up)
STORAGE_BACKEND=local

# R2 Configuration (for cloud upload)
R2_ENDPOINT=https://[account-id].r2.cloudflarestorage.com
R2_BUCKET_NAME=certifypro-backups
R2_ACCESS_KEY_ID=your-access-key
R2_SECRET_ACCESS_KEY=your-secret-key
```

### Manual Backup Example

```bash
# Set environment variables
export DATABASE_URL="postgresql://certifypro:password@localhost/certifypro"
export BACKUP_DIR="/var/backups/certifypro"
export CERTIFYPRO_DATA_DIR="/opt/certifypro/data"
export R2_ENDPOINT="https://abc123.r2.cloudflarestorage.com"
export R2_BUCKET_NAME="certifypro-backups"
export R2_ACCESS_KEY_ID="your-key"
export R2_SECRET_ACCESS_KEY="your-secret"

# Run backup
./scripts/backup.sh
```

**Output:**
```
[2026-12-09 02:00:00] Starting backup: certifypro_backup_20261209_020000
[2026-12-09 02:00:01] Backing up PostgreSQL database...
[2026-12-09 02:00:15] Database backed up: certifypro_backup_20261209_020000_database.sql.gz (12M)
[2026-12-09 02:00:15] Backing up local storage files...
[2026-12-09 02:00:45] Storage backed up: certifypro_backup_20261209_020000_storage.tar.gz (450M)
[2026-12-09 02:00:46] Manifest created: certifypro_backup_20261209_020000_manifest.txt
[2026-12-09 02:00:46] Uploading backup to R2...
[2026-12-09 02:02:30] Backup uploaded to R2: s3://certifypro-backups/backups/
[2026-12-09 02:02:31] Cleaning up backups older than 7 days...
[2026-12-09 02:02:31] Backup completed successfully!
```

### Backup Files

Each backup creates these files:

```
certifypro_backup_20261209_020000_database.sql.gz     # PostgreSQL dump
certifypro_backup_20261209_020000_storage.tar.gz      # Local storage files
certifypro_backup_20261209_020000_templates.tar.gz    # Custom templates
certifypro_backup_20261209_020000_manifest.txt        # Backup metadata
```

---

## Restore Script (`scripts/restore.sh`)

### How It Works

1. Downloads backup from R2 (if not found locally)
2. Shows backup manifest for confirmation
3. Asks for user confirmation (destructive operation!)
4. Backs up current database/files to `*.bak`
5. Restores database, storage, and templates
6. Provides verification steps

### Usage

```bash
# List available backups
ls -1 /var/backups/certifypro | grep certifypro_backup

# Restore a specific backup
./scripts/restore.sh certifypro_backup_20261209_020000
```

**Interactive prompt:**
```
[2026-12-09 15:30:00] Restoring backup: certifypro_backup_20261209_020000
[2026-12-09 15:30:01] Backup manifest:
CertifyPro Backup Manifest
==========================
Timestamp: 2026-12-09 02:00:00 UTC
Hostname: certifypro-prod
Backup Name: certifypro_backup_20261209_020000

Environment:
- Storage Backend: local
- Database: PostgreSQL
- Data Directory: /opt/certifypro/data

Files in this backup:
certifypro_backup_20261209_020000_database.sql.gz 12M
certifypro_backup_20261209_020000_storage.tar.gz 450M
certifypro_backup_20261209_020000_templates.tar.gz 2.1M
certifypro_backup_20261209_020000_manifest.txt 512

WARNING: This will overwrite your current database and files!
Are you sure you want to restore this backup? (yes/no): yes

[2026-12-09 15:30:15] Restoring PostgreSQL database...
[2026-12-09 15:31:45] Database restored successfully
[2026-12-09 15:31:46] Restoring local storage files...
[2026-12-09 15:31:46] Current storage backed up to storage.bak
[2026-12-09 15:33:20] Storage files restored
[2026-12-09 15:33:21] Restoring custom templates...
[2026-12-09 15:33:21] Current templates backed up to templates.bak
[2026-12-09 15:33:22] Templates restored
[2026-12-09 15:33:22] Restore completed successfully!

Next steps:
1. Restart the application: systemctl restart certifypro
2. Verify data integrity: check /health and /ready endpoints
3. Test certificate generation and email sending

Backup copies of replaced files are in /opt/certifypro/data/*.bak
```

### Emergency Restore from R2

If your server is completely lost:

```bash
# 1. Install CertifyPro on new server
git clone https://github.com/yourusername/certifypro.git
cd certifypro

# 2. Configure R2 credentials
export R2_ENDPOINT="https://abc123.r2.cloudflarestorage.com"
export R2_BUCKET_NAME="certifypro-backups"
export R2_ACCESS_KEY_ID="your-key"
export R2_SECRET_ACCESS_KEY="your-secret"

# 3. List available backups
aws s3 ls s3://certifypro-backups/backups/ --endpoint-url $R2_ENDPOINT

# 4. Restore latest backup (downloads automatically)
./scripts/restore.sh certifypro_backup_20261209_020000

# 5. Restart application
systemctl restart certifypro
```

---

## Automated Backups (`scripts/setup-cron.sh`)

### Setup

```bash
sudo ./scripts/setup-cron.sh
```

**Interactive prompts:**
```
Select backup schedule:
1) Daily at 2:00 AM (recommended)
2) Daily at 3:00 AM
3) Every 12 hours (2:00 AM and 2:00 PM)
4) Custom (you'll enter cron expression)
Enter choice (1-4): 1

Enter username to run backups as (default: certifypro): certifypro

Run a test backup now? (yes/no): yes
```

### What Gets Created

1. **Environment file:** `/etc/certifypro/backup.env`
   - Contains database URL, R2 credentials
   - Chmod 600 (secure)

2. **Cron job:** `/etc/cron.d/certifypro-backup`
   - Runs backup.sh on schedule
   - Logs to `/var/log/certifypro/backup.log`

3. **Backup directory:** `/var/backups/certifypro`
   - Owned by backup user
   - Stores local backups

4. **Log directory:** `/var/log/certifypro`
   - Owned by backup user
   - Rotation via logrotate (optional)

### Edit Credentials

After setup, edit `/etc/certifypro/backup.env`:

```bash
sudo nano /etc/certifypro/backup.env
```

**Add your credentials:**
```bash
DATABASE_URL=postgresql://certifypro:your_password@localhost/certifypro
R2_ENDPOINT=https://abc123.r2.cloudflarestorage.com
R2_BUCKET_NAME=certifypro-backups
R2_ACCESS_KEY_ID=your_key_here
R2_SECRET_ACCESS_KEY=your_secret_here
```

### Verify Cron Job

```bash
# Check cron file
cat /etc/cron.d/certifypro-backup

# Monitor next backup
tail -f /var/log/certifypro/backup.log

# List backups
ls -lh /var/backups/certifypro
```

---

## Cloudflare R2 Setup

### 1. Create R2 Bucket

1. Go to [Cloudflare Dashboard](https://dash.cloudflare.com/)
2. Select **R2** from sidebar
3. Click **Create bucket**
4. Name: `certifypro-backups`
5. Location: Automatic (or choose region)
6. Click **Create bucket**

### 2. Generate API Token

1. In R2 dashboard, click **Manage R2 API Tokens**
2. Click **Create API token**
3. Name: `certifypro-backup-token`
4. Permissions:
   - **Object Read & Write** (for backups)
5. TTL: Never expire
6. Click **Create API Token**
7. Copy:
   - Access Key ID
   - Secret Access Key
   - Endpoint URL

### 3. Configure CertifyPro

Add to `/etc/certifypro/backup.env`:

```bash
R2_ENDPOINT=https://[your-account-id].r2.cloudflarestorage.com
R2_BUCKET_NAME=certifypro-backups
R2_ACCESS_KEY_ID=your_access_key_id_here
R2_SECRET_ACCESS_KEY=your_secret_access_key_here
```

### 4. Test Connection

```bash
# Install AWS CLI
sudo apt-get install awscli

# Test upload
export AWS_ACCESS_KEY_ID="your_access_key"
export AWS_SECRET_ACCESS_KEY="your_secret_key"
echo "test" > test.txt
aws s3 cp test.txt s3://certifypro-backups/test.txt \
    --endpoint-url https://[account-id].r2.cloudflarestorage.com

# Test list
aws s3 ls s3://certifypro-backups/ \
    --endpoint-url https://[account-id].r2.cloudflarestorage.com

# Clean up
rm test.txt
aws s3 rm s3://certifypro-backups/test.txt \
    --endpoint-url https://[account-id].r2.cloudflarestorage.com
```

---

## Monitoring & Alerts

### Check Backup Logs

```bash
# View latest backup
tail -n 100 /var/log/certifypro/backup.log

# Watch live
tail -f /var/log/certifypro/backup.log

# Check for errors
grep ERROR /var/log/certifypro/backup.log
```

### Verify Backups Exist

```bash
# Local
ls -lh /var/backups/certifypro

# R2
aws s3 ls s3://certifypro-backups/backups/ \
    --endpoint-url $R2_ENDPOINT \
    --recursive
```

### Alert on Backup Failure

Add to `/etc/cron.d/certifypro-backup`:

```bash
# Send email on failure
MAILTO=admin@example.com

0 2 * * * certifypro . /etc/certifypro/backup.env && /opt/certifypro/scripts/backup.sh >> /var/log/certifypro/backup.log 2>&1 || echo "Backup failed!" | mail -s "CertifyPro Backup Failed" admin@example.com
```

Or use a monitoring service:

```bash
# After backup.sh completes successfully
curl https://hc-ping.com/your-healthcheck-uuid
```

---

## Disaster Recovery Plan

### Scenario: Server Completely Lost

**Recovery Time Objective (RTO):** 2 hours  
**Recovery Point Objective (RPO):** 24 hours (daily backups)

**Steps:**

1. **Provision new server** (15 min)
   ```bash
   # Azure Students VM, Ubuntu 22.04
   ```

2. **Install dependencies** (10 min)
   ```bash
   sudo apt-get update
   sudo apt-get install -y postgresql-client python3 python3-pip git awscli
   ```

3. **Clone CertifyPro** (5 min)
   ```bash
   git clone https://github.com/yourusername/certifypro.git
   cd certifypro
   pip3 install -r requirements.txt
   ```

4. **Configure R2 credentials** (2 min)
   ```bash
   export R2_ENDPOINT="https://[account-id].r2.cloudflarestorage.com"
   export R2_BUCKET_NAME="certifypro-backups"
   export R2_ACCESS_KEY_ID="your_key"
   export R2_SECRET_ACCESS_KEY="your_secret"
   ```

5. **List and select backup** (1 min)
   ```bash
   aws s3 ls s3://certifypro-backups/backups/ --endpoint-url $R2_ENDPOINT
   # Find latest: certifypro_backup_20261209_020000
   ```

6. **Restore backup** (45 min)
   ```bash
   ./scripts/restore.sh certifypro_backup_20261209_020000
   # Follow prompts, confirm restore
   ```

7. **Configure environment** (5 min)
   ```bash
   cp .env.example .env
   nano .env
   # Add DATABASE_URL, R2 keys, Brevo/Resend keys
   ```

8. **Start application** (5 min)
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8002
   ```

9. **Verify functionality** (10 min)
   - Check `/health` endpoint
   - Generate test certificate
   - Send test email
   - Download certificate from R2

10. **Update DNS** (15 min)
    - Point domain to new server IP
    - Wait for propagation

**Total:** ~2 hours

---

## Backup Best Practices

### ✅ DO

- **Test restores monthly** - Verify backups are actually usable
- **Monitor backup logs** - Set up alerts for failures
- **Keep 3-2-1 rule** - 3 copies, 2 media types, 1 offsite (R2)
- **Encrypt R2 bucket** - Enable encryption at rest
- **Document passwords** - Store securely (1Password, etc.)
- **Rotate credentials** - Change R2 keys every 90 days

### ❌ DON'T

- **Don't skip backups** - Even in development
- **Don't store backups on same disk** - Use R2 for offsite
- **Don't commit credentials** - Use environment files
- **Don't ignore errors** - Fix backup failures immediately
- **Don't assume backups work** - Test restore regularly

---

## Troubleshooting

### Backup Script Fails

**Error:** `pg_dump: command not found`  
**Fix:**
```bash
sudo apt-get install postgresql-client
```

**Error:** `aws: command not found`  
**Fix:**
```bash
sudo apt-get install awscli
# Or: pip3 install awscli
```

**Error:** `Permission denied: /var/backups/certifypro`  
**Fix:**
```bash
sudo mkdir -p /var/backups/certifypro
sudo chown certifypro:certifypro /var/backups/certifypro
```

### Restore Script Fails

**Error:** `Backup not found locally and R2 not configured`  
**Fix:**
```bash
# Set R2 credentials
export R2_ENDPOINT="https://[account-id].r2.cloudflarestorage.com"
export R2_ACCESS_KEY_ID="your_key"
export R2_SECRET_ACCESS_KEY="your_secret"
export R2_BUCKET_NAME="certifypro-backups"
```

**Error:** `psql: FATAL: database does not exist`  
**Fix:**
```bash
# Create database first
createdb -U postgres certifypro
# Then restore
./scripts/restore.sh certifypro_backup_20261209_020000
```

### Cron Job Not Running

**Check cron service:**
```bash
sudo systemctl status cron
# Or on CentOS/RHEL:
sudo systemctl status crond
```

**Check cron logs:**
```bash
grep CRON /var/log/syslog
# Or:
journalctl -u cron
```

**Test cron job manually:**
```bash
sudo -u certifypro bash -c '. /etc/certifypro/backup.env && /opt/certifypro/scripts/backup.sh'
```

---

## Cost Estimation

### Local Storage (Free)
- Backups stored on same server: **$0/month**
- Retention: 7 days
- Risk: Lost if server fails

### Cloudflare R2 (Freemium)

**Free Tier:**
- Storage: 10 GB/month free
- Class A operations: 1 million/month free
- Class B operations: 10 million/month free
- Egress: **Free** (no charges, ever)

**Paid Tier (if exceeding free):**
- Storage: $0.015/GB/month beyond 10 GB
- Class A (write): $4.50 per million beyond 1M/month
- Class B (read): $0.36 per million beyond 10M/month

**Example Costs:**

| Backup Size | Daily Backups | Monthly Storage | Monthly Cost |
|------------|---------------|-----------------|--------------|
| 500 MB | Yes | 15 GB | **$0** (under 10GB after retention) |
| 2 GB | Yes | 60 GB | **$0.75/month** (50 GB × $0.015) |
| 10 GB | Yes | 300 GB | **$4.35/month** (290 GB × $0.015) |

**Optimization tips:**
- Compress backups (already done)
- Use 7-day retention (adjust if needed)
- Delete old backups from R2: `aws s3 rm --recursive`
- Database only backups are ~10-50MB typically

---

## Security Considerations

### Backup Encryption

**At Rest (R2):**
- Enable Server-Side Encryption in Cloudflare dashboard
- R2 automatically encrypts with AES-256

**In Transit:**
- backup.sh uses HTTPS (via AWS CLI)
- TLS 1.2+ enforced

**Local Backups:**
- Stored in `/var/backups` with chmod 700
- Only backup user can access

### Credential Protection

**Environment file:**
```bash
sudo chmod 600 /etc/certifypro/backup.env
sudo chown root:root /etc/certifypro/backup.env
```

**R2 API tokens:**
- Use least-privilege (Object Read & Write only)
- Set short TTL (90 days, then rotate)
- Revoke immediately if compromised

**Database passwords:**
- Use strong passwords (20+ characters)
- Rotate every 90 days
- Never commit to git

---

## Appendix

### Backup File Naming Convention

```
certifypro_backup_<timestamp>_<component>.ext
```

**Examples:**
```
certifypro_backup_20261209_020000_database.sql.gz
certifypro_backup_20261209_020000_storage.tar.gz
certifypro_backup_20261209_020000_templates.tar.gz
certifypro_backup_20261209_020000_manifest.txt
```

**Timestamp format:** `YYYYMMDD_HHMMSS` (UTC)

### Manual Database Backup (Without Script)

**PostgreSQL:**
```bash
pg_dump "$DATABASE_URL" | gzip > backup.sql.gz
```

**SQLite:**
```bash
sqlite3 certificates.db ".backup backup.db"
gzip backup.db
```

### Manual R2 Upload (Without Script)

```bash
export AWS_ACCESS_KEY_ID="your_key"
export AWS_SECRET_ACCESS_KEY="your_secret"

aws s3 cp backup.sql.gz s3://certifypro-backups/manual/ \
    --endpoint-url https://[account-id].r2.cloudflarestorage.com
```

---

**Last Updated:** 2026-12-09  
**Version:** 1.0  
**Maintainer:** CertifyPro Team
