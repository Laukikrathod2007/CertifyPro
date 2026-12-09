"""
CertifyPro Benchmark Runner
============================
Run from project root: python docs/run_benchmarks.py
Measures real performance numbers and prints results.
"""
import sys, os, time, statistics, io, csv, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("VERIFY_BASE_URL", "http://localhost:8002")

print("=" * 60)
print("CertifyPro Performance Benchmarks")
print("=" * 60)

# ── Benchmark 1: PDF Generation ───────────────────────────────
print("\n[1] PDF Generation Speed (50 iterations)")
print("    Template: certificate.png (if exists) or blank")

from app.certificate_generator import render_certificate_pdf_bytes, TEMPLATE_PATH

times_no_qr = []
times_with_qr = []
ITERS = 50

for i in range(ITERS):
    start = time.perf_counter()
    render_certificate_pdf_bytes("Benchmark User Test")
    times_no_qr.append(time.perf_counter() - start)

print(f"    WITHOUT QR:")
print(f"      Min:  {min(times_no_qr)*1000:.1f}ms")
print(f"      Mean: {statistics.mean(times_no_qr)*1000:.1f}ms")
print(f"      P95:  {sorted(times_no_qr)[int(ITERS*0.95)]*1000:.1f}ms")
print(f"      Max:  {max(times_no_qr)*1000:.1f}ms")

import uuid
token = str(uuid.uuid4())
for i in range(ITERS):
    start = time.perf_counter()
    render_certificate_pdf_bytes("Benchmark User Test", verify_token=token)
    times_with_qr.append(time.perf_counter() - start)

print(f"    WITH QR code:")
print(f"      Min:  {min(times_with_qr)*1000:.1f}ms")
print(f"      Mean: {statistics.mean(times_with_qr)*1000:.1f}ms")
print(f"      P95:  {sorted(times_with_qr)[int(ITERS*0.95)]*1000:.1f}ms")
print(f"      Max:  {max(times_with_qr)*1000:.1f}ms")

qr_overhead = statistics.mean(times_with_qr) - statistics.mean(times_no_qr)
print(f"    QR overhead: {qr_overhead*1000:.1f}ms per certificate")

# ── Benchmark 2: CSV Parse + DB Insert ────────────────────────
print("\n[2] CSV Ingestion Speed")

import pandas as pd
from app.database import SessionLocal, init_db
from app import models

init_db()

results = {}
for n_rows in [50, 200, 500]:
    # Create in-memory CSV
    rows = [{"Name": f"User {i}", "Email": f"user{i}@bench.com"} for i in range(n_rows)]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["Name", "Email"])
    writer.writeheader()
    writer.writerows(rows)
    csv_content = buf.getvalue()

    # Parse time
    start = time.perf_counter()
    df = pd.read_csv(io.StringIO(csv_content))
    parse_time = time.perf_counter() - start

    # Insert time (clean DB first)
    db = SessionLocal()
    db.query(models.Participant).filter(
        models.Participant.email.like("%@bench.com")
    ).delete(synchronize_session=False)
    db.commit()

    start = time.perf_counter()
    inserted = 0
    for _, row in df.iterrows():
        p = models.Participant(
            name=str(row["Name"]),
            email=str(row["Email"]),
            display_name=str(row["Name"]),
            status="pending",
            verify_token=str(uuid.uuid4()),
        )
        db.add(p)
        inserted += 1
    db.commit()
    insert_time = time.perf_counter() - start

    # Cleanup
    db.query(models.Participant).filter(
        models.Participant.email.like("%@bench.com")
    ).delete(synchronize_session=False)
    db.commit()
    db.close()

    results[n_rows] = (parse_time, insert_time)
    print(f"    {n_rows:4d} rows → parse: {parse_time*1000:.1f}ms  insert: {insert_time*1000:.1f}ms  total: {(parse_time+insert_time)*1000:.1f}ms")

# ── Benchmark 3: API Endpoint Latency ─────────────────────────
print("\n[3] API Endpoint Latency (requires server running on :8002)")

import urllib.request
import urllib.error

endpoints = [
    ("/health",   "GET",  None),
    ("/auth/setup-required", "GET", None),
]

for path, method, token in endpoints:
    try:
        headers = {}
        if token: headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(f"http://127.0.0.1:8002{path}", headers=headers)
        times = []
        for _ in range(10):
            start = time.perf_counter()
            urllib.request.urlopen(req, timeout=5)
            times.append(time.perf_counter() - start)
        print(f"    {path:35s} mean: {statistics.mean(times)*1000:.1f}ms  min: {min(times)*1000:.1f}ms")
    except Exception as e:
        print(f"    {path:35s} SKIPPED (server not running)")

# ── Benchmark 4: JWT Operations ───────────────────────────────
print("\n[4] Auth Operations Speed")

from app.auth import hash_password, verify_password, create_access_token, decode_token

# bcrypt hashing (intentionally slow)
start = time.perf_counter()
hashed = hash_password("TestPassword123!")
hash_time = time.perf_counter() - start
print(f"    bcrypt hash:   {hash_time*1000:.0f}ms (intentionally slow — brute-force protection)")

start = time.perf_counter()
verify_password("TestPassword123!", hashed)
verify_time = time.perf_counter() - start
print(f"    bcrypt verify: {verify_time*1000:.0f}ms")

# JWT (should be very fast)
times_jwt_create = []
times_jwt_decode = []
for _ in range(1000):
    start = time.perf_counter()
    token = create_access_token("bench@test.com")
    times_jwt_create.append(time.perf_counter() - start)

    start = time.perf_counter()
    decode_token(token)
    times_jwt_decode.append(time.perf_counter() - start)

print(f"    JWT create:    {statistics.mean(times_jwt_create)*1000:.3f}ms (1000 iterations)")
print(f"    JWT decode:    {statistics.mean(times_jwt_decode)*1000:.3f}ms (1000 iterations)")

# ── Benchmark 5: QR Code Sizes ────────────────────────────────
print("\n[5] Generated File Sizes")

pdf_no_qr = render_certificate_pdf_bytes("Benchmark User")
pdf_with_qr = render_certificate_pdf_bytes("Benchmark User", verify_token=str(uuid.uuid4()))
print(f"    PDF without QR: {len(pdf_no_qr):,} bytes ({len(pdf_no_qr)//1024}KB)")
print(f"    PDF with QR:    {len(pdf_with_qr):,} bytes ({len(pdf_with_qr)//1024}KB)")
print(f"    QR size delta:  {len(pdf_with_qr)-len(pdf_no_qr):,} bytes")

print("\n" + "=" * 60)
print("✅ Benchmarks complete")
print("=" * 60)
print("\nKey numbers to remember:")
print(f"  PDF generation: ~{statistics.mean(times_with_qr)*1000:.0f}ms per certificate")
print(f"  At 1 cert/sec (email rate limit): 200 certs = ~{200:.0f}s = ~{200//60:.0f}min")
print(f"  CSV insert: ~{results[200][1]*1000/200:.2f}ms per row")
print(f"  JWT overhead per request: ~{statistics.mean(times_jwt_decode)*1000:.3f}ms")
