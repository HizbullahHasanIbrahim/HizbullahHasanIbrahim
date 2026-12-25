#!/usr/bin/env python3
"""Generate Light and Dark GitHub stats Bento Grid SVGs with Kinetic Studio motion."""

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
        "area_opacity": "0.20",
        "glint_color": "#E6EDF5",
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
        "area_opacity": "0.14",
        "glint_color": "#FFFFFF",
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


def build_sparkline_paths(
    values: list[int],
    x0: float,
    y_top: float,
    width: float,
    height: float,
) -> tuple[str, str, float, float]:
    """Build bounded midpoint quadratic Bezier line & area SVG paths."""
    y_base = y_top + height
    if not values or max(values) <= 0:
        line_d = f"M {x0:.2f},{y_base:.2f} L {x0 + width:.2f},{y_base:.2f}"
        area_d = f"{line_d} L {x0 + width:.2f},{y_base:.2f} L {x0:.2f},{y_base:.2f} Z"
        return line_d, area_d, x0 + width, y_base

    max_val = max(values)
    count = len(values)
    step = width / max(1, count - 1)
    pts = [(x0 + idx * step, y_base - (val / max_val) * height) for idx, val in enumerate(values)]

    if len(pts) == 1:
        py = pts[0][1]
        line_d = f"M {x0:.2f},{py:.2f} L {x0 + width:.2f},{py:.2f}"
        area_d = f"{line_d} L {x0 + width:.2f},{y_base:.2f} L {x0:.2f},{y_base:.2f} Z"
        return line_d, area_d, x0 + width, py

    commands = [f"M {pts[0][0]:.2f},{pts[0][1]:.2f}"]
    for i in range(1, len(pts) - 1):
        cx, cy = pts[i]
        nx, ny = pts[i + 1]
        mx, my = (cx + nx) / 2.0, (cy + ny) / 2.0
        commands.append(f"Q {cx:.2f},{cy:.2f} {mx:.2f},{my:.2f}")
    last_x, last_y = pts[-1]
    commands.append(f"L {last_x:.2f},{last_y:.2f}")

    line_d = " ".join(commands)
    area_d = f"{line_d} L {last_x:.2f},{y_base:.2f} L {pts[0][0]:.2f},{y_base:.2f} Z"
    return line_d, area_d, last_x, last_y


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
    """Render a 740x324 Kinetic Architectural Studio Bento Grid SVG."""
    t = THEMES[theme_name]
    langs = compute_language_segments(stats["lang_bytes"], stats["lang_colors"], t)

    contrib_str = format_int(stats["total_contributions"])
    contrib_unit_x = 32 + estimate_kpi_offset(contrib_str)

    repos_str = format_int(stats["public_repos"])
    repos_unit_x = 468 + estimate_kpi_offset(repos_str)

    commits_lbl = f"{format_int(stats['commits_12m'])} commits"
    prs_lbl = f"{format_int(stats['prs_12m'])} PRs"
    repos_act_lbl = f"{format_int(stats['contributed_repos'])} active repos"

    spark_d, spark_area_d, spark_end_x, spark_end_y = build_sparkline_paths(
        stats.get("weekly_counts", []),
        x0=248.0,
        y_top=52.0,
        width=164.0,
        height=44.0,
    )

    followers_n = int(stats["followers"])
    followers_lbl = f"{format_int(followers_n)} {'follower' if followers_n == 1 else 'followers'}"
    owned_lbl = f"{format_int(stats['public_repos'])} owned repositories"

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
            f'    <text x="468" y="114" class="tabular card2-body" style="font-variant-numeric: tabular-nums;" '
            f'font-family=\'{SANS_FONT}\' font-size="12.5" font-weight="500" fill="{t["text_secondary"]}">'
            f'{html.escape(", ".join(repo_extra_items))}</text>'
        )

    lang_caption = f"{format_int(stats['lang_repo_count'])} active codebases"

    # Cascading language bar segments: x=32..708 (width=676), y=214, height=8, rx=4
    bar_x = 32.0
    bar_total_w = 676.0
    bar_rects: list[str] = []
    seg_css: list[str] = []
    cursor_x = bar_x
    for idx, item in enumerate(langs):
        seg_w = (
            bar_total_w - (cursor_x - bar_x)
            if idx == len(langs) - 1
            else round(bar_total_w * (item["pct"] / 100.0), 2)
        )
        if seg_w <= 0:
            continue
        delay_ms = 940 + idx * 90
        seg_css.append(
            f"      .seg-{idx} {{ transform-box: fill-box; transform-origin: left center; "
            f"animation: scale-x-in 380ms cubic-bezier(0.22, 1, 0.36, 1) {delay_ms}ms both; }}"
        )
        bar_rects.append(
            f'        <rect x="{cursor_x:.2f}" y="214" width="{seg_w:.2f}" height="8" '
            f'class="seg-item seg-{idx}" fill="{html.escape(item["color"], quote=True)}" />'
        )
        cursor_x += seg_w

    # 3x2 Legend Grid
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

    clip_bar_id = f"lang-bar-clip-{theme_name}"
    clip_kpi1_id = f"curtain-kpi-1-{theme_name}"
    clip_kpi2_id = f"curtain-kpi-2-{theme_name}"
    area_grad_id = f"spark-area-grad-{theme_name}"

    lines = [
        '<svg width="740" height="324" viewBox="0 0 740 324" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="stats-title">',
        f'  <title id="stats-title">{html.escape(USERNAME)} GitHub activity, repositories, and top languages</title>',
        "  <defs>",
        "    <style>",
        "      .tabular { font-variant-numeric: tabular-nums; }",
        "      @keyframes frame-draw {",
        "        from { stroke-dashoffset: 100; }",
        "        to { stroke-dashoffset: 0; }",
        "      }",
        "      @keyframes fade-in {",
        "        from { opacity: 0; }",
        "        to { opacity: 1; }",
        "      }",
        "      @keyframes rise-soft {",
        "        from { opacity: 0; transform: translateY(6px); }",
        "        to { opacity: 1; transform: translateY(0); }",
        "      }",
        "      @keyframes curtain-rise {",
        "        from { transform: translateY(115%); }",
        "        to { transform: translateY(0%); }",
        "      }",
        "      @keyframes spark-draw {",
        "        from { stroke-dashoffset: 100; }",
        "        to { stroke-dashoffset: 0; }",
        "      }",
        "      @keyframes area-rise {",
        "        from { opacity: 0; transform: translateY(4px); }",
        "        to { opacity: 1; transform: translateY(0); }",
        "      }",
        "      @keyframes status-pulse {",
        "        0% { opacity: 0.65; transform: scale(1); }",
        "        70% { opacity: 0; transform: scale(2.6); }",
        "        100% { opacity: 0; transform: scale(2.6); }",
        "      }",
        "      @keyframes scale-x-in {",
        "        from { transform: scaleX(0); }",
        "        to { transform: scaleX(1); }",
        "      }",
        "      @keyframes scale-y-in {",
        "        from { transform: scaleY(0); }",
        "        to { transform: scaleY(1); }",
        "      }",
        "      @keyframes legend-rise {",
        "        from { opacity: 0; transform: translateY(4px); }",
        "        to { opacity: 1; transform: translateY(0); }",
        "      }",
        "      @keyframes glint-sweep {",
        "        0% { opacity: 0; transform: translateX(0px); }",
        "        3% { opacity: 1; transform: translateX(30px); }",
        "        18% { opacity: 1; transform: translateX(770px); }",
        "        20%, 100% { opacity: 0; transform: translateX(770px); }",
        "      }",
        "      .shell-draw { stroke-dasharray: 100; animation: frame-draw 950ms cubic-bezier(0.16, 1, 0.3, 1) 120ms both; }",
        "      .card-draw-1 { stroke-dasharray: 100; animation: frame-draw 780ms cubic-bezier(0.16, 1, 0.3, 1) 460ms both; }",
        "      .card-draw-2 { stroke-dasharray: 100; animation: frame-draw 780ms cubic-bezier(0.16, 1, 0.3, 1) 620ms both; }",
        "      .card-draw-3 { stroke-dasharray: 100; animation: frame-draw 780ms cubic-bezier(0.16, 1, 0.3, 1) 780ms both; }",
        "      .card1-body { animation: rise-soft 500ms cubic-bezier(0.22, 1, 0.36, 1) 560ms both; }",
        "      .card2-body { animation: rise-soft 500ms cubic-bezier(0.22, 1, 0.36, 1) 720ms both; }",
        "      .card3-body { animation: rise-soft 500ms cubic-bezier(0.22, 1, 0.36, 1) 880ms both; }",
        "      .kpi-curtain-1 { transform-box: fill-box; transform-origin: left bottom; animation: curtain-rise 680ms cubic-bezier(0.16, 1, 0.3, 1) 640ms both; }",
        "      .kpi-curtain-2 { transform-box: fill-box; transform-origin: left bottom; animation: curtain-rise 680ms cubic-bezier(0.16, 1, 0.3, 1) 800ms both; }",
        "      .status-ring { transform-box: fill-box; transform-origin: center; animation: status-pulse 3.2s cubic-bezier(0.22, 1, 0.36, 1) 1.1s infinite; }",
        "      .spark-line { stroke-dasharray: 100; animation: spark-draw 1.4s cubic-bezier(0.22, 1, 0.36, 1) 760ms both; }",
        "      .spark-area { animation: area-rise 580ms cubic-bezier(0.22, 1, 0.36, 1) 1.75s both; }",
        "      .spark-end-dot { animation: fade-in 280ms cubic-bezier(0.22, 1, 0.36, 1) 1.95s both; }",
        "      .spark-tracer { animation: fade-in 300ms cubic-bezier(0.22, 1, 0.36, 1) 1.8s both; }",
        "      .repo-bar { transform-box: fill-box; transform-origin: bottom center; }",
        "      .rb-0 { animation: scale-y-in 420ms cubic-bezier(0.22, 1, 0.36, 1) 880ms both; }",
        "      .rb-1 { animation: scale-y-in 420ms cubic-bezier(0.22, 1, 0.36, 1) 950ms both; }",
        "      .rb-2 { animation: scale-y-in 420ms cubic-bezier(0.22, 1, 0.36, 1) 1020ms both; }",
        "      .rb-3 { animation: scale-y-in 420ms cubic-bezier(0.22, 1, 0.36, 1) 1090ms both; }",
        "      .rb-4 { animation: scale-y-in 420ms cubic-bezier(0.22, 1, 0.36, 1) 1160ms both; }",
        *seg_css,
        "      .bar-glint { animation: glint-sweep 7.5s cubic-bezier(0.22, 1, 0.36, 1) 1.7s infinite; }",
        "      .leg-0 { animation: legend-rise 380ms cubic-bezier(0.22, 1, 0.36, 1) 1120ms both; }",
        "      .leg-1 { animation: legend-rise 380ms cubic-bezier(0.22, 1, 0.36, 1) 1185ms both; }",
        "      .leg-2 { animation: legend-rise 380ms cubic-bezier(0.22, 1, 0.36, 1) 1250ms both; }",
        "      .leg-3 { animation: legend-rise 380ms cubic-bezier(0.22, 1, 0.36, 1) 1315ms both; }",
        "      .leg-4 { animation: legend-rise 380ms cubic-bezier(0.22, 1, 0.36, 1) 1380ms both; }",
        "      .leg-5 { animation: legend-rise 380ms cubic-bezier(0.22, 1, 0.36, 1) 1445ms both; }",
        "      @media (prefers-reduced-motion: reduce) {",
        "        .shell-draw, .card-draw-1, .card-draw-2, .card-draw-3,",
        "        .card1-body, .card2-body, .card3-body,",
        "        .kpi-curtain-1, .kpi-curtain-2, .spark-line, .spark-area, .spark-end-dot,",
        "        .rb-0, .rb-1, .rb-2, .rb-3, .rb-4, .seg-item,",
        "        .leg-0, .leg-1, .leg-2, .leg-3, .leg-4, .leg-5 {",
        "          animation: none !important;",
        "          opacity: 1 !important;",
        "          transform: none !important;",
        "          stroke-dasharray: none !important;",
        "          stroke-dashoffset: 0 !important;",
        "        }",
        "        .status-ring, .spark-tracer, .bar-glint {",
        "          animation: none !important;",
        "          display: none !important;",
        "        }",
        "      }",
        "    </style>",
        f'    <linearGradient id="{area_grad_id}" x1="0" y1="0" x2="0" y2="1">',
        f'      <stop offset="0%" stop-color="{t["accent"]}" stop-opacity="{t["area_opacity"]}" />',
        f'      <stop offset="100%" stop-color="{t["accent"]}" stop-opacity="0" />',
        "    </linearGradient>",
        f'    <clipPath id="{clip_kpi1_id}">',
        '      <rect x="28" y="58" width="212" height="28" />',
        "    </clipPath>",
        f'    <clipPath id="{clip_kpi2_id}">',
        '      <rect x="464" y="58" width="180" height="28" />',
        "    </clipPath>",
        f'    <clipPath id="{clip_bar_id}">',
        '      <rect x="32" y="214" width="676" height="8" rx="4" />',
        "    </clipPath>",
        "  </defs>",
        "",
        f'  <rect x="0.5" y="0.5" width="739" height="323" rx="16" fill="{t["shell_bg"]}" />',
        f'  <rect x="0.5" y="0.5" width="739" height="323" rx="16" fill="none" stroke="{t["border"]}" stroke-width="1" pathLength="100" stroke-dashoffset="0" class="shell-draw" />',
        "",
        f'  <rect x="12.5" y="12.5" width="419" height="143" rx="12" fill="{t["card_bg"]}" />',
        f'  <rect x="12.5" y="12.5" width="419" height="143" rx="12" fill="none" stroke="{t["border"]}" stroke-width="1" pathLength="100" stroke-dashoffset="0" class="card-draw-1" />',
        '  <g opacity="1" class="card1-body">',
        f'    <circle cx="36" cy="32" r="2.5" fill="{t["accent"]}" />',
        f'    <circle cx="36" cy="32" r="2.5" fill="none" stroke="{t["accent"]}" stroke-width="1" opacity="0" class="status-ring" />',
        f'    <text x="48" y="36" font-family=\'{SANS_FONT}\' font-size="13" font-weight="500" fill="{t["text_secondary"]}">Activity, last 12 months</text>',
        f'    <text x="{contrib_unit_x}" y="84" font-family=\'{SANS_FONT}\' font-size="14" font-weight="400" fill="{t["text_secondary"]}">contributions</text>',
        f'    <line x1="248" y1="96" x2="412" y2="96" stroke="{t["border"]}" stroke-width="1" />',
        f'    <path d="{spark_area_d}" opacity="1" class="spark-area" fill="url(#{area_grad_id})" />',
        f'    <path d="{spark_d}" pathLength="100" stroke-dashoffset="0" class="spark-line" stroke="{t["accent"]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" />',
        f'    <circle cx="{spark_end_x:.2f}" cy="{spark_end_y:.2f}" r="2.5" opacity="1" class="spark-end-dot" fill="{t["accent"]}" />',
        '    <g opacity="0" class="spark-tracer">',
        f'      <circle cx="0" cy="0" r="5.5" fill="none" stroke="{t["accent"]}" stroke-opacity="0.45" stroke-width="1" />',
        f'      <circle cx="0" cy="0" r="2.5" fill="{t["accent"]}" />',
        f'      <animateMotion path="{spark_d}" dur="6.5s" begin="1.8s" repeatCount="indefinite" calcMode="spline" keySplines="0.4 0 0.2 1" keyTimes="0;1" />',
        "    </g>",
        f'    <text x="32" y="136" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12.5" font-weight="400" fill="{t["text_muted"]}">{html.escape(commits_lbl)}</text>',
        f'    <text x="156" y="136" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12.5" font-weight="400" fill="{t["text_muted"]}">{html.escape(prs_lbl)}</text>',
        f'    <text x="248" y="136" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12.5" font-weight="400" fill="{t["text_muted"]}">{html.escape(repos_act_lbl)}</text>',
        "  </g>",
        f'  <g clip-path="url(#{clip_kpi1_id})">',
        f'    <text x="32" y="84" opacity="1" class="tabular kpi-curtain-1" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="32" font-weight="600" letter-spacing="-0.6" fill="{t["text_primary"]}">{html.escape(contrib_str)}</text>',
        "  </g>",
        "",
        f'  <rect x="448.5" y="12.5" width="279" height="143" rx="12" fill="{t["card_bg"]}" />',
        f'  <rect x="448.5" y="12.5" width="279" height="143" rx="12" fill="none" stroke="{t["border"]}" stroke-width="1" pathLength="100" stroke-dashoffset="0" class="card-draw-2" />',
        '  <g opacity="1" class="card2-body">',
        f'    <text x="468" y="36" font-family=\'{SANS_FONT}\' font-size="13" font-weight="500" fill="{t["text_secondary"]}">Repositories</text>',
        f'    <text x="{repos_unit_x}" y="84" font-family=\'{SANS_FONT}\' font-size="14" font-weight="400" fill="{t["text_secondary"]}">public repos</text>',
        f'    <line x1="652" y1="96" x2="708" y2="96" stroke="{t["border"]}" stroke-width="1" />',
        f'    <rect x="656" y="80" width="4" height="16" rx="2" opacity="1" class="repo-bar rb-0" fill="{t["text_muted"]}" fill-opacity="0.45" />',
        f'    <rect x="668" y="68" width="4" height="28" rx="2" opacity="1" class="repo-bar rb-1" fill="{t["text_muted"]}" fill-opacity="0.55" />',
        f'    <rect x="680" y="76" width="4" height="20" rx="2" opacity="1" class="repo-bar rb-2" fill="{t["text_muted"]}" fill-opacity="0.45" />',
        f'    <rect x="692" y="58" width="4" height="38" rx="2" opacity="1" class="repo-bar rb-3" fill="{t["accent"]}" fill-opacity="0.85" />',
        f'    <rect x="704" y="70" width="4" height="26" rx="2" opacity="1" class="repo-bar rb-4" fill="{t["text_muted"]}" fill-opacity="0.6" />',
        *repo_extra_svg,
        f'    <text x="468" y="136" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12.5" font-weight="400" fill="{t["text_muted"]}">{html.escape(followers_lbl)}</text>',
        f'    <text x="708" y="136" text-anchor="end" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12.5" font-weight="400" fill="{t["text_muted"]}">{html.escape(owned_lbl)}</text>',
        "  </g>",
        f'  <g clip-path="url(#{clip_kpi2_id})">',
        f'    <text x="468" y="84" opacity="1" class="tabular kpi-curtain-2" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="32" font-weight="600" letter-spacing="-0.6" fill="{t["text_primary"]}">{html.escape(repos_str)}</text>',
        "  </g>",
        "",
        f'  <rect x="12.5" y="172.5" width="715" height="139" rx="12" fill="{t["card_bg"]}" />',
        f'  <rect x="12.5" y="172.5" width="715" height="139" rx="12" fill="none" stroke="{t["border"]}" stroke-width="1" pathLength="100" stroke-dashoffset="0" class="card-draw-3" />',
        '  <g opacity="1" class="card3-body">',
        f'    <text x="32" y="196" font-family=\'{SANS_FONT}\' font-size="13" font-weight="500" fill="{t["text_secondary"]}">Top languages</text>',
        f'    <text x="708" y="196" text-anchor="end" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12" font-weight="400" fill="{t["text_muted"]}">{html.escape(lang_caption)}</text>',
        f'    <rect x="32" y="214" width="676" height="8" rx="4" fill="{t["bar_track"]}" />',
        f'    <g clip-path="url(#{clip_bar_id})">',
        *bar_rects,
        f'      <polygon points="-36,210 -8,210 -22,226 -50,226" fill="{t["glint_color"]}" fill-opacity="0.18" opacity="0" class="bar-glint" />',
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
