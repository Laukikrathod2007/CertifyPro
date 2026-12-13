"""Email designs an organization can choose for the certificates it sends.

Each design is only a set of colours, type and shape that `build_branded_email`
turns into a table-based HTML email, so every design renders the same way in
Gmail, Outlook and Apple Mail.
"""
from typing import Any, Dict, List, Optional

DEFAULT_TEMPLATE = "midnight"

# Order here is the order shown in the picker.
TEMPLATES: Dict[str, Dict[str, Any]] = {
    "midnight": {
        "name": "Midnight",
        "description": "Dark card on a night ground. The CertifyPro look.",
        "dark": True,
        "ground": "#0d0b0a", "card": "#171412", "well": "#120f0d",
        "ink": "#f1ece4", "muted": "#b9b1a6", "faint": "#998f84",
        "button_bg": "#f1ece4", "button_ink": "#120f0d", "button_radius": 999,
        "accent": None, "holder_ink": "#f1ece4",
        "heading_font": "serif", "heading_weight": 300, "card_radius": 18,
    },
    "ivory": {
        "name": "Ivory",
        "description": "Warm paper and dark ink. Formal, like printed stationery.",
        "dark": False,
        "ground": "#e9e3d8", "card": "#faf7f0", "well": "#f1ece1",
        "ink": "#1b1713", "muted": "#5b5349", "faint": "#8b8277",
        "button_bg": "#1b1713", "button_ink": "#f6f1e8", "button_radius": 999,
        "accent": None, "holder_ink": "#1b1713",
        "heading_font": "serif", "heading_weight": 400, "card_radius": 18,
    },
    "amber": {
        "name": "Amber",
        "description": "Dark with a lit amber edge and button. Warm and celebratory.",
        "dark": True,
        "ground": "#0d0b0a", "card": "#171412", "well": "#120f0d",
        "ink": "#f1ece4", "muted": "#b9b1a6", "faint": "#998f84",
        "button_bg": "#ffc86b", "button_ink": "#1a1206", "button_radius": 999,
        "accent": "#ffc86b", "holder_ink": "#ffc86b",
        "heading_font": "serif", "heading_weight": 300, "card_radius": 18,
    },
    "minimal": {
        "name": "Minimal",
        "description": "White and black, one clean sans-serif. Quiet and corporate.",
        "dark": False,
        "ground": "#f4f4f2", "card": "#ffffff", "well": "#f4f4f2",
        "ink": "#111111", "muted": "#4d4d4d", "faint": "#8a8a8a",
        "button_bg": "#111111", "button_ink": "#ffffff", "button_radius": 8,
        "accent": None, "holder_ink": "#111111",
        "heading_font": "sans", "heading_weight": 600, "card_radius": 10,
    },
}


def normalize(template_id: Optional[str]) -> str:
    """A known design id; anything else falls back to the default."""
    key = (template_id or "").strip().lower()
    return key if key in TEMPLATES else DEFAULT_TEMPLATE


def get_theme(template_id: Optional[str]) -> Dict[str, Any]:
    return TEMPLATES[normalize(template_id)]


def is_valid(template_id: Optional[str]) -> bool:
    return (template_id or "").strip().lower() in TEMPLATES


def public_list() -> List[Dict[str, Any]]:
    """What the dashboard needs to draw the picker."""
    return [
        {
            "id": key,
            "name": t["name"],
            "description": t["description"],
            "dark": t["dark"],
            "swatch": {
                "ground": t["ground"], "card": t["card"], "ink": t["ink"],
                "muted": t["faint"], "button": t["button_bg"], "accent": t["accent"],
            },
        }
        for key, t in TEMPLATES.items()
    ]
