# CertifyPro Local Testing Checklist

**Before Production Deployment**  
**Complete all items before deploying**

---

## Phase 1: Local Environment Setup ✅

### 1.1 Virtual Environment
- [ ] Python 3.11+ installed
- [ ] Virtual environment created
- [ ] All dependencies installed (`pip install -r requirements.txt`)
- [ ] No dependency conflicts

**Verify:**
```bash
python --version  # Should be 3.11+
pip list | grep -E "(fastapi|sqlalchemy|alembic)"
```

---

### 1.2 Database Setup
- [ ] SQLite database created
- [ ] All migrations run (`alembic upgrade head`)
- [ ] No migration errors

**Verify:**
```bash
alembic current
# Should show: 825a892bd995 (head)

sqlite3 data/certificates.db ".tables"
# Should show: users, organizations, participants, email_quota, etc.
```

---

### 1.3 Environment Configuration
- [ ] `.env` file created from `.env.example`
- [ ] SECRET_KEY generated (32+ hex characters)
- [ ] BOOTSTRAP_ADMIN_TOKEN generated
- [ ] SENDER_EMAIL and APP_PASSWORD configured (Gmail)
- [ ] VERIFY_BASE_URL set to `http://localhost:8002`

**Verify:**
```bash
cat .env | grep -E "(SECRET_KEY|BOOTSTRAP_ADMIN_TOKEN|SENDER_EMAIL)"
# All should have values
```

---

## Phase 2: Basic Application Tests ✅

### 2.1 Application Startup
- [ ] App starts without errors
- [ ] No import errors
- [ ] Server listens on port 8002

**Test:**
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8002
# Should start without errors
```

---

### 2.2 Health Endpoints
- [ ] `/health` returns 200 OK
- [ ] `/ready` returns 200 OK
- [ ] Response JSON is valid

**Test:**
```bash
curl http://localhost:8002/health
# Expected: {"status":"ok","template_set":true,"credentials_ok":true}

curl http://localhost:8002/ready
# Expected: {"status":"ready","checks":{"database":true,"storage":true}}
```

---

### 2.3 Admin User Registration
- [ ] Navigate to http://localhost:8002/register
- [ ] Register form loads
- [ ] Can create admin user with BOOTSTRAP_ADMIN_TOKEN
- [ ] Login works after registration

**Test:**
1. Open http://localhost:8002/register
2. Enter:
   - Email: admin@example.com
   - Password: TestPassword123!
   - Full Name: Test Admin
   - Bootstrap Token: (from .env)
3. Click Register
4. Should redirect to login
5. Login with credentials
6. Should see dashboard

---

### 2.4 Dashboard Access
- [ ] Dashboard loads after login
- [ ] No JavaScript errors in console
- [ ] All navigation links work
- [ ] User info displayed correctly

---

## Phase 3: Core Functionality Tests ✅

### 3.1 Organization Creation
- [ ] Organization auto-created on first login
- [ ] Can edit organization name
- [ ] Can update organization settings
- [ ] Logo upload works (if applicable)

**Test:**
1. Click "Organizations" or "Settings"
2. Should see default organization
3. Edit organization name
4. Save changes
5. Reload page, changes persist

---

### 3.2 Certificate Generation (Local Storage)
- [ ] Can add participant manually
- [ ] Can generate certificate
- [ ] PDF downloads successfully
- [ ] Certificate stored in `data/storage/certificates/org_X/`
- [ ] Database has storage_key set

**Test:**
```bash
# Add participant manually:
1. Name: John Doe
2. Email: john@example.com
3. Click "Generate Certificate"

# Check file created
ls -la data/storage/certificates/org_1/
# Should see PDF file

# Check database
sqlite3 data/certificates.db "SELECT name, storage_key FROM participants WHERE name='John Doe';"
# Should show storage_key: certificates/org_1/filename.pdf
```

---

### 3.3 Certificate Download
- [ ] Click download link
- [ ] PDF downloads successfully
- [ ] PDF opens and displays correctly
- [ ] Contains correct participant name
- [ ] QR code present (if configured)

---

### 3.4 Email Sending (Gmail SMTP)
- [ ] Can send test certificate via email
- [ ] Email received in inbox
- [ ] PDF attached correctly
- [ ] HTML email renders correctly
- [ ] Links work (claim URL, verification)

**Test:**
1. Add participant with real email
2. Generate and send certificate
3. Check email inbox
4. Verify PDF attached
5. Verify HTML formatting
6. Click claim link (should work)

---

## Phase 4: Storage System Tests ✅

### 4.1 Local Storage (Dev)
- [ ] Certificates saved to `data/storage/certificates/`
- [ ] Files organized by organization: `org_1/`, `org_2/`
- [ ] Download route serves files correctly
- [ ] No path traversal vulnerabilities

**Test:**
```bash
# Generate certificates for 2 participants
# Check directory structure
tree data/storage/
# Should show:
# data/storage/
#   certificates/
#     org_1/
#       john_doe_cert.pdf
#       jane_smith_cert.pdf
```

---

### 4.2 R2 Storage (Prod) - If Configured
- [ ] R2_ENDPOINT configured
- [ ] R2_ACCESS_KEY_ID configured
- [ ] R2_SECRET_ACCESS_KEY configured
- [ ] R2_BUCKET_NAME configured
- [ ] STORAGE_BACKEND=r2 in .env
- [ ] Certificate uploads to R2
- [ ] Download generates signed URL (1-hour expiry)
- [ ] Signed URL works in browser

**Test:**
```bash
# Update .env
STORAGE_BACKEND=r2

# Restart app
# Generate certificate
# Check R2 bucket
aws s3 ls s3://certifypro-production/certificates/ --endpoint-url $R2_ENDPOINT --recursive

# Download certificate from app
# Should redirect to R2 signed URL
# URL should work (download PDF)
```

---

## Phase 5: Email Provider Tests ✅

### 5.1 Brevo Provider (Primary)
- [ ] BREVO_API_KEY configured
- [ ] Can send email via Brevo
- [ ] Email received successfully
- [ ] Quota tracked in database

**Test:**
```bash
# Update .env
BREVO_API_KEY=xkeysib-your-key

# Restart app
# Check quota before
curl http://localhost:8002/email-quota

# Send certificate
# Check quota after
curl http://localhost:8002/email-quota
# brevo.used should increment by 1
```

---

### 5.2 Resend Provider (Backup)
- [ ] RESEND_API_KEY configured
- [ ] Can send email via Resend
- [ ] Email received successfully
- [ ] Quota tracked in database

**Test:**
```bash
# Update .env
RESEND_API_KEY=re_your-key

# Temporarily break Brevo (remove key)
# BREVO_API_KEY=invalid

# Restart app
# Send certificate
# Should failover to Resend
# Check logs: "Brevo quota exhausted, trying Resend"
```

---

### 5.3 Dual-Provider Failover
- [ ] Primary provider tried first
- [ ] Falls back to secondary if primary exhausted
- [ ] Gmail SMTP fallback if both fail
- [ ] Quota resets at midnight UTC

**Test:**
```bash
# Manually exhaust Brevo quota in database
sqlite3 data/certificates.db "
  INSERT OR REPLACE INTO email_quota (provider, date, count)
  VALUES ('brevo', date('now'), 300);
"

# Send email
# Should use Resend (secondary)

# Exhaust Resend too
sqlite3 data/certificates.db "
  INSERT OR REPLACE INTO email_quota (provider, date, count)
  VALUES ('resend', date('now'), 100);
"

# Send email
# Should fall back to Gmail SMTP
```

---

### 5.4 Email Quota Endpoint
- [ ] `/email-quota` returns JSON
- [ ] Shows all provider quotas
- [ ] Shows total used/remaining
- [ ] Updates after sending email

**Test:**
```bash
curl http://localhost:8002/email-quota

# Expected response:
{
  "brevo": {"used": 5, "limit": 300, "remaining": 295},
  "resend": {"used": 0, "limit": 100, "remaining": 100},
  "total": {"used": 5, "limit": 400, "remaining": 395}
}
```

---

## Phase 6: Backup System Tests ✅

### 6.1 Manual Backup (Local)
- [ ] `scripts/backup.sh` is executable
- [ ] Backup runs without errors
- [ ] Creates database dump (gzipped)
- [ ] Creates storage tarball (if STORAGE_BACKEND=local)
- [ ] Creates manifest file
- [ ] Saves to BACKUP_DIR

**Test:**
```bash
chmod +x scripts/backup.sh scripts/restore.sh scripts/setup-cron.sh

# Set environment
export BACKUP_DIR="./backups"
export DATABASE_URL="sqlite:///$(pwd)/data/certificates.db"
export CERTIFYPRO_DATA_DIR="$(pwd)/data"
export STORAGE_BACKEND="local"
export RETENTION_DAYS=7

# Run backup
./scripts/backup.sh

# Check output
ls -lh ./backups/
# Should see:
# certifypro_backup_YYYYMMDD_HHMMSS_sqlite.db.gz
# certifypro_backup_YYYYMMDD_HHMMSS_storage.tar.gz
# certifypro_backup_YYYYMMDD_HHMMSS_manifest.txt
```

---

### 6.2 R2 Upload (Prod) - If Configured
- [ ] R2 credentials configured
- [ ] AWS CLI installed
- [ ] Backup uploads to R2
- [ ] Files visible in R2 dashboard

**Test:**
```bash
# Add R2 config
export R2_ENDPOINT="https://[account].r2.cloudflarestorage.com"
export R2_BUCKET_NAME="certifypro-production"
export R2_ACCESS_KEY_ID="your_key"
export R2_SECRET_ACCESS_KEY="your_secret"

# Run backup
./scripts/backup.sh

# Check R2
aws s3 ls s3://certifypro-production/backups/ --endpoint-url $R2_ENDPOINT

# Should see backup files listed
```

---

### 6.3 Restore Test
- [ ] `scripts/restore.sh` is executable
- [ ] Can list available backups
- [ ] Restore prompts for confirmation
- [ ] Backs up current data to .bak
- [ ] Restores database successfully
- [ ] Restores storage files successfully
- [ ] App works after restore

**Test:**
```bash
# List backups
ls -1 ./backups/ | grep certifypro_backup

# Pick one
BACKUP_NAME=$(ls -1 ./backups/ | grep certifypro_backup | head -n1 | sed 's/_manifest.txt//')

# Restore (creates .bak files)
./scripts/restore.sh $BACKUP_NAME
# Type 'yes' to confirm

# Check backups created
ls -la data/*.bak

# Restart app
# Verify data still there
```

---

### 6.4 Automated Backup Setup
- [ ] `scripts/setup-cron.sh` is executable
- [ ] Can run interactively (need sudo)
- [ ] Creates environment file
- [ ] Creates cron job
- [ ] Test backup runs successfully

**Test (on Linux/Mac):**
```bash
# Run setup (requires sudo)
sudo ./scripts/setup-cron.sh

# Follow prompts:
# 1. Schedule: Daily at 2:00 AM
# 2. User: your-username
# 3. Test backup: yes

# Check cron job created
sudo cat /etc/cron.d/certifypro-backup

# Check logs
tail -f /var/log/certifypro/backup.log
```

**Test (Windows):**
- Manual cron setup not applicable
- Use Task Scheduler instead
- Or test backup.sh manually

---

## Phase 7: Integration Tests ✅

### 7.1 Full User Flow
- [ ] Register admin user
- [ ] Login
- [ ] Create organization
- [ ] Upload participants CSV
- [ ] Generate certificates (batch)
- [ ] Send emails (batch)
- [ ] Download certificates
- [ ] Verify emails received
- [ ] Check R2 storage (if configured)
- [ ] Check email quota
- [ ] Run backup
- [ ] Verify backup created

---

### 7.2 Multi-Organization Test
- [ ] Create second admin user
- [ ] Second user creates organization
- [ ] Both users generate certificates
- [ ] Certificates isolated by organization
- [ ] Storage keys scoped correctly: `org_1/`, `org_2/`
- [ ] No cross-org access

**Test:**
```bash
# Admin 1: Generate cert for participant A
# Admin 2: Generate cert for participant B
# Check storage
tree data/storage/
# Should show:
# certificates/
#   org_1/
#     participantA.pdf
#   org_2/
#     participantB.pdf
```

---

### 7.3 Error Handling
- [ ] Invalid login shows error
- [ ] Missing fields show validation errors
- [ ] Duplicate email prevented
- [ ] Invalid CSV shows clear error
- [ ] Email failure shows error message
- [ ] Storage failure shows error message
- [ ] Quota exhaustion shows clear message

---

### 7.4 Performance Test
- [ ] Can generate 10 certificates in < 30 seconds
- [ ] Can send 10 emails in < 2 minutes
- [ ] Dashboard loads in < 2 seconds
- [ ] Certificate download is instant (local) or < 5 seconds (R2)
- [ ] No memory leaks after 100 operations

**Test:**
```bash
# Generate 10 certificates via UI
# Time it
# Should complete in < 30 seconds

# Check memory usage
ps aux | grep uvicorn
# Should not grow excessively
```

---

## Phase 8: Security Tests ✅

### 8.1 Authentication
- [ ] Cannot access dashboard without login
- [ ] Session expires after logout
- [ ] Invalid token rejected
- [ ] BOOTSTRAP_ADMIN_TOKEN only works once

**Test:**
```bash
# Try accessing protected endpoint without auth
curl http://localhost:8002/participants
# Should return 401 Unauthorized

# Login and get token
# Try with expired/invalid token
# Should return 401
```

---

### 8.2 Path Traversal Protection
- [ ] Cannot download files outside storage directory
- [ ] `../` in filename rejected
- [ ] Absolute paths rejected

**Test:**
```bash
# Try path traversal
curl "http://localhost:8002/generated/../../../etc/passwd"
# Should return 404 or 403

curl "http://localhost:8002/generated/../../.env"
# Should return 404 or 403
```

---

### 8.3 SQL Injection Protection
- [ ] Participant name with `'` handled correctly
- [ ] Email with SQL keywords handled correctly
- [ ] No SQL errors in logs

**Test:**
1. Add participant:
   - Name: `O'Brien` or `'; DROP TABLE participants;--`
   - Email: `test@example.com`
2. Generate certificate
3. Should work without errors
4. Check logs for SQL errors (should be none)

---

### 8.4 XSS Protection
- [ ] HTML in participant name escaped
- [ ] JavaScript in email escaped
- [ ] No `<script>` tags execute in UI

**Test:**
1. Add participant:
   - Name: `<script>alert('XSS')</script>`
   - Email: `test@example.com`
2. Generate certificate
3. View participant list
4. No alert should pop up
5. HTML should be escaped in display

---

## Phase 9: Documentation Review ✅

### 9.1 README Files
- [ ] Root README.md explains project
- [ ] Instructions are clear
- [ ] All links work
- [ ] Screenshots/examples present

---

### 9.2 Technical Documentation
- [ ] DEPLOYMENT_GUIDE.md complete
- [ ] BACKUP_RESTORE.md complete
- [ ] All example commands work
- [ ] All URLs/links valid

---

### 9.3 Code Documentation
- [ ] All functions have docstrings
- [ ] Type hints present
- [ ] Comments explain complex logic
- [ ] No TODO comments in production code

---

## Phase 10: Pre-Production Checklist ✅

### 10.1 Environment Preparation
- [ ] All free-tier accounts created (R2, Brevo, Resend)
- [ ] API keys obtained and saved securely
- [ ] Domain purchased/configured (optional)
- [ ] SSL certificate plan decided (Let's Encrypt)
- [ ] Server provisioned (Azure Students VM or Render)

---

### 10.2 Configuration Review
- [ ] Production `.env` prepared (different from dev)
- [ ] Strong SECRET_KEY generated (never use dev key)
- [ ] PostgreSQL password set (20+ characters)
- [ ] All sensitive data in .env, not code
- [ ] `.env` in .gitignore

---

### 10.3 Deployment Plan
- [ ] Deployment guide read and understood
- [ ] Backup plan documented
- [ ] Rollback plan documented
- [ ] Monitoring plan prepared
- [ ] Team notified of deployment window

---

### 10.4 Final Local Verification
- [ ] All tests above passed ✅
- [ ] No errors in logs
- [ ] All features working
- [ ] Performance acceptable
- [ ] Security tests passed
- [ ] Backup/restore tested

---

## Test Results Summary

**Date:** __________  
**Tester:** __________  
**Version:** __________

| Phase | Status | Notes |
|-------|--------|-------|
| Phase 1: Setup | ⬜ | |
| Phase 2: Basic Tests | ⬜ | |
| Phase 3: Core Functionality | ⬜ | |
| Phase 4: Storage | ⬜ | |
| Phase 5: Email | ⬜ | |
| Phase 6: Backup | ⬜ | |
| Phase 7: Integration | ⬜ | |
| Phase 8: Security | ⬜ | |
| Phase 9: Documentation | ⬜ | |
| Phase 10: Pre-Production | ⬜ | |

**Overall Status:** ⬜ PASS / ⬜ FAIL

**Blocker Issues:**
1. _____________________
2. _____________________
3. _____________________

**Ready for Production:** ⬜ YES / ⬜ NO

**Sign-off:**
- Developer: __________
- QA: __________
- PM: __________

---

**Next Step:** If all tests PASS, proceed to production deployment using `docs/DEPLOYMENT_GUIDE.md`
