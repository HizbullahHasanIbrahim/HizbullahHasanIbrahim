#!/usr/bin/env python3
"""Generate Light and Dark GitHub stats Bento Grid SVGs in Apple Liquid Glass style."""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "HizbullahHasanIbrahim")
REPO_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = REPO_ROOT / "assets"

SANS_FONT = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Noto Sans", Helvetica, Arial, sans-serif'
MONO_FONT = 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "DejaVu Sans Mono", monospace'

THEMES: dict[str, dict[str, object]] = {
    "dark": {
        "shell_bg": "#071120",
        "tint_col": "#08101E",
        "tint_center": "0.44",
        "tint_mid": "0.32",
        "tint_edge": "0.26",
        "rim_top": "0.90",
        "rim_mid": "0.18",
        "rim_bot": "0.75",
        "men_a": "0.32",
        "men_b": "0.14",
        "men_c": "0.10",
        "men_d": "0.24",
        "shadow_show": False,
        "blob_1": ("#0EA5E9", "0.52"),
        "blob_2": ("#2563EB", "0.60"),
        "blob_3": ("#E11D48", "0.34"),
        "blob_4": ("#E2E8F0", "0.24"),
        "text_primary": "#FFFFFF",
        "text_secondary": "#E2E8F0",
        "text_muted": "#E2E8F0",
        "text_muted_op": "0.82",
        "accent": "#38BDF8",
        "accent_text": "#BAE6FD",
        "curve_lip": "#FFFFFF",
        "curve_lip_op": "0.65",
        "area_opacity": "0.28",
        "glint_color": "#FFFFFF",
        "glint_op": "0.34",
        "bar_track": "#FFFFFF",
        "bar_track_op": "0.16",
        "chip_tint": "#08101E",
        "chip_op": "0.36",
        "other_lang": "#94A3B8",
        "lang_colors": {
            "TypeScript": "#38BDF8",
            "PHP": "#818CF8",
            "JavaScript": "#FBBF24",
            "Blade": "#FB7185",
            "CSS": "#A78BFA",
            "Astro": "#FB923C",
            "Vue": "#60A5FA",
            "HTML": "#F43F5E",
            "Python": "#60A5FA",
        },
    },
    "light": {
        "shell_bg": "#DCEEFF",
        "tint_col": "#FFFFFF",
        "tint_center": "0.44",
        "tint_mid": "0.30",
        "tint_edge": "0.24",
        "rim_top": "0.95",
        "rim_mid": "0.28",
        "rim_bot": "0.82",
        "men_a": "0.72",
        "men_b": "0.32",
        "men_c": "0.24",
        "men_d": "0.55",
        "shadow_show": True,
        "blob_1": ("#38BDF8", "0.56"),
        "blob_2": ("#3B82F6", "0.45"),
        "blob_3": ("#FB7185", "0.34"),
        "blob_4": ("#FFFFFF", "0.80"),
        "text_primary": "#0B1324",
        "text_secondary": "#1E293B",
        "text_muted": "#334155",
        "text_muted_op": "1",
        "accent": "#0284C7",
        "accent_text": "#075985",
        "curve_lip": "#FFFFFF",
        "curve_lip_op": "0.88",
        "area_opacity": "0.24",
        "glint_color": "#FFFFFF",
        "glint_op": "0.55",
        "bar_track": "#0B1324",
        "bar_track_op": "0.10",
        "chip_tint": "#FFFFFF",
        "chip_op": "0.42",
        "other_lang": "#64748B",
        "lang_colors": {
            "TypeScript": "#0284C7",
            "PHP": "#4F46E5",
            "JavaScript": "#D97706",
            "Blade": "#E11D48",
            "CSS": "#7C3AED",
            "Astro": "#EA580C",
            "Vue": "#2563EB",
            "HTML": "#DC2626",
            "Python": "#2563EB",
        },
    },
}

GRAPHQL_QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    followers { totalCount }
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        name
        stargazerCount
        forkCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalRepositoriesWithContributedCommits
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
          }
        }
      }
    }
  }
}
"""


def resolve_token() -> str | None:
    """Return a GitHub token from environment variables or local gh CLI if available."""
    for env_key in ("GH_TOKEN", "GITHUB_TOKEN"):
        value = os.environ.get(env_key, "").strip()
        if value:
            return value
    try:
        token = subprocess.check_output(
            ["gh", "auth", "token"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).strip()
        return token or None
    except Exception:
        return None


def http_json(
    url: str,
    *,
    method: str = "GET",
    payload: dict | None = None,
    token: str | None = None,
) -> dict | list:
    """Perform a JSON HTTP request against the GitHub API."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "HizbullahHasanIbrahim-profile-stats",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def fetch_via_graphql(username: str, token: str) -> dict:
    """Fetch profile statistics, 52-week calendar counts, and language bytes via GraphQL."""
    cursor = None
    repo_nodes: list[dict] = []
    user_meta: dict | None = None

    while True:
        res = http_json(
            "https://api.github.com/graphql",
            method="POST",
            payload={"query": GRAPHQL_QUERY, "variables": {"login": username, "cursor": cursor}},
            token=token,
        )
        if "errors" in res:
            raise RuntimeError(f"GraphQL error: {res['errors']}")
        user = res["data"]["user"]
        if user is None:
            raise RuntimeError(f"GitHub user '{username}' not found")
        user_meta = user
        repo_nodes.extend(user["repositories"]["nodes"])
        page_info = user["repositories"]["pageInfo"]
        if not page_info["hasNextPage"]:
            break
        cursor = page_info["endCursor"]

    assert user_meta is not None
    lang_bytes: dict[str, int] = defaultdict(int)
    lang_colors: dict[str, str] = {}
    lang_repo_count = 0
    total_stars = 0
    total_forks = 0

    for repo in repo_nodes:
        total_stars += int(repo.get("stargazerCount", 0))
        total_forks += int(repo.get("forkCount", 0))
        edges = repo.get("languages", {}).get("edges", [])
        if edges:
            lang_repo_count += 1
        for edge in edges:
            name = edge["node"]["name"]
            color = edge["node"].get("color") or "#94A3B8"
            lang_bytes[name] += int(edge["size"])
            lang_colors[name] = color

    cc = user_meta["contributionsCollection"]
    cal = cc["contributionCalendar"]
    weekly_counts = [
        sum(int(day["contributionCount"]) for day in week["contributionDays"])
        for week in cal.get("weeks", [])
    ][-52:]

    return {
        "total_contributions": int(cal["totalContributions"]),
        "commits_12m": int(cc["totalCommitContributions"]),
        "prs_12m": int(cc["totalPullRequestContributions"]),
        "contributed_repos": int(cc["totalRepositoriesWithContributedCommits"]),
        "public_repos": int(user_meta["repositories"]["totalCount"]),
        "total_stars": total_stars,
        "total_forks": total_forks,
        "followers": int(user_meta["followers"]["totalCount"]),
        "lang_repo_count": lang_repo_count,
        "lang_bytes": dict(lang_bytes),
        "lang_colors": lang_colors,
        "weekly_counts": weekly_counts,
    }


def fetch_via_rest(username: str) -> dict:
    """Fallback public REST API collector when no auth token is available."""
    user = http_json(f"https://api.github.com/users/{urllib.parse.quote(username)}")
    repos: list[dict] = []
    page = 1
    while True:
        batch = http_json(
            f"https://api.github.com/users/{urllib.parse.quote(username)}/repos?per_page=100&type=owner&page={page}"
        )
        if not batch:
            break
        repos.extend(r for r in batch if not r.get("fork"))
        if len(batch) < 100:
            break
        page += 1

    lang_bytes: dict[str, int] = defaultdict(int)
    lang_colors: dict[str, str] = {}
    lang_repo_count = 0
    total_stars = 0
    total_forks = 0

    for repo in repos:
        total_stars += int(repo.get("stargazers_count", 0))
        total_forks += int(repo.get("forks_count", 0))
        try:
            langs = http_json(repo["languages_url"])
        except urllib.error.HTTPError:
            langs = {}
        if langs:
            lang_repo_count += 1
        for name, size in langs.items():
            lang_bytes[name] += int(size)
            lang_colors[name] = "#94A3B8"

    now = dt.datetime.now(dt.timezone.utc)
    since_date = (now - dt.timedelta(days=365)).strftime("%Y-%m-%d")
    commits_12m = 0
    prs_12m = 0
    try:
        commit_q = urllib.parse.quote(f"author:{username} committer-date:>={since_date}")
        commit_search = http_json(f"https://api.github.com/search/commits?q={commit_q}&per_page=1")
        commits_12m = int(commit_search.get("total_count", 0))
    except Exception:
        pass
    try:
        pr_q = urllib.parse.quote(f"type:pr author:{username} created:>={since_date}")
        pr_search = http_json(f"https://api.github.com/search/issues?q={pr_q}&per_page=1")
        prs_12m = int(pr_search.get("total_count", 0))
    except Exception:
        pass

    weekly_counts = [0] * 52
    try:
        events = http_json(
            f"https://api.github.com/users/{urllib.parse.quote(username)}/events/public?per_page=100"
        )
        for ev in events:
            created = ev.get("created_at")
            if not created:
                continue
            ev_dt = dt.datetime.fromisoformat(created.replace("Z", "+00:00"))
            weeks_ago = (now - ev_dt).days // 7
            if 0 <= weeks_ago < 52:
                ev_type = ev.get("type")
                if ev_type == "PushEvent":
                    weekly_counts[51 - weeks_ago] += max(1, int(ev.get("payload", {}).get("size", 1)))
                elif ev_type in ("PullRequestEvent", "CreateEvent"):
                    weekly_counts[51 - weeks_ago] += 1
    except Exception:
        pass

    return {
        "total_contributions": commits_12m + prs_12m,
        "commits_12m": commits_12m,
        "prs_12m": prs_12m,
        "contributed_repos": lang_repo_count,
        "public_repos": len(repos),
        "total_stars": total_stars,
        "total_forks": total_forks,
        "followers": int(user.get("followers", 0)),
        "lang_repo_count": lang_repo_count,
        "lang_bytes": dict(lang_bytes),
        "lang_colors": lang_colors,
        "weekly_counts": weekly_counts,
    }


def collect_stats(username: str) -> dict:
    """Collect GitHub profile stats, preferring GraphQL when a token exists."""
    token = resolve_token()
    if token:
        return fetch_via_graphql(username, token)
    return fetch_via_rest(username)


def compute_language_segments(
    lang_bytes: dict[str, int],
    lang_colors: dict[str, str],
    theme: dict[str, object],
    max_items: int = 6,
) -> list[dict]:
    """Summarize top languages (up to 5 + Other) totaling exactly 100.0%."""
    total = sum(lang_bytes.values())
    if total <= 0:
        return []

    sorted_langs = sorted(lang_bytes.items(), key=lambda kv: (-kv[1], kv[0]))
    palette: dict[str, str] = theme["lang_colors"]  # type: ignore[assignment]

    if len(sorted_langs) > max_items:
        top = sorted_langs[: max_items - 1]
        other_size = sum(size for _, size in sorted_langs[max_items - 1 :])
        items = [
            (name, size, palette.get(name, lang_colors.get(name, str(theme["other_lang"]))))
            for name, size in top
        ]
        if other_size > 0:
            items.append(("Other", other_size, str(theme["other_lang"])))
    else:
        items = [
            (name, size, palette.get(name, lang_colors.get(name, str(theme["other_lang"]))))
            for name, size in sorted_langs
        ]

    raw = [(name, size, color, (size / total) * 100.0) for name, size, color in items]
    tenths = [int(item[3] * 10) for item in raw]
    remainder = 1000 - sum(tenths)
    order = sorted(range(len(raw)), key=lambda i: (raw[i][3] * 10) - tenths[i], reverse=True)
    for i in order[: max(0, remainder)]:
        tenths[i] += 1

    return [
        {
            "name": raw[i][0],
            "pct": raw[i][3],
            "label_pct": tenths[i] / 10.0,
            "color": raw[i][2],
        }
        for i in range(len(raw))
    ]


def build_odometer_svg(
    formatted_value: str,
    prefix_id: str,
    x_start: float,
    baseline_y: float,
    fill_color: str,
    base_delay_ms: int,
) -> tuple[list[str], list[str], float]:
    """Build vertical mechanical odometer columns ending inline at the real digit."""
    step_h = 40
    digit_w = 21.0
    comma_w = 9.0
    clip_defs: list[str] = []
    elements: list[str] = []
    cursor_x = x_start
    digit_idx = 0

    for ch in formatted_value:
        if ch.isdigit():
            target = int(ch)
            strip_digits = [(target - 6 + k) % 10 for k in range(7)]
            clip_id = f"{prefix_id}-clip-{digit_idx}"
            clip_defs.append(
                f'    <clipPath id="{clip_id}">'
                f'<rect x="{cursor_x - 1:.1f}" y="{baseline_y - 32:.1f}" width="{digit_w + 2:.1f}" height="{step_h:.1f}" />'
                f"</clipPath>"
            )
            dur_ms = 1360 + min(digit_idx, 3) * 120
            delay_ms = base_delay_ms + digit_idx * 110
            elements.append(f'  <g clip-path="url(#{clip_id})">')
            elements.append(
                f'    <g class="odo-col" style="animation: odo-roll {dur_ms}ms cubic-bezier(0.16, 1, 0.3, 1) {delay_ms}ms both;">'
            )
            for pos, d in enumerate(strip_digits):
                y_pos = baseline_y - (6 - pos) * step_h
                elements.append(
                    f'      <text x="{cursor_x + digit_w / 2:.1f}" y="{y_pos:.1f}" text-anchor="middle" '
                    f'class="tabular" style="font-variant-numeric: tabular-nums;" '
                    f'font-family=\'{SANS_FONT}\' font-size="34" font-weight="600" '
                    f'fill="{fill_color}">{d}</text>'
                )
            elements.append("    </g>")
            elements.append("  </g>")
            cursor_x += digit_w
            digit_idx += 1
        else:
            elements.append(
                f'  <text x="{cursor_x + comma_w / 2:.1f}" y="{baseline_y:.1f}" text-anchor="middle" '
                f'font-family=\'{SANS_FONT}\' font-size="34" font-weight="600" '
                f'fill="{fill_color}">{html.escape(ch)}</text>'
            )
            cursor_x += comma_w

    return clip_defs, elements, cursor_x


def build_monotone_cubic_paths(
    values: list[int],
    x0: float,
    y_top: float,
    width: float,
    height: float,
) -> tuple[str, str, float, float, float, float, int]:
    """Convert 52 weekly counts into a bounded Fritsch-Carlson monotone cubic Bezier (C) path."""
    y_base = y_top + height
    padded = ([0] * (52 - len(values)) + list(values))[-52:]
    max_val = max(padded) if padded else 0
    if max_val <= 0:
        line_d = (
            f"M {x0:.2f},{y_base:.2f} "
            f"C {x0 + width / 3:.2f},{y_base:.2f} {x0 + 2 * width / 3:.2f},{y_base:.2f} {x0 + width:.2f},{y_base:.2f}"
        )
        area_d = f"{line_d} L {x0 + width:.2f},{y_base:.2f} L {x0:.2f},{y_base:.2f} Z"
        return line_d, area_d, x0 + width, y_base, x0 + width, y_base, 0

    n = len(padded)
    h = width / max(1, n - 1)
    xs = [x0 + i * h for i in range(n)]
    ys = [y_base - (v / max_val) * height for v in padded]

    peak_idx = padded.index(max_val)
    peak_x, peak_y = xs[peak_idx], ys[peak_idx]

    d = [(ys[i + 1] - ys[i]) / h for i in range(n - 1)]
    m = [0.0] * n
    m[0] = d[0]
    m[-1] = d[-1]
    for i in range(1, n - 1):
        m[i] = 0.0 if d[i - 1] * d[i] <= 0.0 else (2.0 * d[i - 1] * d[i]) / (d[i - 1] + d[i])

    for i in range(n - 1):
        if abs(d[i]) < 1e-9:
            m[i] = 0.0
            m[i + 1] = 0.0
        else:
            alpha = m[i] / d[i]
            beta = m[i + 1] / d[i]
            s = math.hypot(alpha, beta)
            if s > 3.0:
                tau = 3.0 / s
                m[i] = tau * alpha * d[i]
                m[i + 1] = tau * beta * d[i]

    segs = [f"M {xs[0]:.2f},{ys[0]:.2f}"]
    for i in range(n - 1):
        cx1 = xs[i] + h / 3.0
        cy1 = max(y_top, min(y_base, ys[i] + (m[i] * h) / 3.0))
        cx2 = xs[i + 1] - h / 3.0
        cy2 = max(y_top, min(y_base, ys[i + 1] - (m[i + 1] * h) / 3.0))
        segs.append(f"C {cx1:.2f},{cy1:.2f} {cx2:.2f},{cy2:.2f} {xs[i + 1]:.2f},{ys[i + 1]:.2f}")

    line_d = " ".join(segs)
    area_d = f"{line_d} L {xs[-1]:.2f},{y_base:.2f} L {xs[0]:.2f},{y_base:.2f} Z"
    return line_d, area_d, xs[-1], ys[-1], peak_x, peak_y, max_val


def render_optical_glass_rect(
    x: float,
    y: float,
    w: float,
    h: float,
    rx: float,
    clip_id: str,
    theme: dict[str, object],
    theme_name: str,
) -> list[str]:
    """Emit 4-layer Apple Liquid Glass rect: refracted <use>, clear tint, meniscus, razor rim."""
    cx = x + w / 2.0
    cy = y + h / 2.0
    out: list[str] = []
    if theme["shadow_show"]:
        out.append(f'    <rect x="{x + 0.5:.1f}" y="{y + 4.5:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" fill="#0B1324" fill-opacity="0.05" />')
        out.append(f'    <rect x="{x + 0.5:.1f}" y="{y + 2.0:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" fill="#0B1324" fill-opacity="0.05" />')

    out.extend([
        f'    <g clip-path="url(#{clip_id})">',
        f'      <g filter="url(#refract-blur-{theme_name})">',
        f'        <use href="#liquid-scene" transform="translate({cx:.1f}, {cy:.1f}) scale(1.08) translate({-cx:.1f}, {-cy:.1f})" />',
        "      </g>",
        f'      <rect x="{x + 0.5:.1f}" y="{y + 0.5:.1f}" width="{w - 1:.1f}" height="{h - 1:.1f}" rx="{rx:.1f}" fill="url(#clear-tint-{theme_name})" />',
        f'      <rect x="{x + 0.5:.1f}" y="{y + 0.5:.1f}" width="{w - 1:.1f}" height="{h - 1:.1f}" rx="{rx:.1f}" fill="none" stroke="url(#meniscus-{theme_name})" stroke-width="9" />',
        "    </g>",
    ])
    if theme_name == "light":
        out.append(f'    <rect x="{x + 0.5:.1f}" y="{y + 0.5:.1f}" width="{w - 1:.1f}" height="{h - 1:.1f}" rx="{rx:.1f}" fill="none" stroke="#0B1324" stroke-opacity="0.08" stroke-width="1" />')
    out.append(f'    <rect x="{x + 0.5:.1f}" y="{y + 0.5:.1f}" width="{w - 1:.1f}" height="{h - 1:.1f}" rx="{rx:.1f}" fill="none" stroke="url(#razor-rim-{theme_name})" stroke-width="1.4" />')
    return out


def format_int(n: int) -> str:
    """Format integer with comma separators."""
    return f"{n:,}"


def render_stats_svg(stats: dict, theme_name: str) -> str:
    """Render a 740x368 Apple-style Liquid Glass Bento Grid SVG."""
    t = THEMES[theme_name]
    langs = compute_language_segments(stats["lang_bytes"], stats["lang_colors"], t)

    contrib_str = format_int(stats["total_contributions"])
    repos_str = format_int(stats["public_repos"])

    odo1_clips, odo1_els, odo1_end_x = build_odometer_svg(
        contrib_str, f"odo-c-{theme_name}", x_start=30.0, baseline_y=86.0,
        fill_color=str(t["text_primary"]), base_delay_ms=260,
    )
    odo2_clips, odo2_els, odo2_end_x = build_odometer_svg(
        repos_str, f"odo-r-{theme_name}", x_start=470.0, baseline_y=86.0,
        fill_color=str(t["text_primary"]), base_delay_ms=380,
    )
    contrib_unit_x = odo1_end_x + 7
    repos_unit_x = odo2_end_x + 7

    # Card 1 Liquid Activity Wave: x=244..418 (w=174), y=54..154 (h=100)
    raw_weekly = list(stats.get("weekly_counts", []))
    weekly_52 = ([0] * (52 - len(raw_weekly)) + raw_weekly)[-52:]
    chart_x0, chart_y_top, chart_w, chart_h = 244.0, 54.0, 174.0, 100.0
    spark_d, spark_area_d, spark_end_x, spark_end_y, peak_x, peak_y, peak_val = build_monotone_cubic_paths(
        weekly_52, x0=chart_x0, y_top=chart_y_top, width=chart_w, height=chart_h
    )

    peak_label = f"peak {peak_val}/wk"
    if peak_x > chart_x0 + chart_w * 0.62:
        peak_lbl_x = peak_x - 8
        peak_anchor = "end"
    else:
        peak_lbl_x = peak_x + 8
        peak_anchor = "start"
    peak_lbl_y = max(chart_y_top + 10, peak_y + 3)

    max_w = max(weekly_52) if weekly_52 else 0
    bar_step = chart_w / 52.0
    freq_bars: list[str] = []
    for idx, val in enumerate(weekly_52):
        ratio = (val / max_w) if max_w > 0 else 0.0
        bh = max(4.0, ratio * chart_h) if val > 0 else 2.2
        bx = chart_x0 + idx * bar_step + 0.4
        by = (chart_y_top + chart_h) - bh
        op = "0.28" if val > 0 else "0.10"
        delay_ms = 340 + idx * 16
        breath_delay = f"{(1.8 + (idx % 12) * 0.16):.2f}s"
        freq_bars.append(
            f'    <rect x="{bx:.2f}" y="{by:.2f}" width="2.4" height="{bh:.2f}" rx="1.2" '
            f'fill="{t["accent"]}" fill-opacity="{op}" class="freq-bar" '
            f'style="animation: freq-rise 460ms cubic-bezier(0.22, 1, 0.36, 1) {delay_ms}ms both, '
            f'freq-breath 4.6s ease-in-out {breath_delay} infinite;" />'
        )

    # Card 2: Circular iOS Control Center Glass Widget (cx=658, cy=136, r=44)
    public_n = max(1, int(stats["public_repos"]))
    active_n = min(public_n, int(stats["lang_repo_count"]))
    active_pct = (active_n / public_n) * 100.0
    cc_cx, cc_cy, cc_r = 658.0, 136.0, 44.0
    gauge_r = 32.0
    arc_angle_rad = math.radians(-90.0 + (active_pct / 100.0) * 360.0)
    tip_x = cc_cx + gauge_r * math.cos(arc_angle_rad)
    tip_y = cc_cy + gauge_r * math.sin(arc_angle_rad)

    followers_n = int(stats["followers"])
    followers_lbl = f"{format_int(followers_n)} {'follower' if followers_n == 1 else 'followers'}"
    owned_lbl = f"{format_int(stats['public_repos'])} owned"

    repo_extra_items: list[str] = []
    if stats["total_stars"] > 0:
        s_n = int(stats["total_stars"])
        repo_extra_items.append(f"{format_int(s_n)} {'star' if s_n == 1 else 'stars'}")
    if stats["total_forks"] > 0:
        f_n = int(stats["total_forks"])
        repo_extra_items.append(f"{format_int(f_n)} {'fork' if f_n == 1 else 'forks'}")

    repo_extra_svg: list[str] = []
    if repo_extra_items:
        repo_extra_svg.append(
            f'    <text x="708" y="38" text-anchor="end" class="tabular" style="font-variant-numeric: tabular-nums;" '
            f'font-family=\'{SANS_FONT}\' font-size="12" font-weight="500" fill="{t["text_secondary"]}">'
            f'{html.escape(" · ".join(repo_extra_items))}</text>'
        )

    lang_caption = f"{format_int(stats['lang_repo_count'])} active codebases"

    # Card 3: Clear Liquid Crystal Tube (height=14, rx=7, x=32..708)
    bar_x = 32.0
    bar_y = 252.0
    bar_h = 14.0
    bar_total_w = 676.0
    gap_px = 1.5
    n_langs = len(langs)
    avail_w = bar_total_w - gap_px * max(0, n_langs - 1)
    bar_rects: list[str] = []
    seg_css: list[str] = []
    cursor_x = bar_x
    for idx, item in enumerate(langs):
        seg_w = (
            (bar_x + bar_total_w) - cursor_x
            if idx == n_langs - 1
            else max(2.0, round(avail_w * (item["pct"] / 100.0), 2))
        )
        delay_ms = 640 + idx * 95
        seg_css.append(
            f"      .seg-{idx} {{ transform-box: fill-box; transform-origin: left center; "
            f"animation: scale-x-in 820ms cubic-bezier(0.22, 1, 0.36, 1) {delay_ms}ms both; }}"
        )
        bar_rects.append(
            f'        <rect x="{cursor_x:.2f}" y="{bar_y:.1f}" width="{seg_w:.2f}" height="{bar_h:.1f}" '
            f'class="seg-item seg-{idx}" fill="{html.escape(item["color"], quote=True)}" />'
        )
        cursor_x += seg_w + gap_px

    # Legend 3x2 with #1 Clear Glass Pill + mini crystal capsules (height=4, rx=2)
    col_starts = [32, 268, 504]
    col_widths = [204, 204, 204]
    col_ends = [236, 472, 708]
    row_y = [294, 330]
    legend_nodes: list[str] = []
    for idx, item in enumerate(langs[:6]):
        col = idx % 3
        row = idx // 3
        x_col = col_starts[col]
        w_col = col_widths[col]
        cx = x_col + 6
        cy = row_y[row] - 4
        name_x = x_col + 17
        pct_x = col_ends[col]
        y_text = row_y[row]
        mini_y = y_text + 8
        mini_fill_w = max(4.0, round(w_col * (item["pct"] / 100.0), 2))
        mini_delay = 920 + idx * 90

        primary_chip = ""
        if idx == 0:
            primary_chip = (
                f'\n      <rect x="{x_col - 6}" y="{y_text - 14.5}" width="112" height="21" rx="10.5" '
                f'fill="{t["chip_tint"]}" fill-opacity="{t["chip_op"]}" stroke="url(#razor-rim-{theme_name})" stroke-width="1" />'
            )

        legend_nodes.extend(
            [
                f'    <g opacity="1" class="leg-item" style="animation: legend-rise 420ms cubic-bezier(0.22, 1, 0.36, 1) {880 + idx * 70}ms both;">{primary_chip}',
                f'      <circle cx="{cx}" cy="{cy}" r="4" class="leg-dot" style="animation: dot-pop 340ms cubic-bezier(0.22, 1, 0.36, 1) {880 + idx * 70}ms both;" fill="{html.escape(item["color"], quote=True)}" />',
                f'      <circle cx="{cx - 1.1}" cy="{cy - 1.1}" r="1.1" fill="#FFFFFF" fill-opacity="0.88" />',
                (
                    f'      <text x="{name_x}" y="{y_text}" font-family=\'{SANS_FONT}\' '
                    f'font-size="13" font-weight="{"600" if idx == 0 else "500"}" fill="{t["text_primary"]}">'
                    f'{html.escape(item["name"])}</text>'
                ),
                (
                    f'      <text x="{pct_x}" y="{y_text}" text-anchor="end" class="tabular" '
                    f'style="font-variant-numeric: tabular-nums;" font-family=\'{MONO_FONT}\' '
                    f'font-size="12.5" font-weight="500" fill="{t["text_muted"]}" fill-opacity="{t["text_muted_op"]}">'
                    f'{item["label_pct"]:.1f}%</text>'
                ),
                f'      <rect x="{x_col}" y="{mini_y}" width="{w_col}" height="4" rx="2" fill="{t["bar_track"]}" fill-opacity="{t["bar_track_op"]}" />',
                (
                    f'      <rect x="{x_col}" y="{mini_y}" width="{mini_fill_w:.2f}" height="4" rx="2" '
                    f'class="mini-bar" style="animation: scale-x-in 680ms cubic-bezier(0.22, 1, 0.36, 1) {mini_delay}ms both;" '
                    f'fill="{html.escape(item["color"], quote=True)}" />'
                ),
                "    </g>",
            ]
        )

    shell_clip_id = f"stats-shell-clip-{theme_name}"
    c1_clip_id = f"card1-clip-{theme_name}"
    c2_clip_id = f"card2-clip-{theme_name}"
    c3_clip_id = f"card3-clip-{theme_name}"
    cc_clip_id = f"cc-circle-clip-{theme_name}"
    clip_bar_id = f"lang-bar-clip-{theme_name}"
    area_grad_id = f"spark-area-grad-{theme_name}"
    tube_hl_id = f"tube-highlight-{theme_name}"

    b1_col, b1_op = t["blob_1"]  # type: ignore[misc]
    b2_col, b2_op = t["blob_2"]  # type: ignore[misc]
    b3_col, b3_op = t["blob_3"]  # type: ignore[misc]
    b4_col, b4_op = t["blob_4"]  # type: ignore[misc]
    outer_stroke = "#0B1324" if theme_name == "light" else "#FFFFFF"

    lines = [
        '<svg width="740" height="368" viewBox="0 0 740 368" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="stats-title">',
        f'  <title id="stats-title">{html.escape(USERNAME)} GitHub activity, repositories, and top languages</title>',
        "  <defs>",
        "    <style>",
        "      .tabular { font-variant-numeric: tabular-nums; }",
        "      @keyframes caustic-a { 0% { transform: translate(-45px, -20px) rotate(-6deg) scale(1); } 50% { transform: translate(85px, 32px) rotate(10deg) scale(1.10); } 100% { transform: translate(-20px, 38px) rotate(-4deg) scale(0.95); } }",
        "      @keyframes caustic-b { 0% { transform: translate(38px, 24px) rotate(8deg) scale(1.04); } 50% { transform: translate(-78px, -28px) rotate(-10deg) scale(0.94); } 100% { transform: translate(48px, -14px) rotate(5deg) scale(1.07); } }",
        "      @keyframes caustic-c { 0% { transform: translate(-12px, 8px) rotate(0deg) scale(1); } 50% { transform: translate(52px, -26px) rotate(12deg) scale(1.08); } 100% { transform: translate(-38px, 22px) rotate(-8deg) scale(0.96); } }",
        "      @keyframes caustic-d { 0% { transform: translate(0px, 0px) rotate(-4deg) scale(1); } 50% { transform: translate(-48px, 24px) rotate(8deg) scale(1.06); } 100% { transform: translate(42px, -20px) rotate(-6deg) scale(0.98); } }",
        "      @keyframes rim-glide { from { stroke-dashoffset: 100; } to { stroke-dashoffset: 0; } }",
        "      @keyframes fade-in { from { opacity: 0; } to { opacity: 1; } }",
        "      @keyframes fluid-rise { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }",
        "      @keyframes odo-roll { from { transform: translateY(240px); } to { transform: translateY(0px); } }",
        "      @keyframes freq-rise { from { opacity: 0; transform: scaleY(0); } to { opacity: 1; transform: scaleY(1); } }",
        "      @keyframes freq-breath { 0%, 100% { transform: scaleY(1); } 50% { transform: scaleY(0.86); } }",
        "      @keyframes spark-draw { from { stroke-dashoffset: 100; } to { stroke-dashoffset: 0; } }",
        "      @keyframes area-rise { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: translateY(0); } }",
        "      @keyframes status-pulse { 0% { opacity: 0.72; transform: scale(1); } 75% { opacity: 0; transform: scale(2.8); } 100% { opacity: 0; transform: scale(2.8); } }",
        "      @keyframes water-ripple { 0% { opacity: 0.65; transform: scale(0.8); } 100% { opacity: 0; transform: scale(2.8); } }",
        f"      @keyframes gauge-fill {{ from {{ stroke-dashoffset: 100; }} to {{ stroke-dashoffset: {100.0 - active_pct:.2f}; }} }}",
        "      @keyframes scale-x-in { from { transform: scaleX(0); } to { transform: scaleX(1); } }",
        "      @keyframes dot-pop { from { opacity: 0; transform: scale(0.3); } to { opacity: 1; transform: scale(1); } }",
        "      @keyframes legend-rise { from { opacity: 0; transform: translateY(5px); } to { opacity: 1; transform: translateY(0); } }",
        "      @keyframes glass-glint { 0% { opacity: 0; transform: translateX(0px); } 5% { opacity: 1; transform: translateX(40px); } 25% { opacity: 1; transform: translateX(790px); } 28%, 100% { opacity: 0; transform: translateX(790px); } }",
        "",
        "      .s-blob-1 { transform-box: fill-box; transform-origin: center; animation: caustic-a 15s ease-in-out infinite alternate; }",
        "      .s-blob-2 { transform-box: fill-box; transform-origin: center; animation: caustic-b 19s ease-in-out infinite alternate; }",
        "      .s-blob-3 { transform-box: fill-box; transform-origin: center; animation: caustic-c 22s ease-in-out infinite alternate; }",
        "      .s-blob-4 { transform-box: fill-box; transform-origin: center; animation: caustic-d 24s ease-in-out infinite alternate; }",
        "      .rim-sheen { stroke-dasharray: 20 80; animation: fade-in 500ms ease 500ms both, rim-glide 8.5s ease-in-out 500ms infinite; }",
        "      .card1-wrap { animation: fluid-rise 780ms cubic-bezier(0.22, 1, 0.36, 1) 120ms both; }",
        "      .card2-wrap { animation: fluid-rise 780ms cubic-bezier(0.22, 1, 0.36, 1) 240ms both; }",
        "      .card3-wrap { animation: fluid-rise 780ms cubic-bezier(0.22, 1, 0.36, 1) 360ms both; }",
        "      .freq-bar { transform-box: fill-box; transform-origin: bottom center; }",
        "      .status-ring { transform-box: fill-box; transform-origin: center; animation: status-pulse 3.4s cubic-bezier(0.22, 1, 0.36, 1) 0.9s infinite; }",
        "      .ripple-1 { transform-box: fill-box; transform-origin: center; animation: water-ripple 3.2s cubic-bezier(0.22, 1, 0.36, 1) 1.7s infinite; }",
        "      .ripple-2 { transform-box: fill-box; transform-origin: center; animation: water-ripple 3.2s cubic-bezier(0.22, 1, 0.36, 1) 2.5s infinite; }",
        "      .spark-line { stroke-dasharray: 100; animation: spark-draw 1.5s cubic-bezier(0.22, 1, 0.36, 1) 520ms both; }",
        "      .spark-lip { stroke-dasharray: 100; animation: spark-draw 1.5s cubic-bezier(0.22, 1, 0.36, 1) 560ms both; }",
        "      .spark-area { animation: area-rise 620ms cubic-bezier(0.22, 1, 0.36, 1) 1.45s both; }",
        "      .spark-end-dot { animation: fade-in 300ms ease 1.65s both; }",
        "      .pearl-bead { animation: fade-in 320ms ease 1.7s both; }",
        f"      .gauge-arc {{ stroke-dasharray: {active_pct:.2f} 100; stroke-dashoffset: {100.0 - active_pct:.2f}; animation: gauge-fill 1.4s cubic-bezier(0.16, 1, 0.3, 1) 520ms both; }}",
        "      .gauge-tip { animation: fade-in 320ms ease 1.75s both; }",
        *seg_css,
        "      .dual-glint { animation: glass-glint 6s cubic-bezier(0.22, 1, 0.36, 1) 1.6s infinite; }",
        "      .leg-dot { transform-box: fill-box; transform-origin: center; }",
        "      .mini-bar { transform-box: fill-box; transform-origin: left center; }",
        "      @media (prefers-reduced-motion: reduce) {",
        "        .rim-sheen, .status-ring, .ripple-1, .ripple-2, .pearl-bead, .dual-glint {",
        "          animation: none !important;",
        "          opacity: 0 !important;",
        "          display: none !important;",
        "        }",
        "        .s-blob-1, .s-blob-2, .s-blob-3, .s-blob-4,",
        "        .card1-wrap, .card2-wrap, .card3-wrap, .odo-col, .freq-bar,",
        "        .spark-line, .spark-lip, .spark-area, .spark-end-dot,",
        "        .gauge-arc, .gauge-tip, .seg-item, .leg-item, .leg-dot, .mini-bar {",
        "          animation: none !important;",
        "          opacity: 1 !important;",
        "          transform: none !important;",
        "          stroke-dasharray: none !important;",
        "          stroke-dashoffset: 0 !important;",
        "        }",
        "      }",
        "    </style>",
        "",
        "    <!-- Max 2 Static Blur Filters: Backdrop (18) + Refracted Lens (7) -->",
        f'    <filter id="backdrop-blur-{theme_name}" x="-20%" y="-20%" width="140%" height="140%">',
        '      <feGaussianBlur stdDeviation="18" />',
        "    </filter>",
        f'    <filter id="refract-blur-{theme_name}" x="-15%" y="-15%" width="130%" height="130%">',
        '      <feGaussianBlur stdDeviation="7" />',
        "    </filter>",
        "",
        "    <!-- Shared Vivid Liquid Caustic Scene -->",
        '    <g id="liquid-scene">',
        f'      <ellipse cx="165" cy="105" rx="220" ry="96" fill="{b1_col}" fill-opacity="{b1_op}" class="s-blob-1" />',
        f'      <ellipse cx="575" cy="115" rx="205" ry="92" fill="{b2_col}" fill-opacity="{b2_op}" class="s-blob-2" />',
        f'      <ellipse cx="425" cy="245" rx="210" ry="86" fill="{b3_col}" fill-opacity="{b3_op}" class="s-blob-3" />',
        f'      <ellipse cx="320" cy="175" rx="160" ry="58" fill="{b4_col}" fill-opacity="{b4_op}" class="s-blob-4" />',
        f'      <ellipse cx="640" cy="300" rx="155" ry="64" fill="{b1_col}" fill-opacity="{b1_op}" class="s-blob-2" />',
        "    </g>",
        "",
        f'    <radialGradient id="clear-tint-{theme_name}" cx="50%" cy="50%" r="72%">',
        f'      <stop offset="0%" stop-color="{t["tint_col"]}" stop-opacity="{t["tint_center"]}" />',
        f'      <stop offset="75%" stop-color="{t["tint_col"]}" stop-opacity="{t["tint_mid"]}" />',
        f'      <stop offset="100%" stop-color="{t["tint_col"]}" stop-opacity="{t["tint_edge"]}" />',
        "    </radialGradient>",
        f'    <linearGradient id="meniscus-{theme_name}" x1="0" y1="0" x2="1" y2="1">',
        f'      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="{t["men_a"]}" />',
        f'      <stop offset="35%" stop-color="#7DD3FC" stop-opacity="{t["men_b"]}" />',
        f'      <stop offset="68%" stop-color="#FB7185" stop-opacity="{t["men_c"]}" />',
        f'      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="{t["men_d"]}" />',
        "    </linearGradient>",
        f'    <linearGradient id="razor-rim-{theme_name}" x1="0" y1="0" x2="1" y2="1">',
        f'      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="{t["rim_top"]}" />',
        f'      <stop offset="48%" stop-color="#FFFFFF" stop-opacity="{t["rim_mid"]}" />',
        f'      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="{t["rim_bot"]}" />',
        "    </linearGradient>",
        f'    <linearGradient id="rim-sheen-grad-{theme_name}" x1="0" y1="0" x2="1" y2="1">',
        '      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0" />',
        '      <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.90" />',
        f'      <stop offset="100%" stop-color="{t["accent"]}" stop-opacity="0.2" />',
        "    </linearGradient>",
        f'    <linearGradient id="{area_grad_id}" x1="0" y1="0" x2="0" y2="1">',
        f'      <stop offset="0%" stop-color="{t["accent"]}" stop-opacity="{t["area_opacity"]}" />',
        f'      <stop offset="100%" stop-color="{t["accent"]}" stop-opacity="0" />',
        "    </linearGradient>",
        f'    <linearGradient id="{tube_hl_id}" x1="0" y1="0" x2="0" y2="1">',
        '      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.56" />',
        '      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0" />',
        "    </linearGradient>",
        "",
        f'    <clipPath id="{shell_clip_id}"><rect x="0.5" y="0.5" width="739" height="367" rx="28" /></clipPath>',
        f'    <clipPath id="{c1_clip_id}"><rect x="12.5" y="12.5" width="423" height="189" rx="24" /></clipPath>',
        f'    <clipPath id="{c2_clip_id}"><rect x="450.5" y="12.5" width="277" height="189" rx="24" /></clipPath>',
        f'    <clipPath id="{c3_clip_id}"><rect x="12.5" y="216.5" width="715" height="139" rx="24" /></clipPath>',
        f'    <clipPath id="{cc_clip_id}"><circle cx="{cc_cx:.1f}" cy="{cc_cy:.1f}" r="{cc_r:.1f}" /></clipPath>',
        *odo1_clips,
        *odo2_clips,
        f'    <clipPath id="{clip_bar_id}">',
        f'      <rect x="32" y="{bar_y:.1f}" width="676" height="{bar_h:.1f}" rx="7" />',
        "    </clipPath>",
        "  </defs>",
        "",
        # Outer Shell Base + Shared Backdrop
        f'  <rect x="0.5" y="0.5" width="739" height="367" rx="28" fill="{t["shell_bg"]}" />',
        f'  <g clip-path="url(#{shell_clip_id})">',
        f'    <g filter="url(#backdrop-blur-{theme_name})">',
        '      <use href="#liquid-scene" />',
        "    </g>",
        "  </g>",
        "",
        # Card 1: Liquid Activity Wave (~60%)
        '  <g opacity="1" class="card1-wrap">',
        *render_optical_glass_rect(12, 12, 424, 190, 24, c1_clip_id, t, theme_name),
        f'    <circle cx="34" cy="34" r="3" fill="{t["accent"]}" />',
        f'    <circle cx="33" cy="33" r="1.1" fill="#FFFFFF" fill-opacity="0.92" />',
        f'    <circle cx="34" cy="34" r="3" fill="none" stroke="{t["accent"]}" stroke-width="1" opacity="0" class="status-ring" />',
        f'    <text x="46" y="38" font-family=\'{SANS_FONT}\' font-size="13" font-weight="600" fill="{t["text_secondary"]}">Activity, last 12 months</text>',
        f'    <text x="{contrib_unit_x:.1f}" y="86" font-family=\'{SANS_FONT}\' font-size="13.5" font-weight="500" fill="{t["text_secondary"]}">contributions</text>',
        "",
        "    <!-- 3 Clear Glass Capsule Chips -->",
        f'    <rect x="28.5" y="124.5" width="62" height="52" rx="16" fill="{t["chip_tint"]}" fill-opacity="{t["chip_op"]}" stroke="url(#razor-rim-{theme_name})" stroke-width="1.1" />',
        f'    <text x="38" y="149" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="15" font-weight="600" fill="{t["text_primary"]}">{format_int(stats["commits_12m"])}</text>',
        f'    <text x="38" y="166" font-family=\'{SANS_FONT}\' font-size="11" font-weight="500" fill="{t["text_muted"]}" fill-opacity="{t["text_muted_op"]}">commits</text>',
        f'    <rect x="96.5" y="124.5" width="46" height="52" rx="16" fill="{t["chip_tint"]}" fill-opacity="{t["chip_op"]}" stroke="url(#razor-rim-{theme_name})" stroke-width="1.1" />',
        f'    <text x="106" y="149" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="15" font-weight="600" fill="{t["text_primary"]}">{format_int(stats["prs_12m"])}</text>',
        f'    <text x="106" y="166" font-family=\'{SANS_FONT}\' font-size="11" font-weight="500" fill="{t["text_muted"]}" fill-opacity="{t["text_muted_op"]}">PRs</text>',
        f'    <rect x="148.5" y="124.5" width="82" height="52" rx="16" fill="{t["chip_tint"]}" fill-opacity="{t["chip_op"]}" stroke="url(#razor-rim-{theme_name})" stroke-width="1.1" />',
        f'    <text x="158" y="149" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="15" font-weight="600" fill="{t["text_primary"]}">{format_int(stats["contributed_repos"])}</text>',
        f'    <text x="158" y="166" font-family=\'{SANS_FONT}\' font-size="11" font-weight="500" fill="{t["text_muted"]}" fill-opacity="{t["text_muted_op"]}">active repos</text>',
        "",
        "    <!-- 52-Week Smooth Cubic Bezier Wave -->",
        f'    <line x1="{chart_x0:.1f}" y1="{chart_y_top:.1f}" x2="{chart_x0 + chart_w:.1f}" y2="{chart_y_top:.1f}" stroke="{outer_stroke}" stroke-opacity="0.10" stroke-width="1" />',
        f'    <line x1="{chart_x0:.1f}" y1="{chart_y_top + chart_h / 3:.1f}" x2="{chart_x0 + chart_w:.1f}" y2="{chart_y_top + chart_h / 3:.1f}" stroke="{outer_stroke}" stroke-opacity="0.10" stroke-width="1" />',
        f'    <line x1="{chart_x0:.1f}" y1="{chart_y_top + (2 * chart_h) / 3:.1f}" x2="{chart_x0 + chart_w:.1f}" y2="{chart_y_top + (2 * chart_h) / 3:.1f}" stroke="{outer_stroke}" stroke-opacity="0.10" stroke-width="1" />',
        f'    <line x1="{chart_x0:.1f}" y1="{chart_y_top + chart_h:.1f}" x2="{chart_x0 + chart_w:.1f}" y2="{chart_y_top + chart_h:.1f}" stroke="{outer_stroke}" stroke-opacity="0.22" stroke-width="1" />',
        *freq_bars,
        f'    <path d="{spark_area_d}" opacity="1" class="spark-area" fill="url(#{area_grad_id})" />',
        f'    <path d="{spark_d}" pathLength="100" stroke-dashoffset="0" class="spark-line" stroke="{t["accent"]}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" fill="none" />',
        f'    <path d="{spark_d}" transform="translate(0, -1)" pathLength="100" stroke-dashoffset="0" class="spark-lip" stroke="{t["curve_lip"]}" stroke-opacity="{t["curve_lip_op"]}" stroke-width="1" stroke-linecap="round" fill="none" />',
        f'    <circle cx="{peak_x:.2f}" cy="{peak_y:.2f}" r="3.5" fill="none" stroke="{t["accent"]}" stroke-width="1.1" opacity="0" class="ripple-1" />',
        f'    <circle cx="{peak_x:.2f}" cy="{peak_y:.2f}" r="3.5" fill="none" stroke="{t["accent"]}" stroke-width="1.1" opacity="0" class="ripple-2" />',
        f'    <circle cx="{peak_x:.2f}" cy="{peak_y:.2f}" r="2.8" fill="#FFFFFF" stroke="{t["accent"]}" stroke-width="1.4" />',
        f'    <text x="{peak_lbl_x:.1f}" y="{peak_lbl_y:.1f}" text-anchor="{peak_anchor}" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{MONO_FONT}\' font-size="9.5" font-weight="600" fill="{t["accent_text"]}">{html.escape(peak_label)}</text>',
        f'    <circle cx="{spark_end_x:.2f}" cy="{spark_end_y:.2f}" r="2.6" opacity="1" class="spark-end-dot" fill="{t["accent"]}" />',
        '    <g opacity="0" class="pearl-bead">',
        f'      <circle cx="0" cy="0" r="6.8" fill="#FFFFFF" fill-opacity="0.20" stroke="#FFFFFF" stroke-opacity="0.72" stroke-width="1.1" />',
        f'      <circle cx="0" cy="0" r="2.8" fill="{t["accent"]}" />',
        '      <circle cx="-1" cy="-1" r="1.1" fill="#FFFFFF" fill-opacity="0.95" />',
        f'      <animateMotion path="{spark_d}" dur="6s" begin="1.7s" repeatCount="indefinite" calcMode="spline" keySplines="0.4 0 0.2 1" keyTimes="0;1" />',
        "    </g>",
        f'    <text x="{chart_x0:.1f}" y="172" font-family=\'{MONO_FONT}\' font-size="9.5" font-weight="500" fill="{t["text_muted"]}" fill-opacity="{t["text_muted_op"]}">Q1</text>',
        f'    <text x="{chart_x0 + chart_w * 0.33:.1f}" y="172" font-family=\'{MONO_FONT}\' font-size="9.5" font-weight="500" fill="{t["text_muted"]}" fill-opacity="{t["text_muted_op"]}">Q2</text>',
        f'    <text x="{chart_x0 + chart_w * 0.66:.1f}" y="172" font-family=\'{MONO_FONT}\' font-size="9.5" font-weight="500" fill="{t["text_muted"]}" fill-opacity="{t["text_muted_op"]}">Q3</text>',
        f'    <text x="{chart_x0 + chart_w:.1f}" y="172" text-anchor="end" font-family=\'{MONO_FONT}\' font-size="9.5" font-weight="500" fill="{t["text_muted"]}" fill-opacity="{t["text_muted_op"]}">Q4</text>',
        *odo1_els,
        "  </g>",
        "",
        # Card 2: Repositories + Circular iOS Control Center Liquid Glass Widget (~40%)
        '  <g opacity="1" class="card2-wrap">',
        *render_optical_glass_rect(450, 12, 278, 190, 24, c2_clip_id, t, theme_name),
        f'    <text x="470" y="38" font-family=\'{SANS_FONT}\' font-size="13" font-weight="600" fill="{t["text_secondary"]}">Repositories</text>',
        *repo_extra_svg,
        f'    <text x="{repos_unit_x:.1f}" y="86" font-family=\'{SANS_FONT}\' font-size="13.5" font-weight="500" fill="{t["text_secondary"]}">public repos</text>',
        "",
        "    <!-- iOS Control Center Circular Liquid Glass Dial -->",
        f'    <g clip-path="url(#{cc_clip_id})">',
        f'      <g filter="url(#refract-blur-{theme_name})">',
        f'        <use href="#liquid-scene" transform="translate({cc_cx:.1f}, {cc_cy:.1f}) scale(1.12) translate({-cc_cx:.1f}, {-cc_cy:.1f})" />',
        "      </g>",
        f'      <circle cx="{cc_cx:.1f}" cy="{cc_cy:.1f}" r="{cc_r:.1f}" fill="url(#clear-tint-{theme_name})" />',
        f'      <circle cx="{cc_cx:.1f}" cy="{cc_cy:.1f}" r="{cc_r:.1f}" fill="none" stroke="url(#meniscus-{theme_name})" stroke-width="8" />',
        "    </g>",
        f'    <circle cx="{cc_cx:.1f}" cy="{cc_cy:.1f}" r="{cc_r:.1f}" fill="none" stroke="url(#razor-rim-{theme_name})" stroke-width="1.4" />',
        f'    <circle cx="{cc_cx:.1f}" cy="{cc_cy:.1f}" r="{gauge_r:.1f}" fill="none" stroke="{t["bar_track"]}" stroke-opacity="{t["bar_track_op"]}" stroke-width="6" />',
        f'    <circle cx="{cc_cx:.1f}" cy="{cc_cy:.1f}" r="{gauge_r:.1f}" fill="none" stroke="{t["accent"]}" stroke-width="5.5" stroke-linecap="round" pathLength="100" transform="rotate(-90 {cc_cx:.1f} {cc_cy:.1f})" class="gauge-arc" />',
        f'    <circle cx="{tip_x:.2f}" cy="{tip_y:.2f}" r="1.8" fill="#FFFFFF" fill-opacity="0.95" opacity="1" class="gauge-tip" />',
        f'    <text x="{cc_cx:.1f}" y="{cc_cy + 1:.1f}" text-anchor="middle" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{MONO_FONT}\' font-size="13" font-weight="600" fill="{t["text_primary"]}">{active_pct:.0f}%</text>',
        f'    <text x="{cc_cx:.1f}" y="{cc_cy + 15:.1f}" text-anchor="middle" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{MONO_FONT}\' font-size="9" font-weight="500" fill="{t["text_muted"]}" fill-opacity="{t["text_muted_op"]}">{active_n}/{public_n}</text>',
        "",
        f'    <rect x="470.5" y="122.5" width="116" height="52" rx="16" fill="{t["chip_tint"]}" fill-opacity="{t["chip_op"]}" stroke="url(#razor-rim-{theme_name})" stroke-width="1.1" />',
        f'    <text x="482" y="144" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="13" font-weight="600" fill="{t["text_primary"]}">{html.escape(followers_lbl)}</text>',
        f'    <text x="482" y="163" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="11.5" font-weight="500" fill="{t["text_muted"]}" fill-opacity="{t["text_muted_op"]}">{html.escape(owned_lbl)}</text>',
        *odo2_els,
        "  </g>",
        "",
        # Card 3: Liquid Capsule Spectrum (100%)
        '  <g opacity="1" class="card3-wrap">',
        *render_optical_glass_rect(12, 216, 716, 140, 24, c3_clip_id, t, theme_name),
        f'    <text x="32" y="240" font-family=\'{SANS_FONT}\' font-size="13" font-weight="600" fill="{t["text_secondary"]}">Top languages</text>',
        f'    <text x="708" y="240" text-anchor="end" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12" font-weight="500" fill="{t["text_muted"]}" fill-opacity="{t["text_muted_op"]}">{html.escape(lang_caption)}</text>',
        f'    <rect x="32" y="{bar_y:.1f}" width="676" height="{bar_h:.1f}" rx="7" fill="{t["bar_track"]}" fill-opacity="{t["bar_track_op"]}" stroke="url(#razor-rim-{theme_name})" stroke-width="1" />',
        f'    <g clip-path="url(#{clip_bar_id})">',
        *bar_rects,
        f'      <rect x="32" y="{bar_y:.1f}" width="676" height="7" fill="url(#{tube_hl_id})" />',
        '      <g opacity="0" class="dual-glint">',
        f'        <polygon points="-28,248 -10,248 -22,270 -40,270" fill="{t["glint_color"]}" fill-opacity="{t["glint_op"]}" />',
        f'        <polygon points="-50,248 -42,248 -54,270 -62,270" fill="{t["glint_color"]}" fill-opacity="{t["glint_op"]}" />',
        "      </g>",
        "    </g>",
        *legend_nodes,
        "  </g>",
        "",
        # Outer Shell Razor Specular Rim + Rim Sheen
        f'  <rect x="0.5" y="0.5" width="739" height="367" rx="28" fill="none" stroke="url(#razor-rim-{theme_name})" stroke-width="1.4" />',
        f'  <rect x="0.5" y="0.5" width="739" height="367" rx="28" fill="none" stroke="url(#rim-sheen-grad-{theme_name})" stroke-width="1.6" pathLength="100" stroke-dashoffset="0" opacity="0" class="rim-sheen" />',
        "</svg>",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    """Fetch GitHub stats and write Dark and Light Bento Grid SVGs."""
    stats = collect_stats(USERNAME)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for theme_name in ("dark", "light"):
        out_path = ASSETS_DIR / f"stats-{theme_name}.svg"
        out_path.write_text(render_stats_svg(stats, theme_name), encoding="utf-8")
        print(f"Wrote {out_path.relative_to(REPO_ROOT)} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
