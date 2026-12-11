#!/usr/bin/env python3
"""StormReady Miami — Automated 5-slide Vice City Instagram Carousel Generator.

Usage:
    python make_post.py              # Generate next unused topic & open preview.html
    python make_post.py --no-open    # Generate without opening browser
"""

from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# --- Paths ---
BASE_DIR = Path(__file__).resolve().parent
TOPICS_FILE = BASE_DIR / "topics.txt"
POSTS_DIR = BASE_DIR / "posts"
ENV_FILE = Path.home() / "dev" / "stormready-miami" / ".env"

# --- Canvas ---
WIDTH = 1080
HEIGHT = 1350

# --- Vice City Palette ---
DEEP_NIGHT = (15, 7, 36)
VIOLET_MID = (56, 15, 96)
MAGENTA_HORIZON = (165, 24, 118)
HOT_PINK = (255, 42, 133)
SUNSET_CORAL = (255, 112, 96)
SUNSET_GOLD = (255, 209, 71)
NEON_CYAN = (0, 240, 255)
SOFT_CYAN = (145, 248, 255)
WHITE = (255, 255, 255)
OFF_WHITE = (242, 236, 255)
SILHOUETTE = (13, 6, 30)

CTA_LINE = "Free family plan: stormready.streamlit.app"
CTA_ES = "Plan familiar gratis: stormready.streamlit.app"

# --- Font Discovery (macOS + Linux fallbacks) ---
FONT_CANDIDATES = {
    "display": [
        "/System/Library/Fonts/Supplemental/Impact.ttf",
        "/System/Library/Fonts/Supplemental/Arial Black.ttf",
        "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "bold": [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf",
        "/System/Library/Fonts/Supplemental/Verdana Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "italic": [
        "/System/Library/Fonts/Supplemental/Arial Bold Italic.ttf",
        "/System/Library/Fonts/Supplemental/Trebuchet MS Bold Italic.ttf",
        "/System/Library/Fonts/Supplemental/Arial Italic.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
    ],
    "regular": [
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Supplemental/Verdana.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
}


def load_font(style: str, size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES.get(style, []):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


# --- Topic Queue Management ---
def read_topics() -> List[str]:
    if not TOPICS_FILE.exists():
        raise FileNotFoundError(f"Missing {TOPICS_FILE}")
    return TOPICS_FILE.read_text(encoding="utf-8").splitlines()


def get_next_unused_topic(lines: List[str]) -> Tuple[int, str]:
    for idx, raw in enumerate(lines):
        stripped = raw.strip()
        if not stripped:
            continue
        if stripped.startswith("[USED]") or stripped.startswith("#"):
            continue
        return idx, stripped
    raise RuntimeError(
        "All topics in topics.txt have been used! Add more lines to topics.txt."
    )


def mark_topic_used(lines: List[str], idx: int, post_folder_name: str) -> None:
    lines[idx] = f"[USED] {lines[idx].strip()}  # {post_folder_name}"
    TOPICS_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def next_post_dir(topic: str) -> Tuple[int, Path]:
    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    existing = []
    for p in POSTS_DIR.iterdir():
        if p.is_dir():
            m = re.match(r"^post_(\d+)_", p.name)
            if m:
                existing.append(int(m.group(1)))
    num = max(existing, default=0) + 1
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")[:38]
    folder = POSTS_DIR / f"post_{num:02d}_{slug}"
    folder.mkdir(parents=True, exist_ok=True)
    return num, folder


# --- Built-in Fallback Copy (always works offline / if API fails) ---
FALLBACK_LIBRARY: Dict[str, Dict[str, Any]] = {
    "72-hour water supply": {
        "hook_en": "DON'T WAIT FOR EMPTY SHELVES",
        "hook_es": "No esperes a que se acabe el agua",
        "hook_sub": "72-Hour Water Rule for Miami Families",
        "tips": [
            {
                "en": "1 GALLON PER PERSON, PER DAY",
                "es": "1 galón por persona, por día",
                "detail": "Count at least 3 days — plus extra for kids, babies, and pets.",
            },
            {
                "en": "FREEZE BOTTLES BEFORE THE STORM",
                "es": "Congela botellas antes de la tormenta",
                "detail": "Frozen jugs keep your cooler cold and melt into clean drinking water.",
            },
            {
                "en": "FILL YOUR TUB FOR NON-DRINKING USE",
                "es": "Llena la bañera para uso doméstico",
                "detail": "Use bathtub water for flushing and washing if city pressure drops.",
            },
        ],
        "cta_en": "GET YOUR MIAMI STORM CHECKLIST",
        "cta_es": "Obtén tu lista familiar de huracanes",
    },
    "miami-dade evacuation zones": {
        "hook_en": "KNOW YOUR ZONE BEFORE THE CONE",
        "hook_es": "Conoce tu zona antes del cono",
        "hook_sub": "Miami-Dade Evacuation Zones A–E Explained",
        "tips": [
            {
                "en": "ZONES ARE ABOUT STORM SURGE, NOT WIND",
                "es": "Las zonas son por marejada, no solo viento",
                "detail": "Zone A evacuates first for coastal flooding; inland zones follow if surge rises.",
            },
            {
                "en": "CHECK YOUR EXACT ADDRESS TODAY",
                "es": "Verifica tu dirección exacta hoy",
                "detail": "Two blocks can separate Zone B from Zone C — screenshot your zone now.",
            },
            {
                "en": "LEAVE TENS OF MILES, NOT HUNDREDS",
                "es": "Muévete decenas de millas, no cientos",
                "detail": "Run from water, hide from wind: pick a friend's home or shelter inland.",
            },
        ],
        "cta_en": "BUILD YOUR FAMILY EVAC PLAN",
        "cta_es": "Crea tu plan familiar de evacuación",
    },
    "generator safety": {
        "hook_en": "GENERATORS CAN KILL SILENTLY",
        "hook_es": "Los generadores pueden matar en silencio",
        "hook_sub": "Carbon Monoxide Rules Every Family Needs",
        "tips": [
            {
                "en": "KEEP IT 20 FEET FROM DOORS & WINDOWS",
                "es": "Mantenlo a 20 pies de puertas y ventanas",
                "detail": "Never run a generator in a garage, carport, or screened Miami patio.",
            },
            {
                "en": "TEST BATTERY CO ALARMS TONIGHT",
                "es": "Prueba tus alarmas de monóxido hoy",
                "detail": "Carbon monoxide is invisible and odorless — install alarms near bedrooms.",
            },
            {
                "en": "LET IT COOL BEFORE REFUELING",
                "es": "Déjalo enfriar antes de poner gasolina",
                "detail": "Spilled fuel on a hot engine sparks fast. Store gas safely outside.",
            },
        ],
        "cta_en": "STAY SAFE THROUGH OUTAGES",
        "cta_es": "Mantén segura a tu familia sin luz",
    },
}


def build_fallback_copy(topic: str) -> Dict[str, Any]:
    lower = topic.lower()
    matched = None
    for key, preset in FALLBACK_LIBRARY.items():
        if key in lower:
            matched = preset
            break

    if matched:
        data = dict(matched)
    else:
        short_title = topic.upper()
        if len(short_title) > 38:
            short_title = short_title[:35].rstrip() + "..."
        data = {
            "hook_en": short_title,
            "hook_es": "Prepárate hoy con tu familia en Miami",
            "hook_sub": "3 Fast Steps Before Storm Season Hits",
            "tips": [
                {
                    "en": "PREP 72 HOURS BEFORE WATCHES",
                    "es": "Prepárate 72 horas antes del aviso",
                    "detail": "Beat the Miami grocery rush while shelves, fuel, and pharmacies are stocked.",
                },
                {
                    "en": "ASSIGN ONE ROLE TO EACH ADULT",
                    "es": "Asigna una tarea a cada adulto",
                    "detail": "Split water, documents, chargers, and shutters so nothing gets missed.",
                },
                {
                    "en": "SAVE OFFLINE COPIES ON YOUR PHONE",
                    "es": "Guarda copias sin conexión en tu teléfono",
                    "detail": "Screenshot shelters, family numbers, and meds in case cell towers go down.",
                },
            ],
            "cta_en": "READY IN 5 MINUTES FLAT",
            "cta_es": "Listos en solo 5 minutos",
        }

    caption = (
        f"🌴⚡ {topic} — Miami families, don't wait for the spaghetti models to start prepping!\n\n"
        f"Swipe through these 3 quick steps and share this with your family group chat. "
        f"En Miami nos preparamos juntos antes de que llegue la tormenta.\n\n"
        f"👉 {CTA_LINE}\n\n"
        f"#StormReadyMiami #MiamiHurricanePrep #HurricaneSeason #MiamiDade "
        f"#SouthFloridaFamilies #305 #HuracanMiami #EmergencyPrep #MiamiLife #StayStormReady"
    )
    data["caption"] = caption
    return data


# --- Groq / OpenAI-Compatible Copy Generation ---
def generate_copy_with_ai(topic: str) -> Tuple[Dict[str, Any], str]:
    """Load credentials from ~/dev/stormready-miami/.env (never printed/logged) and call Groq."""
    if ENV_FILE.exists():
        load_dotenv(dotenv_path=ENV_FILE, override=False)

    api_key = os.getenv("AI_API_KEY", "").strip()
    base_url = os.getenv("AI_BASE_URL", "").strip()
    model = os.getenv("AI_MODEL", "").strip()

    if not api_key or not model:
        return build_fallback_copy(topic), "fallback (missing AI_API_KEY or AI_MODEL)"

    try:
        from openai import OpenAI

        client_kwargs: Dict[str, Any] = {"api_key": api_key, "timeout": 25.0}
        if base_url:
            client_kwargs["base_url"] = base_url

        client = OpenAI(**client_kwargs)

        system_prompt = (
            "You are a bilingual (English + Spanish) social media strategist for "
            "'StormReady Miami', a practical, upbeat hurricane-preparedness brand for Miami families. "
            "Respond ONLY with valid JSON — no markdown fences, no commentary."
        )
        user_prompt = f"""Create copy for a 5-slide Instagram carousel on this topic: "{topic}"

Constraints (STRICT — text is rendered big on a mobile carousel):
- hook_en: punchy English headline, ALL CAPS, 4–7 words max.
- hook_es: short natural Spanish subtitle under it, 4–9 words max.
- hook_sub: short English context line, 5–9 words max.
- tips: array of EXACTLY 3 objects, each with:
  - en: bold English tip headline, ALL CAPS, 4–7 words max.
  - es: natural Spanish translation under it, 4–9 words max.
  - detail: 1 concise practical English sentence for Miami families, max 16 words.
- cta_en: bold English call-to-action headline, ALL CAPS, 3–6 words max.
- cta_es: natural Spanish line under it, 4–8 words max.
- caption: engaging Instagram caption (English + a warm Spanish line) mentioning "Free family plan: stormready.streamlit.app" plus 8–10 Miami hurricane hashtags.

Return ONLY this JSON object:
{{
  "hook_en": "...",
  "hook_es": "...",
  "hook_sub": "...",
  "tips": [
    {{"en": "...", "es": "...", "detail": "..."}},
    {{"en": "...", "es": "...", "detail": "..."}},
    {{"en": "...", "es": "...", "detail": "..."}}
  ],
  "cta_en": "...",
  "cta_es": "...",
  "caption": "..."
}}"""

        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.7,
            max_tokens=900,
        )

        raw_text = (resp.choices[0].message.content or "").strip()
        # Strip accidental markdown code fences if present
        raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
        raw_text = re.sub(r"\s*```$", "", raw_text)
        parsed = json.loads(raw_text)

        # Validate structure
        tips = parsed.get("tips", [])
        if (
            not isinstance(tips, list)
            or len(tips) != 3
            or not all(
                isinstance(t, dict) and t.get("en") and t.get("es") and t.get("detail")
                for t in tips
            )
            or not parsed.get("hook_en")
            or not parsed.get("hook_es")
            or not parsed.get("caption")
        ):
            raise ValueError("AI JSON missing required fields")

        parsed.setdefault("hook_sub", topic)
        parsed.setdefault("cta_en", "GET YOUR FREE FAMILY PLAN")
        parsed.setdefault("cta_es", "Obtén tu plan familiar gratis")
        if "stormready.streamlit.app" not in parsed["caption"]:
            parsed["caption"] = parsed["caption"].rstrip() + f"\n\n👉 {CTA_LINE}"

        return parsed, f"AI ({model})"
    except Exception as exc:
        # Never print secrets — only print the exception class name
        return build_fallback_copy(topic), f"fallback ({type(exc).__name__})"


# --- Visual / Pillow Rendering (Vice City 80s Miami Neon) ---
def lerp_color(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def create_vice_city_background(variant: int = 0) -> Image.Image:
    """Build an 80s Miami Vice City sunset gradient + retro sun + synthwave grid + palms."""
    img = Image.new("RGBA", (WIDTH, HEIGHT), DEEP_NIGHT + (255,))
    draw = ImageDraw.Draw(img)

    # 1. Multi-stop neon sunset gradient
    stops = [
        (0.00, (14, 7, 38)),
        (0.28, (48, 13, 88)),
        (0.56, (132, 18, 114)),
        (0.74, (222, 42, 126)),
        (0.84, (255, 108, 96)),
        (0.86, (34, 9, 64)),
        (1.00, (12, 5, 28)),
    ]
    for y in range(HEIGHT):
        frac = y / (HEIGHT - 1)
        color = stops[-1][1]
        for i in range(len(stops) - 1):
            p0, c0 = stops[i]
            p1, c1 = stops[i + 1]
            if p0 <= frac <= p1:
                t = (frac - p0) / max(p1 - p0, 1e-6)
                color = lerp_color(c0, c1, t)
                break
        draw.line([(0, y), (WIDTH, y)], fill=color + (255,))

    # 2. Subtle starry upper sky
    star_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(star_layer)
    for i in range(36):
        sx = (i * 197 + variant * 73) % WIDTH
        sy = (i * 89 + variant * 41) % int(HEIGHT * 0.42)
        r = 1 if i % 3 else 2
        alpha = 110 + (i * 37) % 120
        sdraw.ellipse((sx - r, sy - r, sx + r, sy + r), fill=(255, 240, 255, alpha))
    img = Image.alpha_composite(img, star_layer)

    # 3. Retro striped outrun sun near lower horizon
    horizon_y = int(HEIGHT * 0.845)
    sun_cx = WIDTH // 2
    sun_cy = horizon_y - 95
    sun_r = 215

    # Soft pink/gold glow behind sun
    glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse(
        (sun_cx - sun_r - 70, sun_cy - sun_r - 70, sun_cx + sun_r + 70, sun_cy + sun_r + 70),
        fill=(255, 58, 148, 85),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=48))
    img = Image.alpha_composite(img, glow)

    sun_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    sun_draw = ImageDraw.Draw(sun_layer)
    for dy in range(-sun_r, sun_r + 1):
        y = sun_cy + dy
        if y >= horizon_y:
            continue
        # Horizontal retro Venetian cut-outs on lower half of sun
        if dy > 20:
            band = (dy - 20) % 24
            gap = 4 + int((dy - 20) / 28)
            if band < gap:
                continue
        dx = int(math.sqrt(max(0, sun_r * sun_r - dy * dy)))
        t = (dy + sun_r) / (2 * sun_r)
        col = lerp_color((255, 232, 92), (255, 42, 138), t)
        sun_draw.line([(sun_cx - dx, y), (sun_cx + dx, y)], fill=col + (215,))
    img = Image.alpha_composite(img, sun_layer)

    # 4. Perspective neon cyan synthwave grid below horizon
    grid = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grid)
    # Bright horizon beam
    gdraw.line([(0, horizon_y), (WIDTH, horizon_y)], fill=(0, 240, 255, 220), width=4)

    # Horizontal perspective lines
    for i in range(1, 9):
        t = (i / 8) ** 1.75
        y = horizon_y + int(t * (HEIGHT - horizon_y))
        gdraw.line([(0, y), (WIDTH, y)], fill=(0, 240, 255, 115), width=2)

    # Vertical converging lines
    vp_x = WIDTH // 2
    for offset in range(-8, 9):
        bx = vp_x + offset * 170
        gdraw.line([(vp_x + offset * 32, horizon_y), (bx, HEIGHT)], fill=(255, 42, 133, 120), width=2)

    img = Image.alpha_composite(img, grid)

    # 5. Distant Miami skyline silhouette along the horizon
    skyline = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    kdraw = ImageDraw.Draw(skyline)
    buildings = [
        (30, 58, 42), (82, 92, 48), (138, 66, 36), (186, 115, 52),
        (246, 78, 38), (294, 52, 40), (748, 56, 38), (796, 108, 46),
        (850, 72, 40), (900, 124, 50), (958, 84, 44), (1010, 62, 42),
    ]
    for bx, bh, bw in buildings:
        kdraw.rectangle(
            (bx, horizon_y - bh, bx + bw, horizon_y + 2),
            fill=(20, 8, 44, 210),
        )
    img = Image.alpha_composite(img, skyline)

    # 6. Iconic Palm Tree Silhouettes on left & right edges
    palms = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(palms)
    draw_palm_tree(pdraw, base_x=-10, base_y=HEIGHT + 10, lean=135, trunk_h=470, scale=1.05)
    draw_palm_tree(pdraw, base_x=WIDTH + 15, base_y=HEIGHT + 10, lean=-145, trunk_h=490, scale=1.08)
    draw_palm_tree(pdraw, base_x=95, base_y=HEIGHT + 25, lean=65, trunk_h=270, scale=0.68)
    draw_palm_tree(pdraw, base_x=WIDTH - 90, base_y=HEIGHT + 25, lean=-70, trunk_h=260, scale=0.65)
    img = Image.alpha_composite(img, palms)

    # 7. Dark translucent readability card across upper-center content zone
    # Stops above the retro sun & skyline so the Vice City sunset pops cleanly
    vignette = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    vdraw = ImageDraw.Draw(vignette)
    vdraw.rounded_rectangle(
        (56, 155, WIDTH - 56, HEIGHT - 405),
        radius=38,
        fill=(14, 5, 34, 178),
        outline=(0, 240, 255, 130),
        width=3,
    )
    img = Image.alpha_composite(img, vignette)

    return img


def draw_palm_tree(
    draw: ImageDraw.ImageDraw,
    base_x: int,
    base_y: int,
    lean: int,
    trunk_h: int,
    scale: float = 1.0,
) -> None:
    """Draw a stylized curved palm tree silhouette (trunk + arched fronds)."""
    steps = 18
    pts_left = []
    pts_right = []
    top_x, top_y = base_x, base_y

    for i in range(steps + 1):
        t = i / steps
        cx = base_x + lean * (t ** 1.35)
        cy = base_y - trunk_h * t
        half_w = (22 * (1 - 0.68 * t)) * scale
        pts_left.append((cx - half_w, cy))
        pts_right.append((cx + half_w, cy))
        if i == steps:
            top_x, top_y = cx, cy

    trunk_poly = pts_left + list(reversed(pts_right))
    draw.polygon(trunk_poly, fill=SILHOUETTE + (245,))

    # Fronds radiating from crown
    frond_angles = [-160, -135, -108, -72, -45, -20, 12, 168]
    for idx, deg in enumerate(frond_angles):
        rad = math.radians(deg)
        length = (165 + (idx % 3) * 28) * scale
        droop = (65 + (idx % 2) * 25) * scale
        spine = []
        upper = []
        lower = []
        segs = 10
        for s in range(segs + 1):
            f = s / segs
            fx = top_x + math.cos(rad) * length * f
            fy = top_y + math.sin(rad) * length * f + droop * (f ** 2)
            spine.append((fx, fy))
            # Perpendicular thickness tapering at ends
            thick = math.sin(f * math.pi) * 22 * scale
            nx = -math.sin(rad)
            ny = math.cos(rad)
            upper.append((fx + nx * thick * 0.45, fy + ny * thick * 0.45))
            lower.append((fx - nx * thick * 0.85, fy - ny * thick * 0.85))
        draw.polygon(upper + list(reversed(lower)), fill=SILHOUETTE + (245,))


# --- Text Wrapping & Neon Drawing Helpers ---
def wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
) -> List[str]:
    words = text.split()
    if not words:
        return []
    lines: List[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def draw_neon_text_lines(
    img: Image.Image,
    lines: List[str],
    font: ImageFont.FreeTypeFont,
    center_x: int,
    start_y: int,
    fill: Tuple[int, int, int],
    glow_color: Tuple[int, int, int],
    line_spacing: int = 16,
    glow_radius: int = 10,
    stroke_width: int = 3,
) -> int:
    """Render centered bold lines with an outer neon glow + crisp dark stroke. Returns bottom y."""
    glow_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow_layer)
    tmp_draw = ImageDraw.Draw(img)

    y = start_y
    positions: List[Tuple[int, int, str]] = []
    for line in lines:
        bbox = tmp_draw.textbbox((0, 0), line, font=font)
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]
        x = int(center_x - w / 2)
        positions.append((x, y, line))
        gdraw.text((x, y), line, font=font, fill=glow_color + (210,))
        y += h + line_spacing

    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=glow_radius))
    img.alpha_composite(glow_layer)

    draw = ImageDraw.Draw(img)
    for x, ly, line in positions:
        draw.text(
            (x, ly),
            line,
            font=font,
            fill=fill + (255,),
            stroke_width=stroke_width,
            stroke_fill=(14, 5, 32, 255),
        )
    return y


def draw_chrome_header_footer(
    img: Image.Image,
    slide_num: int,
    total_slides: int,
    badge_text: str,
) -> None:
    """Brand header pill, neon accents, and mobile swipe/progress dots."""
    draw = ImageDraw.Draw(img)

    # Top brand header
    brand_font = load_font("bold", 34)
    brand_text = "STORMREADY MIAMI"
    bb = draw.textbbox((0, 0), brand_text, font=brand_font)
    bw = bb[2] - bb[0]
    bx = (WIDTH - bw) // 2

    # Neon pill behind brand
    pill_pad_x = 34
    pill_top = 56
    pill_bot = 114
    draw.rounded_rectangle(
        (bx - pill_pad_x, pill_top, bx + bw + pill_pad_x, pill_bot),
        radius=28,
        fill=(18, 6, 44, 225),
        outline=HOT_PINK + (245,),
        width=3,
    )
    draw.text((bx, pill_top + 10), brand_text, font=brand_font, fill=NEON_CYAN + (255,))

    # Slide badge inside card top
    badge_font = load_font("bold", 30)
    tbb = draw.textbbox((0, 0), badge_text, font=badge_font)
    tw = tbb[2] - tbb[0]
    tx = (WIDTH - tw) // 2
    draw.rounded_rectangle(
        (tx - 26, 195, tx + tw + 26, 248),
        radius=22,
        fill=HOT_PINK + (235,),
    )
    draw.text((tx, 204), badge_text, font=badge_font, fill=WHITE + (255,))

    # Footer progress dots + swipe cue
    dot_y = HEIGHT - 115
    spacing = 36
    start_x = WIDTH // 2 - ((total_slides - 1) * spacing) // 2
    for i in range(total_slides):
        cx = start_x + i * spacing
        if i + 1 == slide_num:
            draw.ellipse((cx - 11, dot_y - 11, cx + 11, dot_y + 11), fill=NEON_CYAN + (255,))
        else:
            draw.ellipse(
                (cx - 7, dot_y - 7, cx + 7, dot_y + 7),
                fill=(255, 255, 255, 95),
            )

    footer_font = load_font("bold", 28)
    footer_text = (
        "SWIPE FOR TIPS  ->" if slide_num < total_slides else "SAVE & SHARE WITH MIAMI FAMILY"
    )
    fb = draw.textbbox((0, 0), footer_text, font=footer_font)
    fw = fb[2] - fb[0]
    draw.text(
        ((WIDTH - fw) // 2, HEIGHT - 76),
        footer_text,
        font=footer_font,
        fill=SUNSET_GOLD + (255,),
        stroke_width=2,
        stroke_fill=(14, 5, 32, 255),
    )


def fit_headline_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: int,
    max_lines: int,
    start_size: int,
    min_size: int = 58,
) -> Tuple[ImageFont.FreeTypeFont, List[str]]:
    for sz in range(start_size, min_size - 1, -4):
        font = load_font("display", sz)
        lines = wrap_text(draw, text, font, max_width)
        if len(lines) <= max_lines:
            return font, lines
    font = load_font("display", min_size)
    return font, wrap_text(draw, text, font, max_width)


def render_hook_slide(copy: Dict[str, Any], out_path: Path) -> None:
    img = create_vice_city_background(variant=0)
    draw_chrome_header_footer(img, 1, 5, "HURRICANE PREP  •  MIAMI")
    draw = ImageDraw.Draw(img)

    max_w = WIDTH - 190
    head_font, head_lines = fit_headline_font(
        draw, copy["hook_en"].upper(), max_w, max_lines=3, start_size=108, min_size=72
    )
    y = 285
    y = draw_neon_text_lines(
        img,
        head_lines,
        head_font,
        WIDTH // 2,
        y,
        fill=WHITE,
        glow_color=HOT_PINK,
        line_spacing=20,
        glow_radius=14,
        stroke_width=4,
    )

    # Neon divider bar
    bar_y = y + 24
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        (WIDTH // 2 - 140, bar_y, WIDTH // 2 + 140, bar_y + 8),
        radius=4,
        fill=NEON_CYAN + (255,),
    )

    # Spanish subtitle right underneath
    es_font = load_font("italic", 48)
    es_lines = wrap_text(draw, copy["hook_es"], es_font, max_w)
    y = draw_neon_text_lines(
        img,
        es_lines,
        es_font,
        WIDTH // 2,
        bar_y + 34,
        fill=NEON_CYAN,
        glow_color=(0, 180, 255),
        line_spacing=12,
        glow_radius=8,
        stroke_width=3,
    )

    # Short English context pill
    sub_text = copy.get("hook_sub", "")
    if sub_text:
        sub_font = load_font("bold", 38)
        sub_lines = wrap_text(draw, sub_text, sub_font, max_w - 40)
        draw_neon_text_lines(
            img,
            sub_lines,
            sub_font,
            WIDTH // 2,
            min(y + 36, HEIGHT - 495),
            fill=SUNSET_GOLD,
            glow_color=HOT_PINK,
            line_spacing=12,
            glow_radius=6,
            stroke_width=2,
        )

    img.convert("RGB").save(out_path, "PNG", optimize=True)


def render_tip_slide(tip: Dict[str, str], tip_index: int, out_path: Path) -> None:
    slide_num = tip_index + 1  # slides 2, 3, 4
    img = create_vice_city_background(variant=tip_index)
    draw_chrome_header_footer(img, slide_num, 5, f"TIP 0{tip_index} OF 03")
    draw = ImageDraw.Draw(img)

    # Subtle glowing tip number watermark top-left of card (alpha-composited)
    num_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ndraw = ImageDraw.Draw(num_layer)
    num_font = load_font("display", 120)
    ndraw.text(
        (96, 175),
        f"0{tip_index}",
        font=num_font,
        fill=(0, 240, 255, 62),
    )
    img.alpha_composite(num_layer)

    max_w = WIDTH - 190
    head_font, head_lines = fit_headline_font(
        draw, tip["en"].upper(), max_w, max_lines=3, start_size=90, min_size=62
    )
    y = 285
    y = draw_neon_text_lines(
        img,
        head_lines,
        head_font,
        WIDTH // 2,
        y,
        fill=WHITE,
        glow_color=HOT_PINK,
        line_spacing=18,
        glow_radius=12,
        stroke_width=4,
    )

    # Spanish line right below English headline
    es_font = load_font("italic", 44)
    es_lines = wrap_text(draw, tip["es"], es_font, max_w)
    y = draw_neon_text_lines(
        img,
        es_lines,
        es_font,
        WIDTH // 2,
        y + 22,
        fill=NEON_CYAN,
        glow_color=(0, 170, 255),
        line_spacing=10,
        glow_radius=7,
        stroke_width=3,
    )

    # Practical detail box — sits neatly inside the readability card above the sun
    detail_font = load_font("bold", 38)
    detail_lines = wrap_text(draw, tip["detail"], detail_font, max_w - 60)

    draw = ImageDraw.Draw(img)
    line_h = 50
    box_h = len(detail_lines) * line_h + 48
    box_top = max(y + 30, 675)
    box_bot = min(box_top + box_h, HEIGHT - 430)
    box_top = box_bot - box_h

    box_overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(box_overlay)
    bdraw.rounded_rectangle(
        (105, box_top, WIDTH - 105, box_bot),
        radius=26,
        fill=(26, 10, 56, 215),
        outline=HOT_PINK + (220,),
        width=3,
    )
    img.alpha_composite(box_overlay)

    draw_neon_text_lines(
        img,
        detail_lines,
        detail_font,
        WIDTH // 2,
        box_top + 28,
        fill=OFF_WHITE,
        glow_color=(120, 40, 200),
        line_spacing=14,
        glow_radius=4,
        stroke_width=2,
    )

    img.convert("RGB").save(out_path, "PNG", optimize=True)


def render_cta_slide(copy: Dict[str, Any], out_path: Path) -> None:
    img = create_vice_city_background(variant=4)
    draw_chrome_header_footer(img, 5, 5, "FREE MIAMI TOOL")
    draw = ImageDraw.Draw(img)

    max_w = WIDTH - 190
    head_font, head_lines = fit_headline_font(
        draw, copy.get("cta_en", "BUILD YOUR FAMILY PLAN").upper(), max_w, max_lines=3, start_size=96, min_size=66
    )
    y = 280
    y = draw_neon_text_lines(
        img,
        head_lines,
        head_font,
        WIDTH // 2,
        y,
        fill=WHITE,
        glow_color=HOT_PINK,
        line_spacing=18,
        glow_radius=14,
        stroke_width=4,
    )

    # Spanish line under headline
    es_font = load_font("italic", 46)
    es_lines = wrap_text(draw, copy.get("cta_es", "Plan familiar gratis para Miami"), es_font, max_w)
    y = draw_neon_text_lines(
        img,
        es_lines,
        es_font,
        WIDTH // 2,
        y + 20,
        fill=NEON_CYAN,
        glow_color=(0, 180, 255),
        line_spacing=10,
        glow_radius=8,
        stroke_width=3,
    )

    # Prominent glowing CTA button with exact required URL text
    btn_top = max(y + 38, 670)
    btn_bot = min(btn_top + 210, HEIGHT - 425)
    btn_top = btn_bot - 210

    btn_glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bgdraw = ImageDraw.Draw(btn_glow)
    bgdraw.rounded_rectangle(
        (92, btn_top, WIDTH - 92, btn_bot),
        radius=34,
        fill=HOT_PINK + (170,),
    )
    btn_glow = btn_glow.filter(ImageFilter.GaussianBlur(radius=22))
    img.alpha_composite(btn_glow)

    btn_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(btn_layer)
    bdraw.rounded_rectangle(
        (96, btn_top, WIDTH - 96, btn_bot),
        radius=32,
        fill=(22, 8, 52, 240),
        outline=NEON_CYAN + (255,),
        width=5,
    )
    img.alpha_composite(btn_layer)

    label_font = load_font("bold", 40)
    url_font = load_font("display", 52)
    es_url_font = load_font("italic", 34)

    draw_neon_text_lines(
        img,
        ["Free family plan:"],
        label_font,
        WIDTH // 2,
        btn_top + 24,
        fill=SUNSET_GOLD,
        glow_color=HOT_PINK,
        line_spacing=8,
        glow_radius=5,
        stroke_width=2,
    )
    draw_neon_text_lines(
        img,
        ["stormready.streamlit.app"],
        url_font,
        WIDTH // 2,
        btn_top + 82,
        fill=WHITE,
        glow_color=NEON_CYAN,
        line_spacing=8,
        glow_radius=10,
        stroke_width=3,
    )
    draw_neon_text_lines(
        img,
        ["Plan familiar gratis • 100% Free"],
        es_url_font,
        WIDTH // 2,
        btn_top + 154,
        fill=SOFT_CYAN,
        glow_color=(0, 150, 220),
        line_spacing=6,
        glow_radius=4,
        stroke_width=2,
    )

    img.convert("RGB").save(out_path, "PNG", optimize=True)


# --- Optional Stretch: 15-second MP4 Reel via ffmpeg ---
def maybe_build_reel(post_dir: Path, slide_paths: List[Path]) -> Optional[Path]:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return None
    reel_path = post_dir / "reel_15s.mp4"
    concat_file = post_dir / "_slides.txt"
    lines = []
    for sp in slide_paths:
        lines.append(f"file '{sp.name}'")
        lines.append("duration 3")
    lines.append(f"file '{slide_paths[-1].name}'")
    concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_file),
                "-vf",
                "fps=30,format=yuv420p",
                "-t",
                "15",
                str(reel_path),
            ],
            cwd=str(post_dir),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        return reel_path
    except Exception:
        return None
    finally:
        if concat_file.exists():
            concat_file.unlink()


# --- Preview HTML ---
def write_preview_html(
    post_dir: Path,
    post_num: int,
    topic: str,
    copy_source: str,
    slide_files: List[str],
    caption: str,
    reel_path: Optional[Path],
) -> Path:
    slides_html = "\n".join(
        f"""
        <div class="slide-card">
          <div class="slide-label">Slide {i} / {len(slide_files)}</div>
          <img src="{html.escape(fname)}" alt="Slide {i}" />
        </div>"""
        for i, fname in enumerate(slide_files, start=1)
    )

    reel_html = ""
    if reel_path and reel_path.exists():
        reel_html = f"""
        <section class="reel-box">
          <h2>15-Second Reel Preview</h2>
          <video controls loop playsinline src="{html.escape(reel_path.name)}"></video>
        </section>"""

    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Post #{post_num:02d} — {html.escape(topic)} | StormReady Miami</title>
  <style>
    :root {{
      --bg: #0e0622;
      --card: #1a0b38;
      --pink: #ff2a85;
      --cyan: #00f0ff;
      --gold: #ffd147;
      --text: #f5f0ff;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 28px 24px 60px;
      background: radial-gradient(circle at top, #2c0e5c 0%, var(--bg) 65%);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }}
    header {{
      max-width: 1480px;
      margin: 0 auto 24px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      border-bottom: 1px solid rgba(0, 240, 255, 0.28);
      padding-bottom: 16px;
    }}
    h1 {{
      margin: 0;
      font-size: 1.55rem;
      letter-spacing: 0.03em;
      color: var(--cyan);
      text-shadow: 0 0 14px rgba(0, 240, 255, 0.45);
    }}
    .meta {{
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      font-size: 0.85rem;
    }}
    .pill {{
      background: rgba(255, 42, 133, 0.22);
      border: 1px solid var(--pink);
      color: #fff;
      padding: 5px 12px;
      border-radius: 999px;
    }}
    .slides-row {{
      max-width: 1480px;
      margin: 0 auto 28px;
      display: grid;
      grid-template-columns: repeat(5, minmax(220px, 1fr));
      gap: 16px;
      overflow-x: auto;
    }}
    .slide-card {{
      background: var(--card);
      border: 1px solid rgba(0, 240, 255, 0.35);
      border-radius: 16px;
      padding: 10px;
      box-shadow: 0 12px 30px rgba(0, 0, 0, 0.45);
    }}
    .slide-label {{
      font-size: 0.8rem;
      font-weight: 700;
      color: var(--gold);
      margin-bottom: 8px;
      text-transform: uppercase;
      letter-spacing: 0.06em;
    }}
    .slide-card img {{
      width: 100%;
      height: auto;
      display: block;
      border-radius: 10px;
    }}
    .caption-box, .reel-box {{
      max-width: 1480px;
      margin: 0 auto 24px;
      background: var(--card);
      border: 1px solid rgba(255, 42, 133, 0.45);
      border-radius: 16px;
      padding: 20px 24px;
    }}
    .caption-header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 12px;
    }}
    h2 {{
      margin: 0;
      font-size: 1.05rem;
      color: var(--cyan);
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }}
    button {{
      background: linear-gradient(90deg, var(--pink), #ff7060);
      color: #fff;
      border: none;
      border-radius: 999px;
      padding: 8px 18px;
      font-weight: 700;
      cursor: pointer;
    }}
    button:hover {{ filter: brightness(1.1); }}
    pre {{
      white-space: pre-wrap;
      font-family: inherit;
      font-size: 1rem;
      line-height: 1.55;
      margin: 0;
      color: #fff;
    }}
    video {{
      max-height: 520px;
      border-radius: 12px;
      margin-top: 12px;
    }}
    @media (max-width: 1180px) {{
      .slides-row {{ grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); }}
    }}
  </style>
</head>
<body>
  <header>
    <h1>🌴 STORMREADY MIAMI — Post #{post_num:02d}: {html.escape(topic)}</h1>
    <div class="meta">
      <span class="pill">1080×1350 Carousel (5 Slides)</span>
      <span class="pill">Copy: {html.escape(copy_source)}</span>
    </div>
  </header>

  <section class="slides-row">
    {slides_html}
  </section>

  <section class="caption-box">
    <div class="caption-header">
      <h2>Instagram Caption &amp; Hashtags</h2>
      <button onclick="copyCaption()">Copy Caption</button>
    </div>
    <pre id="caption">{html.escape(caption)}</pre>
  </section>

  {reel_html}

  <script>
    function copyCaption() {{
      const text = document.getElementById('caption').innerText;
      navigator.clipboard.writeText(text).then(() => {{
        const btn = document.querySelector('button');
        btn.innerText = 'Copied!';
        setTimeout(() => btn.innerText = 'Copy Caption', 1600);
      }});
    }}
  </script>
</body>
</html>
"""
    preview_path = post_dir / "preview.html"
    preview_path.write_text(page, encoding="utf-8")
    return preview_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a 5-slide StormReady Miami carousel.")
    parser.add_argument("--no-open", action="store_true", help="Do not open preview.html in browser")
    args = parser.parse_args()

    lines = read_topics()
    topic_idx, topic = get_next_unused_topic(lines)
    post_num, post_dir = next_post_dir(topic)

    print(f"[StormReady Miami] Generating Post #{post_num:02d}: {topic}")
    copy, copy_source = generate_copy_with_ai(topic)
    print(f"  Copy source: {copy_source}")

    # Render all 5 slides (1080x1350 PNG)
    slide_names = [
        "slide_1_hook.png",
        "slide_2_tip1.png",
        "slide_3_tip2.png",
        "slide_4_tip3.png",
        "slide_5_cta.png",
    ]
    slide_paths = [post_dir / name for name in slide_names]

    render_hook_slide(copy, slide_paths[0])
    for i, tip in enumerate(copy["tips"], start=1):
        render_tip_slide(tip, i, slide_paths[i])
    render_cta_slide(copy, slide_paths[4])

    # Save caption.txt and structured copy.json
    caption_path = post_dir / "caption.txt"
    caption_path.write_text(copy["caption"].strip() + "\n", encoding="utf-8")

    # Optional ffmpeg 15s reel (skips silently if ffmpeg is not installed)
    reel_path = maybe_build_reel(post_dir, slide_paths)
    if reel_path:
        print(f"  Reel: {reel_path}")

    # Generate preview.html
    preview_path = write_preview_html(
        post_dir=post_dir,
        post_num=post_num,
        topic=topic,
        copy_source=copy_source,
        slide_files=slide_names,
        caption=copy["caption"].strip(),
        reel_path=reel_path,
    )

    # Mark topic as used ONLY after slides, caption, and preview succeeded
    mark_topic_used(lines, topic_idx, post_dir.name)

    print(f"  Saved 5 slides + caption.txt + preview.html -> {post_dir}")
    print(f"  Marked topic as [USED] in {TOPICS_FILE.name}")

    if not args.no_open:
        if sys.platform == "darwin":
            subprocess.run(["open", str(preview_path)], check=False)
        else:
            webbrowser.open(preview_path.as_uri())

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
