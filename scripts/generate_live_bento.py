#!/usr/bin/env python3
"""Generate live Bento Studio SVGs (zero external dependencies):
  1. card-{dark,light}.svg:
       Right-floated levitating Bento holographic card (26px left gutter),
       transparent pixel-art avatar over radial spotlight stage, live GraphQL/REST
       stats, LV badge, 3 pinned repos, hilmicanurlu.github.io CTA, and 10s
       per side (20s cycle) auto-flip.
  2. langs-wide-{dark,light}.svg:
       Full-width 850x214 telemetry cluster (04 · TOP LANGUAGES):
         - Zone 1: Animated drawing Donut Gauge Wheel
         - Zone 2: 10x10 Pixel Waffle Matrix (1 square = 1%, diagonal wave)
         - Zone 3: 6-row horizontal 16-LED telemetry bars
"""

import argparse
import base64
import html
import json
import math
import os
import re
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

PIN_DISPLAY_NAMES = {
    "Comparing-Machine-Learning-Models-for-Credit-Approval-Prediction": "Credit Approval ML",
    "Robot-Arm-Simulation-and-Forward-Kinematics-Application": "Robot Arm Kinematics",
    "Real-time-IoT-Monitoring-with-Telegram-Alerts": "Real-Time IoT Monitor",
    "Breast_Cancer_Prediction_using_XGBoost": "Breast Cancer XGBoost",
    "Mini-LMS-Backend-API-Development-Project": "Mini LMS Backend API",
}

FALLBACK_PINS = [
    {
        "name": "Comparing-Machine-Learning-Models-for-Credit-Approval-Prediction",
        "description": "Comparative ML benchmark for credit risk prediction.",
        "stargazerCount": 0,
    },
    {
        "name": "Robot-Arm-Simulation-and-Forward-Kinematics-Application",
        "description": "2-link robotic arm forward kinematics simulator.",
        "stargazerCount": 1,
    },
    {
        "name": "Real-time-IoT-Monitoring-with-Telegram-Alerts",
        "description": "ESP32 telemetry with MQTT, web UI & Telegram alerts.",
        "stargazerCount": 0,
    },
]


def api_get_json(url: str, token: str | None) -> object:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "profile-bento-generator/3.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def api_graphql(query: str, variables: dict, token: str) -> dict:
    body = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "profile-bento-generator/3.0",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_avatar_data_uri(avatar_url: str) -> str | None:
    if not avatar_url:
        return None
    try:
        req = urllib.request.Request(
            avatar_url,
            headers={"User-Agent": "profile-bento-generator/3.0"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            ctype = resp.headers.get("Content-Type", "image/jpeg").split(";")[0].strip().lower()
            if ctype not in ("image/jpeg", "image/jpg", "image/png", "image/webp"):
                ctype = "image/jpeg"
            if ctype == "image/jpg":
                ctype = "image/jpeg"
            raw = resp.read()
            if not raw or len(raw) > 150_000:
                print(f"Info: skipped avatar embed (bytes={len(raw)}).")
                return None
            return f"data:{ctype};base64,{base64.b64encode(raw).decode('ascii')}"
    except Exception as exc:
        print(f"Warning: failed fetching avatar ({exc}).")
        return None


def fetch_repos(user: str, token: str | None) -> tuple[list[dict], str]:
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


def fetch_profile_card_data(user: str, token: str | None, repos: list[dict]) -> dict:
    total_stars = sum(int(r.get("stargazer_count", r.get("stargazers_count", 0)) or 0) for r in repos)
    data = {
        "name": "Hilmi Can Ürlü",
        "login": user,
        "avatar_url": f"https://github.com/{user}.png?size=240",
        "followers": 9,
        "repos_count": max(1, len(repos)),
        "stars": total_stars,
        "contributions": 149,
        "pins": list(FALLBACK_PINS),
    }

    if token:
        gql = """
        query($login: String!) {
          user(login: $login) {
            name
            avatarUrl(size: 240)
            followers { totalCount }
            repositories(ownerAffiliations: OWNER, isFork: false, first: 100) {
              totalCount
              nodes { stargazerCount }
            }
            contributionsCollection {
              contributionCalendar { totalContributions }
            }
            pinnedItems(first: 3, types: REPOSITORY) {
              nodes {
                ... on Repository {
                  name
                  description
                  stargazerCount
                }
              }
            }
          }
        }
        """
        try:
            resp = api_graphql(gql, {"login": user}, token)
            u = (resp.get("data") or {}).get("user")
            if isinstance(u, dict):
                data["name"] = u.get("name") or data["name"]
                data["avatar_url"] = u.get("avatarUrl") or data["avatar_url"]
                data["followers"] = int(((u.get("followers") or {}).get("totalCount")) or 0)
                repo_info = u.get("repositories") or {}
                data["repos_count"] = int(repo_info.get("totalCount") or data["repos_count"])
                nodes = repo_info.get("nodes") or []
                data["stars"] = sum(int(n.get("stargazerCount") or 0) for n in nodes if isinstance(n, dict))
                cal = ((u.get("contributionsCollection") or {}).get("contributionCalendar") or {})
                contribs = cal.get("totalContributions")
                if isinstance(contribs, int) and contribs > 0:
                    data["contributions"] = contribs
                pins = ((u.get("pinnedItems") or {}).get("nodes") or [])
                valid_pins = [p for p in pins if isinstance(p, dict) and p.get("name")]
                if valid_pins:
                    data["pins"] = valid_pins[:3]
                print(
                    f"GraphQL card stats: LV={max(1, data['contributions'] // 10)} "
                    f"contribs={data['contributions']} stars={data['stars']} "
                    f"repos={data['repos_count']} followers={data['followers']} pins={len(data['pins'])}"
                )
        except Exception as exc:
            print(f"Info: GraphQL card query failed ({exc}), trying REST user endpoint.")
            try:
                u = api_get_json(f"https://api.github.com/users/{user}", token)
                if isinstance(u, dict):
                    data["name"] = u.get("name") or data["name"]
                    data["avatar_url"] = u.get("avatar_url") or data["avatar_url"]
                    data["followers"] = int(u.get("followers") or data["followers"])
                    if not repos:
                        data["repos_count"] = int(u.get("public_repos") or data["repos_count"])
            except Exception as rest_exc:
                print(f"Info: REST user fallback failed ({rest_exc}).")
    else:
        try:
            u = api_get_json(f"https://api.github.com/users/{user}", None)
            if isinstance(u, dict):
                data["name"] = u.get("name") or data["name"]
                data["avatar_url"] = u.get("avatar_url") or data["avatar_url"]
                data["followers"] = int(u.get("followers") or data["followers"])
                data["repos_count"] = int(u.get("public_repos") or data["repos_count"])
        except Exception as exc:
            print(f"Info: unauthenticated REST user fetch failed ({exc}).")

    data["lv"] = max(1, int(data["contributions"]) // 10)
    data["avatar_data_uri"] = fetch_avatar_data_uri(data["avatar_url"])
    return data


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

    sum_top = sum(pct for _, pct in top)
    normalized = [(lang, round((pct / sum_top) * 100.0, 1)) for lang, pct in top]
    if normalized:
        diff = round(100.0 - sum(pct for _, pct in normalized), 1)
        normalized[0] = (normalized[0][0], round(normalized[0][1] + diff, 1))
    return normalized


def apportion_100(langs: list[tuple[str, float]]) -> list[tuple[str, int]]:
    positive = [(lang, max(0.0, pct)) for lang, pct in langs if pct > 0]
    if not positive:
        return []

    total = sum(pct for _, pct in positive)
    quotas = [(lang, (pct / total) * 100.0) for lang, pct in positive]
    counts = {lang: int(math.floor(q)) for lang, q in quotas}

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


def pretty_pin_name(raw_name: str) -> str:
    if raw_name in PIN_DISPLAY_NAMES:
        return PIN_DISPLAY_NAMES[raw_name]
    cleaned = raw_name.replace("-", " ").replace("_", " ").strip()
    return truncate(cleaned, 24)


def build_trading_card_svg(profile: dict, langs: list[tuple[str, float]], theme: str) -> str:
    is_dark = theme == "dark"

    if is_dark:
        foil_stops = (
            '<stop offset="0%" stop-color="#38BDF8"/>'
            '<stop offset="35%" stop-color="#6366F1"/>'
            '<stop offset="68%" stop-color="#7DD3FC"/>'
            '<stop offset="100%" stop-color="#4F46E5"/>'
        )
        bg_stops = (
            '<stop offset="0%" stop-color="#0D1117"/>'
            '<stop offset="52%" stop-color="#111827"/>'
            '<stop offset="100%" stop-color="#0F172A"/>'
        )
        holo_a, holo_b = "#38BDF8", "#6366F1"
        holo_op = "0.09"
        sheen_color = "#E0F2FE"
        sheen_op = "0.12"
        title_fg = "#F0F6FC"
        sub_fg = "#8B949E"
        accent = "#38BDF8"
        accent2 = "#818CF8"
        emerald = "#34D399"
        accent_bg = "#38BDF8"
        accent_bop = "0.12"
        accent_sop = "0.35"
        row_div = "#21262D"
        stat_bg = "#161B22"
        stat_bop = "0.92"
        stat_stroke = "#30363D"
        stat_sop = "1"
        pill_bg = "#161B22"
        pill_stroke = "#30363D"
        pill_fg = "#E6EDF3"
        cta_bg = "#38BDF8"
        cta_fg = "#0D1117"
        shadow_col = "#000000"
        shadow_op_a, shadow_op_b = "0.42", "0.22"
        av_border = "#38BDF8"
        av_bop = "0.42"
        bracket_col = "#38BDF8"
        mono_bg = "#111827"
    else:
        foil_stops = (
            '<stop offset="0%" stop-color="#93C5FD"/>'
            '<stop offset="35%" stop-color="#2563EB"/>'
            '<stop offset="68%" stop-color="#C7D2FE"/>'
            '<stop offset="100%" stop-color="#4F46E5"/>'
        )
        bg_stops = (
            '<stop offset="0%" stop-color="#FFFFFF"/>'
            '<stop offset="52%" stop-color="#F8FAFC"/>'
            '<stop offset="100%" stop-color="#EFF6FF"/>'
        )
        holo_a, holo_b = "#60A5FA", "#818CF8"
        holo_op = "0.1"
        sheen_color = "#FFFFFF"
        sheen_op = "0.48"
        title_fg = "#0F172A"
        sub_fg = "#475569"
        accent = "#2563EB"
        accent2 = "#4F46E5"
        emerald = "#059669"
        accent_bg = "#2563EB"
        accent_bop = "0.09"
        accent_sop = "0.26"
        row_div = "#E2E8F0"
        stat_bg = "#FFFFFF"
        stat_bop = "0.92"
        stat_stroke = "#CBD5E1"
        stat_sop = "1"
        pill_bg = "#F1F5F9"
        pill_stroke = "#CBD5E1"
        pill_fg = "#1E293B"
        cta_bg = "#0F172A"
        cta_fg = "#FFFFFF"
        shadow_col = "#334155"
        shadow_op_a, shadow_op_b = "0.22", "0.1"
        av_border = "#93C5FD"
        av_bop = "0.75"
        bracket_col = "#2563EB"
        mono_bg = "#DBEAFE"

    esc_name = html.escape(truncate(str(profile.get("name", "Hilmi Can Ürlü")), 18), quote=True)
    lv = int(profile.get("lv", 14))
    followers = int(profile.get("followers", 0))
    contribs = int(profile.get("contributions", 0))
    stars = int(profile.get("stars", 0))
    repos_count = int(profile.get("repos_count", 0))
    login = html.escape(str(profile.get("login", "HilmiCanUrlu")), quote=True)

    avatar_uri = profile.get("avatar_data_uri")
    stage_bg = "#0A0F1C" if is_dark else "#EFF6FF"
    spot_a = "#38BDF8" if is_dark else "#FFFFFF"
    spot_b = "#6366F1" if is_dark else "#93C5FD"
    spot_op_a = "0.22" if is_dark else "0.9"
    spot_op_b = "0.08" if is_dark else "0.25"
    dot_col = "#8B949E" if is_dark else "#64748B"
    dot_op = "0.18" if is_dark else "0.2"
    if avatar_uri:
        portrait_xml = (
            f'        <rect x="-122" y="44" width="244" height="156" rx="10" fill="{stage_bg}"/>\n'
            f'        <rect x="-122" y="44" width="244" height="156" rx="10" fill="url(#stage-dots-{theme})"/>\n'
            f'        <ellipse cx="0" cy="118" rx="92" ry="68" fill="url(#stage-spot-{theme})"/>\n'
            f'        <image href="{avatar_uri}" x="-122" y="48" width="244" height="152" '
            f'preserveAspectRatio="xMidYMin meet" clip-path="url(#av-clip-{theme})"/>\n'
            f'        <g stroke="{bracket_col}" stroke-opacity="0.45" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round" fill="none">\n'
            f'          <path d="M-114 58V51H-107"/>\n'
            f'          <path d="M107 51H114V58"/>\n'
            f'          <path d="M-114 186V193H-107"/>\n'
            f'          <path d="M107 193H114V186"/>\n'
            f'        </g>'
        )
    else:
        portrait_xml = (
            f'        <rect x="-122" y="44" width="244" height="156" rx="10" fill="{mono_bg}"/>\n'
            f'        <text x="0" y="132" fill="{accent}" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', sans-serif" '
            f'font-size="44" font-weight="700" text-anchor="middle">HC</text>'
        )

    pin_rows_xml: list[str] = []
    pins = (profile.get("pins") or FALLBACK_PINS)[:3]
    for i, pin in enumerate(pins):
        py = 240 + i * 47
        pname = html.escape(pretty_pin_name(str(pin.get("name", "Project"))), quote=True)
        pdesc = html.escape(truncate(str(pin.get("description") or "Engineering repository"), 34), quote=True)
        pstars = int(pin.get("stargazerCount") or 0)
        line_xml = (
            f'        <line x1="-122" y1="{py + 39}" x2="122" y2="{py + 39}" stroke="{row_div}" stroke-width="0.9"/>\n'
            if i < len(pins) - 1
            else ""
        )
        pin_rows_xml.append(
            f'        <g>\n'
            f'          <text x="-122" y="{py + 13}" fill="{title_fg}" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" font-size="11.4" font-weight="600">{pname}</text>\n'
            f'          <text x="-122" y="{py + 27}" fill="{sub_fg}" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" font-size="9.2">{pdesc}</text>\n'
            f'          <text x="122" y="{py + 18}" fill="{accent}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="11" font-weight="700" text-anchor="end">{pstars}★</text>\n'
            f'{line_xml}'
            f'        </g>'
        )
    pins_block = "\n".join(pin_rows_xml)

    lang_names = [lang for lang, _ in langs[:5] if lang != "Other"] or ["Python", "TypeScript", "PHP", "JS", "C"]
    lang_pills_xml: list[str] = []
    rows: list[list[str]] = [[], []]
    row_w = [0, 0]
    for lname in lang_names[:5]:
        pw = max(44, len(lname) * 6.5 + 18)
        target_row = 0 if (row_w[0] + pw + (6 if rows[0] else 0)) <= 240 else 1
        rows[target_row].append(lname)
        row_w[target_row] += pw + (6 if len(rows[target_row]) > 1 else 0)

    for r_idx, r_items in enumerate(rows):
        if not r_items:
            continue
        cur_x = -row_w[r_idx] / 2.0
        ry = 264 + r_idx * 30
        for lname in r_items:
            pw = max(44, len(lname) * 6.5 + 18)
            esc_l = html.escape(lname, quote=True)
            lang_pills_xml.append(
                f'        <rect x="{cur_x:.1f}" y="{ry}" width="{pw:.1f}" height="22" rx="11" '
                f'fill="{pill_bg}" stroke="{pill_stroke}" stroke-width="0.9"/>\n'
                f'        <text x="{cur_x + pw / 2.0:.1f}" y="{ry + 14.4}" fill="{pill_fg}" '
                f'font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" '
                f'font-size="9.6" font-weight="500" text-anchor="middle">{esc_l}</text>'
            )
            cur_x += pw + 6
    lang_pills_block = "\n".join(lang_pills_xml)

    # Shifted right (cx=169 inside 318px) so the 26px transparent breathing gutter sits on the LEFT when floated align="right".
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="318" height="446" viewBox="0 0 318 446" fill="none" role="img" aria-labelledby="title desc">
  <title id="title">{esc_name} — Holographic Developer Card</title>
  <desc id="desc">Right-floated levitating Bento holographic card with transparent pixel-art avatar, live stats, LV {lv}, and 10s auto-flip.</desc>
  <style><![CDATA[
    @keyframes cardFloat {{
      0% {{ transform: translateY(0px); }}
      100% {{ transform: translateY(-7px); }}
    }}
    @keyframes shadowPulse {{
      0% {{ transform: scaleX(1); opacity: {shadow_op_a}; }}
      100% {{ transform: scaleX(0.86); opacity: {shadow_op_b}; }}
    }}
    @keyframes holoSheen {{
      0% {{ transform: translateX(-320px) skewX(-22deg); opacity: 0; }}
      18% {{ opacity: 1; }}
      65% {{ transform: translateX(340px) skewX(-22deg); opacity: 0.9; }}
      75%, 100% {{ transform: translateX(340px) skewX(-22deg); opacity: 0; }}
    }}
    @keyframes flipFront {{
      0%, 46% {{ transform: scaleX(1); opacity: 1; }}
      48.5% {{ transform: scaleX(0.02); opacity: 0.25; }}
      49.5%, 96% {{ transform: scaleX(0.02); opacity: 0; }}
      98% {{ transform: scaleX(0.02); opacity: 0.25; }}
      100% {{ transform: scaleX(1); opacity: 1; }}
    }}
    @keyframes flipBack {{
      0%, 47.5% {{ transform: scaleX(0.02); opacity: 0; }}
      49% {{ transform: scaleX(0.02); opacity: 0.25; }}
      51.5%, 94% {{ transform: scaleX(1); opacity: 1; }}
      96.5% {{ transform: scaleX(0.02); opacity: 0.25; }}
      98%, 100% {{ transform: scaleX(0.02); opacity: 0; }}
    }}
    .card-float {{
      animation: cardFloat 4s ease-in-out infinite alternate;
    }}
    .card-shadow {{
      animation: shadowPulse 4s ease-in-out infinite alternate;
    }}
    .holo-sheen {{
      animation: holoSheen 6s ease-in-out infinite;
    }}
    .face-front {{
      transform-origin: 0px 205px;
      animation: flipFront 20s ease-in-out infinite;
    }}
    .face-back {{
      transform-origin: 0px 205px;
      animation: flipBack 20s ease-in-out infinite;
    }}
    @media (prefers-reduced-motion: reduce) {{
      .card-float, .card-shadow, .holo-sheen, .face-front, .face-back {{
        animation: none !important;
      }}
      .face-front {{
        transform: none !important;
        opacity: 1 !important;
      }}
      .face-back, .holo-sheen {{
        opacity: 0 !important;
      }}
    }}
  ]]></style>
  <defs>
    <linearGradient id="foil-{theme}" x1="-143" y1="0" x2="143" y2="410" gradientUnits="userSpaceOnUse">
      {foil_stops}
    </linearGradient>
    <linearGradient id="card-surf-{theme}" x1="-138" y1="5" x2="138" y2="405" gradientUnits="userSpaceOnUse">
      {bg_stops}
    </linearGradient>
    <linearGradient id="holo-stripe-{theme}" x1="0" y1="0" x2="110" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{sheen_color}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{sheen_color}" stop-opacity="{sheen_op}"/>
      <stop offset="100%" stop-color="{sheen_color}" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="stage-spot-{theme}" cx="50%" cy="48%" r="54%">
      <stop offset="0%" stop-color="{spot_a}" stop-opacity="{spot_op_a}"/>
      <stop offset="55%" stop-color="{spot_b}" stop-opacity="{spot_op_b}"/>
      <stop offset="100%" stop-color="{spot_b}" stop-opacity="0"/>
    </radialGradient>
    <pattern id="stage-dots-{theme}" x="0" y="0" width="14" height="14" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="0.85" fill="{dot_col}" fill-opacity="{dot_op}"/>
    </pattern>
    <clipPath id="inner-clip-{theme}">
      <rect x="-138" y="5" width="276" height="400" rx="13"/>
    </clipPath>
    <clipPath id="av-clip-{theme}">
      <rect x="-122" y="44" width="244" height="156" rx="10"/>
    </clipPath>
  </defs>

  <!-- Synced Floor Shadow -->
  <g transform="translate(169, 434)">
    <ellipse class="card-shadow" cx="0" cy="0" rx="108" ry="6.5" fill="{shadow_col}"/>
  </g>

  <!-- Levitating Card Wrapper -->
  <g class="card-float">
    <g transform="translate(169, 12)">

      <!-- FRONT FACE -->
      <g class="face-front">
        <rect x="-140.9" y="2.1" width="281.8" height="405.8" rx="16.5" fill="url(#card-surf-{theme})" stroke="url(#foil-{theme})" stroke-width="4.2"/>
        <g clip-path="url(#inner-clip-{theme})">
          <polygon points="-140,80 140,-20 140,70 -140,170" fill="{holo_a}" fill-opacity="{holo_op}"/>
          <polygon points="-140,220 140,120 140,220 -140,320" fill="{holo_b}" fill-opacity="{holo_op}"/>
          <rect class="holo-sheen" x="-55" y="-20" width="110" height="450" fill="url(#holo-stripe-{theme})"/>
        </g>

        <text x="-122" y="32" fill="{title_fg}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="15.2" font-weight="700" letter-spacing="-0.2">{esc_name}</text>
        <text x="122" y="31.5" fill="{accent}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="11.5" font-weight="700" text-anchor="end">LV {lv}</text>

{portrait_xml}
        <rect x="-122" y="44" width="244" height="156" rx="10" stroke="{av_border}" stroke-opacity="{av_bop}" stroke-width="1.2"/>

        <rect x="-122" y="212" width="118" height="20" rx="10" fill="{accent_bg}" fill-opacity="{accent_bop}" stroke="{accent}" stroke-opacity="{accent_sop}" stroke-width="0.9"/>
        <text x="-63" y="225.2" fill="{accent}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.2" font-weight="700" letter-spacing="0.4" text-anchor="middle">AI · IOT · FULL-STACK</text>
        <text x="122" y="225.2" fill="{sub_fg}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.8" font-weight="600" text-anchor="end">{followers} FOLLOWERS</text>

{pins_block}

        <line x1="-122" y1="378" x2="122" y2="378" stroke="{row_div}" stroke-width="0.9"/>
        <text x="-122" y="393.5" fill="{sub_fg}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="9.2">@{login}</text>
        <circle cx="15" cy="390" r="2.8" fill="{emerald}"/>
        <text x="122" y="393.5" fill="{accent2}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="9.6" font-weight="600" text-anchor="end">★ Builder · Turkey</text>
      </g>

      <!-- BACK FACE -->
      <g class="face-back">
        <rect x="-140.9" y="2.1" width="281.8" height="405.8" rx="16.5" fill="url(#card-surf-{theme})" stroke="url(#foil-{theme})" stroke-width="4.2"/>
        <g clip-path="url(#inner-clip-{theme})">
          <polygon points="-140,110 140,10 140,120 -140,220" fill="{holo_a}" fill-opacity="{holo_op}"/>
          <polygon points="-140,250 140,150 140,260 -140,360" fill="{holo_b}" fill-opacity="{holo_op}"/>
          <rect class="holo-sheen" x="-55" y="-20" width="110" height="450" fill="url(#holo-stripe-{theme})"/>
        </g>

        <text x="-122" y="46" fill="{title_fg}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="19.5" font-weight="700" letter-spacing="-0.3">About Hilmi</text>
        <text x="-122" y="66" fill="{sub_fg}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="11">AI/ML · IoT · Full-Stack Developer</text>

        <g>
          <rect x="-122" y="88" width="118" height="64" rx="10" fill="{stat_bg}" fill-opacity="{stat_bop}" stroke="{stat_stroke}" stroke-opacity="{stat_sop}" stroke-width="1"/>
          <text x="-108" y="119" fill="{accent}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="22" font-weight="700">{contribs}</text>
          <text x="-108" y="137" fill="{sub_fg}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.4" letter-spacing="0.6">CONTRIBUTIONS</text>

          <rect x="4" y="88" width="118" height="64" rx="10" fill="{stat_bg}" fill-opacity="{stat_bop}" stroke="{stat_stroke}" stroke-opacity="{stat_sop}" stroke-width="1"/>
          <text x="18" y="119" fill="{accent2}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="22" font-weight="700">{stars}</text>
          <text x="18" y="137" fill="{sub_fg}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.4" letter-spacing="0.6">STARS</text>

          <rect x="-122" y="162" width="118" height="64" rx="10" fill="{stat_bg}" fill-opacity="{stat_bop}" stroke="{stat_stroke}" stroke-opacity="{stat_sop}" stroke-width="1"/>
          <text x="-108" y="193" fill="{emerald}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="22" font-weight="700">{repos_count}</text>
          <text x="-108" y="211" fill="{sub_fg}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.4" letter-spacing="0.6">REPOS</text>

          <rect x="4" y="162" width="118" height="64" rx="10" fill="{stat_bg}" fill-opacity="{stat_bop}" stroke="{stat_stroke}" stroke-opacity="{stat_sop}" stroke-width="1"/>
          <text x="18" y="193" fill="{title_fg}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="22" font-weight="700">{followers}</text>
          <text x="18" y="211" fill="{sub_fg}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.4" letter-spacing="0.6">FOLLOWERS</text>
        </g>

        <text x="0" y="250" fill="{sub_fg}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.6" letter-spacing="0.8" text-anchor="middle">TOP LANGUAGES</text>
{lang_pills_block}

        <rect x="-122" y="346" width="244" height="36" rx="18" fill="{cta_bg}"/>
        <text x="0" y="368.5" fill="{cta_fg}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="11.8" font-weight="700" text-anchor="middle">hilmicanurlu.github.io</text>
      </g>

    </g>
  </g>
</svg>
'''


def build_langs_wide_svg(
    langs: list[tuple[str, float]],
    source_label: str,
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
    muted = "#8B949E" if is_dark else "#64748B"
    h_col = "#38BDF8" if is_dark else "#2563EB"
    lang_colors = LANG_COLORS_DARK if is_dark else LANG_COLORS_LIGHT

    cx, cy, r, sw = 128, 126, 50, 14
    circ = 2.0 * math.pi * r
    gap = 2.8 if len(langs) > 1 else 0.0

    extra_keyframes: list[str] = []
    arcs_xml: list[str] = []
    waffle_xml: list[str] = []
    telemetry_xml: list[str] = []
    animated_classes: list[str] = [".wf", ".led", ".card-sweep"]

    if langs:
        cum_pct = 0.0
        for idx, (lang, pct) in enumerate(langs):
            if pct <= 0:
                continue
            start_deg = -90.0 + (cum_pct / 100.0) * 360.0
            seg_len = max(1.5, circ * (pct / 100.0) - gap)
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

        # Zone 2: 10x10 Pixel Waffle Matrix (8.5x8.5 squares, 2.5px gap = 107.5x107.5, centered at x=343)
        square_colors: list[str] = []
        for lang, count in apportion_100(langs):
            square_colors.extend([lang_colors.get(lang, lang_colors["Other"])] * count)
        square_colors = (square_colors + [track] * 100)[:100]

        for sq_idx, sq_color in enumerate(square_colors):
            col = sq_idx // 10
            row = 9 - (sq_idx % 10)
            sx = 289.25 + col * 11.0
            sy = 60.0 + row * 11.0
            w_delay = (col + (9 - row)) * 0.045
            waffle_xml.append(
                f'    <rect class="wf" x="{sx:.2f}" y="{sy:.2f}" width="8.5" height="8.5" rx="2" '
                f'fill="{sq_color}" style="animation-delay:{w_delay:.2f}s"/>'
            )

        # Zone 3: 6 horizontal 16-LED telemetry rows (x=464..826, width=362px)
        led_count = 16
        led_w = 10.0
        led_h = 6.5
        led_gap = 2.5
        for idx, (lang, pct) in enumerate(langs[:6]):
            ry = 57 + idx * 24.5
            color = lang_colors.get(lang, lang_colors["Other"])
            esc_lang = html.escape(truncate(lang, 11), quote=True)
            filled = max(1, min(led_count, int(round((pct / 100.0) * led_count))))
            led_rects: list[str] = []
            for b in range(led_count):
                bx = 108 + b * (led_w + led_gap)
                if b < filled:
                    l_delay = idx * 0.14 + b * 0.04
                    led_rects.append(
                        f'      <rect class="led" x="{bx:.1f}" y="3.5" width="{led_w:.1f}" height="{led_h:.1f}" '
                        f'rx="1.5" fill="{color}" style="animation-delay:{l_delay:.2f}s"/>'
                    )
                else:
                    led_rects.append(
                        f'      <rect x="{bx:.1f}" y="3.5" width="{led_w:.1f}" height="{led_h:.1f}" rx="1.5" fill="{track}"/>'
                    )
            leds_block = "\n".join(led_rects)
            telemetry_xml.append(
                f'    <g transform="translate(464, {ry:.1f})">\n'
                f'      <circle cx="4" cy="6.8" r="3.4" fill="{color}"/>\n'
                f'      <text x="14" y="10.5" fill="{title_fg}" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" font-size="11" font-weight="500">{esc_lang}</text>\n'
                f'{leds_block}\n'
                f'      <text x="362" y="10.5" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.4" font-weight="600" text-anchor="end">{pct:.1f}%</text>\n'
                f'    </g>'
            )
    else:
        center_pct_text = "—"
        center_lang_text = "No Data"
        telemetry_xml.append(
            f'    <text x="464" y="126" fill="{muted}" font-family="-apple-system, BlinkMacSystemFont, \'Segoe UI\', Helvetica, Arial, sans-serif" font-size="12">No language data found.</text>'
        )

    esc_source = html.escape(source_label, quote=True)
    arcs_block = "\n".join(arcs_xml)
    waffle_block = "\n".join(waffle_xml)
    telemetry_block = "\n".join(telemetry_xml)
    extra_kf_block = "\n".join(extra_keyframes)
    reduced_selector = ", ".join(animated_classes)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="850" height="214" viewBox="0 0 850 214" fill="none" role="img" aria-labelledby="title desc">
  <title id="title">Top GitHub Languages Telemetry</title>
  <desc id="desc">Live animated donut gauge wheel, 10x10 pixel waffle matrix, and segmented LED language telemetry bars.</desc>
  <style><![CDATA[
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
      0% {{ transform: translateX(-160px); opacity: 0; }}
      10% {{ opacity: 1; }}
      42% {{ transform: translateX(880px); opacity: 0.9; }}
      52%, 100% {{ transform: translateX(880px); opacity: 0; }}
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
    <linearGradient id="lw-bg-{theme}" x1="0" y1="0" x2="850" y2="214" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{card_s0}"/>
      <stop offset="100%" stop-color="{card_s1}"/>
    </linearGradient>
    <linearGradient id="lw-sweep-{theme}" x1="0" y1="0" x2="150" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{h_col}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{h_col}" stop-opacity="{"0.85" if is_dark else "0.55"}"/>
      <stop offset="100%" stop-color="{h_col}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="clip-lw-div-{theme}">
      <rect x="24" y="40.5" width="802" height="3"/>
    </clipPath>
  </defs>

  <rect x="0.5" y="0.5" width="849" height="213" rx="14" fill="url(#lw-bg-{theme})" stroke="{border}" stroke-width="1"/>
  <text x="24" y="30" fill="{h_col}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" font-weight="600" letter-spacing="1.2">04 · TOP LANGUAGES</text>
  <text x="826" y="29.5" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.8" letter-spacing="0.6" text-anchor="end">{esc_source}</text>
  <line x1="24" y1="42" x2="826" y2="42" stroke="{divider}" stroke-width="1"/>
  <g clip-path="url(#clip-lw-div-{theme})">
    <rect class="card-sweep" x="24" y="41" width="150" height="2" fill="url(#lw-sweep-{theme})"/>
  </g>

  <!-- Vertical Zone Dividers -->
  <line x1="244" y1="56" x2="244" y2="196" stroke="{divider}" stroke-width="1"/>
  <line x1="442" y1="56" x2="442" y2="196" stroke="{divider}" stroke-width="1"/>

  <!-- Zone 1: Animated Donut Gauge Wheel -->
  <circle cx="{cx}" cy="{cy}" r="64" fill="none" stroke="{tick_col}" stroke-opacity="0.28" stroke-width="1.2" stroke-dasharray="2 5"/>
  <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{track}" stroke-width="{sw}"/>
{arcs_block}
  <text x="{cx}" y="{cy - 2}" fill="{title_fg}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="18" font-weight="700" text-anchor="middle">{center_pct_text}</text>
  <text x="{cx}" y="{cy + 16}" fill="{muted}" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif" font-size="10.4" font-weight="500" text-anchor="middle">{center_lang_text}</text>

  <!-- Zone 2: 10x10 Pixel Waffle Matrix (1 square = 1%) -->
  <g>
{waffle_block}
  </g>
  <text x="343" y="187" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.8" text-anchor="middle">1 square = 1%</text>

  <!-- Zone 3: 6-Row 16-LED Telemetry Bars -->
  <g>
{telemetry_block}
  </g>
</svg>
'''


def build_cwo_companion_svg(
    items: list[dict],
    profile: dict,
    langs: list[tuple[str, float]],
    theme: str,
) -> str:
    is_dark = theme == "dark"
    card_s0 = "#0D1117" if is_dark else "#FFFFFF"
    card_s1 = "#111827" if is_dark else "#F8FAFC"
    border = "#30363D" if is_dark else "#D0D7DE"
    divider = "#21262D" if is_dark else "#E2E8F0"
    track = "#161B22" if is_dark else "#E2E8F0"
    title_fg = "#F0F6FC" if is_dark else "#0F172A"
    sub_fg = "#8B949E" if is_dark else "#475569"
    muted = "#8B949E" if is_dark else "#64748B"

    h_cwo = "#34D399" if is_dark else "#059669"
    h_pet = "#38BDF8" if is_dark else "#2563EB"
    live_dot = "#3FB950" if is_dark else "#16A34A"
    accent_map = ACCENT_MAP_DARK if is_dark else ACCENT_MAP_LIGHT

    # Companion palette
    bot_shell = "#1E293B" if is_dark else "#E2E8F0"
    bot_shell_inner = "#334155" if is_dark else "#CBD5E1"
    bot_stroke = "#38BDF8" if is_dark else "#2563EB"
    visor_bg = "#070B14" if is_dark else "#0F172A"
    eye_col = "#38BDF8"
    core_col = "#818CF8" if is_dark else "#4F46E5"
    ear_inner = "#38BDF8" if is_dark else "#2563EB"
    bubble_bg = "#161B22" if is_dark else "#F1F5F9"
    bubble_stroke = "#30363D" if is_dark else "#CBD5E1"
    shadow_col = "#38BDF8" if is_dark else "#64748B"
    shadow_op = "0.22" if is_dark else "0.2"
    spark_col = "#818CF8" if is_dark else "#4F46E5"

    # Left card: 01 · CURRENTLY WORKING ON (x=0.5..534.5, inner width=486px)
    items_xml: list[str] = []
    shown_items = items[:3]
    led_count = 24
    led_w = 17.5
    led_gap = 2.8
    led_h = 4.8

    for idx, item in enumerate(shown_items):
        iy = 56 + idx * 66
        title = html.escape(truncate(str(item.get("title", "Project")), 36), quote=True)
        repo = html.escape(truncate(str(item.get("repo", "")), 56), quote=True)
        desc = html.escape(truncate(str(item.get("description", "")), 68), quote=True)
        status = html.escape(str(item.get("status", "ACTIVE")).upper()[:12], quote=True)
        accent_key = str(item.get("accent", "cyan")).lower()
        acc_fg, acc_dim = accent_map.get(accent_key, accent_map["cyan"])
        try:
            progress = max(0, min(100, int(item.get("progress", 70))))
        except (TypeError, ValueError):
            progress = 70

        filled_count = int(round((progress / 100.0) * led_count))
        led_fill = acc_fg if is_dark else acc_dim
        led_rects: list[str] = []
        for b in range(led_count):
            bx = b * (led_w + led_gap)
            if b < filled_count:
                l_delay = idx * 0.22 + b * 0.04
                led_rects.append(
                    f'      <rect class="led" x="{bx:.1f}" y="46.2" width="{led_w:.1f}" height="{led_h:.1f}" rx="1.5" '
                    f'fill="{led_fill}" style="animation-delay:{l_delay:.2f}s"/>'
                )
            else:
                led_rects.append(
                    f'      <rect x="{bx:.1f}" y="46.2" width="{led_w:.1f}" height="{led_h:.1f}" rx="1.5" fill="{track}"/>'
                )

        pill_w = max(48, len(status) * 6 + 16)
        pill_x = 484 - pill_w
        pill_cx = pill_x + pill_w / 2.0
        div_xml = (
            f'    <line x1="0" y1="56.5" x2="484" y2="56.5" stroke="{divider}" stroke-width="1"/>\n'
            if idx < len(shown_items) - 1
            else ""
        )
        leds_block = "\n".join(led_rects)
        items_xml.append(
            f'  <g transform="translate(24, {iy})">\n'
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
    items_block = "\n\n".join(items_xml)

    # Right card: 02 · COMPANION (BIT-07)
    contribs = int(profile.get("contributions", 0))
    lv = int(profile.get("lv", max(1, contribs // 10)))
    xp_pct = 100 if (contribs > 0 and contribs % 10 == 0) else (contribs % 10) * 10
    top_lang = langs[0][0] if langs else "Python"
    speech = html.escape(truncate(f"{contribs} commits · {top_lang} mode!", 32), quote=True)

    xp_led_count = 16
    xp_w = 13.5
    xp_gap = 2.6
    xp_filled = int(round((xp_pct / 100.0) * xp_led_count))
    xp_leds: list[str] = []
    for b in range(xp_led_count):
        bx = 572 + b * (xp_w + xp_gap)
        if b < xp_filled:
            x_col = h_pet if b < 11 else core_col
            xp_leds.append(
                f'    <rect class="led" x="{bx:.1f}" y="234" width="{xp_w:.1f}" height="5.2" rx="1.5" '
                f'fill="{x_col}" style="animation-delay:{b * 0.05:.2f}s"/>'
            )
        else:
            xp_leds.append(
                f'    <rect x="{bx:.1f}" y="234" width="{xp_w:.1f}" height="5.2" rx="1.5" fill="{track}"/>'
            )
    xp_leds_block = "\n".join(xp_leds)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="850" height="264" viewBox="0 0 850 264" fill="none" role="img" aria-labelledby="title desc">
  <title id="title">Currently Working On and Coding Companion BIT-07</title>
  <desc id="desc">Active projects with segmented LED progress bars alongside live animated pixel-art companion BIT-07.</desc>
  <style><![CDATA[
    @keyframes pulseRing {{
      0% {{ transform: scale(1); opacity: 0.7; }}
      75%, 100% {{ transform: scale(2.4); opacity: 0; }}
    }}
    @keyframes ledPulse {{
      0% {{ opacity: 0.2; }}
      12%, 86% {{ opacity: 1; }}
      95%, 100% {{ opacity: 0.2; }}
    }}
    @keyframes cardSweep {{
      0% {{ transform: translateX(-160px); opacity: 0; }}
      10% {{ opacity: 1; }}
      42% {{ transform: translateX(580px); opacity: 0.9; }}
      52%, 100% {{ transform: translateX(580px); opacity: 0; }}
    }}
    @keyframes petFloat {{
      0% {{ transform: translateY(0px); }}
      100% {{ transform: translateY(-5px); }}
    }}
    @keyframes petShadow {{
      0% {{ transform: scaleX(1); opacity: {shadow_op}; }}
      100% {{ transform: scaleX(0.84); opacity: 0.09; }}
    }}
    @keyframes petBlink {{
      0%, 88%, 94%, 100% {{ transform: scaleY(1); }}
      91% {{ transform: scaleY(0.1); }}
    }}
    @keyframes petWave {{
      0%, 100% {{ transform: rotate(0deg); }}
      25% {{ transform: rotate(-16deg); }}
      50% {{ transform: rotate(4deg); }}
      75% {{ transform: rotate(-12deg); }}
    }}
    @keyframes orbPulse {{
      0%, 100% {{ opacity: 0.6; }}
      50% {{ opacity: 1; }}
    }}
    @keyframes sparkDrift {{
      0% {{ transform: translateY(4px); opacity: 0; }}
      35% {{ opacity: 0.9; }}
      100% {{ transform: translateY(-10px); opacity: 0; }}
    }}
    .pulse-ring {{ animation: pulseRing 2.6s ease-out infinite; }}
    .led {{ animation: ledPulse 8s ease-out infinite; }}
    .card-sweep {{ animation: cardSweep 8s ease-in-out infinite; }}
    .pet-float {{ animation: petFloat 3.2s ease-in-out infinite alternate; }}
    .pet-shadow {{ animation: petShadow 3.2s ease-in-out infinite alternate; }}
    .pet-eyes {{ transform-origin: 0px -6px; animation: petBlink 4.2s ease-in-out infinite; }}
    .pet-paw {{ transform-origin: 18px 22px; animation: petWave 2.8s ease-in-out infinite; }}
    .orb {{ animation: orbPulse 1.8s ease-in-out infinite; }}
    .spark-1 {{ animation: sparkDrift 3.6s ease-in-out infinite; }}
    .spark-2 {{ animation: sparkDrift 4.2s ease-in-out 1.1s infinite; }}
    .spark-3 {{ animation: sparkDrift 3.8s ease-in-out 2.0s infinite; }}
    @media (prefers-reduced-motion: reduce) {{
      .pulse-ring, .led, .card-sweep, .pet-float, .pet-shadow, .pet-eyes, .pet-paw, .orb, .spark-1, .spark-2, .spark-3 {{
        animation: none !important;
      }}
      .led {{ opacity: 1 !important; }}
      .card-sweep, .spark-1, .spark-2, .spark-3 {{ opacity: 0 !important; }}
    }}
  ]]></style>
  <defs>
    <linearGradient id="cwo-bg-l-{theme}" x1="0" y1="0" x2="534" y2="264" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{card_s0}"/>
      <stop offset="100%" stop-color="{card_s1}"/>
    </linearGradient>
    <linearGradient id="cwo-bg-r-{theme}" x1="550" y1="0" x2="850" y2="264" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{card_s0}"/>
      <stop offset="100%" stop-color="{card_s1}"/>
    </linearGradient>
    <linearGradient id="cwo-sw-em-{theme}" x1="0" y1="0" x2="140" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{h_cwo}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{h_cwo}" stop-opacity="{"0.85" if is_dark else "0.55"}"/>
      <stop offset="100%" stop-color="{h_cwo}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="cwo-sw-cy-{theme}" x1="0" y1="0" x2="120" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{h_pet}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{h_pet}" stop-opacity="{"0.85" if is_dark else "0.55"}"/>
      <stop offset="100%" stop-color="{h_pet}" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="pet-glow-{theme}" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{h_pet}" stop-opacity="{"0.16" if is_dark else "0.1"}"/>
      <stop offset="100%" stop-color="{h_pet}" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="clip-cwo-l-{theme}"><rect x="24" y="40.5" width="484" height="3"/></clipPath>
    <clipPath id="clip-cwo-r-{theme}"><rect x="572" y="40.5" width="256" height="3"/></clipPath>
  </defs>

  <!-- LEFT CARD: 01 · CURRENTLY WORKING ON -->
  <rect x="0.5" y="0.5" width="534" height="263" rx="14" fill="url(#cwo-bg-l-{theme})" stroke="{border}" stroke-width="1"/>
  <text x="24" y="30" fill="{h_cwo}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" font-weight="600" letter-spacing="1.2">01 · CURRENTLY WORKING ON</text>
  <g transform="translate(460, 26)">
    <circle class="pulse-ring" cx="0" cy="0" r="3" fill="none" stroke="{live_dot}" stroke-width="1.2"/>
    <circle cx="0" cy="0" r="3" fill="{live_dot}"/>
  </g>
  <text x="469" y="29.5" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.8" letter-spacing="0.6">ACTIVE</text>
  <line x1="24" y1="42" x2="508" y2="42" stroke="{divider}" stroke-width="1"/>
  <g clip-path="url(#clip-cwo-l-{theme})">
    <rect class="card-sweep" x="24" y="41" width="140" height="2" fill="url(#cwo-sw-em-{theme})"/>
  </g>

{items_block}

  <!-- RIGHT CARD: 02 · COMPANION (BIT-07) -->
  <rect x="550.5" y="0.5" width="299" height="263" rx="14" fill="url(#cwo-bg-r-{theme})" stroke="{border}" stroke-width="1"/>
  <text x="572" y="30" fill="{h_pet}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" font-weight="600" letter-spacing="1.2">02 · COMPANION</text>
  <g transform="translate(778, 26)">
    <circle class="pulse-ring" cx="0" cy="0" r="3" fill="none" stroke="{live_dot}" stroke-width="1.2"/>
    <circle cx="0" cy="0" r="3" fill="{live_dot}"/>
  </g>
  <text x="787" y="29.5" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.8" letter-spacing="0.6">ONLINE</text>
  <line x1="572" y1="42" x2="828" y2="42" stroke="{divider}" stroke-width="1"/>
  <g clip-path="url(#clip-cwo-r-{theme})">
    <rect class="card-sweep" x="572" y="41" width="120" height="2" fill="url(#cwo-sw-cy-{theme})" style="animation-delay:0.9s"/>
  </g>

  <!-- Live Dynamic Speech Bubble -->
  <rect x="580" y="52" width="240" height="24" rx="12" fill="{bubble_bg}" stroke="{bubble_stroke}" stroke-width="1"/>
  <polygon points="695,75.5 705,75.5 700,82" fill="{bubble_bg}" stroke="{bubble_stroke}" stroke-width="1" stroke-linejoin="round"/>
  <rect x="694" y="73.5" width="12" height="3" fill="{bubble_bg}"/>
  <text x="700" y="67.5" fill="{title_fg}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="9.5" font-weight="600" text-anchor="middle">{speech}</text>

  <!-- Ambient Halo & Synced Shadow -->
  <ellipse cx="700" cy="134" rx="56" ry="44" fill="url(#pet-glow-{theme})"/>
  <g transform="translate(700, 180)">
    <ellipse class="pet-shadow" cx="0" cy="0" rx="26" ry="4" fill="{shadow_col}"/>
  </g>

  <!-- Floating Pixel Sparkles -->
  <text class="spark-1" x="644" y="122" fill="{h_pet}" font-size="11" font-family="ui-monospace, monospace">✦</text>
  <text class="spark-2" x="748" y="114" fill="{spark_col}" font-size="9.5" font-weight="700" font-family="ui-monospace, monospace">&lt;/&gt;</text>
  <rect class="spark-3" x="746" y="152" width="4" height="4" rx="1" fill="{h_cwo}"/>

  <!-- BIT-07 Pixel-Art Cyber-Cat/Bot Companion -->
  <g class="pet-float">
    <g transform="translate(700, 130)">
      <!-- Antenna -->
      <line x1="0" y1="-24" x2="0" y2="-34" stroke="{bot_stroke}" stroke-width="2" stroke-linecap="round"/>
      <circle class="orb" cx="0" cy="-36.5" r="4.8" fill="{h_cwo}" fill-opacity="0.28"/>
      <circle class="orb" cx="0" cy="-36.5" r="2.8" fill="{live_dot}"/>

      <!-- Twin Cyber Cat-Ears -->
      <polygon points="-24,-21 -19,-36 -8,-23" fill="{bot_shell}" stroke="{bot_stroke}" stroke-width="1.4" stroke-linejoin="round"/>
      <polygon points="-20,-22 -18,-30 -12,-23" fill="{ear_inner}" fill-opacity="0.75"/>
      <polygon points="24,-21 19,-36 8,-23" fill="{bot_shell}" stroke="{bot_stroke}" stroke-width="1.4" stroke-linejoin="round"/>
      <polygon points="20,-22 18,-30 12,-23" fill="{ear_inner}" fill-opacity="0.75"/>

      <!-- Left & Right Tiny Legs -->
      <rect x="-13" y="36" width="8" height="6" rx="2" fill="{bot_shell_inner}" stroke="{bot_stroke}" stroke-width="1"/>
      <rect x="5" y="36" width="8" height="6" rx="2" fill="{bot_shell_inner}" stroke="{bot_stroke}" stroke-width="1"/>

      <!-- Waving Right Cyber Paw -->
      <g class="pet-paw">
        <rect x="17" y="19" width="11" height="7" rx="3.5" fill="{bot_shell}" stroke="{bot_stroke}" stroke-width="1.2"/>
        <circle cx="26" cy="22.5" r="2.2" fill="{eye_col}"/>
      </g>
      <!-- Left Resting Paw -->
      <rect x="-26" y="21" width="9" height="7" rx="3.5" fill="{bot_shell}" stroke="{bot_stroke}" stroke-width="1.2"/>

      <!-- Compact Body -->
      <rect x="-18" y="15" width="36" height="22" rx="7" fill="{bot_shell}" stroke="{bot_stroke}" stroke-width="1.4"/>
      <rect x="-6" y="21" width="12" height="10" rx="2.5" fill="{visor_bg}"/>
      <rect class="orb" x="-3.5" y="23.5" width="7" height="5" rx="1.2" fill="{core_col}"/>

      <!-- Head Chassis -->
      <rect x="-27" y="-24" width="54" height="38" rx="9" fill="{bot_shell}" stroke="{bot_stroke}" stroke-width="1.6"/>
      <rect x="-21" y="-18" width="42" height="26" rx="5" fill="{visor_bg}"/>

      <!-- Blinking Glowing Cyan Visor Eyes -->
      <g class="pet-eyes">
        <rect x="-13" y="-11" width="7.5" height="9.5" rx="2.5" fill="{eye_col}"/>
        <rect x="-11.5" y="-9.5" width="2.5" height="2.5" rx="0.8" fill="#FFFFFF" fill-opacity="0.9"/>
        <rect x="5.5" y="-11" width="7.5" height="9.5" rx="2.5" fill="{eye_col}"/>
        <rect x="7" y="-9.5" width="2.5" height="2.5" rx="0.8" fill="#FFFFFF" fill-opacity="0.9"/>
      </g>

      <!-- Tiny Pixel Smile & Cheek Sensors -->
      <rect x="-4" y="2.5" width="8" height="2" rx="1" fill="{eye_col}" fill-opacity="0.85"/>
      <rect x="-17" y="1.5" width="3.5" height="2.2" rx="1" fill="{core_col}" fill-opacity="0.7"/>
      <rect x="13.5" y="1.5" width="3.5" height="2.2" rx="1" fill="{core_col}" fill-opacity="0.7"/>
    </g>
  </g>

  <!-- Retro Companion HUD -->
  <line x1="572" y1="190" x2="828" y2="190" stroke="{divider}" stroke-width="1"/>
  <text x="572" y="208" fill="{title_fg}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="11.2" font-weight="700" letter-spacing="0.4">BIT-07</text>
  <text x="828" y="208" fill="{h_cwo}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.8" font-weight="600" letter-spacing="0.4" text-anchor="end">MOOD: FOCUSED</text>

  <text x="572" y="226" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="9">LV {lv} → LV {lv + 1}</text>
  <text x="828" y="226" fill="{h_pet}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="9" font-weight="600" text-anchor="end">{xp_pct}% XP</text>

  <g>
{xp_leds_block}
  </g>
</svg>
'''


def theme_and_wrap_snake_svg(raw_svg: str, theme: str) -> str:
    """Re-theme Platane/snk SVG variables and frame inside an 850x236 Bento Studio 05 card."""
    if 'id="bento-snake-frame"' in raw_svg:
        return raw_svg

    is_dark = theme == "dark"
    vb_match = re.search(r'viewBox="([^"]+)"', raw_svg)
    inner_vb = html.escape(vb_match.group(1), quote=True) if vb_match else "-16 -32 880 192"

    style_match = re.search(r"<style[^>]*>(.*?)</style>", raw_svg, re.DOTALL)
    if not style_match:
        raise ValueError("Snake SVG is missing a <style> block.")
    snake_css = style_match.group(1)

    if is_dark:
        new_root = (
            ":root{--cb:#30363D80;--cs:#38BDF8;--ce:#161B22;"
            "--c0:#161B22;--c1:#172554;--c2:#1E3A8A;--c3:#4F46E5;--c4:#818CF8}"
        )
        card_s0, card_s1 = "#0D1117", "#111827"
        border, divider = "#30363D", "#21262D"
        h_col, muted = "#818CF8", "#8B949E"
        live_dot = "#3FB950"
        sweep_op = "0.85"
    else:
        new_root = (
            ":root{--cb:#CBD5E188;--cs:#0284C7;--ce:#E2E8F0;"
            "--c0:#E2E8F0;--c1:#DBEAFE;--c2:#93C5FD;--c3:#4F46E5;--c4:#312E81}"
        )
        card_s0, card_s1 = "#FFFFFF", "#F8FAFC"
        border, divider = "#D0D7DE", "#E2E8F0"
        h_col, muted = "#4F46E5", "#64748B"
        live_dot = "#16A34A"
        sweep_op = "0.55"

    snake_css, replaced = re.subn(r":root\{[^}]+\}", new_root, snake_css, count=1)
    if replaced != 1:
        raise ValueError("Snake SVG CSS is missing a :root{...} variable block.")

    inner_body = re.sub(r"^\s*<svg[^>]*>", "", raw_svg, count=1)
    inner_body = re.sub(r"</svg>\s*$", "", inner_body, count=1)
    inner_body = re.sub(r"<style[^>]*>.*?</style>", "", inner_body, flags=re.DOTALL)
    inner_body = re.sub(r"<desc[^>]*>.*?</desc>", "", inner_body, flags=re.DOTALL)
    inner_body = inner_body.strip()

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="850" height="236" viewBox="0 0 850 236" fill="none" role="img" aria-labelledby="title desc" id="bento-snake-frame">
  <title id="title">Contribution Snake</title>
  <desc id="desc">Live 365-day GitHub contribution graph animated snake in Bento Studio theme.</desc>
  <style><![CDATA[
    @keyframes snkPulseRing {{
      0% {{ transform: scale(1); opacity: 0.7; }}
      75%, 100% {{ transform: scale(2.4); opacity: 0; }}
    }}
    @keyframes snkSweep {{
      0% {{ transform: translateX(-160px); opacity: 0; }}
      10% {{ opacity: 1; }}
      42% {{ transform: translateX(880px); opacity: 0.9; }}
      52%, 100% {{ transform: translateX(880px); opacity: 0; }}
    }}
    .snk-pulse-ring {{ animation: snkPulseRing 2.6s ease-out infinite; }}
    .snk-sweep {{ animation: snkSweep 8s ease-in-out infinite; }}
    {snake_css}
    @media (prefers-reduced-motion: reduce) {{
      .snk-pulse-ring, .snk-sweep, .c, .s, .u {{
        animation: none !important;
      }}
      .snk-sweep {{
        opacity: 0 !important;
      }}
    }}
  ]]></style>
  <defs>
    <linearGradient id="snk-bg-{theme}" x1="0" y1="0" x2="850" y2="236" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{card_s0}"/>
      <stop offset="100%" stop-color="{card_s1}"/>
    </linearGradient>
    <linearGradient id="snk-sweep-{theme}" x1="0" y1="0" x2="150" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{h_col}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{h_col}" stop-opacity="{sweep_op}"/>
      <stop offset="100%" stop-color="{h_col}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="clip-snk-div-{theme}">
      <rect x="24" y="40.5" width="802" height="3"/>
    </clipPath>
  </defs>

  <rect x="0.5" y="0.5" width="849" height="235" rx="14" fill="url(#snk-bg-{theme})" stroke="{border}" stroke-width="1"/>
  <text x="24" y="30" fill="{h_col}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="10.5" font-weight="600" letter-spacing="1.2">05 · CONTRIBUTION SNAKE</text>
  <g transform="translate(722, 26)">
    <circle class="snk-pulse-ring" cx="0" cy="0" r="3" fill="none" stroke="{live_dot}" stroke-width="1.2"/>
    <circle cx="0" cy="0" r="3" fill="{live_dot}"/>
  </g>
  <text x="731" y="29.5" fill="{muted}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="8.8" letter-spacing="0.6">LIVE · 365 DAYS</text>
  <line x1="24" y1="42" x2="826" y2="42" stroke="{divider}" stroke-width="1"/>
  <g clip-path="url(#clip-snk-div-{theme})">
    <rect class="snk-sweep" x="24" y="41" width="150" height="2" fill="url(#snk-sweep-{theme})"/>
  </g>

  <svg x="9" y="42" width="832" height="181.5" viewBox="{inner_vb}">
    {inner_body}
  </svg>
</svg>
'''


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Bento Studio live SVGs.")
    parser.add_argument("--user", default="HilmiCanUrlu", help="GitHub username")
    parser.add_argument("--config", default="currently-working.json", help="Path to JSON config")
    parser.add_argument("--avatar", default="assets/avatar-transparent.png", help="Optional local transparent avatar PNG")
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

    profile_data = fetch_profile_card_data(args.user, token, repos)
    avatar_local = Path(args.avatar)
    if avatar_local.exists():
        raw_png = avatar_local.read_bytes()
        profile_data["avatar_data_uri"] = f"data:image/png;base64,{base64.b64encode(raw_png).decode('ascii')}"
        print(f"Using local transparent avatar: {avatar_local} ({len(raw_png)} bytes)")

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for theme in ("dark", "light"):
        langs_out = out_dir / f"langs-wide-{theme}.svg"
        langs_out.write_text(build_langs_wide_svg(langs, source_label, theme), encoding="utf-8")
        print(f"Wrote {langs_out} ({langs_out.stat().st_size} bytes)")

        card_out = out_dir / f"card-{theme}.svg"
        card_out.write_text(build_trading_card_svg(profile_data, langs, theme), encoding="utf-8")
        print(f"Wrote {card_out} ({card_out.stat().st_size} bytes)")

        cwo_out = out_dir / f"cwo-companion-{theme}.svg"
        cwo_out.write_text(build_cwo_companion_svg(items, profile_data, langs, theme), encoding="utf-8")
        print(f"Wrote {cwo_out} ({cwo_out.stat().st_size} bytes)")

    snake_targets = (
        ("github-contribution-grid-snake-dark.svg", "dark"),
        ("github-contribution-grid-snake.svg", "light"),
    )
    for filename, theme in snake_targets:
        snake_path = out_dir / filename
        if snake_path.exists():
            raw_svg = snake_path.read_text(encoding="utf-8")
            themed_svg = theme_and_wrap_snake_svg(raw_svg, theme)
            snake_path.write_text(themed_svg, encoding="utf-8")
            print(f"Themed {snake_path} ({snake_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
