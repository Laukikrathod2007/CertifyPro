import io
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import qrcode
import qrcode.image.pil
from reportlab.lib.colors import Color
from reportlab.lib.pagesizes import A4, landscape, portrait
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from .storage import get_storage

PROJECT_ROOT = Path(__file__).resolve().parent.parent
logger = logging.getLogger(__name__)
DATA_DIR = Path(os.getenv("CERTIFYPRO_DATA_DIR", str(PROJECT_ROOT))).expanduser().resolve()
TEMPLATE_PATH = DATA_DIR / "templates" / "certificate.png"
GENERATED_DIR = DATA_DIR / "generated"
LAYOUT_PATH = DATA_DIR / "layout.json"
TEMPLATE_CONFIG_PATH = DATA_DIR / "template_config.json"

# Initialize storage backend
_storage_backend = None

def get_certificate_storage():
    """Get the configured storage backend for certificates."""
    global _storage_backend
    if _storage_backend is None:
        _storage_backend = get_storage()
    return _storage_backend


def _ensure_generated_dir() -> None:
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)


def _sanitize_filename_component(value: str) -> str:
    value = value.strip()
    if not value:
        return "participant"
    sanitized = re.sub(r"[^A-Za-z0-9]+", "_", value)
    sanitized = sanitized.strip("_")
    return sanitized or "participant"


# ── DEFAULT LAYOUT ────────────────────────────────────────────
# Positions stored as RATIOS (0.0–1.0) relative to template dimensions.
# Sertifier-inspired: support multi-attribute placement (name, title, date, qr, skills).
def _default_layout() -> dict:
    return {
        "version": 2,
        # Primary recipient name
        "name_x": 0.5,          # 50% from left
        "name_y": 0.48,         # 48% from top
        "font_size": 0.047,     # ~40px on 850px canvas
        "font_family": "Helvetica-Bold",
        "color": "#000000",
        "max_width": 0.7,       # 70% of page width
        # Optional dynamic attribute fields (Sertifier model)
        "extra_fields": [
            {
                "id": "certificate_title",
                "label": "Certificate Title / Event",
                "visible": True,
                "x": 0.5,
                "y": 0.38,
                "font_size": 0.024,
                "font_family": "Helvetica-Bold",
                "color": "#4338ca",
                "max_width": 0.8,
            },
            {
                "id": "issue_date",
                "label": "Issue Date",
                "visible": True,
                "x": 0.25,
                "y": 0.78,
                "font_size": 0.016,
                "font_family": "Helvetica",
                "color": "#64748b",
                "max_width": 0.3,
            },
            {
                "id": "issuer_name",
                "label": "Issuer / Organization",
                "visible": True,
                "x": 0.75,
                "y": 0.78,
                "font_size": 0.016,
                "font_family": "Helvetica-Bold",
                "color": "#1e293b",
                "max_width": 0.3,
            },
        ],
    }


def load_layout() -> dict:
    """Load layout.json, merge with defaults, guarantee all fields present."""
    default = _default_layout()
    try:
        with open(LAYOUT_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return default

    merged = {**default, **data}

    # Legacy absolute pixel migration (version < 2)
    if merged.get("version", 1) < 2:
        if float(merged.get("name_x", 0)) > 1.0:
            merged["name_x"] = float(merged["name_x"]) / 850.0
        if float(merged.get("name_y", 0)) > 1.0:
            merged["name_y"] = 1.0 - (float(merged["name_y"]) / 520.0)
        if float(merged.get("font_size", 0)) > 1.0:
            merged["font_size"] = float(merged["font_size"]) / 850.0
        if float(merged.get("max_width", 0)) > 1.0:
            merged["max_width"] = float(merged["max_width"]) / 850.0
        merged["version"] = 2

    return merged


def merge_layout(layout: dict) -> dict:
    """Complete a (partial) layout with the defaults, without saving anything."""
    data = {**_default_layout(), **layout}
    data["version"] = 2
    return data


def save_layout(layout: dict) -> dict:
    """Save complete layout to the shared layout.json (admin/scripts only)."""
    data = merge_layout(layout)
    LAYOUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    LAYOUT_PATH.write_text(json.dumps(data, indent=4), encoding="utf-8")
    return data


def _hex_to_color(value: str) -> Color:
    v = str(value).strip()
    if not v.startswith("#"):
        v = "#" + v
    if len(v) == 4:
        v = "#" + "".join(ch * 2 for ch in v[1:])
    if len(v) != 7:
        return Color(0, 0, 0)
    try:
        r = int(v[1:3], 16) / 255.0
        g = int(v[3:5], 16) / 255.0
        b = int(v[5:7], 16) / 255.0
        return Color(r, g, b)
    except Exception:
        return Color(0, 0, 0)


def _get_reportlab_font(family: str) -> str:
    """Map font_family string to a valid built-in ReportLab font name."""
    VALID_FONTS = {
        "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique",
        "Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic",
        "Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique",
    }
    if family in VALID_FONTS:
        return family

    lookup = {
        "Sans": "Helvetica-Bold",
        "Serif": "Times-Bold",
        "Mono": "Courier-Bold",
        "sans-serif": "Helvetica-Bold",
        "serif": "Times-Bold",
        "monospace": "Courier-Bold",
    }
    return lookup.get(family, "Helvetica-Bold")


def _fit_font_size(c: canvas.Canvas, text: str, font_name: str, desired_size: int, max_width: float) -> int:
    size = max(8, desired_size)
    if max_width <= 0:
        return size
    while size > 8:
        if c.stringWidth(text, font_name, size) <= max_width:
            return size
        size -= 1
    return 8


def _make_qr_bytes(verify_url: str) -> bytes:
    """Generate high-resolution PNG bytes for a QR code."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=1,
    )
    qr.add_data(verify_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _draw_qr_on_canvas(c: canvas.Canvas, verify_url: str, img_width: float, img_height: float) -> None:
    """Draw a verification QR code and label in the bottom-right corner."""
    try:
        qr_bytes = _make_qr_bytes(verify_url)
        qr_reader = ImageReader(io.BytesIO(qr_bytes))
        qr_size = min(img_width, img_height) * 0.11
        margin = min(img_width, img_height) * 0.04
        qr_x = img_width - margin - qr_size
        qr_y = margin + 12

        c.drawImage(qr_reader, qr_x, qr_y, width=qr_size, height=qr_size, mask="auto")
        label_size = max(6, int(qr_size * 0.09))
        c.setFont("Helvetica", label_size)
        c.setFillColor(Color(0.3, 0.3, 0.3))
        c.drawCentredString(qr_x + qr_size / 2, qr_y - label_size - 2, "Scan to verify")
    except Exception as e:
        logger.warning("Could not draw certificate verification QR code: %s", e)


def render_certificate_pdf_bytes(
    name: str,
    layout: dict = None,
    verify_token: str = None,
    template_path: Union[str, Path] = None,
    attributes: Optional[Dict[str, Any]] = None,
) -> bytes:
    """
    Render a certificate PDF to bytes using the saved (or provided) layout and template.

    Parameters:
        name          — The recipient name to print
        layout        — Layout config dict (uses saved layout if None)
        verify_token  — UUID token for QR verification URL (no QR drawn if None)
        template_path — Path to certificate PNG background (uses TEMPLATE_PATH if None)
        attributes    — Optional dict of dynamic extra fields (e.g. certificate_title, issue_date, issuer_name)
    """
    if layout is None:
        layout = load_layout()

    attrs = attributes or {}
    t_path = Path(template_path) if template_path else TEMPLATE_PATH

    buf = io.BytesIO()

    # Determine canvas dimensions
    orientation = str(layout.get("orientation", "landscape")).lower()
    if t_path.exists():
        try:
            img = ImageReader(str(t_path))
            img_width, img_height = img.getSize()
        except Exception:
            img_width, img_height = portrait(A4) if orientation == "portrait" else landscape(A4)
    else:
        if "width" in layout and "height" in layout and float(layout["width"]) > 0 and float(layout["height"]) > 0:
            img_width, img_height = float(layout["width"]), float(layout["height"])
        elif orientation == "portrait":
            img_width, img_height = portrait(A4)
        else:
            img_width, img_height = landscape(A4)

    c = canvas.Canvas(buf, pagesize=(img_width, img_height))

    # Draw template background
    if t_path.exists():
        c.drawImage(
            str(t_path), 0, 0,
            width=img_width, height=img_height,
            preserveAspectRatio=False, mask="auto",
        )
    else:
        c.setFillColor(Color(1, 1, 1))
        c.rect(0, 0, img_width, img_height, fill=1, stroke=0)

    # 1. ── Primary Recipient Name ──
    font_name = _get_reportlab_font(str(layout.get("font_family", "Helvetica-Bold")))
    x_ratio = float(layout.get("name_x", 0.5))
    y_ratio = float(layout.get("name_y", 0.48))
    size_ratio = float(layout.get("font_size", 0.047))
    color_hex = str(layout.get("color", "#000000"))
    width_ratio = float(layout.get("max_width", 0.7))

    pdf_x = x_ratio * img_width
    pdf_y = (1.0 - y_ratio) * img_height

    base_size = max(8, int(size_ratio * img_width))
    max_width_px = width_ratio * img_width

    fitted_size = _fit_font_size(c, name, font_name, base_size, max_width_px)
    c.setFont(font_name, fitted_size)
    c.setFillColor(_hex_to_color(color_hex))
    c.drawCentredString(pdf_x, pdf_y, name)

    # 2. ── Dynamic Extra Fields (Sertifier model) ──
    extra_fields = layout.get("extra_fields", [])
    if isinstance(extra_fields, list):
        for field in extra_fields:
            if not isinstance(field, dict) or not field.get("visible", True):
                continue
            field_id = field.get("id")
            # Lookup value in provided attributes or layout defaults
            val = attrs.get(field_id) or field.get("default_value")
            if not val:
                continue

            text_val = str(val).strip()
            if not text_val:
                continue

            f_font = _get_reportlab_font(str(field.get("font_family", "Helvetica")))
            f_x = float(field.get("x", 0.5)) * img_width
            f_y = (1.0 - float(field.get("y", 0.5))) * img_height
            f_size = max(6, int(float(field.get("font_size", 0.02)) * img_width))
            f_max_w = float(field.get("max_width", 0.5)) * img_width
            f_color = str(field.get("color", "#475569"))

            f_fitted = _fit_font_size(c, text_val, f_font, f_size, f_max_w)
            c.setFont(f_font, f_fitted)
            c.setFillColor(_hex_to_color(f_color))
            c.drawCentredString(f_x, f_y, text_val)

    # 3. ── QR Verification Code ──
    if verify_token:
        base_url = os.getenv("VERIFY_BASE_URL", "http://localhost:8002")
        verify_url = f"{base_url}/verify/{verify_token}"
        _draw_qr_on_canvas(c, verify_url, img_width, img_height)

    c.showPage()
    c.save()
    return buf.getvalue()


def generate_certificate(
    name: str,
    email: Optional[str] = None,
    display_name: str = None,
    verify_token: str = None,
    layout: dict = None,
    template_path: Union[str, Path] = None,
    attributes: Optional[Dict[str, Any]] = None,
    org_id: Optional[int] = None,
) -> tuple[str, str]:
    """
    Generate a PDF certificate and save to storage.
    
    Returns:
        tuple: (storage_key, legacy_file_path)
        - storage_key: Cloud storage key (e.g., "certificates/org_123/cert_abc.pdf")
        - legacy_file_path: Local file path (for backward compatibility, may be empty)
    """
    printed_name = (display_name or name).strip() or name
    safe_name = _sanitize_filename_component(name)
    clean_email = (email or "").strip()
    email_local = clean_email.split("@")[0] if "@" in clean_email else (clean_email or "offline")
    safe_email = _sanitize_filename_component(email_local)
    unique_suffix = _sanitize_filename_component(verify_token) if verify_token else ""
    filename = f"{safe_name}_{safe_email}_{unique_suffix}.pdf" if unique_suffix else f"{safe_name}_{safe_email}.pdf"
    
    # Generate PDF bytes
    pdf_bytes = render_certificate_pdf_bytes(
        printed_name,
        layout=layout,
        verify_token=verify_token,
        template_path=template_path,
        attributes=attributes,
    )
    
    # Determine storage key (organize by organization)
    if org_id:
        storage_key = f"certificates/org_{org_id}/{filename}"
    else:
        storage_key = f"certificates/{filename}"
    
    # Save to storage backend
    storage = get_certificate_storage()
    storage.save_file(storage_key, pdf_bytes, "application/pdf")
    logger.info(f"Certificate saved to storage: {storage_key}")
    
    # Also save to local disk for backward compatibility (if using local storage)
    legacy_path = ""
    if os.getenv("STORAGE_BACKEND", "local") == "local":
        _ensure_generated_dir()
        output_path = GENERATED_DIR / filename
        output_path.write_bytes(pdf_bytes)
        legacy_path = str(output_path)
    
    return storage_key, legacy_path
