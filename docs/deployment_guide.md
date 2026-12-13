# CertifyPro Deployment Guide

**Version:** 1.0  
**Last Updated:** 2026-12-09  
**Target:** Production deployment from scratch

---

## Prerequisites

### Required Accounts (Free Tier)
1. **Cloudflare R2** - Storage and backups (10GB free)
2. **Brevo** - Primary email (300/day free)
3. **Resend** - Backup email (100/day free)
4. **Azure Students** or **Render.com** - Hosting (free credits)
5. **GitHub** - Code repository

### Local Requirements
- Python 3.11+
- PostgreSQL 14+ (or SQLite for dev)
- Git
- AWS CLI (for R2 uploads)

---

## Part 1: Local Development Setup

### Step 1: Clone Repository

```bash
git clone https://github.com/yourusername/certifypro.git
cd certifypro/certificate_system
```

### Step 2: Create Virtual Environment

```bash
# Create venv
python -m venv venv

# Activate (Linux/Mac)
source venv/bin/activate

# Activate (Windows)
.\venv\Scripts\activate
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Setup Environment Variables

```bash
cp .env.example .env
nano .env
```

**Local Development `.env`:**
```bash
# Database (SQLite for dev)
# DATABASE_URL not set = uses SQLite

# Gmail (for local testing)
SENDER_EMAIL=your-email@gmail.com
APP_PASSWORD=xxxx-xxxx-xxxx-xxxx
SENDER_NAME=CertifyPro
SMTP_HOST=smtp.gmail.com
SMTP_PORT=465
SMTP_USE_SSL=true

# JWT Secret
SECRET_KEY=your-secret-key-here-generate-with-python

# Bootstrap token (first admin signup)
BOOTSTRAP_ADMIN_TOKEN=your-bootstrap-token

# Base URL
VERIFY_BASE_URL=http://localhost:8002

# Storage (local for dev)
STORAGE_BACKEND=local
CERTIFYPRO_DATA_DIR=./data

# Email providers (optional for local dev)
# BREVO_API_KEY=your-brevo-key
# RESEND_API_KEY=your-resend-key
```

**Generate secrets:**
```bash
# Generate SECRET_KEY
python -c "import secrets; print(secrets.token_hex(32))"

# Generate BOOTSTRAP_ADMIN_TOKEN
python -c "import secrets; print(secrets.token_hex(16))"
```

### Step 5: Run Migrations

```bash
alembic upgrade head
```

**Expected output:**
```
INFO  [alembic.runtime.migration] Running upgrade  -> 0001
INFO  [alembic.runtime.migration] Running upgrade 0001 -> 0002
INFO  [alembic.runtime.migration] Running upgrade 0002 -> 0003
INFO  [alembic.runtime.migration] Running upgrade 0003 -> 825a892bd995
```

### Step 6: Start Application

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8002
```

**Verify:**
- http://localhost:8002 - Main dashboard
- http://localhost:8002/health - Should return `{"status": "ok"}`
- http://localhost:8002/ready - Should return `{"status": "ready"}`

### Step 7: Create First Admin User

```bash
# Open browser
http://localhost:8002

# Click "Register" or go to /register
# Enter:
#   - Email: admin@example.com
#   - Password: your-secure-password
#   - Full Name: Admin User
#   - Bootstrap Token: (paste from .env)

# Click Register
# Login with credentials
```

### Step 8: Test Certificate Generation

```bash
# In dashboard:
1. Create organization (if not auto-created)
2. Upload participants CSV or add manually
3. Generate certificate
4. Download PDF
5. Check email (if configured)
```

---

## Part 2: Get Free-Tier API Keys

### A. Cloudflare R2 Setup

**Step 1: Create Account**
1. Go to https://dash.cloudflare.com/sign-up
2. Verify email
3. Skip website setup (we only need R2)

**Step 2: Create R2 Bucket**
1. Click **R2** in sidebar
2. Click **Create bucket**
3. Bucket name: `certifypro-production`
4. Location: **Automatic** (or choose region)
5. Click **Create bucket**

**Step 3: Generate API Token**
1. Click **Manage R2 API Tokens**
2. Click **Create API token**
3. Token name: `certifypro-access`
4. Permissions: **Object Read & Write**
5. TTL: **Forever** (or 1 year, then rotate)
6. Click **Create API Token**
7. **SAVE THESE** (shown only once):
   - Access Key ID: `abc123...`
   - Secret Access Key: `xyz789...`
   - Endpoint: `https://[account-id].r2.cloudflarestorage.com`

**Step 4: Test R2 Connection**

```bash
# Install AWS CLI
pip install awscli

# Configure credentials
export AWS_ACCESS_KEY_ID="your-access-key-id"
export AWS_SECRET_ACCESS_KEY="your-secret-access-key"
export R2_ENDPOINT="https://[account-id].r2.cloudflarestorage.com"

# Test upload
echo "test" > test.txt
aws s3 cp test.txt s3://certifypro-production/test.txt --endpoint-url $R2_ENDPOINT

# Test list
aws s3 ls s3://certifypro-production/ --endpoint-url $R2_ENDPOINT

# Test download
aws s3 cp s3://certifypro-production/test.txt test-download.txt --endpoint-url $R2_ENDPOINT

# Clean up
rm test.txt test-download.txt
aws s3 rm s3://certifypro-production/test.txt --endpoint-url $R2_ENDPOINT
```

**Step 5: Add to `.env`**

```bash
STORAGE_BACKEND=r2
R2_ENDPOINT=https://[your-account-id].r2.cloudflarestorage.com
R2_ACCESS_KEY_ID=your_access_key_id
R2_SECRET_ACCESS_KEY=your_secret_access_key
R2_BUCKET_NAME=certifypro-production
```

---

### B. Brevo (Primary Email) Setup

**Step 1: Create Account**
1. Go to https://app.brevo.com/account/register
2. Email: your-email@example.com
3. Verify email
4. Complete profile

**Step 2: Get API Key**
1. Go to https://app.brevo.com/settings/keys/api
2. Click **Generate a new API key**
3. Name: `certifypro-production`
4. Click **Generate**
5. **SAVE THIS** (shown only once): `xkeysib-...`

**Step 3: Verify Sender Domain (Optional but Recommended)**
1. Go to **Senders & IP** → **Domains**
2. Click **Add a domain**
3. Enter your domain: `yourdomain.com`
4. Add DNS records (DKIM, SPF, DMARC)
5. Wait for verification (~15 minutes)

**Step 4: Test Brevo API**

```bash
# Test with curl
curl -X POST \
  https://api.brevo.com/v3/smtp/email \
  -H "api-key: your-brevo-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "sender": {"email": "noreply@yourdomain.com", "name": "CertifyPro"},
    "to": [{"email": "your-email@example.com", "name": "Test User"}],
    "subject": "Test from Brevo",
    "htmlContent": "<h1>It works!</h1>"
  }'
```

**Expected response:**
```json
{
  "messageId": "<...@smtp-relay.mailin.fr>"
}
```

**Step 5: Add to `.env`**

```bash
BREVO_API_KEY=xkeysib-your-api-key-here
```

---

### C. Resend (Backup Email) Setup

**Step 1: Create Account**
1. Go to https://resend.com/signup
2. Email: your-email@example.com
3. Verify email

**Step 2: Get API Key**
1. Go to https://resend.com/api-keys
2. Click **Create API Key**
3. Name: `certifypro-production`
4. Permission: **Full Access**
5. Click **Add**
6. **SAVE THIS** (shown only once): `re_...`

**Step 3: Verify Domain (Optional but Recommended)**
1. Go to **Domains** → **Add Domain**
2. Enter domain: `yourdomain.com`
3. Add DNS records (provided by Resend)
4. Wait for verification (~15 minutes)

**Step 4: Test Resend API**

```bash
# Test with curl
curl -X POST \
  https://api.resend.com/emails \
  -H "Authorization: Bearer your-resend-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "from": "CertifyPro <noreply@yourdomain.com>",
    "to": ["your-email@example.com"],
    "subject": "Test from Resend",
    "html": "<h1>It works!</h1>"
  }'
```

**Expected response:**
```json
{
  "id": "..."
}
```

**Step 5: Add to `.env`**

```bash
RESEND_API_KEY=re_your-api-key-here
```

---

## Part 3: Test All Systems Locally

### Test 1: Storage (R2)

```bash
# Update .env
STORAGE_BACKEND=r2

# Restart app
uvicorn app.main:app --reload --host 0.0.0.0 --port 8002

# Generate a certificate
# Should upload to R2 automatically
# Check in Cloudflare dashboard: R2 → certifypro-production → certificates/
```

### Test 2: Email (Dual-Provider)

```bash
# Update .env with both keys
BREVO_API_KEY=xkeysib-...
RESEND_API_KEY=re_...

# Restart app

# Check quota endpoint
curl http://localhost:8002/email-quota

# Expected response:
{
  "brevo": {"used": 0, "limit": 300, "remaining": 300},
  "resend": {"used": 0, "limit": 100, "remaining": 100},
  "total": {"used": 0, "limit": 400, "remaining": 400}
}

# Generate and email a certificate
# Should send via Brevo (primary)
# Check quota again (brevo.used should be 1)
```

### Test 3: Backup System

```bash
# Configure R2 for backups in .env
export R2_ENDPOINT="https://[account-id].r2.cloudflarestorage.com"
export R2_BUCKET_NAME="certifypro-production"
export R2_ACCESS_KEY_ID="your_key"
export R2_SECRET_ACCESS_KEY="your_secret"
export DATABASE_URL="sqlite:///./data/certificates.db"
export CERTIFYPRO_DATA_DIR="./data"
export BACKUP_DIR="./backups"

# Run backup
./scripts/backup.sh

# Check output
ls -lh ./backups/

# Should see:
# certifypro_backup_20261209_HHMMSS_database.sql.gz
# certifypro_backup_20261209_HHMMSS_manifest.txt

# Check R2
aws s3 ls s3://certifypro-production/backups/ --endpoint-url $R2_ENDPOINT
```

### Test 4: Restore System

```bash
# List backups
ls -1 ./backups/ | grep certifypro_backup

# Pick latest
BACKUP_NAME=certifypro_backup_20261209_123456

# Test restore (creates backup of current data first)
./scripts/restore.sh $BACKUP_NAME
# Type 'yes' to confirm

# Verify data restored correctly
# Start app and check certificates exist
```

---

## Part 4: Production Deployment

### Option A: Azure Students VM (Free Credits)

**Step 1: Create VM**
1. Go to Azure Portal
2. Create **Ubuntu 22.04 LTS** VM
3. Size: **B1s** (1 vCPU, 1 GB RAM - free tier)
4. SSH key: Generate or use existing
5. Networking: Allow HTTP (80), HTTPS (443), SSH (22), Custom (8002)

**Step 2: Connect via SSH**

```bash
ssh azureuser@<vm-public-ip>
```

**Step 3: Install Dependencies**

```bash
# Update system
sudo apt-get update
sudo apt-get upgrade -y

# Install Python 3.11
sudo apt-get install -y python3.11 python3.11-venv python3-pip

# Install PostgreSQL
sudo apt-get install -y postgresql postgresql-contrib

# Install Git
sudo apt-get install -y git

# Install AWS CLI
sudo apt-get install -y awscli

# Install Nginx (reverse proxy)
sudo apt-get install -y nginx

# Install Supervisor (process manager)
sudo apt-get install -y supervisor
```

**Step 4: Setup PostgreSQL**

```bash
# Switch to postgres user
sudo -u postgres psql

# In PostgreSQL shell:
CREATE DATABASE certifypro;
CREATE USER certifypro WITH PASSWORD 'your-secure-password';
GRANT ALL PRIVILEGES ON DATABASE certifypro TO certifypro;
\q
```

**Step 5: Clone and Setup App**

```bash
# Clone repo
cd /opt
sudo git clone https://github.com/yourusername/certifypro.git
sudo chown -R azureuser:azureuser certifypro
cd certifypro/certificate_system

# Create venv
python3.11 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Create data directory
mkdir -p /var/certifypro/data
sudo chown -R azureuser:azureuser /var/certifypro
```

**Step 6: Configure Environment**

```bash
# Create production .env
nano .env
```

**Production `.env`:**
```bash
# Database
DATABASE_URL=postgresql://certifypro:your-password@localhost/certifypro

# JWT Secret (generate new!)
SECRET_KEY=your-production-secret-key

# Bootstrap token (use once, then remove)
BOOTSTRAP_ADMIN_TOKEN=your-bootstrap-token

# Base URL
VERIFY_BASE_URL=https://yourdomain.com
ENVIRONMENT=production

# Storage (R2)
STORAGE_BACKEND=r2
R2_ENDPOINT=https://[account-id].r2.cloudflarestorage.com
R2_ACCESS_KEY_ID=your_key
R2_SECRET_ACCESS_KEY=your_secret
R2_BUCKET_NAME=certifypro-production

# Email (Dual-provider)
BREVO_API_KEY=xkeysib-...
RESEND_API_KEY=re_...
SENDER_EMAIL=noreply@yourdomain.com
SENDER_NAME=CertifyPro

# Data directory
CERTIFYPRO_DATA_DIR=/var/certifypro/data
```

**Step 7: Run Migrations**

```bash
alembic upgrade head
```

**Step 8: Setup Supervisor**

```bash
sudo nano /etc/supervisor/conf.d/certifypro.conf
```

```ini
[program:certifypro]
command=/opt/certifypro/certificate_system/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8002
directory=/opt/certifypro/certificate_system
user=azureuser
autostart=true
autorestart=true
redirect_stderr=true
stdout_logfile=/var/log/certifypro/app.log
environment=PATH="/opt/certifypro/certificate_system/venv/bin"
```

```bash
# Create log directory
sudo mkdir -p /var/log/certifypro
sudo chown azureuser:azureuser /var/log/certifypro

# Reload supervisor
sudo supervisorctl reread
sudo supervisorctl update
sudo supervisorctl start certifypro

# Check status
sudo supervisorctl status certifypro
```

**Step 9: Setup Nginx Reverse Proxy**

```bash
sudo nano /etc/nginx/sites-available/certifypro
```

```nginx
server {
    listen 80;
    server_name yourdomain.com www.yourdomain.com;

    location / {
        proxy_pass http://127.0.0.1:8002;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

```bash
# Enable site
sudo ln -s /etc/nginx/sites-available/certifypro /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

**Step 10: Setup SSL with Let's Encrypt**

```bash
# Install certbot
sudo apt-get install -y certbot python3-certbot-nginx

# Get certificate
sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com

# Auto-renewal (already configured by certbot)
```

**Step 11: Setup Automated Backups**

```bash
# Run cron setup
cd /opt/certifypro/certificate_system
sudo ./scripts/setup-cron.sh

# Follow prompts:
# 1. Schedule: Daily at 2:00 AM
# 2. User: azureuser
# 3. Run test backup: yes

# Edit credentials
sudo nano /etc/certifypro/backup.env
# Add DATABASE_URL, R2 credentials

# Test backup
sudo -u azureuser bash -c '. /etc/certifypro/backup.env && /opt/certifypro/certificate_system/scripts/backup.sh'
```

**Step 12: Verify Production Deployment**

```bash
# Health check
curl https://yourdomain.com/health

# Ready check
curl https://yourdomain.com/ready

# Email quota
curl https://yourdomain.com/email-quota

# Create admin user
# Navigate to: https://yourdomain.com/register
# Use BOOTSTRAP_ADMIN_TOKEN

# Generate test certificate
# Send test email
# Check R2 storage
```

---

### Option B: Render.com (Simpler, Limited Free Tier)

**Step 1: Create Account**
1. Go to https://render.com/
2. Sign up with GitHub

**Step 2: Create PostgreSQL Database**
1. Click **New** → **PostgreSQL**
2. Name: `certifypro-db`
3. Region: **Oregon (US West)** (free)
4. Instance: **Free**
5. Click **Create Database**
6. Copy **Internal Database URL**

**Step 3: Create Web Service**
1. Click **New** → **Web Service**
2. Connect your GitHub repository
3. Name: `certifypro`
4. Region: **Oregon (US West)**
5. Branch: `main`
6. Root Directory: `certificate_system`
7. Runtime: **Python 3**
8. Build Command: `pip install -r requirements.txt`
9. Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
10. Instance: **Free**

**Step 4: Add Environment Variables**

In Render dashboard, add:
```
DATABASE_URL=<internal-database-url>
SECRET_KEY=<generate-new>
BOOTSTRAP_ADMIN_TOKEN=<generate-new>
VERIFY_BASE_URL=https://certifypro.onrender.com
ENVIRONMENT=production
STORAGE_BACKEND=r2
R2_ENDPOINT=https://[account-id].r2.cloudflarestorage.com
R2_ACCESS_KEY_ID=your_key
R2_SECRET_ACCESS_KEY=your_secret
R2_BUCKET_NAME=certifypro-production
BREVO_API_KEY=xkeysib-...
RESEND_API_KEY=re_...
SENDER_EMAIL=noreply@yourdomain.com
SENDER_NAME=CertifyPro
```

**Step 5: Deploy**
1. Click **Create Web Service**
2. Wait for build (~5 minutes)
3. Visit: `https://certifypro.onrender.com`

**Note:** Render free tier has limitations:
- Spins down after 15 minutes of inactivity (30s cold start)
- 750 hours/month free (enough for one service)
- No SSH access for backups (need to use Render Cron Jobs)

---

## Part 5: Post-Deployment Checklist

### Immediate (Day 1)
- [ ] Verify /health endpoint returns 200
- [ ] Verify /ready endpoint returns 200
- [ ] Create admin user with BOOTSTRAP_ADMIN_TOKEN
- [ ] Remove BOOTSTRAP_ADMIN_TOKEN from .env (security)
- [ ] Generate test certificate
- [ ] Send test email via Brevo
- [ ] Check email quota: /email-quota
- [ ] Upload certificate to R2
- [ ] Download certificate from R2
- [ ] Run manual backup
- [ ] Verify backup uploaded to R2

### Week 1
- [ ] Monitor backup cron logs
- [ ] Check email quota daily
- [ ] Test restore procedure on staging
- [ ] Set up monitoring alerts (UptimeRobot, Healthchecks.io)
- [ ] Configure DNS if using custom domain
- [ ] Test SSL certificate renewal (dry-run)
- [ ] Load test with 10 concurrent users
- [ ] Review error logs

### Month 1
- [ ] Rotate R2 API tokens
- [ ] Review backup retention policy
- [ ] Check R2 storage usage
- [ ] Check email provider quotas
- [ ] Run disaster recovery drill
- [ ] Review and update documentation
- [ ] Optimize database queries if slow
- [ ] Consider CDN for certificate downloads

---

## Troubleshooting

### App Won't Start

**Check logs:**
```bash
# Supervisor
sudo tail -f /var/log/certifypro/app.log

# Render
# Dashboard → Logs tab
```

**Common issues:**
- Database URL incorrect
- Missing environment variables
- Port already in use
- Migrations not run

### Email Not Sending

**Check:**
```bash
# Test Brevo API key
curl -X POST https://api.brevo.com/v3/account \
  -H "api-key: your-key"

# Test Resend API key
curl https://api.resend.com/domains \
  -H "Authorization: Bearer your-key"
```

**Common issues:**
- API keys incorrect
- Sender email not verified
- Daily quota exceeded
- Recipient in spam folder

### R2 Upload Failing

**Check:**
```bash
# Test connection
aws s3 ls s3://certifypro-production/ --endpoint-url $R2_ENDPOINT
```

**Common issues:**
- Incorrect endpoint URL
- Wrong bucket name
- API token expired
- Bucket permissions

### Backup Not Running

**Check cron:**
```bash
# View cron job
sudo cat /etc/cron.d/certifypro-backup

# Check logs
tail -f /var/log/certifypro/backup.log

# Test manually
sudo -u azureuser bash -c '. /etc/certifypro/backup.env && /opt/certifypro/scripts/backup.sh'
```

---

## Security Checklist

- [ ] Strong SECRET_KEY (32+ characters, random)
- [ ] PostgreSQL password (20+ characters)
- [ ] BOOTSTRAP_ADMIN_TOKEN removed after first use
- [ ] R2 API tokens have minimal permissions
- [ ] Email API keys have minimal permissions
- [ ] SSL certificate installed and auto-renewing
- [ ] Firewall configured (only 80, 443, 22 open)
- [ ] Regular backups verified
- [ ] Logs monitored for errors
- [ ] Rate limiting enabled (if high traffic)
- [ ] CORS configured properly
- [ ] Security headers enabled

---

## Monitoring Setup

### UptimeRobot (Free)

1. Go to https://uptimerobot.com/
2. Add Monitor → HTTP(s)
3. URL: `https://yourdomain.com/health`
4. Interval: 5 minutes
5. Alerts: Email + SMS

### Healthchecks.io (Free)

```bash
# Add to end of backup.sh
curl https://hc-ping.com/your-uuid
```

### Sentry (Free Tier)

```bash
# Install
pip install sentry-sdk

# Add to app/main.py
import sentry_sdk
sentry_sdk.init(dsn="your-dsn")
```

---

## Cost Summary

### Free Tier (Month 1-6)
- **Azure Students VM:** $100 credits (B1s = $7.60/month)
- **Cloudflare R2:** $0 (under 10GB)
- **Brevo Email:** $0 (under 300/day)
- **Resend Email:** $0 (under 100/day)
- **Total:** $0/month (using Azure credits)

### After Free Credits
- **VM (B1s):** $7.60/month
- **PostgreSQL (managed):** $0 (self-hosted) or $20/month (managed)
- **R2:** $0-2/month (10-50GB)
- **Email:** $0-45/month (free tier or paid plans)
- **Total:** $8-75/month depending on usage

---

**Next:** Test everything locally, then deploy to production! 🚀


## VERIFY_BASE_URL must be your public address

Every QR code, claim link and password reset link is built from `VERIFY_BASE_URL`. Set it to the address people
actually open (for example `https://certifypro.cv`), not a guessed `onrender.com` name. On Render the server logs a
warning at startup when the value is an `onrender.com` host that is not this service's own
(`RENDER_EXTERNAL_URL`). Certificates already generated keep the address they were built with, so fix the value
before sending, and resend any test certificates made with the wrong one.
