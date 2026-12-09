# CertifyPro — Actual Updates to Build Now

> Not future plans. Things you can build right now that make a real difference.
> Split into what's in the code vs what needs new code.

---

## Update 1 — Built-in Template Library (High Impact, Medium Effort)

### What it is
A set of pre-designed certificate PNG templates inside the app. User picks one, it sets as the active template. Their own upload still works exactly as before.

### How the existing pipeline stays the same
`generate_certificate()` reads from `templates/certificate.png`. Whether that file came from a user upload or from a built-in template copy — the generator doesn't know and doesn't care. Zero changes to PDF generation.

### What to build

**Backend — 2 new routes in `main.py`:**
```python
# List available built-in templates
GET /builtin-templates
→ returns: [{ "id": "participation_formal", "name": "Participation – Formal", 
              "category": "participation", "preview_url": "/builtin-templates/participation_formal/preview" }]

# Activate a built-in template (copies it to templates/certificate.png)
POST /builtin-templates/{template_id}/use
→ copies app/builtin_templates/{template_id}.png → templates/certificate.png
→ returns: { "status": "ok", "template_set": true }
```

**Frontend — Template picker modal:**
- A button in Step 1 "Browse Templates"
- Opens a grid of template thumbnails
- Click one → preview → "Use This Template" button
- Calls `POST /builtin-templates/{id}/use`
- Modal closes, canvas reloads with new template
- "Upload Your Own" option stays exactly where it is

**Files to create:**
```
app/
└── builtin_templates/
    ├── participation_formal.png
    ├── participation_modern.png
    ├── participation_colorful.png
    ├── achievement_gold.png
    ├── achievement_silver.png
    ├── appreciation_warm.png
    ├── course_completion_blue.png
    ├── internship_corporate.png
    └── previews/  (same PNGs, just smaller thumbnails at 400x283)
```

**Where to get template designs:**
- Design them in Canva (free), export as PNG at 1920×1357
- Or use Figma with a certificate frame template
- Keep center area empty — that's where the name goes
- 3 templates to start is enough

---

## Update 2 — Real-time Email Progress (High Impact, Medium Effort)

### The problem right now
User clicks "Generate & Send Emails", the button freezes, nothing happens visually for minutes, then either it works or it times out. No feedback. Looks broken.

### The fix
Use FastAPI's `BackgroundTasks` (already imported in main.py, just not used for email) + a simple in-memory job tracker + a polling endpoint.

**New approach in `main.py`:**
```python
# In-memory job store (fine for single-instance)
jobs: dict[str, dict] = {}

@app.post("/send-emails")
def send_emails(background_tasks: BackgroundTasks, payload: ..., db: ...):
    job_id = str(uuid.uuid4())
    jobs[job_id] = {"status": "running", "total": 0, "sent": 0, "failed": 0, "done": False}
    background_tasks.add_task(run_email_job, job_id, payload, db)
    return {"job_id": job_id}

@app.get("/job/{job_id}")
def get_job_status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(404)
    return jobs[job_id]
```

**Frontend:**
- After clicking send, gets back a `job_id`
- Polls `/job/{job_id}` every 2 seconds
- Shows a live progress bar: "Sent 23 / 78 — 3 failed"
- Button stays in "Sending..." state until `done: true`
- On done, refreshes the participant table

This is maybe 80 lines of new code total. Highest ROI change in the project.

---

## Update 3 — Multi-field CSV Support (Medium Impact, Low Effort)

### The problem
Right now the certificate only puts one thing on it — the name. But real certificates need: event name, date, role (Participant / Winner / Speaker).

### How it works
The layout gets extra text fields. Each field has its own x/y ratio, font size, color.

**Changes needed:**

`layout.json` format extension (backward compatible):
```json
{
  "version": 3,
  "name_x": 0.5, "name_y": 0.54, "font_size": 0.023,
  "font_family": "Times-Bold", "color": "#1c1d21", "max_width": 0.7,
  "extra_fields": [
    { "key": "event",    "x": 0.5, "y": 0.65, "font_size": 0.014, "color": "#555" },
    { "key": "date",     "x": 0.5, "y": 0.72, "font_size": 0.012, "color": "#777" }
  ]
}
```

CSV format stays the same — just add optional columns:
```
Name, Email, Event, Date, Role
Laukik Rathod, l@ex.com, Python Bootcamp, Sept 2026, Participant
```

`certificate_generator.py` — render extra fields after the name if present in layout.

Canvas editor — add extra draggable text nodes for each extra field (more complex, can be Phase 2).

**Short-term shortcut:** Add event name and date as fixed fields pulled from a settings input in the sidebar. Single event = same event name on all certificates. This is simpler and covers 90% of use cases.

---

## Update 4 — QR Code Verification on Every Certificate (High Impact, Low Effort)

### What it does
Every generated certificate gets a small QR code printed in the corner. QR encodes a URL: `https://yourapp.com/verify/{unique_token}`. Anyone who scans it sees a simple page confirming the certificate is real.

### Why this matters
This is the single feature that makes a certificate mean something. Without it, the PDF is just a decorated document anyone could fake. With it, employers, LinkedIn connections, or college admissions can verify instantly.

### Implementation

**DB change:** Add `verify_token` column to `participants` table (UUID, generated at certificate creation).

**`certificate_generator.py` change:**
```python
import qrcode  # pip install qrcode[pil]

def _draw_qr_code(c, verify_url: str, img_width: float, img_height: float):
    qr = qrcode.make(verify_url)
    # Draw in bottom-right corner, small (5% of page width)
    size = img_width * 0.07
    buf = io.BytesIO()
    qr.save(buf, format='PNG')
    buf.seek(0)
    from reportlab.lib.utils import ImageReader
    c.drawImage(ImageReader(buf), img_width - size - 20, 20, width=size, height=size)
```

**New public route (no auth needed):**
```
GET /verify/{token}
→ returns HTML page: Name, Event, Issuer, Date Issued, "✓ This certificate is authentic"
```

One dependency addition: `qrcode[pil]`. Everything else is in the existing stack.

---

## Update 5 — PDF Generation Preview Before Sending (Medium Impact, Low Effort)

### The problem
User sets the layout, clicks send, and only after 200 emails go out do they realize the name is positioned slightly off, or the font is too small.

### The fix
A "Preview Final PDF" button that generates a real PDF for the first participant in the list (or a sample name) and opens it in a new tab. User can see exactly what recipients will receive before committing.

This already works via the `/preview?name=...` endpoint. It just needs a prominent button in the UI.

**Frontend only — 5 lines:**
```javascript
document.getElementById('btnPreviewPDF').addEventListener('click', () => {
    const name = S.sampleName || 'Sample Name';
    window.open(`/preview?name=${encodeURIComponent(name)}`, '_blank');
});
```

Add a "Preview Final PDF" button next to "Publish Layout". Done.

---

## Update 6 — Duplicate Email Guard (Low Impact, Low Effort)

### The problem
If a user uploads the same CSV twice, everyone gets two emails. There's no deduplication.

### The fix
Before inserting a participant, check if that email already exists in the database for the current session. If yes, skip it.

**In `main.py`, inside the CSV insert loop:**
```python
existing = db.query(models.Participant).filter_by(email=email).first()
if existing:
    skipped += 1
    continue
```

5 lines. Prevents a very embarrassing user error.

---

## Update 7 — Download Individual Certificate from Table (Medium Impact, Low Effort)

### The problem
The table shows participant status but there's no way to download a specific person's certificate. You can only download all as ZIP.

### The fix
Add a download icon in each table row. If `certificate_file` exists, it links to `/generated/{filename}`. If not, it triggers generation first.

The `/generated/{filename}` endpoint already exists. This is just a frontend change — add a link column to the table.

---

## Summary — What to Build First

| Update | Lines of Code | Impact | Do It |
|---|---|---|---|
| Preview Final PDF button | ~5 | Medium | Today |
| Duplicate email guard | ~5 | Medium | Today |
| Download from table row | ~10 | Medium | Today |
| Real-time email progress | ~80 | High | This week |
| Built-in template library | ~150 + design files | High | This week |
| QR code verification | ~60 + 1 new route | Very High | This week |
| Multi-field CSV support | ~100 | Medium | Next week |

The first three are literally under 30 lines combined. Do those right now.
The real-time progress and QR verification are the ones that actually change how the product feels.
