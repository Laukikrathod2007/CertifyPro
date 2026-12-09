"""
CertifyPro Built-in Template Generator
=======================================

Generates professional certificate PNG templates programmatically using Pillow.
No external design files required — templates are generated on first use and cached.

Why generate in Python instead of shipping PNG files:
- No large binary files in the git repository
- Templates can be customized (colors, text) per org in the future
- Full control over every pixel — no compression artifacts
- Smaller repo size

Template dimensions: 1654 x 1169 pixels (A4 landscape at 144 DPI)
Name area: always centered horizontally, at ~54% from top — matches default layout.json
"""

import io
from pathlib import Path
from typing import Tuple

from PIL import Image, ImageDraw, ImageFont

# Standard A4 landscape at 144 DPI
W, H = 1654, 1169

# Built-in templates directory
BUILTIN_DIR = Path(__file__).parent / "builtin_templates"

# Template catalog — id, display name, category, description, style params
TEMPLATES = [
    {
        "id": "participation_minimal",
        "name": "Participation — Minimal",
        "category": "participation",
        "description": "Clean white design with indigo border. Works for any event.",
        "style": "minimal",
        "primary": "#6366f1",
        "secondary": "#f8f9ff",
        "accent": "#4f46e5",
    },
    {
        "id": "participation_dark",
        "name": "Participation — Dark",
        "category": "participation",
        "description": "Dark navy design with gold accents. Professional and bold.",
        "style": "dark",
        "primary": "#f59e0b",
        "secondary": "#0f172a",
        "accent": "#fbbf24",
    },
    {
        "id": "achievement_gold",
        "name": "Achievement — Gold",
        "category": "achievement",
        "description": "Prestigious gold design for winners and top performers.",
        "style": "gold",
        "primary": "#d97706",
        "secondary": "#fffbeb",
        "accent": "#92400e",
    },
    {
        "id": "completion_blue",
        "name": "Course Completion — Blue",
        "category": "completion",
        "description": "Academic blue design for course and training completions.",
        "style": "academic",
        "primary": "#1d4ed8",
        "secondary": "#eff6ff",
        "accent": "#1e40af",
    },
    {
        "id": "appreciation_green",
        "name": "Appreciation — Green",
        "category": "appreciation",
        "description": "Warm green design for volunteer recognition and appreciation.",
        "style": "warm",
        "primary": "#059669",
        "secondary": "#f0fdf4",
        "accent": "#065f46",
    },
    {
        "id": "internship_corporate",
        "name": "Internship — Corporate",
        "category": "internship",
        "description": "Formal corporate design for internship completion letters.",
        "style": "corporate",
        "primary": "#334155",
        "secondary": "#f8fafc",
        "accent": "#0f172a",
    },
]


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))


def _make_template(template: dict) -> bytes:
    """
    Generate a certificate template PNG as bytes.
    Returns the PNG image data.
    """
    primary = _hex_to_rgb(template["primary"])
    secondary = _hex_to_rgb(template["secondary"])
    accent = _hex_to_rgb(template["accent"])
    style = template["style"]

    img = Image.new("RGB", (W, H), secondary)
    draw = ImageDraw.Draw(img)

    if style == "minimal":
        _draw_minimal(draw, img, primary, secondary, accent, template["name"])
    elif style == "dark":
        img = Image.new("RGB", (W, H), secondary)
        draw = ImageDraw.Draw(img)
        _draw_dark(draw, img, primary, secondary, accent, template["name"])
    elif style == "gold":
        _draw_gold(draw, img, primary, secondary, accent, template["name"])
    elif style == "academic":
        _draw_academic(draw, img, primary, secondary, accent, template["name"])
    elif style == "warm":
        _draw_warm(draw, img, primary, secondary, accent, template["name"])
    elif style == "corporate":
        _draw_corporate(draw, img, primary, secondary, accent, template["name"])

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _draw_border(draw, color, thickness=12, margin=40):
    """Draw a decorative border rectangle."""
    x0, y0 = margin, margin
    x1, y1 = W - margin, H - margin
    for i in range(thickness):
        draw.rectangle([x0+i, y0+i, x1-i, y1-i], outline=color)


def _draw_double_border(draw, outer_color, inner_color, margin=40):
    """Double border — outer thick, inner thin with gap."""
    _draw_border(draw, outer_color, thickness=8, margin=margin)
    _draw_border(draw, inner_color, thickness=2, margin=margin + 16)


def _center_text(draw, y, text, font, color, width=W):
    """Draw centered text at given y position."""
    try:
        bbox = draw.textbbox((0, 0), text, font=font)
        text_width = bbox[2] - bbox[0]
    except Exception:
        text_width = len(text) * 10
    x = (width - text_width) // 2
    draw.text((x, y), text, fill=color, font=font)


def _get_font(size: int, bold: bool = False):
    """Get a font — falls back to default if truetype unavailable."""
    try:
        # Try common system fonts
        font_paths = [
            "C:/Windows/Fonts/Arial.ttf",
            "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/Arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
        for fp in font_paths:
            if Path(fp).exists():
                from PIL import ImageFont
                return ImageFont.truetype(fp, size)
    except Exception:
        pass
    from PIL import ImageFont
    return ImageFont.load_default()


def _draw_minimal(draw, img, primary, secondary, accent, name):
    """Clean minimal design — white background, colored border and accents."""
    # Outer border
    _draw_double_border(draw, primary, primary)

    # Top decorative bar
    draw.rectangle([40, 40, W-40, 140], fill=primary)

    # Header text
    font_large = _get_font(52, bold=True)
    font_medium = _get_font(32)
    font_small = _get_font(22)

    _center_text(draw, 65, "CERTIFICATE", font_large, (255, 255, 255))

    # Subtitle line
    draw.line([(W//2 - 200, 180), (W//2 + 200, 180)], fill=primary, width=2)
    _center_text(draw, 195, "OF PARTICIPATION", font_medium, primary)
    draw.line([(W//2 - 200, 240), (W//2 + 200, 240)], fill=primary, width=2)

    # "This is to certify that"
    _center_text(draw, 290, "This is to certify that", font_small, (100, 100, 120))

    # Name area indicator (subtle underline where name goes)
    name_y = int(H * 0.54)
    draw.line([(W//2 - 350, name_y + 55), (W//2 + 350, name_y + 55)], fill=primary, width=3)

    # "has successfully participated in"
    _center_text(draw, name_y + 75, "has successfully participated in", font_small, (100, 100, 120))

    # Decorative bottom
    draw.rectangle([40, H-140, W-40, H-40], fill=primary)

    # Signature lines
    line_y = H - 220
    for x_pos in [280, W - 460]:
        draw.line([(x_pos, line_y), (x_pos + 280, line_y)], fill=(180, 180, 200), width=2)

    _center_text(draw, line_y + 12, "Authorized Signatory", font_small, (140, 140, 160))


def _draw_dark(draw, img, primary, secondary, accent, name):
    """Dark navy design with gold accents."""
    # Fill dark background
    draw.rectangle([0, 0, W, H], fill=secondary)

    # Gold corner decorations
    corner_size = 80
    for cx, cy in [(0, 0), (W-corner_size, 0), (0, H-corner_size), (W-corner_size, H-corner_size)]:
        draw.rectangle([cx, cy, cx+corner_size, cy+corner_size], fill=primary)

    # Border
    _draw_double_border(draw, primary, accent)

    font_large = _get_font(56, bold=True)
    font_medium = _get_font(34)
    font_small = _get_font(22)

    _center_text(draw, 110, "CERTIFICATE", font_large, primary)
    _center_text(draw, 185, "OF PARTICIPATION", font_medium, accent)

    # Horizontal rule
    rule_y = 240
    draw.line([(120, rule_y), (W-120, rule_y)], fill=primary, width=2)

    _center_text(draw, 280, "This is to certify that", font_small, (180, 180, 200))

    name_y = int(H * 0.54)
    draw.line([(W//2-350, name_y+55), (W//2+350, name_y+55)], fill=primary, width=3)
    _center_text(draw, name_y+75, "has successfully participated in", font_small, (180, 180, 200))

    # Bottom bar
    draw.rectangle([40, H-120, W-40, H-40], fill=primary)

    # Signature lines
    line_y = H - 200
    for x_pos in [220, W - 500]:
        draw.line([(x_pos, line_y), (x_pos+280, line_y)], fill=(80, 80, 100), width=2)
        _center_text(draw, line_y+12, "Authorized Signatory", font_small, (120, 120, 140))


def _draw_gold(draw, img, primary, secondary, accent, name):
    """Gold achievement design."""
    draw.rectangle([0, 0, W, H], fill=secondary)

    # Three deliberate frame colors: primary, accent, and a darker primary.
    dark_primary = tuple(round(channel * 0.8) for channel in primary)
    for color, thickness, margin in (
        (primary, 10, 30),
        (accent, 2, 52),
        (dark_primary, 2, 60),
    ):
        _draw_border(draw, color, thickness=thickness, margin=margin)

    font_xl = _get_font(60, bold=True)
    font_large = _get_font(40, bold=True)
    font_medium = _get_font(28)
    font_small = _get_font(20)

    _center_text(draw, 100, "CERTIFICATE OF ACHIEVEMENT", font_xl, primary)
    draw.line([(W//2-300, 180), (W//2+300, 180)], fill=primary, width=3)
    _center_text(draw, 200, "This is to certify that", font_medium, (120, 80, 20))

    name_y = int(H * 0.54)
    draw.line([(W//2-380, name_y+58), (W//2+380, name_y+58)], fill=primary, width=4)
    _center_text(draw, name_y+80, "has demonstrated outstanding achievement in", font_small, (120, 80, 20))

    # Medal/star decoration placeholder
    star_y = H - 250
    draw.ellipse([W//2-50, star_y, W//2+50, star_y+100], outline=primary, width=4)
    _center_text(draw, star_y+30, "★", _get_font(48), primary)

    line_y = H - 160
    for x_pos in [200, W-480]:
        draw.line([(x_pos, line_y), (x_pos+280, line_y)], fill=(180, 140, 60), width=2)


def _draw_academic(draw, img, primary, secondary, accent, name):
    """Academic blue design."""
    draw.rectangle([0, 0, W, H], fill=secondary)
    draw.rectangle([0, 0, W, 160], fill=primary)

    _draw_double_border(draw, primary, accent)

    font_xl = _get_font(54, bold=True)
    font_large = _get_font(36)
    font_medium = _get_font(26)
    font_small = _get_font(20)

    _center_text(draw, 55, "CERTIFICATE OF COMPLETION", font_xl, (255, 255, 255))

    # Seal area
    seal_x, seal_y = W//2 - 50, 180
    draw.ellipse([seal_x, seal_y, seal_x+100, seal_y+100], outline=primary, width=4)
    _center_text(draw, seal_y+30, "✓", _get_font(44, bold=True), primary)

    _center_text(draw, 310, "This certifies that", font_medium, (60, 80, 120))

    name_y = int(H * 0.54)
    draw.line([(W//2-350, name_y+55), (W//2+350, name_y+55)], fill=primary, width=3)
    _center_text(draw, name_y+75, "has successfully completed the requirements of", font_small, (60, 80, 120))

    # Bottom section
    draw.rectangle([0, H-130, W, H], fill=primary)

    line_y = H - 210
    for x_pos in [200, W-480]:
        draw.line([(x_pos, line_y), (x_pos+280, line_y)], fill=(100, 140, 200), width=2)


def _draw_warm(draw, img, primary, secondary, accent, name):
    """Warm green appreciation design."""
    draw.rectangle([0, 0, W, H], fill=secondary)

    # Soft gradient feel with rectangles
    draw.rectangle([0, 0, W, 8], fill=primary)
    draw.rectangle([0, H-8, W, H], fill=primary)
    draw.rectangle([0, 0, 8, H], fill=primary)
    draw.rectangle([W-8, 0, W, H], fill=primary)

    _draw_border(draw, accent, thickness=3, margin=30)

    font_xl = _get_font(52, bold=True)
    font_large = _get_font(34)
    font_medium = _get_font(26)
    font_small = _get_font(20)

    _center_text(draw, 100, "CERTIFICATE OF APPRECIATION", font_xl, accent)
    draw.line([(W//2-250, 175), (W//2+250, 175)], fill=primary, width=3)

    _center_text(draw, 220, "This certificate is proudly presented to", font_medium, (40, 80, 60))

    name_y = int(H * 0.54)
    draw.line([(W//2-350, name_y+55), (W//2+350, name_y+55)], fill=primary, width=3)
    _center_text(draw, name_y+75, "in recognition of valuable contribution and dedication", font_small, (40, 80, 60))

    line_y = H - 200
    for x_pos in [200, W-480]:
        draw.line([(x_pos, line_y), (x_pos+280, line_y)], fill=(100, 160, 120), width=2)


def _draw_corporate(draw, img, primary, secondary, accent, name):
    """Corporate internship design."""
    draw.rectangle([0, 0, W, H], fill=secondary)
    draw.rectangle([0, 0, 12, H], fill=primary)
    draw.rectangle([0, 0, W, 12], fill=primary)

    _draw_border(draw, primary, thickness=4, margin=30)
    _draw_border(draw, (200, 210, 220), thickness=2, margin=42)

    font_xl = _get_font(50, bold=True)
    font_large = _get_font(32)
    font_medium = _get_font(24)
    font_small = _get_font(20)

    _center_text(draw, 90, "INTERNSHIP COMPLETION CERTIFICATE", font_xl, accent)
    draw.line([(W//2-300, 165), (W//2+300, 165)], fill=primary, width=2)

    _center_text(draw, 200, "This is to certify that", font_medium, (80, 90, 100))

    name_y = int(H * 0.54)
    draw.line([(W//2-350, name_y+55), (W//2+350, name_y+55)], fill=primary, width=3)
    _center_text(draw, name_y+75, "has successfully completed the internship program", font_small, (80, 90, 100))

    line_y = H - 200
    for label, x_pos in [("Authorized Signatory", 200), ("Date", W-380)]:
        draw.line([(x_pos, line_y), (x_pos+280, line_y)], fill=(160, 170, 180), width=2)
        _center_text(draw, line_y+15, label, font_small, (120, 130, 140))


def get_template_list():
    """Return the catalog of built-in templates."""
    return [
        {
            "id": t["id"],
            "name": t["name"],
            "category": t["category"],
            "description": t["description"],
        }
        for t in TEMPLATES
    ]


def get_template_bytes(template_id: str) -> bytes | None:
    """
    Get template PNG bytes. Uses cached file if available, generates otherwise.
    """
    tmpl = next((template for template in TEMPLATES if template["id"] == template_id), None)
    if tmpl is None:
        return None

    BUILTIN_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = BUILTIN_DIR / f"{tmpl['id']}.png"

    if cache_path.exists():
        return cache_path.read_bytes()

    png_bytes = _make_template(tmpl)
    cache_path.write_bytes(png_bytes)
    return png_bytes


def get_template_preview_bytes(template_id: str, max_size: Tuple[int, int] = (480, 340)) -> bytes | None:
    """Return a small PNG preview while keeping the full-resolution source intact."""
    png_bytes = get_template_bytes(template_id)
    if png_bytes is None:
        return None

    with Image.open(io.BytesIO(png_bytes)) as source:
        preview = source.copy()
    preview.thumbnail(max_size, Image.Resampling.LANCZOS)

    output = io.BytesIO()
    preview.save(output, format="PNG", optimize=True)
    return output.getvalue()


def generate_all_templates():
    """Pre-generate all built-in templates. Call once on startup or via CLI."""
    BUILTIN_DIR.mkdir(parents=True, exist_ok=True)
    for t in TEMPLATES:
        path = BUILTIN_DIR / f"{t['id']}.png"
        if not path.exists():
            print(f"  Generating {t['id']}...")
            png = _make_template(t)
            path.write_bytes(png)
            print(f"  ✓ {t['id']} ({len(png)//1024}KB)")
