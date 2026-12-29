#!/usr/bin/env python3
"""Generate Light and Dark GitHub stats Bento Grid SVGs in Apple Minimal Glass style."""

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
        "shell_bg": "#111215",
        "ambient_a": "#0A84FF",
        "ambient_a_op": "0.09",
        "ambient_b": "#1E293B",
        "ambient_b_op": "0.05",
        "card_top": "#1C1D22",
        "card_bot": "#16171B",
        "card_op": "0.88",
        "border_base": "0.06",
        "border_peak": "0.24",
        "border_bot": "0.04",
        "text_primary": "#F5F5F7",
        "text_secondary": "#A1A1A6",
        "text_muted": "#86868B",
        "accent": "#0A84FF",
        "accent_text": "#409CFF",
        "sweep_col": "#FFFFFF",
        "bar_glint_op": "0.24",
        "divider": "#FFFFFF",
        "divider_op": "0.09",
        "grid_op": "0.07",
        "base_op": "0.14",
        "area_op": "0.16",
        "track": "#FFFFFF",
        "track_op": "0.10",
        "other_lang": "#86868B",
        "lang_colors": {
            "TypeScript": "#0A84FF",
            "PHP": "#6E79B8",
            "JavaScript": "#D4AE4E",
            "Blade": "#D46A64",
            "CSS": "#8E73C7",
            "Astro": "#D9824C",
            "Vue": "#5C9E82",
            "HTML": "#CF6B57",
            "Python": "#568BC2",
        },
    },
    "light": {
        "shell_bg": "#F5F5F7",
        "ambient_a": "#E0EEFF",
        "ambient_a_op": "0.35",
        "ambient_b": "#E0EEFF",
        "ambient_b_op": "0.15",
        "card_top_op": "0.86",
        "card_bot_op": "0.94",
        "text_primary": "#1D1D1F",
        "text_secondary": "#6E6E73",
        "text_muted": "#6E6E73",
        "accent": "#0071E3",
        "accent_text": "#0071E3",
        "sweep_col": "#93C5FD",
        "bar_glint_op": "0.48",
        "divider": "#000000",
        "divider_op": "0.08",
        "grid_op": "0.06",
        "base_op": "0.14",
        "area_op": "0.14",
        "track": "#000000",
        "track_op": "0.07",
        "other_lang": "#86868B",
        "lang_colors": {
            "TypeScript": "#0071E3",
            "PHP": "#546099",
            "JavaScript": "#C29327",
            "Blade": "#C9524C",
            "CSS": "#7657B5",
            "Astro": "#CC6B33",
            "Vue": "#428569",
            "HTML": "#C45743",
            "Python": "#3B70A6",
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
            color = edge["node"].get("color") or "#86868B"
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
            lang_colors[name] = "#86868B"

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
    dur_ms: int,
) -> tuple[list[str], list[str], float]:
    """Build 5-digit vertical odometer columns locking onto the real digit."""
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
            strip_digits = [(target - 4 + k) % 10 for k in range(5)]
            clip_id = f"{prefix_id}-clip-{digit_idx}"
            clip_defs.append(
                f'    <clipPath id="{clip_id}">'
                f'<rect x="{cursor_x - 1:.1f}" y="{baseline_y - 32:.1f}" width="{digit_w + 2:.1f}" height="{step_h:.1f}" />'
                f"</clipPath>"
            )
            delay_ms = base_delay_ms + digit_idx * 110
            elements.append(f'  <g clip-path="url(#{clip_id})">')
            elements.append(
                f'    <g class="odo-col" style="animation: odo-roll {dur_ms}ms cubic-bezier(0.16, 1, 0.3, 1) {delay_ms}ms both;">'
            )
            for pos, d in enumerate(strip_digits):
                y_pos = baseline_y - (4 - pos) * step_h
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
    """Convert 52 weekly counts into a bounded perceptual-scale Fritsch-Carlson cubic Bezier path."""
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
    ys = [y_base - ((v / max_val) ** 0.72) * height for v in padded]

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


def render_apple_card(
    x: float,
    y: float,
    w: float,
    h: float,
    rx: float,
    card_idx: int,
    theme: dict[str, object],
    theme_name: str,
) -> list[str]:
    """Emit clean Apple Minimal Glass card surface and drifting specular edge."""
    out: list[str] = []
    if theme_name == "light":
        out.append(
            f'    <rect x="{x + 0.5:.1f}" y="{y + 2.5:.1f}" width="{w - 1:.1f}" height="{h - 1:.1f}" '
            f'rx="{rx:.1f}" fill="#000000" fill-opacity="0.04" />'
        )
        out.append(
            f'    <rect x="{x + 0.5:.1f}" y="{y + 0.5:.1f}" width="{w - 1:.1f}" height="{h - 1:.1f}" '
            f'rx="{rx:.1f}" fill="url(#card-fill-light)" stroke="#000000" stroke-opacity="0.08" stroke-width="1" />'
        )
        out.append(
            f'    <path d="M {x + rx:.1f} {y + 1.5:.1f} L {x + w - rx:.1f} {y + 1.5:.1f}" '
            f'fill="none" stroke="url(#top-lip-light-{card_idx})" stroke-width="1" />'
        )
    else:
        out.append(
            f'    <rect x="{x + 0.5:.1f}" y="{y + 0.5:.1f}" width="{w - 1:.1f}" height="{h - 1:.1f}" '
            f'rx="{rx:.1f}" fill="url(#card-fill-dark)" fill-opacity="{theme["card_op"]}" '
            f'stroke="url(#card-border-dark-{card_idx})" stroke-width="1" />'
        )
    return out


def format_int(n: int) -> str:
    """Format integer with comma separators."""
    return f"{n:,}"


def render_stats_svg(stats: dict, theme_name: str) -> str:
    """Render a 740x348 Apple Minimal Glass Bento Grid SVG with rich varied choreography."""
    t = THEMES[theme_name]
    langs = compute_language_segments(stats["lang_bytes"], stats["lang_colors"], t)

    contrib_str = format_int(stats["total_contributions"])
    repos_str = format_int(stats["public_repos"])

    # Delayed Apple Odometer Roll: 740ms (1.35s) & 900ms (1.3s)
    odo1_clips, odo1_els, odo1_end_x = build_odometer_svg(
        contrib_str, f"odo-c-{theme_name}", x_start=32.0, baseline_y=86.0,
        fill_color=str(t["text_primary"]), base_delay_ms=740, dur_ms=1350,
    )
    odo2_clips, odo2_els, odo2_end_x = build_odometer_svg(
        repos_str, f"odo-r-{theme_name}", x_start=468.0, baseline_y=86.0,
        fill_color=str(t["text_primary"]), base_delay_ms=900, dur_ms=1300,
    )
    contrib_unit_x = odo1_end_x + 8
    repos_unit_x = odo2_end_x + 8

    # Dynamic aligned 1-row metrics below contributions KPI
    commits_val = format_int(stats["commits_12m"])
    prs_val = format_int(stats["prs_12m"])
    repos_act_val = format_int(stats["contributed_repos"])

    m1_x = 32.0
    m1_w = max(48.0, len(commits_val) * 9.5 + 12.0)
    div1_x = m1_x + m1_w + 8.0
    m2_x = div1_x + 12.0
    m2_w = max(26.0, len(prs_val) * 9.5 + 8.0)
    div2_x = m2_x + m2_w + 8.0
    m3_x = div2_x + 12.0

    # Card 1 52-week smooth cubic Bezier chart: x=240..416 (w=176), y=52..142 (h=90)
    raw_weekly = list(stats.get("weekly_counts", []))
    weekly_52 = ([0] * (52 - len(raw_weekly)) + raw_weekly)[-52:]
    chart_x0, chart_y_top, chart_w, chart_h = 240.0, 52.0, 176.0, 90.0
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

    # Card 2: Apple Activity-style Minimal Ring Gauge (cx=664, cy=130, r=32)
    public_n = max(1, int(stats["public_repos"]))
    active_n = min(public_n, int(stats["lang_repo_count"]))
    active_pct = (active_n / public_n) * 100.0
    gauge_cx, gauge_cy, gauge_r = 664.0, 130.0, 32.0
    circumference = 2.0 * math.pi * gauge_r
    filled_len = circumference * (active_pct / 100.0)
    gauge_offset = max(0.0, circumference - filled_len)

    # Tip dot + Luminous Ring Sweep (~14% of circumference = 50.4deg)
    arc_angle_rad = math.radians(-90.0 + (active_pct / 100.0) * 360.0)
    tip_x = gauge_cx + gauge_r * math.cos(arc_angle_rad)
    tip_y = gauge_cy + gauge_r * math.sin(arc_angle_rad)

    sweep_a = math.radians(50.4)
    sx1, sy1 = gauge_cx, gauge_cy - gauge_r
    sx2 = gauge_cx + gauge_r * math.sin(sweep_a)
    sy2 = gauge_cy - gauge_r * math.cos(sweep_a)
    ring_sweep_d = f"M {sx1:.2f} {sy1:.2f} A {gauge_r:.1f} {gauge_r:.1f} 0 0 1 {sx2:.2f} {sy2:.2f}"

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

    # Card 3: Cascading Top Languages Bar (height=8, rx=4, 2px gaps, start 1100ms, stagger 95ms)
    bar_x = 32.0
    bar_y = 240.0
    bar_h = 8.0
    bar_total_w = 676.0
    gap_px = 2.0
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
        delay_ms = 1100 + idx * 95
        seg_css.append(
            f"      .seg-{idx} {{ transform-box: fill-box; transform-origin: left center; "
            f"animation: scale-x-in 800ms cubic-bezier(0.16, 1, 0.3, 1) {delay_ms}ms both; }}"
        )
        bar_rects.append(
            f'        <rect x="{cursor_x:.2f}" y="{bar_y:.1f}" width="{seg_w:.2f}" height="{bar_h:.1f}" '
            f'class="seg-item seg-{idx}" fill="{html.escape(item["color"], quote=True)}" />'
        )
        cursor_x += seg_w + gap_px

    # Diagonal Legend Wave: stagger = (col + row) * 85ms starting 1320ms
    col_starts = [32, 268, 504]
    col_widths = [204, 204, 204]
    col_ends = [236, 472, 708]
    row_y = [276, 308]
    legend_nodes: list[str] = []
    for idx, item in enumerate(langs[:6]):
        col = idx % 3
        row = idx // 3
        diag = col + row
        x_col = col_starts[col]
        w_col = col_widths[col]
        cx = x_col + 3.5
        cy = row_y[row] - 4
        name_x = x_col + 14
        pct_x = col_ends[col]
        y_text = row_y[row]
        mini_y = y_text + 8
        mini_fill_w = max(4.0, round(w_col * (item["pct"] / 100.0), 2))

        base_d = 1320 + diag * 85
        shimmer_delay = f"{(2.8 + diag * 0.35):.2f}s"

        legend_nodes.extend(
            [
                "    <g>",
                f'      <g opacity="1" class="leg-dot-pop" style="animation: dot-spring 400ms cubic-bezier(0.34, 1.56, 0.64, 1) {base_d}ms both;">',
                f'        <circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.5" class="dot-shimmer" style="animation: dot-shimmer 9s ease-in-out {shimmer_delay} infinite;" fill="{html.escape(item["color"], quote=True)}" />',
                "      </g>",
                (
                    f'      <text x="{name_x}" y="{y_text}" opacity="1" class="leg-name" '
                    f'style="animation: slide-right-in 480ms cubic-bezier(0.16, 1, 0.3, 1) {base_d + 25}ms both;" '
                    f'font-family=\'{SANS_FONT}\' font-size="13" font-weight="500" fill="{t["text_primary"]}">'
                    f'{html.escape(item["name"])}</text>'
                ),
                (
                    f'      <text x="{pct_x}" y="{y_text}" text-anchor="end" opacity="1" class="tabular leg-pct" '
                    f'style="font-variant-numeric: tabular-nums; animation: fade-in 480ms cubic-bezier(0.16, 1, 0.3, 1) {base_d + 65}ms both;" '
                    f'font-family=\'{MONO_FONT}\' font-size="12.5" font-weight="400" fill="{t["text_muted"]}">'
                    f'{item["label_pct"]:.1f}%</text>'
                ),
                f'      <rect x="{x_col}" y="{mini_y}" width="{w_col}" height="3" rx="1.5" opacity="1" class="leg-track" style="animation: fade-in 400ms ease {base_d}ms both;" fill="{t["track"]}" fill-opacity="{t["track_op"]}" />',
                (
                    f'      <rect x="{x_col}" y="{mini_y}" width="{mini_fill_w:.2f}" height="3" rx="1.5" '
                    f'class="mini-bar" style="animation: scale-x-in 720ms cubic-bezier(0.16, 1, 0.3, 1) {base_d + 85}ms both;" '
                    f'fill="{html.escape(item["color"], quote=True)}" />'
                ),
                "    </g>",
            ]
        )

    shell_clip_id = f"stats-shell-clip-{theme_name}"
    chart_clip_id = f"chart-area-clip-{theme_name}"
    clip_bar_id = f"lang-bar-clip-{theme_name}"
    area_grad_id = f"spark-area-grad-{theme_name}"

    if theme_name == "dark":
        shell_stroke_attrs = 'stroke="url(#shell-border-dark)" stroke-width="1"'
        shell_lip_el = ""
        card_defs = [
            '    <linearGradient id="shell-border-dark" x1="-0.2" y1="0" x2="0.8" y2="1">',
            '      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.05" />',
            '      <stop offset="35%" stop-color="#FFFFFF" stop-opacity="0.16" />',
            '      <stop offset="68%" stop-color="#FFFFFF" stop-opacity="0.05" />',
            '      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0.04" />',
            '      <animate attributeName="x1" values="-0.2;0.45;-0.2" dur="19s" repeatCount="indefinite" />',
            '      <animate attributeName="x2" values="0.8;1.35;0.8" dur="19s" repeatCount="indefinite" />',
            "    </linearGradient>",
            '    <linearGradient id="card-fill-dark" x1="0" y1="0" x2="0" y2="1">',
            f'      <stop offset="0%" stop-color="{t["card_top"]}" />',
            f'      <stop offset="100%" stop-color="{t["card_bot"]}" />',
            "    </linearGradient>",
        ]
        for idx_c, period in [(1, "13s"), (2, "15s"), (3, "17s")]:
            card_defs.extend([
                f'    <linearGradient id="card-border-dark-{idx_c}" x1="-0.2" y1="0" x2="0.8" y2="1">',
                f'      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="{t["border_base"]}" />',
                f'      <stop offset="35%" stop-color="#FFFFFF" stop-opacity="{t["border_peak"]}" />',
                f'      <stop offset="68%" stop-color="#FFFFFF" stop-opacity="{t["border_base"]}" />',
                f'      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="{t["border_bot"]}" />',
                f'      <animate attributeName="x1" values="-0.2;0.45;-0.2" dur="{period}" repeatCount="indefinite" />',
                f'      <animate attributeName="x2" values="0.8;1.35;0.8" dur="{period}" repeatCount="indefinite" />',
                "    </linearGradient>",
            ])
    else:
        shell_stroke_attrs = 'stroke="#000000" stroke-opacity="0.07" stroke-width="1"'
        shell_lip_el = '\n  <path d="M 25 1.5 L 715 1.5" fill="none" stroke="url(#shell-lip-light)" stroke-width="1" />'
        card_defs = [
            '    <linearGradient id="card-fill-light" x1="0" y1="0" x2="0" y2="1">',
            f'      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="{t["card_top_op"]}" />',
            f'      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="{t["card_bot_op"]}" />',
            "    </linearGradient>",
            '    <linearGradient id="shell-lip-light" x1="-0.2" y1="0" x2="0.8" y2="0">',
            '      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.25" />',
            '      <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.98" />',
            '      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0.25" />',
            '      <animate attributeName="x1" values="-0.2;0.45;-0.2" dur="19s" repeatCount="indefinite" />',
            '      <animate attributeName="x2" values="0.8;1.35;0.8" dur="19s" repeatCount="indefinite" />',
            "    </linearGradient>",
        ]
        for idx_c, period in [(1, "13s"), (2, "15s"), (3, "17s")]:
            card_defs.extend([
                f'    <linearGradient id="top-lip-light-{idx_c}" x1="-0.2" y1="0" x2="0.8" y2="0">',
                '      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.25" />',
                '      <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.98" />',
                '      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0.25" />',
                f'      <animate attributeName="x1" values="-0.2;0.45;-0.2" dur="{period}" repeatCount="indefinite" />',
                f'      <animate attributeName="x2" values="0.8;1.35;0.8" dur="{period}" repeatCount="indefinite" />',
                "    </linearGradient>",
            ])

    lines = [
        '<svg width="740" height="348" viewBox="0 0 740 348" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="stats-title">',
        f'  <title id="stats-title">{html.escape(USERNAME)} GitHub activity, repositories, and top languages</title>',
        "  <defs>",
        "    <style>",
        "      .tabular { font-variant-numeric: tabular-nums; }",
        "      @keyframes ambient-in { from { opacity: 0; transform: scale(0.92); } to { opacity: 1; transform: scale(1); } }",
        "      @keyframes ambient-orbit { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }",
        "      @keyframes bloom-left { from { opacity: 0; transform: translate(-6px, 14px) scale(0.978); } to { opacity: 1; transform: translate(0px, 0px) scale(1); } }",
        "      @keyframes bloom-right { from { opacity: 0; transform: translate(6px, 14px) scale(0.978); } to { opacity: 1; transform: translate(0px, 0px) scale(1); } }",
        "      @keyframes bloom-up { from { opacity: 0; transform: translateY(16px) scale(0.984); } to { opacity: 1; transform: translateY(0px) scale(1); } }",
        "      @keyframes odo-roll { from { transform: translateY(160px); } to { transform: translateY(0px); } }",
        "      @keyframes scale-x-in { from { transform: scaleX(0); } to { transform: scaleX(1); } }",
        "      @keyframes scale-y-in { from { transform: scaleY(0); } to { transform: scaleY(1); } }",
        "      @keyframes fade-in { from { opacity: 0; } to { opacity: 1; } }",
        "      @keyframes slide-right-in { from { opacity: 0; transform: translateX(-6px); } to { opacity: 1; transform: translateX(0px); } }",
        "      @keyframes slide-left-in { from { opacity: 0; transform: translateX(6px); } to { opacity: 1; transform: translateX(0px); } }",
        "      @keyframes dot-spring { from { opacity: 0; transform: scale(0); } to { opacity: 1; transform: scale(1); } }",
        "      @keyframes spark-draw {",
        "        0% { stroke-dasharray: 100 100; stroke-dashoffset: 100; }",
        "        99% { stroke-dasharray: 100 100; stroke-dashoffset: 0; }",
        "        100% { stroke-dasharray: none; stroke-dashoffset: 0; }",
        "      }",
        "      @keyframes area-rise { from { opacity: 0; transform: scaleY(0); } to { opacity: 1; transform: scaleY(1); } }",
        "      @keyframes area-breath { 0%, 100% { opacity: 0.88; } 50% { opacity: 1; } }",
        "      @keyframes peak-halo { 0% { opacity: 0.45; transform: scale(0.9); } 75%, 100% { opacity: 0; transform: scale(2.4); } }",
        f"      @keyframes gauge-fill {{ from {{ stroke-dashoffset: {circumference:.2f}; }} to {{ stroke-dashoffset: {gauge_offset:.2f}; }} }}",
        "      @keyframes gauge-settle { from { opacity: 0; transform: scale(0.90); } to { opacity: 1; transform: scale(1); } }",
        "      @keyframes tip-breathe { 0%, 100% { opacity: 0.75; transform: scale(0.88); } 50% { opacity: 1; transform: scale(1.15); } }",
        "      @keyframes ind-pulse { 0%, 100% { opacity: 0.35; transform: scale(0.9); } 50% { opacity: 1; transform: scale(1.18); } }",
        "      @keyframes bar-glint-sweep { 0% { opacity: 0; transform: translateX(0px); } 6% { opacity: 1; transform: translateX(48px); } 26% { opacity: 1; transform: translateX(760px); } 30%, 100% { opacity: 0; transform: translateX(760px); } }",
        "      @keyframes dot-shimmer { 0%, 100% { opacity: 0.82; transform: scale(1); } 50% { opacity: 1; transform: scale(1.15); } }",
        "",
        "      .ambient-in { transform-box: fill-box; transform-origin: center; animation: ambient-in 900ms cubic-bezier(0.16, 1, 0.3, 1) 180ms both; }",
        "      .ambient-orbit { transform-box: view-box; transform-origin: 632px 32px; animation: ambient-orbit 18s linear infinite; }",
        "      .card1-wrap { transform-box: fill-box; transform-origin: center; animation: bloom-left 880ms cubic-bezier(0.16, 1, 0.3, 1) 480ms both; }",
        "      .card2-wrap { transform-box: fill-box; transform-origin: center; animation: bloom-right 880ms cubic-bezier(0.16, 1, 0.3, 1) 640ms both; }",
        "      .card3-wrap { transform-box: fill-box; transform-origin: center; animation: bloom-up 880ms cubic-bezier(0.16, 1, 0.3, 1) 800ms both; }",
        "",
        "      .m-div-1 { transform-box: fill-box; transform-origin: top center; animation: scale-y-in 500ms cubic-bezier(0.16, 1, 0.3, 1) 1080ms both; }",
        "      .m-div-2 { transform-box: fill-box; transform-origin: top center; animation: scale-y-in 500ms cubic-bezier(0.16, 1, 0.3, 1) 1140ms both; }",
        "      .met-0 { animation: fade-in 500ms cubic-bezier(0.16, 1, 0.3, 1) 1120ms both; }",
        "      .met-1 { animation: fade-in 500ms cubic-bezier(0.16, 1, 0.3, 1) 1210ms both; }",
        "      .met-2 { animation: fade-in 500ms cubic-bezier(0.16, 1, 0.3, 1) 1300ms both; }",
        "",
        "      .grid-line { transform-box: fill-box; transform-origin: left center; }",
        "      .gl-0 { animation: scale-x-in 650ms cubic-bezier(0.16, 1, 0.3, 1) 860ms both; }",
        "      .gl-1 { animation: scale-x-in 650ms cubic-bezier(0.16, 1, 0.3, 1) 930ms both; }",
        "      .gl-2 { animation: scale-x-in 650ms cubic-bezier(0.16, 1, 0.3, 1) 1000ms both; }",
        "      .spark-line { animation: spark-draw 1.45s cubic-bezier(0.22, 1, 0.36, 1) 1020ms both; }",
        "      .spark-area { transform-box: fill-box; transform-origin: center bottom; animation: area-rise 750ms cubic-bezier(0.16, 1, 0.3, 1) 1550ms both; }",
        "      .area-breath { animation: area-breath 7s ease-in-out 2.4s infinite; }",
        "      .peak-dot { transform-box: fill-box; transform-origin: center; animation: dot-spring 450ms cubic-bezier(0.34, 1.56, 0.64, 1) 1820ms both; }",
        "      .peak-lbl { animation: slide-left-in 480ms cubic-bezier(0.16, 1, 0.3, 1) 1880ms both; }",
        "      .peak-halo { transform-box: fill-box; transform-origin: center; animation: peak-halo 4.5s cubic-bezier(0.16, 1, 0.3, 1) 2.2s infinite; }",
        "      .spark-glider { animation: fade-in 420ms cubic-bezier(0.16, 1, 0.3, 1) 2.4s both; }",
        "",
        "      .gauge-track { animation: fade-in 450ms cubic-bezier(0.16, 1, 0.3, 1) 920ms both; }",
        "      .gauge-arc { animation: gauge-fill 1.45s cubic-bezier(0.16, 1, 0.3, 1) 1060ms both; }",
        "      .gauge-text { transform-box: fill-box; transform-origin: center; animation: gauge-settle 600ms cubic-bezier(0.16, 1, 0.3, 1) 1380ms both; }",
        "      .ring-sweep { animation: fade-in 400ms ease 2.2s both; }",
        "      .ring-tip { transform-box: fill-box; transform-origin: center; animation: fade-in 320ms ease 2.2s both, tip-breathe 3.6s ease-in-out 2.5s infinite; }",
        "      .repo-row-1 { animation: slide-right-in 500ms cubic-bezier(0.16, 1, 0.3, 1) 1180ms both; }",
        "      .repo-row-2 { animation: slide-right-in 500ms cubic-bezier(0.16, 1, 0.3, 1) 1290ms both; }",
        "      .ind-a { transform-box: fill-box; transform-origin: center; animation: ind-pulse 6s ease-in-out 2.0s infinite; }",
        "      .ind-b { transform-box: fill-box; transform-origin: center; animation: ind-pulse 6s ease-in-out 5.0s infinite; }",
        "",
        "      .bar-track { animation: fade-in 450ms cubic-bezier(0.16, 1, 0.3, 1) 980ms both; }",
        *seg_css,
        "      .bar-glint { animation: bar-glint-sweep 7.5s cubic-bezier(0.16, 1, 0.3, 1) 2.5s infinite; }",
        "      .leg-dot-pop { transform-box: fill-box; transform-origin: center; }",
        "      .dot-shimmer { transform-box: fill-box; transform-origin: center; }",
        "      .mini-bar { transform-box: fill-box; transform-origin: left center; }",
        "      @media (prefers-reduced-motion: reduce) {",
        "        .spark-glider, .peak-halo, .ring-sweep, .bar-glint {",
        "          animation: none !important;",
        "          opacity: 0 !important;",
        "          display: none !important;",
        "        }",
        "        .ambient-in, .ambient-orbit, .card1-wrap, .card2-wrap, .card3-wrap, .odo-col,",
        "        .m-div-1, .m-div-2, .met-0, .met-1, .met-2, .grid-line,",
        "        .spark-line, .spark-area, .area-breath, .peak-dot, .peak-lbl,",
        "        .gauge-track, .gauge-text, .ring-tip, .repo-row-1, .repo-row-2, .ind-a, .ind-b,",
        "        .bar-track, .seg-item, .leg-dot-pop, .dot-shimmer, .leg-name, .leg-pct, .leg-track, .mini-bar {",
        "          animation: none !important;",
        "          opacity: 1 !important;",
        "          transform: none !important;",
        "          stroke-dasharray: none !important;",
        "          stroke-dashoffset: 0 !important;",
        "        }",
        f"        .gauge-arc {{ animation: none !important; stroke-dasharray: {circumference:.2f} !important; stroke-dashoffset: {gauge_offset:.2f} !important; }}",
        "      }",
        "    </style>",
        "",
        f'    <radialGradient id="ambient-{theme_name}" cx="50%" cy="50%" r="50%">',
        f'      <stop offset="0%" stop-color="{t["ambient_a"]}" stop-opacity="{t["ambient_a_op"]}" />',
        f'      <stop offset="60%" stop-color="{t["ambient_b"]}" stop-opacity="{t["ambient_b_op"]}" />',
        f'      <stop offset="100%" stop-color="{t["shell_bg"]}" stop-opacity="0" />',
        "    </radialGradient>",
        *card_defs,
        f'    <linearGradient id="{area_grad_id}" x1="0" y1="0" x2="0" y2="1">',
        f'      <stop offset="0%" stop-color="{t["accent"]}" stop-opacity="{t["area_op"]}" />',
        f'      <stop offset="100%" stop-color="{t["accent"]}" stop-opacity="0" />',
        "    </linearGradient>",
        f'    <clipPath id="{shell_clip_id}"><rect x="0.5" y="0.5" width="739" height="347" rx="24" /></clipPath>',
        f'    <clipPath id="{chart_clip_id}"><rect x="{chart_x0:.1f}" y="{chart_y_top:.1f}" width="{chart_w:.1f}" height="{chart_h:.1f}" /></clipPath>',
        *odo1_clips,
        *odo2_clips,
        f'    <clipPath id="{clip_bar_id}">',
        f'      <rect x="32" y="{bar_y:.1f}" width="676" height="{bar_h:.1f}" rx="4" />',
        "    </clipPath>",
        "  </defs>",
        "",
        # Outer Shell + Closed Orbit Ambient Light
        f'  <rect x="0.5" y="0.5" width="739" height="347" rx="24" fill="{t["shell_bg"]}" {shell_stroke_attrs} />{shell_lip_el}',
        f'  <g clip-path="url(#{shell_clip_id})">',
        '    <g class="ambient-orbit">',
        f'      <ellipse cx="652" cy="24" rx="310" ry="250" fill="url(#ambient-{theme_name})" opacity="1" class="ambient-in" />',
        "    </g>",
        "  </g>",
        "",
        # Card 1: Activity (~60%)
        '  <g opacity="1" class="card1-wrap">',
        *render_apple_card(12, 12, 424, 176, 18, 1, t, theme_name),
        f'    <text x="32" y="38" font-family=\'{SANS_FONT}\' font-size="13" font-weight="500" fill="{t["text_secondary"]}">Activity, last 12 months</text>',
        f'    <text x="{contrib_unit_x:.1f}" y="86" font-family=\'{SANS_FONT}\' font-size="13.5" font-weight="400" fill="{t["text_secondary"]}">contributions</text>',
        "",
        "    <!-- 1 Aligned Metric Row with Drawing Hairline Dividers -->",
        f'    <g opacity="1" class="met-0">',
        f'      <text x="{m1_x:.1f}" y="142" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="15" font-weight="600" fill="{t["text_primary"]}">{html.escape(commits_val)}</text>',
        f'      <text x="{m1_x:.1f}" y="160" font-family=\'{SANS_FONT}\' font-size="11.5" font-weight="400" fill="{t["text_muted"]}">commits</text>',
        "    </g>",
        f'    <line x1="{div1_x:.1f}" y1="130" x2="{div1_x:.1f}" y2="162" class="m-div-1" stroke="{t["divider"]}" stroke-opacity="{t["divider_op"]}" stroke-width="1" />',
        f'    <g opacity="1" class="met-1">',
        f'      <text x="{m2_x:.1f}" y="142" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="15" font-weight="600" fill="{t["text_primary"]}">{html.escape(prs_val)}</text>',
        f'      <text x="{m2_x:.1f}" y="160" font-family=\'{SANS_FONT}\' font-size="11.5" font-weight="400" fill="{t["text_muted"]}">PRs</text>',
        "    </g>",
        f'    <line x1="{div2_x:.1f}" y1="130" x2="{div2_x:.1f}" y2="162" class="m-div-2" stroke="{t["divider"]}" stroke-opacity="{t["divider_op"]}" stroke-width="1" />',
        f'    <g opacity="1" class="met-2">',
        f'      <text x="{m3_x:.1f}" y="142" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="15" font-weight="600" fill="{t["text_primary"]}">{html.escape(repos_act_val)}</text>',
        f'      <text x="{m3_x:.1f}" y="160" font-family=\'{SANS_FONT}\' font-size="11.5" font-weight="400" fill="{t["text_muted"]}">active repos</text>',
        "    </g>",
        "",
        "    <!-- Multi-Stage Perceptual 52-Week Chart -->",
        f'    <line x1="{chart_x0:.1f}" y1="{chart_y_top:.1f}" x2="{chart_x0 + chart_w:.1f}" y2="{chart_y_top:.1f}" class="grid-line gl-0" stroke="{t["divider"]}" stroke-opacity="{t["grid_op"]}" stroke-width="1" />',
        f'    <line x1="{chart_x0:.1f}" y1="{chart_y_top + chart_h / 2:.1f}" x2="{chart_x0 + chart_w:.1f}" y2="{chart_y_top + chart_h / 2:.1f}" class="grid-line gl-1" stroke="{t["divider"]}" stroke-opacity="{t["grid_op"]}" stroke-width="1" />',
        f'    <line x1="{chart_x0:.1f}" y1="{chart_y_top + chart_h:.1f}" x2="{chart_x0 + chart_w:.1f}" y2="{chart_y_top + chart_h:.1f}" class="grid-line gl-2" stroke="{t["divider"]}" stroke-opacity="{t["base_op"]}" stroke-width="1" />',
        '    <g opacity="1" class="area-breath">',
        f'      <path d="{spark_area_d}" opacity="1" class="spark-area" fill="url(#{area_grad_id})" />',
        "    </g>",
        f'    <g clip-path="url(#{chart_clip_id})">',
        '      <g opacity="0" class="spark-glider">',
        f'        <line x1="0" y1="2" x2="0" y2="{chart_h:.1f}" stroke="{t["accent"]}" stroke-opacity="0.16" stroke-width="1" />',
        f'        <animateMotion path="{spark_d}" dur="9s" begin="2.4s" repeatCount="indefinite" calcMode="spline" keySplines="0.42 0 0.58 1" keyTimes="0;1" />',
        "      </g>",
        "    </g>",
        f'    <path d="{spark_d}" pathLength="100" class="spark-line" stroke="{t["accent"]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" />',
        f'    <circle cx="{peak_x:.2f}" cy="{peak_y:.2f}" r="3.2" fill="none" stroke="{t["accent"]}" stroke-width="1" opacity="0" class="peak-halo" />',
        f'    <circle cx="{peak_x:.2f}" cy="{peak_y:.2f}" r="2.8" opacity="1" class="peak-dot" fill="{t["accent"]}" />',
        f'    <text x="{peak_lbl_x:.1f}" y="{peak_lbl_y:.1f}" text-anchor="{peak_anchor}" opacity="1" class="tabular peak-lbl" style="font-variant-numeric: tabular-nums;" font-family=\'{MONO_FONT}\' font-size="10" font-weight="500" fill="{t["accent_text"]}">{html.escape(peak_label)}</text>',
        '    <g opacity="0" class="spark-glider">',
        f'      <circle cx="0" cy="0" r="6" fill="{t["accent"]}" fill-opacity="0.18" />',
        f'      <circle cx="0" cy="0" r="2.6" fill="{t["accent"]}" />',
        '      <circle cx="0" cy="0" r="1" fill="#FFFFFF" />',
        f'      <animateMotion path="{spark_d}" dur="9s" begin="2.4s" repeatCount="indefinite" calcMode="spline" keySplines="0.42 0 0.58 1" keyTimes="0;1" />',
        "    </g>",
        f'    <text x="{chart_x0:.1f}" y="160" font-family=\'{MONO_FONT}\' font-size="10" font-weight="400" fill="{t["text_muted"]}">Q1</text>',
        f'    <text x="{chart_x0 + chart_w * 0.33:.1f}" y="160" font-family=\'{MONO_FONT}\' font-size="10" font-weight="400" fill="{t["text_muted"]}">Q2</text>',
        f'    <text x="{chart_x0 + chart_w * 0.66:.1f}" y="160" font-family=\'{MONO_FONT}\' font-size="10" font-weight="400" fill="{t["text_muted"]}">Q3</text>',
        f'    <text x="{chart_x0 + chart_w:.1f}" y="160" text-anchor="end" font-family=\'{MONO_FONT}\' font-size="10" font-weight="400" fill="{t["text_muted"]}">Q4</text>',
        *odo1_els,
        "  </g>",
        "",
        # Card 2: Repositories (~40%) + Apple Watch Ring Momentum
        '  <g opacity="1" class="card2-wrap">',
        *render_apple_card(448, 12, 280, 176, 18, 2, t, theme_name),
        f'    <text x="468" y="38" font-family=\'{SANS_FONT}\' font-size="13" font-weight="500" fill="{t["text_secondary"]}">Repositories</text>',
        *repo_extra_svg,
        f'    <text x="{repos_unit_x:.1f}" y="86" font-family=\'{SANS_FONT}\' font-size="13.5" font-weight="400" fill="{t["text_secondary"]}">public repos</text>',
        '    <g opacity="1" class="repo-row-1">',
        f'      <circle cx="470" cy="138" r="2" fill="{t["accent"]}" opacity="1" class="ind-a" />',
        f'      <text x="479" y="142" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="13" font-weight="500" fill="{t["text_primary"]}">{html.escape(followers_lbl)}</text>',
        "    </g>",
        '    <g opacity="1" class="repo-row-2">',
        f'      <circle cx="470" cy="156" r="2" fill="{t["text_muted"]}" opacity="1" class="ind-b" />',
        f'      <text x="479" y="160" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12" font-weight="400" fill="{t["text_muted"]}">{html.escape(owned_lbl)}</text>',
        "    </g>",
        "",
        "    <!-- Apple Activity-Style Minimal Ring Gauge (exact 2*pi*r circumference) -->",
        f'    <circle cx="{gauge_cx:.1f}" cy="{gauge_cy:.1f}" r="{gauge_r:.1f}" fill="none" opacity="1" class="gauge-track" stroke="{t["track"]}" stroke-opacity="{t["track_op"]}" stroke-width="5" />',
        f'    <circle cx="{gauge_cx:.1f}" cy="{gauge_cy:.1f}" r="{gauge_r:.1f}" fill="none" stroke="{t["accent"]}" stroke-width="5" stroke-linecap="round" stroke-dasharray="{circumference:.2f}" stroke-dashoffset="{gauge_offset:.2f}" transform="rotate(-90 {gauge_cx:.1f} {gauge_cy:.1f})" class="gauge-arc" />',
        f'    <path d="{ring_sweep_d}" fill="none" stroke="{t["sweep_col"]}" stroke-opacity="0.34" stroke-width="3" stroke-linecap="round" opacity="0" class="ring-sweep">',
        f'      <animateTransform attributeName="transform" type="rotate" from="0 {gauge_cx:.1f} {gauge_cy:.1f}" to="360 {gauge_cx:.1f} {gauge_cy:.1f}" dur="8.5s" repeatCount="indefinite" />',
        "    </path>",
        f'    <circle cx="{tip_x:.2f}" cy="{tip_y:.2f}" r="1.8" fill="#FFFFFF" opacity="1" class="ring-tip" />',
        '    <g opacity="1" class="gauge-text">',
        f'      <text x="{gauge_cx:.1f}" y="{gauge_cy + 1:.1f}" text-anchor="middle" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{MONO_FONT}\' font-size="13" font-weight="600" fill="{t["text_primary"]}">{active_pct:.0f}%</text>',
        f'      <text x="{gauge_cx:.1f}" y="{gauge_cy + 15:.1f}" text-anchor="middle" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{MONO_FONT}\' font-size="10" font-weight="400" fill="{t["text_muted"]}">{active_n}/{public_n}</text>',
        "    </g>",
        *odo2_els,
        "  </g>",
        "",
        # Card 3: Top languages (100%)
        '  <g opacity="1" class="card3-wrap">',
        *render_apple_card(12, 200, 716, 136, 18, 3, t, theme_name),
        f'    <text x="32" y="224" font-family=\'{SANS_FONT}\' font-size="13" font-weight="500" fill="{t["text_secondary"]}">Top languages</text>',
        f'    <text x="708" y="224" text-anchor="end" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12" font-weight="400" fill="{t["text_muted"]}">{html.escape(lang_caption)}</text>',
        f'    <rect x="32" y="{bar_y:.1f}" width="676" height="{bar_h:.1f}" rx="4" opacity="1" class="bar-track" fill="{t["track"]}" fill-opacity="{t["track_op"]}" />',
        f'    <g clip-path="url(#{clip_bar_id})">',
        *bar_rects,
        f'      <polygon points="-28,238 -12,238 -20,250 -36,250" fill="#FFFFFF" fill-opacity="{t["bar_glint_op"]}" opacity="0" class="bar-glint" />',
        "    </g>",
        *legend_nodes,
        "  </g>",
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
