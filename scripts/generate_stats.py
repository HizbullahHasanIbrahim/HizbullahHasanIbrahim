#!/usr/bin/env python3
"""Generate Light and Dark GitHub stats Bento Grid SVGs from the GitHub API."""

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
        "card_bg": "#11151C",
        "card_elevated": "#161B22",
        "border": "#2B313B",
        "text_primary": "#F0F6FC",
        "text_secondary": "#9EAAB8",
        "text_muted": "#8B949E",
        "accent": "#38BDF8",
        "bar_track": "#21262D",
        "other_lang": "#8B949E",
        "lang_overrides": {},
    },
    "light": {
        "card_bg": "#F6F8FA",
        "card_elevated": "#FFFFFF",
        "border": "#D0D7DE",
        "text_primary": "#1F2328",
        "text_secondary": "#4B5563",
        "text_muted": "#57606A",
        "accent": "#0369A1",
        "bar_track": "#EAECEF",
        "other_lang": "#57606A",
        "lang_overrides": {
            "JavaScript": "#CA8A04",
            "TypeScript": "#2563EB",
            "PHP": "#4F5D95",
            "Blade": "#E11D48",
            "CSS": "#6D28D9",
            "Astro": "#EA580C",
            "Vue": "#059669",
            "HTML": "#DC2626",
        },
    },
}

DEFAULT_LANG_COLORS: dict[str, str] = {
    "TypeScript": "#3178C6",
    "PHP": "#4F5D95",
    "JavaScript": "#F1E05A",
    "Blade": "#F7523F",
    "CSS": "#663399",
    "Astro": "#FF5A03",
    "Vue": "#41B883",
    "HTML": "#E34C26",
    "Python": "#3572A5",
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
    """Fetch profile statistics and language bytes via GitHub GraphQL API."""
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
            color = edge["node"].get("color") or DEFAULT_LANG_COLORS.get(name, "#8B949E")
            lang_bytes[name] += int(edge["size"])
            lang_colors[name] = color

    cc = user_meta["contributionsCollection"]
    return {
        "total_contributions": int(cc["contributionCalendar"]["totalContributions"]),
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
            lang_colors[name] = DEFAULT_LANG_COLORS.get(name, "#8B949E")

    since_date = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=365)).strftime("%Y-%m-%d")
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
    """Summarize top languages (up to 5 + Other) with calibrated theme colors."""
    total = sum(lang_bytes.values())
    if total <= 0:
        return []

    sorted_langs = sorted(lang_bytes.items(), key=lambda kv: (-kv[1], kv[0]))
    overrides: dict[str, str] = theme["lang_overrides"]  # type: ignore[assignment]

    if len(sorted_langs) > max_items:
        top = sorted_langs[: max_items - 1]
        other_size = sum(size for _, size in sorted_langs[max_items - 1 :])
        items = [(name, size, overrides.get(name, lang_colors.get(name, "#8B949E"))) for name, size in top]
        if other_size > 0:
            items.append(("Other", other_size, str(theme["other_lang"])))
    else:
        items = [
            (name, size, overrides.get(name, lang_colors.get(name, "#8B949E")))
            for name, size in sorted_langs
        ]

    raw = [
        (name, size, color, (size / total) * 100.0)
        for name, size, color in items
    ]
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


def estimate_kpi_offset(formatted_number: str) -> int:
    """Estimate conservative pixel width for 32px bold digits to position inline unit labels safely."""
    width = 0
    for ch in formatted_number:
        if ch.isdigit():
            width += 20
        elif ch in (",", "."):
            width += 9
        else:
            width += 17
    return width + 9


def format_int(n: int) -> str:
    """Format integer with comma separators."""
    return f"{n:,}"


def render_stats_svg(stats: dict, theme_name: str) -> str:
    """Render a 740x268 Bento Grid SVG for the requested theme ('dark' or 'light')."""
    t = THEMES[theme_name]
    langs = compute_language_segments(stats["lang_bytes"], stats["lang_colors"], t)

    contrib_str = format_int(stats["total_contributions"])
    contrib_unit_x = 24 + estimate_kpi_offset(contrib_str)

    repos_str = format_int(stats["public_repos"])
    repos_unit_x = 402 + estimate_kpi_offset(repos_str)

    activity_sub = (
        f"{format_int(stats['commits_12m'])} commits · "
        f"{format_int(stats['prs_12m'])} PRs · "
        f"{format_int(stats['contributed_repos'])} repos"
    )
    repos_sub = (
        f"{format_int(stats['total_stars'])} stars · "
        f"{format_int(stats['total_forks'])} forks · "
        f"{format_int(stats['followers'])} followers"
    )
    lang_caption = f"Across {format_int(stats['lang_repo_count'])} codebases"

    # Segmented bar geometry: x=24..715 (width=691)
    bar_x = 24.0
    bar_total_w = 691.0
    bar_rects: list[str] = []
    cursor_x = bar_x
    for idx, item in enumerate(langs):
        seg_w = (bar_total_w - (cursor_x - bar_x)) if idx == len(langs) - 1 else round(bar_total_w * (item["pct"] / 100.0), 2)
        if seg_w <= 0:
            continue
        bar_rects.append(
            f'    <rect x="{cursor_x:.2f}" y="182" width="{seg_w:.2f}" height="10" fill="{html.escape(item["color"], quote=True)}" />'
        )
        cursor_x += seg_w

    # 2x3 Legend Grid: 3 symmetric columns of 211px with 29px gaps
    col_starts = [24, 264, 504]
    col_ends = [235, 475, 715]
    row_y = [218, 246]
    legend_nodes: list[str] = []
    for idx, item in enumerate(langs[:6]):
        col = idx % 3
        row = idx // 3
        cx = col_starts[col] + 5
        cy = row_y[row] - 4
        name_x = col_starts[col] + 17
        pct_x = col_ends[col]
        y_text = row_y[row]
        legend_nodes.extend(
            [
                f'  <circle cx="{cx}" cy="{cy}" r="4" fill="{html.escape(item["color"], quote=True)}" />',
                (
                    f'  <text x="{name_x}" y="{y_text}" font-family=\'{SANS_FONT}\' '
                    f'font-size="13" font-weight="500" fill="{t["text_primary"]}">'
                    f'{html.escape(item["name"])}</text>'
                ),
                (
                    f'  <text x="{pct_x}" y="{y_text}" text-anchor="end" font-family=\'{MONO_FONT}\' '
                    f'font-size="12.5" font-weight="400" fill="{t["text_muted"]}">'
                    f'{item["label_pct"]:.1f}%</text>'
                ),
            ]
        )

    clip_id = f"lang-bar-clip-{theme_name}"
    lines = [
        '<svg width="740" height="268" viewBox="0 0 740 268" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="stats-title">',
        f'  <title id="stats-title">{html.escape(USERNAME)} — GitHub Activity, Repositories, and Top Languages</title>',
        "  <defs>",
        f'    <clipPath id="{clip_id}">',
        '      <rect x="24" y="182" width="691" height="10" rx="5" />',
        "    </clipPath>",
        "  </defs>",
        "",
        f'  <rect x="0.5" y="0.5" width="361" height="120" rx="12" fill="{t["card_elevated"]}" stroke="{t["border"]}" stroke-width="1" />',
        f'  <circle cx="27" cy="25" r="3" fill="{t["accent"]}" />',
        f'  <text x="38" y="29" font-family=\'{MONO_FONT}\' font-size="11.5" font-weight="600" letter-spacing="0.5" fill="{t["text_secondary"]}">ACTIVITY · 12M</text>',
        f'  <text x="337" y="29" text-anchor="end" font-family=\'{SANS_FONT}\' font-size="11.5" font-weight="400" fill="{t["text_muted"]}">Rolling 365 days</text>',
        f'  <text x="24" y="74" font-family=\'{SANS_FONT}\' font-size="32" font-weight="700" letter-spacing="-0.6" fill="{t["text_primary"]}">{html.escape(contrib_str)}</text>',
        f'  <text x="{contrib_unit_x}" y="74" font-family=\'{SANS_FONT}\' font-size="14" font-weight="500" fill="{t["text_secondary"]}">contributions</text>',
        f'  <text x="24" y="102" font-family=\'{SANS_FONT}\' font-size="13" font-weight="400" fill="{t["text_muted"]}">{html.escape(activity_sub)}</text>',
        "",
        f'  <rect x="378.5" y="0.5" width="361" height="120" rx="12" fill="{t["card_bg"]}" stroke="{t["border"]}" stroke-width="1" />',
        f'  <text x="402" y="29" font-family=\'{MONO_FONT}\' font-size="11.5" font-weight="600" letter-spacing="0.5" fill="{t["text_secondary"]}">REPOSITORIES</text>',
        f'  <text x="715" y="29" text-anchor="end" font-family=\'{SANS_FONT}\' font-size="11.5" font-weight="400" fill="{t["text_muted"]}">Owned · Non-fork</text>',
        f'  <text x="402" y="74" font-family=\'{SANS_FONT}\' font-size="32" font-weight="700" letter-spacing="-0.6" fill="{t["text_primary"]}">{html.escape(repos_str)}</text>',
        f'  <text x="{repos_unit_x}" y="74" font-family=\'{SANS_FONT}\' font-size="14" font-weight="500" fill="{t["text_secondary"]}">public repos</text>',
        f'  <text x="402" y="102" font-family=\'{SANS_FONT}\' font-size="13" font-weight="400" fill="{t["text_muted"]}">{html.escape(repos_sub)}</text>',
        "",
        f'  <rect x="0.5" y="136.5" width="739" height="131" rx="12" fill="{t["card_bg"]}" stroke="{t["border"]}" stroke-width="1" />',
        f'  <text x="24" y="166" font-family=\'{MONO_FONT}\' font-size="11.5" font-weight="600" letter-spacing="0.5" fill="{t["text_secondary"]}">TOP LANGUAGES</text>',
        f'  <text x="715" y="166" text-anchor="end" font-family=\'{SANS_FONT}\' font-size="12" font-weight="400" fill="{t["text_muted"]}">{html.escape(lang_caption)}</text>',
        f'  <rect x="24" y="182" width="691" height="10" rx="5" fill="{t["bar_track"]}" />',
        f'  <g clip-path="url(#{clip_id})">',
        *bar_rects,
        "  </g>",
        *legend_nodes,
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
