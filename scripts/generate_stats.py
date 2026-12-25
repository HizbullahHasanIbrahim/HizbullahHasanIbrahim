#!/usr/bin/env python3
"""Generate Light and Dark GitHub stats Bento Grid SVGs with studio motion."""

from __future__ import annotations

import datetime as dt
import html
import json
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
        "shell_bg": "#0F141B",
        "card_bg": "#151B24",
        "border": "#26303D",
        "text_primary": "#E6EDF5",
        "text_secondary": "#9AA7B8",
        "text_muted": "#8593A5",
        "accent": "#58A6FF",
        "bar_track": "#1F2733",
        "other_lang": "#6E7B8C",
        "lang_colors": {
            "TypeScript": "#4C8EDB",
            "PHP": "#7382B8",
            "JavaScript": "#D4B85B",
            "Blade": "#D6685C",
            "CSS": "#8B6CC1",
            "Astro": "#D97E4A",
            "Vue": "#5AA382",
            "HTML": "#D16952",
            "Python": "#5386B5",
        },
    },
    "light": {
        "shell_bg": "#F4F6F9",
        "card_bg": "#FFFFFF",
        "border": "#D4DCE6",
        "text_primary": "#18202A",
        "text_secondary": "#4A5565",
        "text_muted": "#5E6977",
        "accent": "#0969DA",
        "bar_track": "#E4E9F0",
        "other_lang": "#5E6977",
        "lang_colors": {
            "TypeScript": "#2B6CB0",
            "PHP": "#546196",
            "JavaScript": "#B78916",
            "Blade": "#C54B43",
            "CSS": "#6D4AA8",
            "Astro": "#C45E26",
            "Vue": "#3B8564",
            "HTML": "#C0523B",
            "Python": "#356899",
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
            color = edge["node"].get("color") or "#6E7B8C"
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
            lang_colors[name] = "#6E7B8C"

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

    # Approximate trailing weekly curve from public events when GraphQL is unavailable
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


def build_sparkline_path(
    values: list[int],
    x0: float,
    y_top: float,
    width: float,
    height: float,
) -> tuple[str, float, float]:
    """Build a bounded midpoint quadratic Bezier SVG path and return (d, end_x, end_y)."""
    y_base = y_top + height
    if not values:
        return f"M {x0:.2f},{y_base:.2f} L {x0 + width:.2f},{y_base:.2f}", x0 + width, y_base

    max_val = max(values)
    if max_val <= 0:
        return f"M {x0:.2f},{y_base:.2f} L {x0 + width:.2f},{y_base:.2f}", x0 + width, y_base

    count = len(values)
    step = width / max(1, count - 1)
    pts = [
        (
            x0 + idx * step,
            y_base - (val / max_val) * height,
        )
        for idx, val in enumerate(values)
    ]
    if len(pts) == 1:
        px, py = pts[0]
        return f"M {x0:.2f},{py:.2f} L {x0 + width:.2f},{py:.2f}", x0 + width, py

    commands = [f"M {pts[0][0]:.2f},{pts[0][1]:.2f}"]
    for i in range(1, len(pts) - 1):
        cx, cy = pts[i]
        nx, ny = pts[i + 1]
        mx, my = (cx + nx) / 2.0, (cy + ny) / 2.0
        commands.append(f"Q {cx:.2f},{cy:.2f} {mx:.2f},{my:.2f}")
    last_x, last_y = pts[-1]
    commands.append(f"L {last_x:.2f},{last_y:.2f}")
    return " ".join(commands), last_x, last_y


def estimate_kpi_offset(formatted_number: str) -> int:
    """Estimate conservative pixel width for 32px semibold digits to align inline units."""
    width = 0
    for ch in formatted_number:
        if ch.isdigit():
            width += 19
        elif ch in (",", "."):
            width += 9
        else:
            width += 16
    return width + 8


def format_int(n: int) -> str:
    """Format integer with comma separators."""
    return f"{n:,}"


def render_stats_svg(stats: dict, theme_name: str) -> str:
    """Render a 740x324 asymmetric Bento Grid SVG with GPU-friendly animations."""
    t = THEMES[theme_name]
    langs = compute_language_segments(stats["lang_bytes"], stats["lang_colors"], t)

    contrib_str = format_int(stats["total_contributions"])
    contrib_unit_x = 32 + estimate_kpi_offset(contrib_str)

    repos_str = format_int(stats["public_repos"])
    repos_unit_x = 468 + estimate_kpi_offset(repos_str)

    commits_lbl = f"{format_int(stats['commits_12m'])} commits"
    prs_lbl = f"{format_int(stats['prs_12m'])} PRs"
    repos_act_lbl = f"{format_int(stats['contributed_repos'])} active repos"

    spark_d, spark_end_x, spark_end_y = build_sparkline_path(
        stats.get("weekly_counts", []),
        x0=252.0,
        y_top=52.0,
        width=160.0,
        height=44.0,
    )

    followers_n = int(stats["followers"])
    followers_lbl = f"{format_int(followers_n)} {'follower' if followers_n == 1 else 'followers'}"
    owned_lbl = f"{format_int(stats['public_repos'])} owned repositories"

    # Dynamic secondary metrics: only show stars/forks when > 0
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
            f'    <text x="468" y="114" class="tabular" style="font-variant-numeric: tabular-nums;" '
            f'font-family=\'{SANS_FONT}\' font-size="12.5" font-weight="500" fill="{t["text_secondary"]}">'
            f'{html.escape(", ".join(repo_extra_items))}</text>'
        )

    lang_caption = f"{format_int(stats['lang_repo_count'])} active codebases"

    # Language bar: x=32..708 (width=676), y=214, height=8, rx=4
    bar_x = 32.0
    bar_total_w = 676.0
    bar_rects: list[str] = []
    cursor_x = bar_x
    for idx, item in enumerate(langs):
        seg_w = (
            bar_total_w - (cursor_x - bar_x)
            if idx == len(langs) - 1
            else round(bar_total_w * (item["pct"] / 100.0), 2)
        )
        if seg_w <= 0:
            continue
        bar_rects.append(
            f'        <rect x="{cursor_x:.2f}" y="214" width="{seg_w:.2f}" height="8" fill="{html.escape(item["color"], quote=True)}" />'
        )
        cursor_x += seg_w

    # 3x2 Legend Grid: 3 columns of 204px with 32px gaps inside x=32..708
    col_starts = [32, 268, 504]
    col_ends = [236, 472, 708]
    row_y = [252, 280]
    legend_nodes: list[str] = []
    for idx, item in enumerate(langs[:6]):
        col = idx % 3
        row = idx // 3
        cx = col_starts[col] + 5
        cy = row_y[row] - 4
        name_x = col_starts[col] + 16
        pct_x = col_ends[col]
        y_text = row_y[row]
        legend_nodes.extend(
            [
                f'    <g opacity="1" class="legend-item leg-{idx}">',
                f'      <circle cx="{cx}" cy="{cy}" r="4" fill="{html.escape(item["color"], quote=True)}" />',
                (
                    f'      <text x="{name_x}" y="{y_text}" font-family=\'{SANS_FONT}\' '
                    f'font-size="13" font-weight="500" fill="{t["text_primary"]}">'
                    f'{html.escape(item["name"])}</text>'
                ),
                (
                    f'      <text x="{pct_x}" y="{y_text}" text-anchor="end" class="tabular" '
                    f'style="font-variant-numeric: tabular-nums;" font-family=\'{MONO_FONT}\' '
                    f'font-size="12.5" font-weight="400" fill="{t["text_muted"]}">'
                    f'{item["label_pct"]:.1f}%</text>'
                ),
                "    </g>",
            ]
        )

    clip_id = f"lang-bar-clip-{theme_name}"
    lines = [
        '<svg width="740" height="324" viewBox="0 0 740 324" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="stats-title">',
        f'  <title id="stats-title">{html.escape(USERNAME)} GitHub activity, repositories, and top languages</title>',
        "  <defs>",
        "    <style>",
        "      .tabular { font-variant-numeric: tabular-nums; }",
        "      @keyframes card-rise {",
        "        from { opacity: 0; transform: translateY(8px); }",
        "        to { opacity: 1; transform: translateY(0); }",
        "      }",
        "      @keyframes spark-draw {",
        "        from { stroke-dashoffset: 1; }",
        "        to { stroke-dashoffset: 0; }",
        "      }",
        "      @keyframes fade-in {",
        "        from { opacity: 0; }",
        "        to { opacity: 1; }",
        "      }",
        "      @keyframes bar-grow {",
        "        from { transform: scaleX(0); }",
        "        to { transform: scaleX(1); }",
        "      }",
        "      @keyframes legend-rise {",
        "        from { opacity: 0; transform: translateY(4px); }",
        "        to { opacity: 1; transform: translateY(0); }",
        "      }",
        "      .card-1 { animation: card-rise 480ms cubic-bezier(0.22, 1, 0.36, 1) 0ms both; }",
        "      .card-2 { animation: card-rise 480ms cubic-bezier(0.22, 1, 0.36, 1) 90ms both; }",
        "      .card-3 { animation: card-rise 480ms cubic-bezier(0.22, 1, 0.36, 1) 180ms both; }",
        "      .spark-path { stroke-dasharray: 1; animation: spark-draw 900ms cubic-bezier(0.22, 1, 0.36, 1) 280ms both; }",
        "      .spark-dot { animation: fade-in 260ms cubic-bezier(0.22, 1, 0.36, 1) 1040ms both; }",
        "      .lang-bar-fill { transform-box: fill-box; transform-origin: left center; animation: bar-grow 700ms cubic-bezier(0.22, 1, 0.36, 1) 320ms both; }",
        "      .leg-0 { animation: legend-rise 380ms cubic-bezier(0.22, 1, 0.36, 1) 420ms both; }",
        "      .leg-1 { animation: legend-rise 380ms cubic-bezier(0.22, 1, 0.36, 1) 475ms both; }",
        "      .leg-2 { animation: legend-rise 380ms cubic-bezier(0.22, 1, 0.36, 1) 530ms both; }",
        "      .leg-3 { animation: legend-rise 380ms cubic-bezier(0.22, 1, 0.36, 1) 585ms both; }",
        "      .leg-4 { animation: legend-rise 380ms cubic-bezier(0.22, 1, 0.36, 1) 640ms both; }",
        "      .leg-5 { animation: legend-rise 380ms cubic-bezier(0.22, 1, 0.36, 1) 695ms both; }",
        "      @media (prefers-reduced-motion: reduce) {",
        "        .card-1, .card-2, .card-3, .spark-path, .spark-dot, .lang-bar-fill,",
        "        .leg-0, .leg-1, .leg-2, .leg-3, .leg-4, .leg-5 {",
        "          animation: none !important;",
        "          opacity: 1 !important;",
        "          transform: none !important;",
        "          stroke-dashoffset: 0 !important;",
        "        }",
        "      }",
        "    </style>",
        f'    <clipPath id="{clip_id}">',
        '      <rect x="32" y="214" width="676" height="8" rx="4" />',
        "    </clipPath>",
        "  </defs>",
        "",
        f'  <rect x="0.5" y="0.5" width="739" height="323" rx="16" fill="{t["shell_bg"]}" stroke="{t["border"]}" stroke-width="1" />',
        "",
        '  <g opacity="1" class="card-1">',
        f'    <rect x="12.5" y="12.5" width="419" height="143" rx="12" fill="{t["card_bg"]}" stroke="{t["border"]}" stroke-width="1" />',
        f'    <text x="32" y="36" font-family=\'{SANS_FONT}\' font-size="13" font-weight="500" fill="{t["text_secondary"]}">Activity, last 12 months</text>',
        f'    <text x="32" y="84" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="32" font-weight="600" letter-spacing="-0.6" fill="{t["text_primary"]}">{html.escape(contrib_str)}</text>',
        f'    <text x="{contrib_unit_x}" y="84" font-family=\'{SANS_FONT}\' font-size="14" font-weight="400" fill="{t["text_secondary"]}">contributions</text>',
        f'    <line x1="252" y1="96" x2="412" y2="96" stroke="{t["border"]}" stroke-width="1" />',
        f'    <path d="{spark_d}" pathLength="1" stroke-dasharray="1" stroke-dashoffset="0" class="spark-path" stroke="{t["accent"]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" />',
        f'    <circle cx="{spark_end_x:.2f}" cy="{spark_end_y:.2f}" r="3" opacity="1" class="spark-dot" fill="{t["accent"]}" />',
        f'    <text x="32" y="136" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12.5" font-weight="400" fill="{t["text_muted"]}">{html.escape(commits_lbl)}</text>',
        f'    <text x="156" y="136" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12.5" font-weight="400" fill="{t["text_muted"]}">{html.escape(prs_lbl)}</text>',
        f'    <text x="252" y="136" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12.5" font-weight="400" fill="{t["text_muted"]}">{html.escape(repos_act_lbl)}</text>',
        "  </g>",
        "",
        '  <g opacity="1" class="card-2">',
        f'    <rect x="448.5" y="12.5" width="279" height="143" rx="12" fill="{t["card_bg"]}" stroke="{t["border"]}" stroke-width="1" />',
        f'    <text x="468" y="36" font-family=\'{SANS_FONT}\' font-size="13" font-weight="500" fill="{t["text_secondary"]}">Repositories</text>',
        f'    <text x="468" y="84" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="32" font-weight="600" letter-spacing="-0.6" fill="{t["text_primary"]}">{html.escape(repos_str)}</text>',
        f'    <text x="{repos_unit_x}" y="84" font-family=\'{SANS_FONT}\' font-size="14" font-weight="400" fill="{t["text_secondary"]}">public repos</text>',
        *repo_extra_svg,
        f'    <text x="468" y="136" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12.5" font-weight="400" fill="{t["text_muted"]}">{html.escape(followers_lbl)}</text>',
        f'    <text x="708" y="136" text-anchor="end" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12.5" font-weight="400" fill="{t["text_muted"]}">{html.escape(owned_lbl)}</text>',
        "  </g>",
        "",
        '  <g opacity="1" class="card-3">',
        f'    <rect x="12.5" y="172.5" width="715" height="139" rx="12" fill="{t["card_bg"]}" stroke="{t["border"]}" stroke-width="1" />',
        f'    <text x="32" y="196" font-family=\'{SANS_FONT}\' font-size="13" font-weight="500" fill="{t["text_secondary"]}">Top languages</text>',
        f'    <text x="708" y="196" text-anchor="end" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12" font-weight="400" fill="{t["text_muted"]}">{html.escape(lang_caption)}</text>',
        f'    <rect x="32" y="214" width="676" height="8" rx="4" fill="{t["bar_track"]}" />',
        f'    <g clip-path="url(#{clip_id})">',
        '      <g opacity="1" class="lang-bar-fill">',
        *bar_rects,
        "      </g>",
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
