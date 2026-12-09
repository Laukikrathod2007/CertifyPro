# CertifyPro — Template System Design

> How built-in templates + custom uploads work together without changing the core pipeline.

---

## The Key Insight

The certificate generator doesn't care where the background PNG came from.
It only cares that `templates/certificate.png` exists when it renders.

So the template system is simple:
- Built-in templates are pre-designed PNGs stored in the app
- Custom upload replaces the active template with the user's PNG
- Either way, the generator sees the same file and does the same thing

The pipeline stays identical. Zero changes to PDF generation or email sending.

---

## Template Flow

```
User picks template
       ↓
(built-in) copy to templates/certificate.png
(custom)   upload saves to templates/certificate.png
       ↓
Layout editor opens with the active template as background
       ↓
User positions the name field
       ↓
Generate → Send  (unchanged)
```

---

## Built-in Template Categories

### 1. Participation
For workshops, seminars, events, hackathons.
- Clean, professional look
- Space for event name, date, org name
- Variants: formal (dark border), modern (minimal), colorful (gradient accent)

### 2. Achievement / Winner
For competition winners, top performers, ranks.
- Gold/silver/bronze accent variants
- Bold design, stands out

### 3. Course Completion
For bootcamps, online courses, training programs.
- Academic tone
- Space for course name, duration, score (optional)

### 4. Appreciation
For volunteers, contributors, speakers.
- Warm, less formal
- Works for NGOs, community orgs, college clubs

### 5. Internship
For internship completion letters.
- Professional, corporate look
- Space for role, duration, org name

---

## Template Variable System

Beyond just the name, templates can have placeholders for dynamic content.
The user maps CSV columns to template variables in the layout editor.

| Variable | Description | Example |
|---|---|---|
| `{{name}}` | Recipient name | Laukik Rathod |
| `{{event}}` | Event or course name | Python Bootcamp |
| `{{date}}` | Issue date | September 17, 2026 |
| `{{org}}` | Issuing organization | TechClub PICT |
| `{{role}}` | Role or position | Participant / Winner |
| `{{score}}` | Score or grade (optional) | 92% |
| `{{duration}}` | Duration (optional) | 3 months |

CSV columns map to these variables. If the column exists, it fills in. If not, it's left blank or hidden.

---

## Template Picker UI

A modal/page in the dashboard:

```
┌─────────────────────────────────────────────────────┐
│  Choose a Template                                   │
│                                                      │
│  [Participation]  [Achievement]  [Course Completion] │
│  [Appreciation]   [Internship]   [Upload Your Own ↑] │
│                                                      │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐           │
│  │ Formal   │  │ Modern   │  │ Colorful │           │
│  │ [preview]│  │ [preview]│  │ [preview]│           │
│  │          │  │          │  │          │           │
│  └──────────┘  └──────────┘  └──────────┘           │
│                                                      │
│  [Use This Template]    [Upload Custom PNG]          │
└─────────────────────────────────────────────────────┘
```

- Clicking any built-in template shows a full preview
- "Use This Template" copies it to the active template slot
- "Upload Custom PNG" opens the existing file upload (no change)
- After selection, editor opens automatically

---

## What Needs to Be Built

### Backend
- `/templates/list` — returns list of built-in templates with metadata
- `/templates/use/{template_id}` — copies built-in template to active slot
- Built-in templates stored in `app/builtin_templates/` as PNGs
- Existing `/upload-template` endpoint unchanged

### Frontend
- Template picker page/modal
- Preview thumbnails for each built-in template
- "Use this" button per template
- Existing upload flow unchanged

### Template Files
- Design 12–15 PNG templates across 5 categories
- Each at a standard size (e.g. 1920×1357 landscape or A4 proportions)
- Consistent placeholder zones so the layout editor works predictably

---

## Important: Template Design Guidelines

All built-in templates must:
- Leave the center-left area clear for the name (consistent with default layout)
- Use a standard aspect ratio (landscape A4: 1123×794 at 96dpi or 1654×1169 at 144dpi)
- Be PNG with transparent or solid background (no JPEG artifacts)
- Look professional at both screen and print resolution
- Not have the recipient name pre-typed — that's the generator's job

---

## Custom Template Rules (Validation)

When user uploads a custom template:
- Must be PNG or JPEG (already enforced)
- Warn if dimensions are below 800×566 (too low resolution)
- Warn if file size exceeds 10MB
- Show a size/resolution indicator in the editor so user knows what they're working with

---

## Phase Plan

**Phase 1 (Now):** 3 built-in templates (Participation, Achievement, Appreciation)
- Enough to cover 80% of use cases
- Proves the concept

**Phase 2:** 10+ templates across all categories, variable system (multi-field)

**Phase 3:** Community templates — users can submit their designs, vetted and published
