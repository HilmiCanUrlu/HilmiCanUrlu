#!/usr/bin/env python3
"""Generate dark/light live Bento SVGs:
  - Left card  (04 · TOP LANGUAGES): Per-repo normalized donut gauge wheel from GitHub API.
  - Right card (05 · CURRENTLY WORKING ON): Driven by currently-working.json.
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
        except Exception as exc:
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

    # Donut gauge wheel geometry (left card: x=0.5..416.5, y=0.5..255.5)
    cx, cy, r, sw = 110, 148, 56, 15
    circ = 2.0 * math.pi * r
    gap = 3.0 if len(langs) > 1 else 0.0

    arcs_xml: list[str] = []
    legend_xml: list[str] = []

    if langs:
        offset = 0.0
        for lang, pct in langs:
            frac = max(0.0, pct / 100.0)
            seg_len = max(1.0, circ * frac - gap)
            color = lang_colors.get(lang, lang_colors["Other"])
            arcs_xml.append(
                f'      <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{color}" '
                f'stroke-width="{sw}" stroke-linecap="butt" '
                f'stroke-dasharray="{seg_len:.2f} {circ:.2f}" '
                f'stroke-dashoffset="{-offset:.2f}"/>'
            )
            offset += circ * frac

        dom_lang, dom_pct = langs[0]
        center_pct_text = f"{dom_pct:.1f}%"
        center_lang_text = html.escape(truncate(dom_lang, 12), quote=True)

        # Space up to 6 rows evenly between y=66 and y=236
        n = min(len(langs), 6)
        step = 30 if n == 6 else (34 if n <= 5 else 30)
        start_y = 70 if n == 6 else 74
        bar_w = 186
        for idx, (lang, pct) in enumerate(langs[:6]):
            ry = start_y + idx * step
            color = lang_colors.get(lang, lang_colors["Other"])
            fill_w = max(3.0, (bar_w * max(0.0, min(100.0, pct))) / 100.0)
            esc_lang = html.escape(lang, quote=True)
            legend_xml.append(
                f'    <g transform="translate(206, {ry})">\n'
                f'      <circle cx="4" cy="4" r="3.6" fill="{color}"/>\n'
                f'      <text x="14" y="7.8" fill="{title_fg}" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" font-size="11.5" font-weight="500">{esc_lang}</text>\n'
                f'      <text x="{bar_w}" y="7.8" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" text-anchor="end">{pct:.1f}%</text>\n'
                f'      <rect x="0" y="14" width="{bar_w}" height="3.5" rx="1.75" fill="{track}"/>\n'
                f'      <rect x="0" y="14" width="{fill_w:.1f}" height="3.5" rx="1.75" fill="{color}"/>\n'
                f'    </g>'
            )
    else:
        center_pct_text = "—"
        center_lang_text = "No Data"
        legend_xml.append(
            f'    <text x="206" y="148" fill="{muted}" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" font-size="12">No language data found.</text>'
        )

    # Right card: 05 · CURRENTLY WORKING ON (up to 3 items)
    items_xml: list[str] = []
    shown_items = items[:3]
    for idx, item in enumerate(shown_items):
        iy = 56 + idx * 64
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

        prog_w = 370
        fill_w = max(4.0, (prog_w * progress) / 100.0)
        pill_w = max(48, len(status) * 6 + 16)
        pill_x = 370 - pill_w
        pill_cx = pill_x + pill_w / 2.0

        div_xml = (
            f'    <line x1="0" y1="54" x2="370" y2="54" stroke="{divider}" stroke-width="1"/>\n'
            if idx < len(shown_items) - 1
            else ""
        )
        items_xml.append(
            f'  <g transform="translate(456, {iy})">\n'
            f'    <circle cx="4.5" cy="9" r="3.2" fill="{acc_fg}"/>\n'
            f'    <text x="15" y="13" fill="{title_fg}" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" font-size="12.6" font-weight="600">{title}</text>\n'
            f'    <rect x="{pill_x}" y="1" width="{pill_w}" height="16" rx="8" fill="{acc_fg}" fill-opacity="{"0.14" if is_dark else "0.1"}" stroke="{acc_fg}" stroke-opacity="{"0.35" if is_dark else "0.28"}" stroke-width="0.9"/>\n'
            f'    <text x="{pill_cx:.1f}" y="12.2" fill="{acc_fg}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.6" font-weight="600" letter-spacing="0.4" text-anchor="middle">{status}</text>\n'
            f'    <text x="15" y="27.5" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="9.2">{repo}</text>\n'
            f'    <text x="15" y="40.5" fill="{sub_fg}" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" font-size="10.5">{desc}</text>\n'
            f'    <rect x="0" y="46.5" width="{prog_w}" height="3.2" rx="1.6" fill="{track}"/>\n'
            f'    <rect x="0" y="46.5" width="{fill_w:.1f}" height="3.2" rx="1.6" fill="{acc_dim if not is_dark else acc_fg}"/>\n'
            f'{div_xml}'
            f'  </g>'
        )

    esc_source = html.escape(source_label, quote=True)
    arcs_block = "\n".join(arcs_xml)
    legend_block = "\n".join(legend_xml)
    items_block = "\n\n".join(items_xml)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="850" height="256" viewBox="0 0 850 256" fill="none" role="img" aria-labelledby="title desc">
  <title id="title">Top GitHub Languages and Currently Working On</title>
  <desc id="desc">Live GitHub language distribution wheel and active projects panel.</desc>
  <style><![CDATA[
    @keyframes pulseRing {{
      0% {{ transform: scale(1); opacity: 0.7; }}
      75%, 100% {{ transform: scale(2.4); opacity: 0; }}
    }}
    .pulse-ring {{
      animation: pulseRing 2.6s ease-out infinite;
    }}
    @media (prefers-reduced-motion: reduce) {{
      .pulse-ring {{
        animation: none !important;
      }}
    }}
  ]]></style>
  <defs>
    <linearGradient id="live-bg-l-{theme}" x1="0" y1="0" x2="416" y2="256" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{card_s0}"/>
      <stop offset="100%" stop-color="{card_s1}"/>
    </linearGradient>
    <linearGradient id="live-bg-r-{theme}" x1="432" y1="0" x2="850" y2="256" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{card_s0}"/>
      <stop offset="100%" stop-color="{card_s1}"/>
    </linearGradient>
  </defs>

  <!-- LEFT CARD: 04 · TOP LANGUAGES -->
  <rect x="0.5" y="0.5" width="416" height="255" rx="14" fill="url(#live-bg-l-{theme})" stroke="{border}" stroke-width="1"/>
  <text x="24" y="30" fill="{h1_col}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" font-weight="600" letter-spacing="1.2">04 · TOP LANGUAGES</text>
  <text x="392" y="29.5" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.8" letter-spacing="0.6" text-anchor="end">{esc_source}</text>
  <line x1="24" y1="42" x2="392" y2="42" stroke="{divider}" stroke-width="1"/>

  <!-- Oval/Circular Donut Gauge Dial -->
  <circle cx="{cx}" cy="{cy}" r="73" fill="none" stroke="{tick_col}" stroke-opacity="0.28" stroke-width="1.2" stroke-dasharray="2 5"/>
  <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{track}" stroke-width="{sw}"/>
  <g transform="rotate(-90 {cx} {cy})">
{arcs_block}
  </g>
  <text x="{cx}" y="{cy - 2}" fill="{title_fg}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="18.5" font-weight="700" text-anchor="middle">{center_pct_text}</text>
  <text x="{cx}" y="{cy + 16}" fill="{muted}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="10.6" font-weight="500" text-anchor="middle">{center_lang_text}</text>

  <!-- Right-side Legend -->
  <g>
{legend_block}
  </g>

  <!-- RIGHT CARD: 05 · CURRENTLY WORKING ON -->
  <rect x="432.5" y="0.5" width="417" height="255" rx="14" fill="url(#live-bg-r-{theme})" stroke="{border}" stroke-width="1"/>
  <text x="456" y="30" fill="{h2_col}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" font-weight="600" letter-spacing="1.2">05 · CURRENTLY WORKING ON</text>
  <g transform="translate(774, 26)">
    <circle class="pulse-ring" cx="0" cy="0" r="3" fill="none" stroke="{live_dot}" stroke-width="1.2"/>
    <circle cx="0" cy="0" r="3" fill="{live_dot}"/>
  </g>
  <text x="783" y="29.5" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.8" letter-spacing="0.6">ACTIVE</text>
  <line x1="456" y1="42" x2="825" y2="42" stroke="{divider}" stroke-width="1"/>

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
