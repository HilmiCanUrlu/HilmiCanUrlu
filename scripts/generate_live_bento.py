#!/usr/bin/env python3
"""Generate dark/light live Bento SVGs with kinetic CSS animations:
  - Left card  (04 · TOP LANGUAGES):
      * Animated drawing Donut Gauge Wheel (cx=86, cy=148, r=46)
      * 10x10 Pixel Waffle Matrix (1 square = 1%, staggered diagonal wave)
      * Right-side legend with animated bar fill
  - Right card (05 · CURRENTLY WORKING ON):
      * 20 segmented LED blocks per project illuminating left-to-right
  - Subtle header divider sweep shimmer on both cards
Zero external dependencies (Python 3 standard library only).
"""

import argparse
import html
import json
import math
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

LANG_COLORS_DARK = {
    "Python": "#3B82F6",
    "JavaScript": "#F1E05A",
    "TypeScript": "#3178C6",
    "PHP": "#8993BE",
    "C": "#94A3B8",
    "C++": "#F472B6",
    "HTML": "#E34F26",
    "CSS": "#A855F7",
    "SCSS": "#C084FC",
    "TSQL": "#06B6D4",
    "SQL": "#06B6D4",
    "Dockerfile": "#2496ED",
    "Shell": "#34D399",
    "C#": "#22C55E",
    "Other": "#64748B",
}

LANG_COLORS_LIGHT = {
    "Python": "#2563EB",
    "JavaScript": "#CA8A04",
    "TypeScript": "#3178C6",
    "PHP": "#5C6299",
    "C": "#475569",
    "C++": "#DB2777",
    "HTML": "#EA580C",
    "CSS": "#7E22CE",
    "SCSS": "#9333EA",
    "TSQL": "#0891B2",
    "SQL": "#0891B2",
    "Dockerfile": "#0284C7",
    "Shell": "#059669",
    "C#": "#16A34A",
    "Other": "#64748B",
}

ACCENT_MAP_DARK = {
    "cyan": ("#38BDF8", "#0284C7"),
    "emerald": ("#34D399", "#059669"),
    "indigo": ("#818CF8", "#4F46E5"),
    "amber": ("#FBBF24", "#D97706"),
    "rose": ("#FB7185", "#E11D48"),
}

ACCENT_MAP_LIGHT = {
    "cyan": ("#0284C7", "#0369A1"),
    "emerald": ("#059669", "#047857"),
    "indigo": ("#4F46E5", "#4338CA"),
    "amber": ("#D97706", "#B45309"),
    "rose": ("#E11D48", "#BE123C"),
}


def api_get_json(url: str, token: str | None) -> object:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-bento-generator/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_repos(user: str, token: str | None) -> tuple[list[dict], str]:
    # Try /user/repos when a token is provided so a PAT with repo scope includes private repos.
    if token:
        try:
            data = api_get_json(
                "https://api.github.com/user/repos?per_page=100&affiliation=owner",
                token,
            )
            if isinstance(data, list) and data:
                owned = [
                    r
                    for r in data
                    if r.get("owner", {}).get("login", "").lower() == user.lower()
                    and not r.get("fork")
                    and r.get("name", "").lower() != user.lower()
                ]
                return owned, "LIVE · ALL REPOS"
        except urllib.error.HTTPError as exc:
            if exc.code not in (401, 403, 404):
                raise
            print(f"Info: /user/repos returned HTTP {exc.code}, falling back to public repos.")
        except Exception as exc:
            print(f"Info: /user/repos failed ({exc}), falling back to public repos.")

    data = api_get_json(
        f"https://api.github.com/users/{user}/repos?per_page=100&type=owner",
        token,
    )
    if not isinstance(data, list):
        return [], "PUBLIC"
    owned = [
        r
        for r in data
        if not r.get("fork") and r.get("name", "").lower() != user.lower()
    ]
    return owned, "LIVE · GITHUB"


def compute_languages(repos: list[dict], token: str | None) -> list[tuple[str, float]]:
    weights: dict[str, float] = {}
    for repo in repos:
        lang_url = repo.get("languages_url")
        if not lang_url:
            continue
        try:
            lang_map = api_get_json(lang_url, token)
        except Exception:
            print("Warning: failed fetching languages for one repository (skipped).")
            continue
        if not isinstance(lang_map, dict) or not lang_map:
            continue
        repo_total = sum(float(v) for v in lang_map.values() if isinstance(v, (int, float)) and v > 0)
        if repo_total <= 0:
            continue
        # Per-repo normalized weighting prevents a single large static/WP repo from drowning others.
        for lang, raw_bytes in lang_map.items():
            if not isinstance(raw_bytes, (int, float)) or raw_bytes <= 0:
                continue
            weights[lang] = weights.get(lang, 0.0) + (float(raw_bytes) / repo_total)

    if not weights:
        return []

    total_weight = sum(weights.values())
    ranked = sorted(
        [(lang, (w / total_weight) * 100.0) for lang, w in weights.items()],
        key=lambda item: item[1],
        reverse=True,
    )

    top = ranked[:5]
    rest = sum(pct for _, pct in ranked[5:])
    if rest >= 0.5:
        top.append(("Other", rest))

    # Re-normalize so displayed percentages sum cleanly to 100.0%.
    sum_top = sum(pct for _, pct in top)
    normalized = [(lang, round((pct / sum_top) * 100.0, 1)) for lang, pct in top]
    if normalized:
        diff = round(100.0 - sum(pct for _, pct in normalized), 1)
        normalized[0] = (normalized[0][0], round(normalized[0][1] + diff, 1))
    return normalized


def apportion_100(langs: list[tuple[str, float]]) -> list[tuple[str, int]]:
    """Hamilton largest-remainder apportionment so waffle squares sum strictly to 100."""
    positive = [(lang, max(0.0, pct)) for lang, pct in langs if pct > 0]
    if not positive:
        return []

    total = sum(pct for _, pct in positive)
    quotas = [(lang, (pct / total) * 100.0) for lang, pct in positive]
    counts = {lang: int(math.floor(q)) for lang, q in quotas}

    # Ensure every displayed positive language gets at least 1 square if feasible.
    if len(positive) <= 100:
        for lang, _ in quotas:
            if counts[lang] == 0:
                counts[lang] = 1

    diff = 100 - sum(counts.values())
    remainders = sorted(quotas, key=lambda item: item[1] - math.floor(item[1]), reverse=True)
    if diff > 0:
        idx = 0
        while diff > 0:
            lang = remainders[idx % len(remainders)][0]
            counts[lang] += 1
            diff -= 1
            idx += 1
    elif diff < 0:
        # Remove from largest counts with smallest fractional remainders first.
        rem_asc = sorted(quotas, key=lambda item: (item[1] - math.floor(item[1]), -counts[item[0]]))
        idx = 0
        while diff < 0 and idx < 200:
            lang = rem_asc[idx % len(rem_asc)][0]
            if counts[lang] > 1:
                counts[lang] -= 1
                diff += 1
            idx += 1

    return [(lang, counts[lang]) for lang, _ in positive]


def truncate(text: str, max_len: int) -> str:
    text = text.strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def build_svg(
    langs: list[tuple[str, float]],
    source_label: str,
    items: list[dict],
    theme: str,
) -> str:
    is_dark = theme == "dark"
    card_s0 = "#0D1117" if is_dark else "#FFFFFF"
    card_s1 = "#111827" if is_dark else "#F8FAFC"
    border = "#30363D" if is_dark else "#D0D7DE"
    divider = "#21262D" if is_dark else "#E2E8F0"
    track = "#161B22" if is_dark else "#E2E8F0"
    tick_col = "#8B949E" if is_dark else "#94A3B8"
    title_fg = "#F0F6FC" if is_dark else "#0F172A"
    sub_fg = "#8B949E" if is_dark else "#475569"
    muted = "#8B949E" if is_dark else "#64748B"

    h1_col = "#38BDF8" if is_dark else "#2563EB"
    h2_col = "#34D399" if is_dark else "#059669"
    live_dot = "#3FB950" if is_dark else "#16A34A"

    lang_colors = LANG_COLORS_DARK if is_dark else LANG_COLORS_LIGHT
    accent_map = ACCENT_MAP_DARK if is_dark else ACCENT_MAP_LIGHT

    # Donut gauge wheel geometry (cx=86, cy=148, r=46, sw=13)
    cx, cy, r, sw = 86, 148, 46, 13
    circ = 2.0 * math.pi * r
    gap = 2.6 if len(langs) > 1 else 0.0

    extra_keyframes: list[str] = []
    arcs_xml: list[str] = []
    waffle_xml: list[str] = []
    legend_xml: list[str] = []
    animated_classes: list[str] = [".pulse-ring", ".wf", ".led", ".card-sweep"]

    if langs:
        cum_pct = 0.0
        for idx, (lang, pct) in enumerate(langs):
            if pct <= 0:
                continue
            start_deg = -90.0 + (cum_pct / 100.0) * 360.0
            frac = max(0.0, pct / 100.0)
            seg_len = max(1.5, circ * frac - gap)
            color = lang_colors.get(lang, lang_colors["Other"])
            cls = f"arc-{idx}"
            animated_classes.append(f".{cls}")
            kf = f"arcDraw{idx}"
            delay = idx * 0.14
            extra_keyframes.append(
                f"    @keyframes {kf} {{\n"
                f"      0% {{ stroke-dashoffset: {seg_len:.2f}; opacity: 0.2; }}\n"
                f"      18%, 88% {{ stroke-dashoffset: 0; opacity: 1; }}\n"
                f"      96%, 100% {{ stroke-dashoffset: {seg_len:.2f}; opacity: 0.2; }}\n"
                f"    }}\n"
                f"    .{cls} {{\n"
                f"      animation: {kf} 8s ease-out {delay:.2f}s infinite;\n"
                f"    }}"
            )
            arcs_xml.append(
                f'  <circle class="{cls}" cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{color}" '
                f'stroke-width="{sw}" stroke-linecap="butt" '
                f'stroke-dasharray="{seg_len:.2f} {circ:.2f}" '
                f'transform="rotate({start_deg:.2f} {cx} {cy})"/>'
            )
            cum_pct += pct

        dom_lang, dom_pct = langs[0]
        center_pct_text = f"{dom_pct:.1f}%"
        center_lang_text = html.escape(truncate(dom_lang, 12), quote=True)

        # 10x10 Pixel Waffle Matrix (1 square = 1%) at x=160, y=104
        square_colors: list[str] = []
        for lang, count in apportion_100(langs):
            c = lang_colors.get(lang, lang_colors["Other"])
            square_colors.extend([c] * count)
        square_colors = (square_colors + [track] * 100)[:100]

        for sq_idx, sq_color in enumerate(square_colors):
            col = sq_idx // 10
            row = 9 - (sq_idx % 10)  # stack bottom-to-top per column
            sx = 160 + col * 8.5
            sy = 104 + row * 8.5
            w_delay = (col + (9 - row)) * 0.045
            waffle_xml.append(
                f'    <rect class="wf" x="{sx:.1f}" y="{sy:.1f}" width="6.5" height="6.5" rx="1.5" '
                f'fill="{sq_color}" style="animation-delay:{w_delay:.2f}s"/>'
            )

        # Right-side Legend (x=256..394, bar_w=138)
        n = min(len(langs), 6)
        step = 31
        start_y = 64 if n == 6 else 70
        bar_w = 138
        for idx, (lang, pct) in enumerate(langs[:6]):
            ry = start_y + idx * step
            color = lang_colors.get(lang, lang_colors["Other"])
            fill_w = max(3.0, (bar_w * max(0.0, min(100.0, pct))) / 100.0)
            esc_lang = html.escape(truncate(lang, 11), quote=True)
            b_cls = f"bar-{idx}"
            animated_classes.append(f".{b_cls}")
            b_kf = f"barDraw{idx}"
            b_delay = idx * 0.12
            extra_keyframes.append(
                f"    @keyframes {b_kf} {{\n"
                f"      0% {{ stroke-dashoffset: {fill_w:.2f}; opacity: 0.25; }}\n"
                f"      18%, 88% {{ stroke-dashoffset: 0; opacity: 1; }}\n"
                f"      96%, 100% {{ stroke-dashoffset: {fill_w:.2f}; opacity: 0.25; }}\n"
                f"    }}\n"
                f"    .{b_cls} {{\n"
                f"      animation: {b_kf} 8s ease-out {b_delay:.2f}s infinite;\n"
                f"    }}"
            )
            legend_xml.append(
                f'    <g transform="translate(256, {ry})">\n'
                f'      <circle cx="3.5" cy="4.2" r="3.2" fill="{color}"/>\n'
                f'      <text x="12" y="7.8" fill="{title_fg}" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" font-size="10.6" font-weight="500">{esc_lang}</text>\n'
                f'      <text x="{bar_w}" y="7.8" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="9.8" text-anchor="end">{pct:.1f}%</text>\n'
                f'      <rect x="0" y="13.2" width="{bar_w}" height="3.2" rx="1.6" fill="{track}"/>\n'
                f'      <line class="{b_cls}" x1="1.6" y1="14.8" x2="{max(1.6, fill_w - 1.6):.2f}" y2="14.8" stroke="{color}" stroke-width="3.2" stroke-linecap="round" stroke-dasharray="{fill_w:.2f} {fill_w + 10:.2f}"/>\n'
                f'    </g>'
            )
    else:
        center_pct_text = "—"
        center_lang_text = "No Data"
        legend_xml.append(
            f'    <text x="256" y="148" fill="{muted}" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" font-size="11.5">No language data found.</text>'
        )

    # Right card: 05 · CURRENTLY WORKING ON (20 segmented LED blocks per project)
    items_xml: list[str] = []
    shown_items = items[:3]
    led_count = 20
    led_w = 15.5
    led_gap = 3.0
    led_h = 4.8

    for idx, item in enumerate(shown_items):
        iy = 56 + idx * 66
        title = html.escape(truncate(str(item.get("title", "Project")), 30), quote=True)
        repo = html.escape(truncate(str(item.get("repo", "")), 44), quote=True)
        desc = html.escape(truncate(str(item.get("description", "")), 54), quote=True)
        status = html.escape(str(item.get("status", "ACTIVE")).upper()[:12], quote=True)
        accent_key = str(item.get("accent", "cyan")).lower()
        acc_fg, acc_dim = accent_map.get(accent_key, accent_map["cyan"])
        try:
            progress = max(0, min(100, int(item.get("progress", 70))))
        except (TypeError, ValueError):
            progress = 70

        filled_count = int(round((progress / 100.0) * led_count))
        led_rects: list[str] = []
        led_fill = acc_fg if is_dark else acc_dim
        for b in range(led_count):
            bx = b * (led_w + led_gap)
            if b < filled_count:
                l_delay = idx * 0.22 + b * 0.045
                led_rects.append(
                    f'      <rect class="led" x="{bx:.1f}" y="46.2" width="{led_w:.1f}" height="{led_h:.1f}" rx="1.5" '
                    f'fill="{led_fill}" style="animation-delay:{l_delay:.2f}s"/>'
                )
            else:
                led_rects.append(
                    f'      <rect x="{bx:.1f}" y="46.2" width="{led_w:.1f}" height="{led_h:.1f}" rx="1.5" fill="{track}"/>'
                )

        pill_w = max(48, len(status) * 6 + 16)
        pill_x = 367 - pill_w
        pill_cx = pill_x + pill_w / 2.0
        div_xml = (
            f'    <line x1="0" y1="56.5" x2="367" y2="56.5" stroke="{divider}" stroke-width="1"/>\n'
            if idx < len(shown_items) - 1
            else ""
        )
        leds_block = "\n".join(led_rects)
        items_xml.append(
            f'  <g transform="translate(456, {iy})">\n'
            f'    <circle cx="4.5" cy="9" r="3.2" fill="{acc_fg}"/>\n'
            f'    <text x="15" y="13" fill="{title_fg}" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" font-size="12.6" font-weight="600">{title}</text>\n'
            f'    <rect x="{pill_x}" y="1" width="{pill_w}" height="16" rx="8" fill="{acc_fg}" fill-opacity="{"0.14" if is_dark else "0.1"}" stroke="{acc_fg}" stroke-opacity="{"0.35" if is_dark else "0.28"}" stroke-width="0.9"/>\n'
            f'    <text x="{pill_cx:.1f}" y="12.2" fill="{acc_fg}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.6" font-weight="600" letter-spacing="0.4" text-anchor="middle">{status}</text>\n'
            f'    <text x="15" y="27.2" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="9.2">{repo}</text>\n'
            f'    <text x="15" y="39.8" fill="{sub_fg}" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" font-size="10.4">{desc}</text>\n'
            f'    <g>\n{leds_block}\n    </g>\n'
            f'{div_xml}'
            f'  </g>'
        )

    esc_source = html.escape(source_label, quote=True)
    arcs_block = "\n".join(arcs_xml)
    waffle_block = "\n".join(waffle_xml)
    legend_block = "\n".join(legend_xml)
    items_block = "\n\n".join(items_xml)
    extra_kf_block = "\n".join(extra_keyframes)
    reduced_selector = ", ".join(animated_classes)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="850" height="264" viewBox="0 0 850 264" fill="none" role="img" aria-labelledby="title desc">
  <title id="title">Top GitHub Languages and Currently Working On</title>
  <desc id="desc">Animated GitHub language wheel, 10x10 pixel waffle matrix, and segmented LED active projects panel.</desc>
  <style><![CDATA[
    @keyframes pulseRing {{
      0% {{ transform: scale(1); opacity: 0.7; }}
      75%, 100% {{ transform: scale(2.4); opacity: 0; }}
    }}
    @keyframes waffleCell {{
      0% {{ opacity: 0.14; }}
      14%, 86% {{ opacity: 1; }}
      95%, 100% {{ opacity: 0.14; }}
    }}
    @keyframes ledPulse {{
      0% {{ opacity: 0.18; }}
      12%, 86% {{ opacity: 1; }}
      95%, 100% {{ opacity: 0.18; }}
    }}
    @keyframes cardSweep {{
      0% {{ transform: translateX(-140px); opacity: 0; }}
      10% {{ opacity: 1; }}
      42% {{ transform: translateX(460px); opacity: 0.9; }}
      52%, 100% {{ transform: translateX(460px); opacity: 0; }}
    }}
    .pulse-ring {{
      animation: pulseRing 2.6s ease-out infinite;
    }}
    .wf {{
      animation: waffleCell 8s ease-out infinite;
    }}
    .led {{
      animation: ledPulse 8s ease-out infinite;
    }}
    .card-sweep {{
      animation: cardSweep 8s ease-in-out infinite;
    }}
{extra_kf_block}
    @media (prefers-reduced-motion: reduce) {{
      {reduced_selector} {{
        animation: none !important;
        opacity: 1 !important;
        stroke-dashoffset: 0 !important;
      }}
      .card-sweep {{
        opacity: 0 !important;
      }}
    }}
  ]]></style>
  <defs>
    <linearGradient id="live-bg-l-{theme}" x1="0" y1="0" x2="416" y2="264" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{card_s0}"/>
      <stop offset="100%" stop-color="{card_s1}"/>
    </linearGradient>
    <linearGradient id="live-bg-r-{theme}" x1="432" y1="0" x2="850" y2="264" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{card_s0}"/>
      <stop offset="100%" stop-color="{card_s1}"/>
    </linearGradient>
    <linearGradient id="lsweep-cyan-{theme}" x1="0" y1="0" x2="120" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{h1_col}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{h1_col}" stop-opacity="{"0.85" if is_dark else "0.55"}"/>
      <stop offset="100%" stop-color="{h1_col}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="lsweep-em-{theme}" x1="0" y1="0" x2="120" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{h2_col}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{h2_col}" stop-opacity="{"0.85" if is_dark else "0.55"}"/>
      <stop offset="100%" stop-color="{h2_col}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="clip-l-div-{theme}">
      <rect x="24" y="40.5" width="368" height="3"/>
    </clipPath>
    <clipPath id="clip-r-div-{theme}">
      <rect x="456" y="40.5" width="369" height="3"/>
    </clipPath>
  </defs>

  <!-- LEFT CARD: 04 · TOP LANGUAGES -->
  <rect x="0.5" y="0.5" width="416" height="263" rx="14" fill="url(#live-bg-l-{theme})" stroke="{border}" stroke-width="1"/>
  <text x="24" y="30" fill="{h1_col}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" font-weight="600" letter-spacing="1.2">04 · TOP LANGUAGES</text>
  <text x="392" y="29.5" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.8" letter-spacing="0.6" text-anchor="end">{esc_source}</text>
  <line x1="24" y1="42" x2="392" y2="42" stroke="{divider}" stroke-width="1"/>
  <g clip-path="url(#clip-l-div-{theme})">
    <rect class="card-sweep" x="24" y="41" width="120" height="2" fill="url(#lsweep-cyan-{theme})"/>
  </g>

  <!-- Animated Donut Gauge Dial -->
  <circle cx="{cx}" cy="{cy}" r="60" fill="none" stroke="{tick_col}" stroke-opacity="0.28" stroke-width="1.2" stroke-dasharray="2 5"/>
  <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{track}" stroke-width="{sw}"/>
{arcs_block}
  <text x="{cx}" y="{cy - 2}" fill="{title_fg}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="16.5" font-weight="700" text-anchor="middle">{center_pct_text}</text>
  <text x="{cx}" y="{cy + 14}" fill="{muted}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="9.8" font-weight="500" text-anchor="middle">{center_lang_text}</text>

  <!-- 10x10 Pixel Waffle Matrix (1 square = 1%) -->
  <g>
{waffle_block}
  </g>
  <text x="201.5" y="204" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.6" text-anchor="middle">1 square = 1%</text>

  <!-- Right-side Legend -->
  <g>
{legend_block}
  </g>

  <!-- RIGHT CARD: 05 · CURRENTLY WORKING ON -->
  <rect x="432.5" y="0.5" width="417" height="263" rx="14" fill="url(#live-bg-r-{theme})" stroke="{border}" stroke-width="1"/>
  <text x="456" y="30" fill="{h2_col}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" font-weight="600" letter-spacing="1.2">05 · CURRENTLY WORKING ON</text>
  <g transform="translate(774, 26)">
    <circle class="pulse-ring" cx="0" cy="0" r="3" fill="none" stroke="{live_dot}" stroke-width="1.2"/>
    <circle cx="0" cy="0" r="3" fill="{live_dot}"/>
  </g>
  <text x="783" y="29.5" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.8" letter-spacing="0.6">ACTIVE</text>
  <line x1="456" y1="42" x2="825" y2="42" stroke="{divider}" stroke-width="1"/>
  <g clip-path="url(#clip-r-div-{theme})">
    <rect class="card-sweep" x="456" y="41" width="120" height="2" fill="url(#lsweep-em-{theme})" style="animation-delay:0.8s"/>
  </g>

{items_block}
</svg>
'''


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate live Bento SVGs.")
    parser.add_argument("--user", default="HilmiCanUrlu", help="GitHub username")
    parser.add_argument("--config", default="currently-working.json", help="Path to JSON config")
    parser.add_argument("--output-dir", default="dist", help="Output directory")
    args = parser.parse_args()

    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or None
    if token == "":
        token = None

    config_path = Path(args.config)
    items: list[dict] = []
    if config_path.exists():
        cfg = json.loads(config_path.read_text(encoding="utf-8"))
        if isinstance(cfg, dict) and isinstance(cfg.get("items"), list):
            items = cfg["items"]
    else:
        print(f"Warning: config file not found: {config_path}", file=sys.stderr)

    repos, source_label = fetch_repos(args.user, token)
    print(f"Fetched {len(repos)} repos (source={source_label})")

    langs = compute_languages(repos, token)
    print("Computed normalized languages:")
    for lang, pct in langs:
        print(f"  - {lang}: {pct:.1f}%")

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for theme in ("dark", "light"):
        out_path = out_dir / f"live-bento-{theme}.svg"
        svg = build_svg(langs, source_label, items, theme)
        out_path.write_text(svg, encoding="utf-8")
        print(f"Wrote {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
