#!/usr/bin/env python3
"""Custom Aurora Glass SVG profile generator for yuumuu (watermark-free)."""

from __future__ import annotations

import html
import io
import json
import math
import os
import subprocess
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "profile.config.json"
OUT_DIR = ROOT / "generated"

SVG_WIDTH = 920
FONT_SANS = "'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif"
FONT_MONO = "'JetBrains Mono', 'Cascadia Code', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

THEMES: dict[str, dict[str, Any]] = {
    "dark": {
        "bg": "#070B14",
        "bg2": "#0D1526",
        "card": "rgba(15, 23, 42, 0.72)",
        "card_solid": "#0E1629",
        "card_inner": "#0A1020",
        "border": "rgba(148, 163, 184, 0.18)",
        "border_glow": "rgba(56, 189, 248, 0.35)",
        "text": "#F8FAFC",
        "text_muted": "#94A3B8",
        "text_dim": "#64748B",
        "cyan": "#38BDF8",
        "teal": "#2DD4BF",
        "indigo": "#818CF8",
        "violet": "#C084FC",
        "pink": "#F472B6",
        "pill_bg": "rgba(56, 189, 248, 0.12)",
        "pill_border": "rgba(56, 189, 248, 0.28)",
        "portrait_bg": "#050912",
        "heat_0": "#131C31",
        "heat_1": "#0E4B68",
        "heat_2": "#1D6FA5",
        "heat_3": "#6366F1",
        "heat_4": "#A855F7",
        "blob_opacity": "0.28",
        "grid_line": "rgba(148, 163, 184, 0.06)",
    },
    "light": {
        "bg": "#F4F7FF",
        "bg2": "#EBF1FF",
        "card": "rgba(255, 255, 255, 0.84)",
        "card_solid": "#FFFFFF",
        "card_inner": "#F1F5FF",
        "border": "rgba(99, 102, 241, 0.18)",
        "border_glow": "rgba(14, 165, 233, 0.35)",
        "text": "#0F172A",
        "text_muted": "#475569",
        "text_dim": "#64748B",
        "cyan": "#0284C7",
        "teal": "#0D9488",
        "indigo": "#4F46E5",
        "violet": "#9333EA",
        "pink": "#DB2777",
        "pill_bg": "rgba(14, 165, 233, 0.10)",
        "pill_border": "rgba(14, 165, 233, 0.26)",
        "portrait_bg": "#E9F0FF",
        "heat_0": "#E2E8F0",
        "heat_1": "#7DD3FC",
        "heat_2": "#38BDF8",
        "heat_3": "#6366F1",
        "heat_4": "#9333EA",
        "blob_opacity": "0.20",
        "grid_line": "rgba(79, 70, 229, 0.06)",
    },
}

DEFAULT_LANG_COLORS = {
    "PHP": "#777BB4",
    "Blade": "#F7523F",
    "HTML": "#E34F26",
    "CSS": "#563D7C",
    "JavaScript": "#F1E05A",
    "TypeScript": "#3178C6",
    "Svelte": "#FF3E00",
    "Kotlin": "#A97BFF",
    "Rust": "#DEA584",
    "Python": "#3572A5",
    "C++": "#F34B7D",
    "Shell": "#89E051",
}


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def get_github_token() -> str | None:
    for env_key in ("PROFILE_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        token = os.environ.get(env_key, "").strip()
        if token:
            return token
    try:
        res = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except OSError:
        pass
    return None


def http_json(url: str, headers: dict[str, str], payload: dict[str, Any] | None = None) -> Any:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_github_data(config: dict[str, Any]) -> dict[str, Any]:
    username = config["username"]
    token = get_github_token()
    headers = {
        "User-Agent": "yuumuu-profile-generator",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    featured_cfg = config.get("featured_repos", [])
    result: dict[str, Any] = {
        "public_repos": 0,
        "total_stars": 0,
        "followers": 0,
        "total_contributions": 0,
        "current_streak": 0,
        "longest_streak": 0,
        "active_days": 0,
        "top_languages": [],
        "weeks": [],
        "featured": [],
        "updated_at": datetime.now(timezone(timedelta(hours=7))).strftime("%d %b %Y · %H:%M WIB"),
    }

    if token:
        try:
            repo_fragments = []
            for idx, item in enumerate(featured_cfg):
                owner, name = item["repo"].split("/", 1)
                repo_fragments.append(
                    f'repo_{idx}: repository(owner: "{owner}", name: "{name}") '
                    "{ name nameWithOwner url description stargazerCount forkCount "
                    "primaryLanguage { name color } pushedAt }"
                )

            query = f"""
            query($login: String!) {{
              user(login: $login) {{
                followers {{ totalCount }}
                repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {{
                  totalCount
                  nodes {{
                    stargazerCount
                    primaryLanguage {{ name color }}
                    languages(first: 6, orderBy: {{ field: SIZE, direction: DESC }}) {{
                      edges {{
                        size
                        node {{ name color }}
                      }}
                    }}
                  }}
                }}
                contributionsCollection {{
                  contributionCalendar {{
                    totalContributions
                    weeks {{
                      contributionDays {{
                        date
                        contributionCount
                        contributionLevel
                      }}
                    }}
                  }}
                }}
              }}
              {" ".join(repo_fragments)}
            }}
            """
            gql = http_json(
                "https://api.github.com/graphql",
                headers,
                {"query": query, "variables": {"login": username}},
            )
            data = gql.get("data", {})
            user = data.get("user") or {}
            repos_data = user.get("repositories") or {}
            repo_nodes = repos_data.get("nodes") or []

            result["public_repos"] = repos_data.get("totalCount", 0)
            result["followers"] = (user.get("followers") or {}).get("totalCount", 0)
            result["total_stars"] = sum(r.get("stargazerCount", 0) for r in repo_nodes)

            lang_sizes: dict[str, dict[str, Any]] = {}
            for repo in repo_nodes:
                edges = ((repo.get("languages") or {}).get("edges")) or []
                for edge in edges:
                    node = edge.get("node") or {}
                    lname = node.get("name")
                    if not lname:
                        continue
                    lcolor = node.get("color") or DEFAULT_LANG_COLORS.get(lname, "#94A3B8")
                    if lname not in lang_sizes:
                        lang_sizes[lname] = {"name": lname, "color": lcolor, "size": 0}
                    lang_sizes[lname]["size"] += edge.get("size", 0)

            total_bytes = sum(v["size"] for v in lang_sizes.values()) or 1
            sorted_langs = sorted(lang_sizes.values(), key=lambda x: x["size"], reverse=True)[:6]
            result["top_languages"] = [
                {
                    "name": item["name"],
                    "color": item["color"],
                    "pct": round((item["size"] / total_bytes) * 100, 1),
                }
                for item in sorted_langs
            ]

            calendar = ((user.get("contributionsCollection") or {}).get("contributionCalendar")) or {}
            result["total_contributions"] = calendar.get("totalContributions", 0)
            weeks = calendar.get("weeks") or []
            result["weeks"] = weeks

            all_days = [d for w in weeks for d in (w.get("contributionDays") or [])]
            result["active_days"] = sum(1 for d in all_days if d.get("contributionCount", 0) > 0)
            curr_streak, max_streak = compute_streaks(all_days)
            result["current_streak"] = curr_streak
            result["longest_streak"] = max_streak

            featured_list = []
            for idx, item in enumerate(featured_cfg):
                raw = data.get(f"repo_{idx}") or {}
                plang = raw.get("primaryLanguage") or {}
                lname = plang.get("name") or item.get("fallback_language", "Code")
                lcolor = plang.get("color") or DEFAULT_LANG_COLORS.get(lname, "#38BDF8")
                featured_list.append(
                    {
                        "repo": item["repo"],
                        "name": raw.get("name") or item["repo"].split("/", 1)[1],
                        "url": raw.get("url") or f"https://github.com/{item['repo']}",
                        "description": (raw.get("description") or item.get("fallback_description") or "").strip(),
                        "language": lname,
                        "language_color": lcolor,
                        "stars": raw.get("stargazerCount", 0),
                        "forks": raw.get("forkCount", 0),
                    }
                )
            result["featured"] = featured_list
            return result
        except Exception as exc:
            print(f"[warn] GraphQL fetch failed, falling back to REST: {exc}")

    # REST fallback (unauthenticated or GraphQL failure)
    user_rest = http_json(f"https://api.github.com/users/{username}", headers)
    repos_rest = http_json(f"https://api.github.com/users/{username}/repos?per_page=100", headers)
    owned = [r for r in repos_rest if not r.get("fork")]
    result["public_repos"] = user_rest.get("public_repos", len(owned))
    result["followers"] = user_rest.get("followers", 0)
    result["total_stars"] = sum(r.get("stargazers_count", 0) for r in owned)

    lang_counts: dict[str, int] = {}
    for r in owned:
        lang = r.get("language")
        if lang:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1
    total_l = sum(lang_counts.values()) or 1
    result["top_languages"] = [
        {
            "name": k,
            "color": DEFAULT_LANG_COLORS.get(k, "#38BDF8"),
            "pct": round((v / total_l) * 100, 1),
        }
        for k, v in sorted(lang_counts.items(), key=lambda kv: kv[1], reverse=True)[:6]
    ]

    featured_list = []
    for item in featured_cfg:
        try:
            r = http_json(f"https://api.github.com/repos/{item['repo']}", headers)
        except Exception:
            r = {}
        lname = r.get("language") or item.get("fallback_language", "Code")
        featured_list.append(
            {
                "repo": item["repo"],
                "name": r.get("name") or item["repo"].split("/", 1)[1],
                "url": r.get("html_url") or f"https://github.com/{item['repo']}",
                "description": (r.get("description") or item.get("fallback_description") or "").strip(),
                "language": lname,
                "language_color": DEFAULT_LANG_COLORS.get(lname, "#38BDF8"),
                "stars": r.get("stargazers_count", 0),
                "forks": r.get("forks_count", 0),
            }
        )
    result["featured"] = featured_list
    return result


def compute_streaks(days: list[dict[str, Any]]) -> tuple[int, int]:
    if not days:
        return 0, 0
    longest = 0
    running = 0
    for d in days:
        if d.get("contributionCount", 0) > 0:
            running += 1
            if running > longest:
                longest = running
        else:
            running = 0

    # Current streak: allow today to have 0 commits if yesterday had > 0
    idx = len(days) - 1
    today_iso = date.today().isoformat()
    if idx >= 0 and days[idx].get("date") == today_iso and days[idx].get("contributionCount", 0) == 0:
        idx -= 1

    current = 0
    while idx >= 0 and days[idx].get("contributionCount", 0) > 0:
        current += 1
        idx -= 1
    return current, longest


def load_portrait_image(config: dict[str, Any]) -> Image.Image:
    for rel_path in config.get("portrait_candidates", []):
        candidate = ROOT / rel_path
        if candidate.is_file():
            img = Image.open(candidate)
            return ImageOps.exif_transpose(img).convert("RGBA")

    avatar_url = config.get("avatar_fallback_url", "")
    req = urllib.request.Request(avatar_url, headers={"User-Agent": "yuumuu-profile-generator"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        img = Image.open(io.BytesIO(resp.read()))
        return ImageOps.exif_transpose(img).convert("RGBA")


def clamp(v: float, lo: float = 0.0, hi: float = 255.0) -> int:
    return int(max(lo, min(hi, round(v))))


def quantize_hex(r: float, g: float, b: float, step: int = 16) -> str:
    qr = clamp(round(r / step) * step)
    qg = clamp(round(g / step) * step)
    qb = clamp(round(b / step) * step)
    return f"#{qr:02x}{qg:02x}{qb:02x}"


def render_ascii_portrait_svg(
    img: Image.Image,
    mode: str,
    box_x: float,
    box_y: float,
    cols: int = 68,
    rows: int = 38,
) -> str:
    """Convert portrait image into high-detail Colored Aurora ASCII <text> rows."""
    rgba = img.convert("RGBA")
    w, h = rgba.size
    alpha_band = rgba.getchannel("A")
    alpha_min, _ = alpha_band.getextrema()
    has_cutout = alpha_min < 240

    # Tight head-and-shoulders framing for vertical portraits so facial details stay crisp
    bbox = alpha_band.getbbox() if has_cutout else None
    base_side = min(w, h)
    if bbox:
        bx0, by0, bx1, by1 = bbox
        sub_w = bx1 - bx0
        sub_h = by1 - by0
        cx = (bx0 + bx1) / 2.0
        # For full/half-body vertical cutouts, zoom into upper ~70% (head + shoulders + upper batik)
        crop_side = int(min(base_side, sub_w * 0.86)) if sub_h > sub_w * 1.25 else base_side
        left = int(max(0, min(w - crop_side, cx - crop_side / 2.0)))
        top = int(max(0, min(h - crop_side, by0 - crop_side * 0.05)))
    else:
        crop_side = base_side
        left = (w - crop_side) // 2
        top = int((h - crop_side) * 0.12) if h > w else (h - crop_side) // 2

    cropped = rgba.crop((left, top, left + crop_side, top + crop_side))
    rgb_part = cropped.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.8, percent=135, threshold=2))
    rgb_part = ImageEnhance.Contrast(rgb_part).enhance(1.28)
    rgb_part = ImageEnhance.Color(rgb_part).enhance(1.12)
    r_g_b_a = rgb_part.convert("RGBA")
    r_g_b_a.putalpha(cropped.getchannel("A"))
    small = r_g_b_a.resize((cols, rows), Image.Resampling.LANCZOS)

    bg_is_dark = True
    if not has_cutout:
        border_lums = []
        for x in range(cols):
            for y in (0, rows - 1):
                r, g, b, _ = small.getpixel((x, y))
                border_lums.append((0.299 * r + 0.587 * g + 0.114 * b) / 255.0)
        bg_is_dark = (sum(border_lums) / max(1, len(border_lums))) < 0.45

    ramp = " .,:;i1tfLCG08@#"
    aurora_stops = [
        (56.0, 189.0, 248.0),
        (129.0, 140.0, 248.0),
        (192.0, 132.0, 252.0),
    ]

    lines_svg: list[str] = []
    line_h = 5.95
    start_x = box_x + 11
    start_y = box_y + 15

    for y in range(rows):
        row_runs: list[tuple[str, str]] = []
        for x in range(cols):
            pr, pg, pb, pa = small.getpixel((x, y))
            lum = (0.299 * pr + 0.587 * pg + 0.114 * pb) / 255.0
            t = (x / max(1, cols - 1)) * 0.65 + (y / max(1, rows - 1)) * 0.35
            if t < 0.5:
                u = t * 2.0
                ar = aurora_stops[0][0] * (1 - u) + aurora_stops[1][0] * u
                ag = aurora_stops[0][1] * (1 - u) + aurora_stops[1][1] * u
                ab = aurora_stops[0][2] * (1 - u) + aurora_stops[1][2] * u
            else:
                u = (t - 0.5) * 2.0
                ar = aurora_stops[1][0] * (1 - u) + aurora_stops[2][0] * u
                ag = aurora_stops[1][1] * (1 - u) + aurora_stops[2][1] * u
                ab = aurora_stops[1][2] * (1 - u) + aurora_stops[2][2] * u

            if has_cutout and pa < 45:
                ch = "·" if (x + y) % 2 == 0 else " "
                hex_c = "#131D35" if mode == "dark" else "#DCE5F4"
            elif has_cutout:
                if mode == "dark":
                    # Preserve facial depth: dark hair/eyes use sparser/medium glyphs & darker tone; skin highlights shine
                    idx = min(len(ramp) - 1, max(2, int((0.18 + (lum ** 0.92) * 0.82) * (len(ramp) - 1))))
                    ch = ramp[idx]
                    mr = max(pr, 30.0) * 0.78 + ar * 0.22
                    mg = max(pg, 36.0) * 0.78 + ag * 0.22
                    mb = max(pb, 58.0) * 0.78 + ab * 0.22
                    boost = 0.86 + lum * 0.34
                    hex_c = quantize_hex(mr * boost, mg * boost, mb * boost, step=14)
                else:
                    # On light mode, shadows (hair, eyes, collar) get dense deep ink; skin gets crisp mid-dark ink
                    inv = 1.0 - lum
                    idx = min(len(ramp) - 1, max(5, int((0.36 + (inv ** 0.85) * 0.64) * (len(ramp) - 1))))
                    ch = ramp[idx]
                    mr = pr * 0.72 + ar * 0.28
                    mg = pg * 0.72 + ag * 0.28
                    mb = pb * 0.72 + ab * 0.28
                    scale = 0.60 - inv * 0.28
                    hex_c = quantize_hex(mr * scale, mg * scale, mb * scale, step=14)
            else:
                intensity = lum if bg_is_dark else (1.0 - lum)
                idx = min(len(ramp) - 1, max(0, int((intensity ** 0.9) * (len(ramp) - 1))))
                ch = ramp[idx] if intensity > 0.08 else "·"
                if mode == "dark":
                    mr = pr * 0.74 + ar * 0.26
                    mg = pg * 0.74 + ag * 0.26
                    mb = pb * 0.74 + ab * 0.26
                    boost = 0.88 + intensity * 0.40
                    hex_c = quantize_hex(mr * boost, mg * boost, mb * boost, step=14)
                else:
                    if intensity <= 0.08:
                        hex_c = "#CBD5E1"
                    else:
                        mr = pr * 0.65 + ar * 0.35
                        mg = pg * 0.65 + ag * 0.35
                        mb = pb * 0.65 + ab * 0.35
                        scale = 0.76 - intensity * 0.30
                        hex_c = quantize_hex(mr * scale, mg * scale, mb * scale, step=14)

            if row_runs and row_runs[-1][0] == hex_c:
                row_runs[-1] = (hex_c, row_runs[-1][1] + ch)
            else:
                row_runs.append((hex_c, ch))

        tspans = "".join(
            f'<tspan fill="{color}">{esc(text)}</tspan>' for color, text in row_runs
        )
        cy = start_y + y * line_h
        lines_svg.append(
            f'<text x="{start_x:.1f}" y="{cy:.1f}" font-family="{FONT_MONO}" '
            f'font-size="5.6" xml:space="preserve" letter-spacing="0.15">{tspans}</text>'
        )

    return "\n  ".join(lines_svg)


def aurora_backdrop(uid: str, width: int, height: int, mode: str) -> str:
    t = THEMES[mode]
    return f"""  <defs>
    <linearGradient id="{uid}-bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg']}" />
      <stop offset="100%" stop-color="{t['bg2']}" />
    </linearGradient>
    <linearGradient id="{uid}-aurora" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['cyan']}" />
      <stop offset="50%" stop-color="{t['indigo']}" />
      <stop offset="100%" stop-color="{t['violet']}" />
    </linearGradient>
    <radialGradient id="{uid}-blob1" cx="20%" cy="20%" r="55%">
      <stop offset="0%" stop-color="{t['cyan']}" stop-opacity="{t['blob_opacity']}" />
      <stop offset="100%" stop-color="{t['cyan']}" stop-opacity="0" />
    </radialGradient>
    <radialGradient id="{uid}-blob2" cx="85%" cy="25%" r="55%">
      <stop offset="0%" stop-color="{t['violet']}" stop-opacity="{t['blob_opacity']}" />
      <stop offset="100%" stop-color="{t['violet']}" stop-opacity="0" />
    </radialGradient>
    <radialGradient id="{uid}-blob3" cx="55%" cy="90%" r="50%">
      <stop offset="0%" stop-color="{t['indigo']}" stop-opacity="{t['blob_opacity']}" />
      <stop offset="100%" stop-color="{t['indigo']}" stop-opacity="0" />
    </radialGradient>
    <clipPath id="{uid}-clip">
      <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" />
    </clipPath>
    <pattern id="{uid}-grid" width="28" height="28" patternUnits="userSpaceOnUse">
      <path d="M 28 0 L 0 0 0 28" fill="none" stroke="{t['grid_line']}" stroke-width="1" />
    </pattern>
  </defs>
  <style>
    @keyframes {uid}-pulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.45; }} }}
    @keyframes {uid}-drift {{ 0%, 100% {{ transform: translate(0px, 0px); }} 50% {{ transform: translate(12px, -8px); }} }}
    .{uid}-dot {{ animation: {uid}-pulse 2.4s ease-in-out infinite; }}
    .{uid}-orb {{ animation: {uid}-drift 9s ease-in-out infinite; }}
  </style>
  <g clip-path="url(#{uid}-clip)">
    <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" fill="url(#{uid}-bg)" />
    <rect x="1" y="1" width="{width - 2}" height="{height - 2}" fill="url(#{uid}-grid)" />
    <rect class="{uid}-orb" x="-40" y="-40" width="{width + 80}" height="{height + 80}" fill="url(#{uid}-blob1)" />
    <rect x="0" y="0" width="{width}" height="{height}" fill="url(#{uid}-blob2)" />
    <rect x="0" y="0" width="{width}" height="{height}" fill="url(#{uid}-blob3)" />
  </g>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="18" fill="none" stroke="{t['border']}" stroke-width="1.2" />
  <rect x="28" y="1" width="{width - 56}" height="2" rx="1" fill="url(#{uid}-aurora)" opacity="0.75" />"""


def pill_svg(x: float, y: float, text: str, bg: str, border: str, fg: str, dot_color: str | None = None) -> tuple[str, float]:
    pad_x = 10
    dot_w = 12 if dot_color else 0
    w = pad_x * 2 + dot_w + len(text) * 6.4
    parts = [
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="24" rx="12" fill="{bg}" stroke="{border}" stroke-width="1" />'
    ]
    if dot_color:
        parts.append(f'<circle cx="{x + 12:.1f}" cy="{y + 12:.1f}" r="3.3" fill="{dot_color}" />')
    parts.append(
        f'<text x="{x + pad_x + dot_w:.1f}" y="{y + 15.6:.1f}" fill="{fg}" font-family="{FONT_MONO}" font-size="10.5" font-weight="600">{esc(text)}</text>'
    )
    return "\n  ".join(parts), w


def build_hero_svg(config: dict[str, Any], portrait: Image.Image, mode: str) -> str:
    w, h = SVG_WIDTH, 324
    t = THEMES[mode]
    uid = f"hero-{mode}"

    # Left ASCII Portrait Frame
    p_x, p_y, p_w, p_h = 24, 24, 266, 276
    ascii_art = render_ascii_portrait_svg(portrait, mode, p_x, p_y + 16, cols=68, rows=38)

    # Right side content
    rx = 314
    status_text = config.get("status", "Open to collaborate").upper()
    loc_text = config.get("location", "Yogyakarta, Indonesia").upper()

    highlights = config.get("focus", {}).get("highlights", [])
    pills_svg = []
    px = rx
    py = 216
    for idx, label in enumerate(highlights):
        accent = [t["cyan"], t["indigo"], t["violet"], t["teal"]][idx % 4]
        p_markup, pw = pill_svg(px, py, label, t["pill_bg"], t["pill_border"], t["text"], dot_color=accent)
        pills_svg.append(p_markup)
        px += pw + 8

    focus_building = config.get("focus", {}).get("building", "")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(config['name'])} Aurora ASCII Profile Hero">
{aurora_backdrop(uid, w, h, mode)}

  <!-- ASCII Portrait Glass Frame -->
  <rect x="{p_x}" y="{p_y}" width="{p_w}" height="{p_h}" rx="14" fill="{t['portrait_bg']}" stroke="{t['border_glow']}" stroke-width="1.2" />
  <circle cx="{p_x + 15}" cy="{p_y + 13}" r="3.2" fill="{t['pink']}" opacity="0.8" />
  <circle cx="{p_x + 26}" cy="{p_y + 13}" r="3.2" fill="{t['cyan']}" opacity="0.8" />
  <circle cx="{p_x + 37}" cy="{p_y + 13}" r="3.2" fill="{t['teal']}" opacity="0.8" />
  <text x="{p_x + p_w - 12}" y="{p_y + 16.5}" text-anchor="end" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="0.8">ASCII · LIVE</text>
  <line x1="{p_x + 10}" y1="{p_y + 24}" x2="{p_x + p_w - 10}" y2="{p_y + 24}" stroke="{t['border']}" stroke-width="1" />
  {ascii_art}
  <text x="{p_x + p_w / 2:.1f}" y="{p_y + p_h - 10}" text-anchor="middle" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="1.2">@{esc(config['username'].upper())} · IDENTITY</text>

  <!-- Right Identity Block -->
  <rect x="{rx}" y="30" width="196" height="24" rx="12" fill="{t['pill_bg']}" stroke="{t['pill_border']}" stroke-width="1" />
  <circle class="{uid}-dot" cx="{rx + 14}" cy="42" r="4" fill="{t['teal']}" />
  <text x="{rx + 25}" y="45.8" fill="{t['teal']}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" letter-spacing="0.6">{esc(status_text)}</text>

  <text x="{w - 28}" y="45.8" text-anchor="end" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="10.5" letter-spacing="0.9">{esc(loc_text)}</text>

  <text x="{rx}" y="102" fill="{t['text']}" font-family="{FONT_SANS}" font-size="34" font-weight="800" letter-spacing="-0.6">{esc(config['name'])}</text>
  <text x="{rx}" y="132" fill="url(#{uid}-aurora)" font-family="{FONT_SANS}" font-size="19" font-weight="700">{esc(config['role'])}</text>

  <text x="{rx}" y="168" fill="{t['text_muted']}" font-family="{FONT_SANS}" font-size="14">{esc(config['tagline'])}</text>
  <text x="{rx}" y="192" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="11.5">&gt; currently building: {esc(focus_building)}</text>

  {" ".join(pills_svg)}

  <!-- Bottom right subtle signature -->
  <rect x="{rx}" y="258" width="{w - rx - 28}" height="42" rx="10" fill="{t['card']}" stroke="{t['border']}" stroke-width="1" />
  <text x="{rx + 14}" y="283" fill="{t['text_muted']}" font-family="{FONT_MONO}" font-size="11.5">
    <tspan fill="{t['cyan']}" font-weight="700">~/{esc(config['username'])}</tspan>
    <tspan fill="{t['text_dim']}"> $ </tspan>
    <tspan fill="{t['text']}">learning rust · shipping laravel, svelte &amp; kotlin</tspan>
  </text>
</svg>"""


def build_stats_svg(config: dict[str, Any], stats: dict[str, Any], mode: str) -> str:
    w, h = SVG_WIDTH, 254
    t = THEMES[mode]
    uid = f"stats-{mode}"

    # Left card: Signal metrics + Streak
    lc_x, lc_y, lc_w, lc_h = 24, 22, 468, 210
    rc_x, rc_y, rc_w, rc_h = 508, 22, 388, 210

    metrics = [
        ("REPOSITORIES", str(stats["public_repos"]), t["cyan"]),
        ("TOTAL STARS", str(stats["total_stars"]), t["indigo"]),
        ("CONTRIBUTIONS", f"{stats['total_contributions']:,}", t["violet"]),
        ("FOLLOWERS", str(stats["followers"]), t["teal"]),
    ]

    tiles_svg = []
    tile_w = 101
    for i, (label, val, accent) in enumerate(metrics):
        tx = lc_x + 16 + i * (tile_w + 10)
        ty = lc_y + 46
        tiles_svg.append(
            f'<rect x="{tx}" y="{ty}" width="{tile_w}" height="74" rx="11" fill="{t["card_inner"]}" stroke="{t["border"]}" stroke-width="1" />'
            f'<rect x="{tx + 12}" y="{ty}" width="{tile_w - 24}" height="2" rx="1" fill="{accent}" opacity="0.85" />'
            f'<text x="{tx + 12}" y="{ty + 25}" fill="{t["text_dim"]}" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="0.5">{esc(label)}</text>'
            f'<text x="{tx + 12}" y="{ty + 55}" fill="{t["text"]}" font-family="{FONT_SANS}" font-size="24" font-weight="800">{esc(val)}</text>'
        )

    # Streak & Learning bar inside bottom of left card
    streak_y = lc_y + 134
    curr_s = f"{stats['current_streak']}d"
    long_s = f"{stats['longest_streak']}d"
    act_d = f"{stats['active_days']}d"

    # Right card: Top Languages
    langs = stats.get("top_languages", [])[:6]
    bar_x, bar_y, bar_w, bar_h = rc_x + 18, rc_y + 52, rc_w - 36, 10
    total_pct = sum(l["pct"] for l in langs) or 100.0
    bar_segs = []
    cur_x = float(bar_x)
    for l in langs:
        seg_w = max(4.0, (l["pct"] / total_pct) * bar_w)
        bar_segs.append(f'<rect x="{cur_x:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="{bar_h}" fill="{esc(l["color"])}" />')
        cur_x += seg_w

    lang_rows = []
    for i, l in enumerate(langs):
        col = i % 2
        row = i // 2
        lx = rc_x + 18 + col * 178
        ly = rc_y + 84 + row * 34
        lang_rows.append(
            f'<rect x="{lx}" y="{ly}" width="166" height="26" rx="8" fill="{t["card_inner"]}" stroke="{t["border"]}" stroke-width="1" />'
            f'<circle cx="{lx + 13}" cy="{ly + 13}" r="4.5" fill="{esc(l["color"])}" />'
            f'<text x="{lx + 24}" y="{ly + 17}" fill="{t["text"]}" font-family="{FONT_SANS}" font-size="12" font-weight="600">{esc(l["name"])}</text>'
            f'<text x="{lx + 156}" y="{ly + 17}" text-anchor="end" fill="{t["text_muted"]}" font-family="{FONT_MONO}" font-size="11">{l["pct"]:.1f}%</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Live GitHub Signal and Top Languages">
{aurora_backdrop(uid, w, h, mode)}
  <defs>
    <clipPath id="{uid}-barclip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" />
    </clipPath>
  </defs>

  <!-- Left Signal Card -->
  <rect x="{lc_x}" y="{lc_y}" width="{lc_w}" height="{lc_h}" rx="14" fill="{t['card']}" stroke="{t['border']}" stroke-width="1" />
  <text x="{lc_x + 16}" y="{lc_y + 27}" fill="{t['cyan']}" font-family="{FONT_MONO}" font-size="11" font-weight="700" letter-spacing="1.1">LIVE GITHUB SIGNAL</text>
  <text x="{lc_x + lc_w - 16}" y="{lc_y + 27}" text-anchor="end" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="10">{esc(stats['updated_at'])}</text>
  {" ".join(tiles_svg)}

  <rect x="{lc_x + 16}" y="{streak_y}" width="{lc_w - 32}" height="58" rx="11" fill="{t['card_inner']}" stroke="{t['border']}" stroke-width="1" />
  <text x="{lc_x + 30}" y="{streak_y + 23}" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="0.6">CURRENT STREAK</text>
  <text x="{lc_x + 30}" y="{streak_y + 44}" fill="{t['teal']}" font-family="{FONT_SANS}" font-size="16" font-weight="800">{esc(curr_s)}</text>

  <line x1="{lc_x + 150}" y1="{streak_y + 12}" x2="{lc_x + 150}" y2="{streak_y + 46}" stroke="{t['border']}" stroke-width="1" />
  <text x="{lc_x + 166}" y="{streak_y + 23}" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="0.6">LONGEST STREAK</text>
  <text x="{lc_x + 166}" y="{streak_y + 44}" fill="{t['indigo']}" font-family="{FONT_SANS}" font-size="16" font-weight="800">{esc(long_s)}</text>

  <line x1="{lc_x + 292}" y1="{streak_y + 12}" x2="{lc_x + 292}" y2="{streak_y + 46}" stroke="{t['border']}" stroke-width="1" />
  <text x="{lc_x + 308}" y="{streak_y + 23}" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="0.6">ACTIVE DAYS (1Y)</text>
  <text x="{lc_x + 308}" y="{streak_y + 44}" fill="{t['violet']}" font-family="{FONT_SANS}" font-size="16" font-weight="800">{esc(act_d)}</text>

  <!-- Right Top Languages Card -->
  <rect x="{rc_x}" y="{rc_y}" width="{rc_w}" height="{rc_h}" rx="14" fill="{t['card']}" stroke="{t['border']}" stroke-width="1" />
  <text x="{rc_x + 18}" y="{rc_y + 27}" fill="{t['indigo']}" font-family="{FONT_MONO}" font-size="11" font-weight="700" letter-spacing="1.1">LANGUAGE FOOTPRINT</text>
  <text x="{rc_x + rc_w - 18}" y="{rc_y + 27}" text-anchor="end" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="10">OWNED REPOS</text>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" fill="{t['card_inner']}" />
  <g clip-path="url(#{uid}-barclip)">
    {" ".join(bar_segs)}
  </g>
  {" ".join(lang_rows)}
</svg>"""


def build_stack_svg(config: dict[str, Any], mode: str) -> str:
    w, h = SVG_WIDTH, 268
    t = THEMES[mode]
    uid = f"stack-{mode}"
    groups = config.get("tech_stack", [])

    # 2x2 grid of category cards
    cards_svg = []
    positions = [
        (24, 52, 428, 92),
        (468, 52, 428, 92),
        (24, 156, 560, 90),
        (600, 156, 296, 90),
    ]
    accent_map = {
        "cyan": t["cyan"],
        "indigo": t["indigo"],
        "violet": t["violet"],
        "teal": t["teal"],
    }

    for idx, group in enumerate(groups[:4]):
        cx, cy, cw, ch = positions[idx]
        accent = accent_map.get(group.get("accent", "cyan"), t["cyan"])
        cards_svg.append(
            f'<rect x="{cx}" y="{cy}" width="{cw}" height="{ch}" rx="13" fill="{t["card"]}" stroke="{t["border"]}" stroke-width="1" />'
            f'<text x="{cx + 16}" y="{cy + 24}" fill="{accent}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" letter-spacing="1.0">{esc(group["category"].upper())}</text>'
        )

        # Render tech chips wrapping cleanly inside card
        px = cx + 16
        py = cy + 36
        for item in group.get("items", []):
            label = item["name"]
            badge = item.get("badge")
            chip_text = f"{label} · {badge}" if badge else label
            chip_w = 24 + len(chip_text) * 6.8
            if px + chip_w > cx + cw - 12:
                px = cx + 16
                py += 28
            cards_svg.append(
                f'<rect x="{px:.1f}" y="{py:.1f}" width="{chip_w:.1f}" height="23" rx="7" fill="{t["card_inner"]}" stroke="{t["border"]}" stroke-width="1" />'
                f'<circle cx="{px + 10:.1f}" cy="{py + 11.5:.1f}" r="3.6" fill="{esc(item["color"])}" />'
                f'<text x="{px + 18:.1f}" y="{py + 15.3:.1f}" fill="{t["text"]}" font-family="{FONT_SANS}" font-size="11.5" font-weight="600">{esc(chip_text)}</text>'
            )
            px += chip_w + 7

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Tech Stack Showcase">
{aurora_backdrop(uid, w, h, mode)}
  <text x="26" y="34" fill="{t['text']}" font-family="{FONT_SANS}" font-size="15" font-weight="800">Tech Stack &amp; Daily Tools</text>
  <text x="{w - 26}" y="34" text-anchor="end" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="10.5">WEB · MOBILE · SYSTEMS</text>
  {" ".join(cards_svg)}
</svg>"""


def wrap_lines(text: str, max_chars: int = 52, max_lines: int = 2) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for word in words:
        candidate = f"{cur} {word}".strip()
        if len(candidate) <= max_chars:
            cur = candidate
        else:
            if cur:
                lines.append(cur)
            cur = word
            if len(lines) == max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines and words:
        joined = " ".join(lines)
        if len(joined) < len(" ".join(words)):
            lines[-1] = lines[-1][: max(0, max_chars - 3)].rstrip() + "..."
    return lines or [""]


def build_projects_svg(stats: dict[str, Any], mode: str) -> str:
    w, h = SVG_WIDTH, 286
    t = THEMES[mode]
    uid = f"proj-{mode}"
    featured = stats.get("featured", [])[:4]

    cards = []
    card_w, card_h = 428, 104
    for idx, repo in enumerate(featured):
        col = idx % 2
        row = idx // 2
        cx = 24 + col * (card_w + 16)
        cy = 52 + row * (card_h + 14)
        accent = [t["cyan"], t["indigo"], t["violet"], t["teal"]][idx % 4]
        desc_lines = wrap_lines(repo["description"], max_chars=56, max_lines=2)

        desc_svg = ""
        for li, line in enumerate(desc_lines):
            desc_svg += (
                f'<text x="{cx + 16}" y="{cy + 49 + li * 16}" fill="{t["text_muted"]}" '
                f'font-family="{FONT_SANS}" font-size="12">{esc(line)}</text>'
            )

        cards.append(
            f'<rect x="{cx}" y="{cy}" width="{card_w}" height="{card_h}" rx="13" fill="{t["card"]}" stroke="{t["border"]}" stroke-width="1" />'
            f'<rect x="{cx}" y="{cy + 16}" width="3" height="24" rx="1.5" fill="{accent}" />'
            f'<text x="{cx + 16}" y="{cy + 27}" fill="{t["text"]}" font-family="{FONT_SANS}" font-size="15" font-weight="800">{esc(repo["name"])}</text>'
            f'<text x="{cx + card_w - 16}" y="{cy + 26}" text-anchor="end" fill="{t["text_dim"]}" font-family="{FONT_MONO}" font-size="10.5">{esc(repo["repo"])}</text>'
            f'{desc_svg}'
            f'<circle cx="{cx + 20}" cy="{cy + 86}" r="4.2" fill="{esc(repo["language_color"])}" />'
            f'<text x="{cx + 30}" y="{cy + 89.5}" fill="{t["text"]}" font-family="{FONT_MONO}" font-size="11">{esc(repo["language"])}</text>'
            f'<text x="{cx + card_w - 16}" y="{cy + 89.5}" text-anchor="end" fill="{t["text_muted"]}" font-family="{FONT_MONO}" font-size="11">★ {repo["stars"]} · {repo["forks"]} forks</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Featured GitHub Projects">
{aurora_backdrop(uid, w, h, mode)}
  <text x="26" y="34" fill="{t['text']}" font-family="{FONT_SANS}" font-size="15" font-weight="800">Selected Projects</text>
  <text x="{w - 26}" y="34" text-anchor="end" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="10.5">LIVE REPOSITORY SIGNALS</text>
  {" ".join(cards)}
</svg>"""


def build_heatmap_svg(stats: dict[str, Any], mode: str) -> str:
    w, h = SVG_WIDTH, 206
    t = THEMES[mode]
    uid = f"heat-{mode}"
    weeks = stats.get("weeks", [])[-53:]

    level_colors = {
        "NONE": t["heat_0"],
        "FIRST_QUARTILE": t["heat_1"],
        "SECOND_QUARTILE": t["heat_2"],
        "THIRD_QUARTILE": t["heat_3"],
        "FOURTH_QUARTILE": t["heat_4"],
    }

    cells = []
    start_x = 34
    start_y = 60
    cell_size = 11.8
    gap = 4.2
    step = cell_size + gap

    if weeks:
        for wi, week in enumerate(weeks):
            days = week.get("contributionDays") or []
            for di, day in enumerate(days):
                lvl = day.get("contributionLevel", "NONE")
                fill = level_colors.get(lvl, t["heat_0"])
                cx = start_x + wi * step
                cy = start_y + di * step
                cells.append(
                    f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cell_size:.1f}" height="{cell_size:.1f}" rx="3" fill="{fill}" />'
                )
    else:
        # Clean decorative placeholder grid if offline/no token
        for wi in range(52):
            for di in range(7):
                cx = start_x + wi * step
                cy = start_y + di * step
                cells.append(
                    f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cell_size:.1f}" height="{cell_size:.1f}" rx="3" fill="{t["heat_0"]}" />'
                )

    # Legend
    legend_x = w - 165
    legend_cells = []
    for li, key in enumerate(["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]):
        legend_cells.append(
            f'<rect x="{legend_x + 36 + li * 16}" y="180" width="11" height="11" rx="2.5" fill="{level_colors[key]}" />'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Contribution Activity Heatmap">
{aurora_backdrop(uid, w, h, mode)}
  <rect x="20" y="18" width="{w - 40}" height="{h - 36}" rx="14" fill="{t['card']}" stroke="{t['border']}" stroke-width="1" />
  <text x="34" y="42" fill="{t['text']}" font-family="{FONT_SANS}" font-size="14.5" font-weight="800">Contribution Aurora Field</text>
  <text x="{w - 34}" y="42" text-anchor="end" fill="{t['cyan']}" font-family="{FONT_MONO}" font-size="11" font-weight="600">{stats['total_contributions']:,} contributions · {stats['active_days']} active days</text>
  {" ".join(cells)}
  <text x="34" y="189" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="10">LAST 52 WEEKS · DAILY COMMIT CADENCE</text>
  <text x="{legend_x}" y="189" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="10">Less</text>
  {" ".join(legend_cells)}
  <text x="{legend_x + 120}" y="189" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="10">More</text>
</svg>"""


def build_connect_svg(config: dict[str, Any], mode: str) -> str:
    w, h = SVG_WIDTH, 126
    t = THEMES[mode]
    uid = f"conn-{mode}"
    socials = config.get("socials", [])

    chips = []
    cx = 30
    cy = 68
    for item in socials:
        text = f"{item['label']}: {item['handle']}"
        cw = 30 + len(text) * 6.9
        chips.append(
            f'<rect x="{cx:.1f}" y="{cy}" width="{cw:.1f}" height="32" rx="10" fill="{t["card_inner"]}" stroke="{t["border"]}" stroke-width="1" />'
            f'<circle cx="{cx + 14:.1f}" cy="{cy + 16}" r="4" fill="{esc(item["color"])}" />'
            f'<text x="{cx + 25:.1f}" y="{cy + 20.5}" fill="{t["text"]}" font-family="{FONT_MONO}" font-size="11.5" font-weight="600">{esc(text)}</text>'
        )
        cx += cw + 12

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Connect with Haidar Yahya Mudhofar">
{aurora_backdrop(uid, w, h, mode)}
  <text x="30" y="42" fill="{t['text']}" font-family="{FONT_SANS}" font-size="17" font-weight="800">Let's build something worth shipping.</text>
  <text x="{w - 30}" y="42" text-anchor="end" fill="{t['text_dim']}" font-family="{FONT_MONO}" font-size="10.5">OPEN FOR COLLABORATION</text>
  {" ".join(chips)}
</svg>"""


def main() -> None:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print("Fetching GitHub data...")
    stats = fetch_github_data(config)
    print(
        f"Stats: repos={stats['public_repos']} stars={stats['total_stars']} "
        f"contribs={stats['total_contributions']} streak={stats['current_streak']}d"
    )

    print("Rendering ASCII portrait...")
    portrait = load_portrait_image(config)

    for mode in ("dark", "light"):
        (OUT_DIR / f"hero-{mode}.svg").write_text(build_hero_svg(config, portrait, mode), encoding="utf-8")
        (OUT_DIR / f"stats-{mode}.svg").write_text(build_stats_svg(config, stats, mode), encoding="utf-8")
        (OUT_DIR / f"stack-{mode}.svg").write_text(build_stack_svg(config, mode), encoding="utf-8")
        (OUT_DIR / f"projects-{mode}.svg").write_text(build_projects_svg(stats, mode), encoding="utf-8")
        (OUT_DIR / f"heatmap-{mode}.svg").write_text(build_heatmap_svg(stats, mode), encoding="utf-8")
        (OUT_DIR / f"connect-{mode}.svg").write_text(build_connect_svg(config, mode), encoding="utf-8")

    print(f"Generated 12 SVG files in {OUT_DIR}")


if __name__ == "__main__":
    main()
