#!/usr/bin/env python3
"""Generate Light and Dark GitHub stats Bento Grid SVGs with Monumental Kinetic Architecture."""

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
        "area_opacity": "0.22",
        "glint_color": "#E6EDF5",
        "iso_top": "#58A6FF",
        "iso_mid": "#9AA7B8",
        "iso_bot": "#8593A5",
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
        "iso_top": "#0969DA",
        "iso_mid": "#4A5565",
        "iso_bot": "#5E6977",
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
            dur_ms = 1320 + min(digit_idx, 3) * 130
            delay_ms = base_delay_ms + digit_idx * 120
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


def build_sparkline_paths(
    values: list[int],
    x0: float,
    y_top: float,
    width: float,
    height: float,
) -> tuple[str, str, float, float, float, float, int]:
    """Build bounded midpoint quadratic Bezier line & area paths plus peak info."""
    y_base = y_top + height
    padded = ([0] * (52 - len(values)) + list(values))[-52:]
    max_val = max(padded) if padded else 0
    if max_val <= 0:
        line_d = f"M {x0:.2f},{y_base:.2f} L {x0 + width:.2f},{y_base:.2f}"
        area_d = f"{line_d} L {x0 + width:.2f},{y_base:.2f} L {x0:.2f},{y_base:.2f} Z"
        return line_d, area_d, x0 + width, y_base, x0 + width, y_base, 0

    step = width / max(1, len(padded) - 1)
    pts = [(x0 + idx * step, y_base - (val / max_val) * height) for idx, val in enumerate(padded)]
    peak_idx = padded.index(max_val)
    peak_x, peak_y = pts[peak_idx]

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
    return line_d, area_d, last_x, last_y, peak_x, peak_y, max_val


def format_int(n: int) -> str:
    """Format integer with comma separators."""
    return f"{n:,}"


def render_stats_svg(stats: dict, theme_name: str) -> str:
    """Render a 740x368 Monumental Kinetic Architecture Bento Grid SVG."""
    t = THEMES[theme_name]
    langs = compute_language_segments(stats["lang_bytes"], stats["lang_colors"], t)

    contrib_str = format_int(stats["total_contributions"])
    repos_str = format_int(stats["public_repos"])

    odo1_clips, odo1_els, odo1_end_x = build_odometer_svg(
        contrib_str, f"odo-c-{theme_name}", x_start=32.0, baseline_y=86.0,
        fill_color=str(t["text_primary"]), base_delay_ms=540,
    )
    odo2_clips, odo2_els, odo2_end_x = build_odometer_svg(
        repos_str, f"odo-r-{theme_name}", x_start=470.0, baseline_y=86.0,
        fill_color=str(t["text_primary"]), base_delay_ms=700,
    )
    contrib_unit_x = odo1_end_x + 7
    repos_unit_x = odo2_end_x + 7

    # 52-week Telemetry Deck: x=222..414 (width=192), y=50..144 (height=94)
    raw_weekly = list(stats.get("weekly_counts", []))
    weekly_52 = ([0] * (52 - len(raw_weekly)) + raw_weekly)[-52:]
    chart_x0, chart_y_top, chart_w, chart_h = 222.0, 50.0, 192.0, 94.0
    spark_d, spark_area_d, spark_end_x, spark_end_y, peak_x, peak_y, peak_val = build_sparkline_paths(
        weekly_52, x0=chart_x0, y_top=chart_y_top, width=chart_w, height=chart_h
    )

    # Peak label positioned safely without colliding with edges
    peak_label = f"peak {peak_val}/wk"
    if peak_x > chart_x0 + chart_w * 0.65:
        peak_lbl_x = peak_x - 8
        peak_anchor = "end"
    else:
        peak_lbl_x = peak_x + 8
        peak_anchor = "start"
    peak_lbl_y = max(chart_y_top + 10, peak_y + 3)

    # 52 thin vertical frequency bars rising in a wave
    max_w = max(weekly_52) if weekly_52 else 0
    bar_step = chart_w / 52.0
    freq_bars: list[str] = []
    for idx, val in enumerate(weekly_52):
        ratio = (val / max_w) if max_w > 0 else 0.0
        bh = max(3.0, ratio * chart_h) if val > 0 else 1.5
        bx = chart_x0 + idx * bar_step + 0.5
        by = (chart_y_top + chart_h) - bh
        op = "0.32" if val > 0 else "0.12"
        delay_ms = 560 + idx * 18
        breath_delay = f"{(2.1 + (idx % 13) * 0.14):.2f}s"
        freq_bars.append(
            f'    <rect x="{bx:.2f}" y="{by:.2f}" width="2.2" height="{bh:.2f}" rx="0.8" '
            f'fill="{t["accent"]}" fill-opacity="{op}" class="freq-bar" '
            f'style="animation: freq-rise 460ms cubic-bezier(0.16, 1, 0.3, 1) {delay_ms}ms both, '
            f'freq-breath 4.4s ease-in-out {breath_delay} infinite;" />'
        )

    # Radial Arc Gauge for Active Codebases Ratio (Card 2)
    public_n = max(1, int(stats["public_repos"]))
    active_n = min(public_n, int(stats["lang_repo_count"]))
    active_pct = (active_n / public_n) * 100.0
    gauge_cx, gauge_cy, gauge_r = 512.0, 134.0, 22.0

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
            f'    <text x="708" y="36" text-anchor="end" class="tabular" style="font-variant-numeric: tabular-nums;" '
            f'font-family=\'{SANS_FONT}\' font-size="12" font-weight="500" fill="{t["text_secondary"]}">'
            f'{html.escape(" · ".join(repo_extra_items))}</text>'
        )

    lang_caption = f"{format_int(stats['lang_repo_count'])} active codebases"

    # Card 3: Monumental Language Spectrum bar (height=12, gap=1.5px, x=32..708)
    bar_x = 32.0
    bar_y = 250.0
    bar_h = 12.0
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
        delay_ms = 940 + idx * 100
        seg_css.append(
            f"      .seg-{idx} {{ transform-box: fill-box; transform-origin: left center; "
            f"animation: scale-x-in 850ms cubic-bezier(0.16, 1, 0.3, 1) {delay_ms}ms both; }}"
        )
        bar_rects.append(
            f'        <rect x="{cursor_x:.2f}" y="{bar_y:.1f}" width="{seg_w:.2f}" height="{bar_h:.1f}" '
            f'class="seg-item seg-{idx}" fill="{html.escape(item["color"], quote=True)}" />'
        )
        cursor_x += seg_w + gap_px

    # 3x2 Legend Grid with mini proportional velocity bar (3px) & #1 rank indicator
    col_starts = [32, 268, 504]
    col_widths = [204, 204, 204]
    col_ends = [236, 472, 708]
    row_y = [292, 330]
    legend_nodes: list[str] = []
    for idx, item in enumerate(langs[:6]):
        col = idx % 3
        row = idx // 3
        x_col = col_starts[col]
        w_col = col_widths[col]
        cx = x_col + 5
        cy = row_y[row] - 4
        name_x = x_col + 16
        pct_x = col_ends[col]
        y_text = row_y[row]
        mini_y = y_text + 8
        mini_fill_w = max(4.0, round(w_col * (item["pct"] / 100.0), 2))
        mini_delay = 1220 + idx * 90

        rank_marker = ""
        if idx == 0:
            rank_marker = (
                f'\n      <rect x="{x_col - 7}" y="{y_text - 11}" width="2" height="22" rx="1" fill="{t["accent"]}" />'
            )

        legend_nodes.extend(
            [
                f'    <g opacity="1" class="leg-item" style="animation: legend-rise 400ms cubic-bezier(0.16, 1, 0.3, 1) {1160 + idx * 70}ms both;">{rank_marker}',
                f'      <circle cx="{cx}" cy="{cy}" r="4" class="leg-dot" style="animation: dot-pop 340ms cubic-bezier(0.16, 1, 0.3, 1) {1160 + idx * 70}ms both;" fill="{html.escape(item["color"], quote=True)}" />',
                (
                    f'      <text x="{name_x}" y="{y_text}" font-family=\'{SANS_FONT}\' '
                    f'font-size="13" font-weight="{"600" if idx == 0 else "500"}" fill="{t["text_primary"]}">'
                    f'{html.escape(item["name"])}</text>'
                ),
                (
                    f'      <text x="{pct_x}" y="{y_text}" text-anchor="end" class="tabular" '
                    f'style="font-variant-numeric: tabular-nums;" font-family=\'{MONO_FONT}\' '
                    f'font-size="12.5" font-weight="400" fill="{t["text_muted"]}">'
                    f'{item["label_pct"]:.1f}%</text>'
                ),
                f'      <rect x="{x_col}" y="{mini_y}" width="{w_col}" height="3" rx="1.5" fill="{t["bar_track"]}" />',
                (
                    f'      <rect x="{x_col}" y="{mini_y}" width="{mini_fill_w:.2f}" height="3" rx="1.5" '
                    f'class="mini-bar" style="animation: scale-x-in 680ms cubic-bezier(0.16, 1, 0.3, 1) {mini_delay}ms both;" '
                    f'fill="{html.escape(item["color"], quote=True)}" />'
                ),
                "    </g>",
            ]
        )

    shell_clip_id = f"stats-shell-clip-{theme_name}"
    grid_pat_id = f"bp-grid-{theme_name}"
    clip_bar_id = f"lang-bar-clip-{theme_name}"
    area_grad_id = f"spark-area-grad-{theme_name}"

    lines = [
        '<svg width="740" height="368" viewBox="0 0 740 368" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="stats-title">',
        f'  <title id="stats-title">{html.escape(USERNAME)} GitHub activity, repositories, and top languages</title>',
        "  <defs>",
        "    <style>",
        "      .tabular { font-variant-numeric: tabular-nums; }",
        "      @keyframes curtain-split-left {",
        "        0% { opacity: 1; transform: scaleX(1); }",
        "        92% { opacity: 1; transform: scaleX(0.02); }",
        "        100% { opacity: 0; transform: scaleX(0); }",
        "      }",
        "      @keyframes curtain-split-right {",
        "        0% { opacity: 1; transform: scaleX(1); }",
        "        92% { opacity: 1; transform: scaleX(0.02); }",
        "        100% { opacity: 0; transform: scaleX(0); }",
        "      }",
        "      @keyframes frame-draw { from { stroke-dashoffset: 100; } to { stroke-dashoffset: 0; } }",
        "      @keyframes runner-cw { from { stroke-dashoffset: 100; } to { stroke-dashoffset: 0; } }",
        "      @keyframes runner-ccw { from { stroke-dashoffset: 0; } to { stroke-dashoffset: 100; } }",
        "      @keyframes bracket-tl { from { opacity: 0; transform: translate(-12px, -12px); } to { opacity: 1; transform: translate(0, 0); } }",
        "      @keyframes bracket-tr { from { opacity: 0; transform: translate(12px, -12px); } to { opacity: 1; transform: translate(0, 0); } }",
        "      @keyframes bracket-bl { from { opacity: 0; transform: translate(-12px, 12px); } to { opacity: 1; transform: translate(0, 0); } }",
        "      @keyframes bracket-br { from { opacity: 0; transform: translate(12px, 12px); } to { opacity: 1; transform: translate(0, 0); } }",
        "      @keyframes fade-in { from { opacity: 0; } to { opacity: 1; } }",
        "      @keyframes rise-soft { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: translateY(0); } }",
        "      @keyframes odo-roll { from { transform: translateY(240px); } to { transform: translateY(0px); } }",
        "      @keyframes freq-rise { from { opacity: 0; transform: scaleY(0); } to { opacity: 1; transform: scaleY(1); } }",
        "      @keyframes freq-breath { 0%, 100% { transform: scaleY(1); } 50% { transform: scaleY(0.84); } }",
        "      @keyframes spark-draw { from { stroke-dashoffset: 100; } to { stroke-dashoffset: 0; } }",
        "      @keyframes area-rise { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: translateY(0); } }",
        "      @keyframes status-pulse { 0% { opacity: 0.7; transform: scale(1); } 75% { opacity: 0; transform: scale(2.8); } 100% { opacity: 0; transform: scale(2.8); } }",
        "      @keyframes peak-pulse { 0%, 100% { opacity: 0.65; transform: scale(1); } 50% { opacity: 0.1; transform: scale(2.2); } }",
        "      @keyframes orbit-cw { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }",
        f"      @keyframes gauge-fill {{ from {{ stroke-dashoffset: 100; }} to {{ stroke-dashoffset: {100.0 - active_pct:.2f}; }} }}",
        "      @keyframes scale-x-in { from { transform: scaleX(0); } to { transform: scaleX(1); } }",
        "      @keyframes dot-pop { from { opacity: 0; transform: scale(0); } to { opacity: 1; transform: scale(1); } }",
        "      @keyframes legend-rise { from { opacity: 0; transform: translateY(5px); } to { opacity: 1; transform: translateY(0); } }",
        "      @keyframes dual-glint-sweep { 0% { opacity: 0; transform: translateX(0px); } 4% { opacity: 1; transform: translateX(40px); } 24% { opacity: 1; transform: translateX(790px); } 27%, 100% { opacity: 0; transform: translateX(790px); } }",
        "      @keyframes iso-enter-1 { from { opacity: 0; transform: translateY(20px); } to { opacity: 1; transform: translateY(0px); } }",
        "      @keyframes iso-enter-2 { from { opacity: 0; transform: translateY(13px); } to { opacity: 1; transform: translateY(0px); } }",
        "      @keyframes iso-enter-3 { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: translateY(0px); } }",
        "      @keyframes iso-float-1 { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-5px); } }",
        "      @keyframes iso-float-2 { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-4px); } }",
        "      @keyframes iso-float-3 { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-6px); } }",
        "      @keyframes sig-h { 0% { stroke-dashoffset: 100; } 35%, 100% { stroke-dashoffset: -100; } }",
        "      @keyframes sig-v { 0%, 28% { stroke-dashoffset: 100; } 68%, 100% { stroke-dashoffset: -100; } }",
        "",
        "      .stage-left { transform-box: view-box; transform-origin: 0px 184px; animation: curtain-split-left 880ms cubic-bezier(0.77, 0, 0.175, 1) 40ms both; }",
        "      .stage-right { transform-box: view-box; transform-origin: 740px 184px; animation: curtain-split-right 880ms cubic-bezier(0.77, 0, 0.175, 1) 40ms both; }",
        "      .shell-draw { stroke-dasharray: 100; animation: frame-draw 1.05s cubic-bezier(0.16, 1, 0.3, 1) 140ms both; }",
        "      .runner-a { stroke-dasharray: 14 86; animation: fade-in 400ms ease 1.05s both, runner-cw 7s linear 1.05s infinite; }",
        "      .runner-b { stroke-dasharray: 14 86; animation: fade-in 400ms ease 1.25s both, runner-ccw 9.5s linear 1.25s infinite; }",
        "      .brk-tl { animation: bracket-tl 620ms cubic-bezier(0.16, 1, 0.3, 1) 300ms both; }",
        "      .brk-tr { animation: bracket-tr 620ms cubic-bezier(0.16, 1, 0.3, 1) 340ms both; }",
        "      .brk-bl { animation: bracket-bl 620ms cubic-bezier(0.16, 1, 0.3, 1) 380ms both; }",
        "      .brk-br { animation: bracket-br 620ms cubic-bezier(0.16, 1, 0.3, 1) 420ms both; }",
        "      .card-draw-1 { stroke-dasharray: 100; animation: frame-draw 780ms cubic-bezier(0.16, 1, 0.3, 1) 400ms both; }",
        "      .card-draw-2 { stroke-dasharray: 100; animation: frame-draw 780ms cubic-bezier(0.16, 1, 0.3, 1) 560ms both; }",
        "      .card-draw-3 { stroke-dasharray: 100; animation: frame-draw 780ms cubic-bezier(0.16, 1, 0.3, 1) 720ms both; }",
        "      .card1-body { animation: rise-soft 500ms cubic-bezier(0.22, 1, 0.36, 1) 500ms both; }",
        "      .card2-body { animation: rise-soft 500ms cubic-bezier(0.22, 1, 0.36, 1) 660ms both; }",
        "      .card3-body { animation: rise-soft 500ms cubic-bezier(0.22, 1, 0.36, 1) 820ms both; }",
        "      .micro-bar { transform-box: fill-box; transform-origin: left center; }",
        "      .mb-0 { animation: scale-x-in 500ms cubic-bezier(0.16, 1, 0.3, 1) 760ms both; }",
        "      .mb-1 { animation: scale-x-in 500ms cubic-bezier(0.16, 1, 0.3, 1) 860ms both; }",
        "      .mb-2 { animation: scale-x-in 500ms cubic-bezier(0.16, 1, 0.3, 1) 960ms both; }",
        "      .freq-bar { transform-box: fill-box; transform-origin: bottom center; }",
        "      .status-ring { transform-box: fill-box; transform-origin: center; animation: status-pulse 3.2s cubic-bezier(0.22, 1, 0.36, 1) 1.1s infinite; }",
        "      .peak-ring { transform-box: fill-box; transform-origin: center; animation: peak-pulse 2.8s ease-in-out 1.8s infinite; }",
        "      .spark-line { stroke-dasharray: 100; animation: spark-draw 1.5s cubic-bezier(0.16, 1, 0.3, 1) 820ms both; }",
        "      .spark-area { animation: area-rise 600ms cubic-bezier(0.16, 1, 0.3, 1) 1.75s both; }",
        "      .spark-end-dot { animation: fade-in 280ms ease 1.95s both; }",
        "      .spark-scanner { animation: fade-in 320ms ease 1.8s both; }",
        f"      .gauge-arc {{ stroke-dasharray: {active_pct:.2f} 100; stroke-dashoffset: {100.0 - active_pct:.2f}; animation: gauge-fill 1.4s cubic-bezier(0.16, 1, 0.3, 1) 780ms both; }}",
        f"      .gauge-scale {{ transform-box: view-box; transform-origin: {gauge_cx:.1f}px {gauge_cy:.1f}px; animation: orbit-cw 28s linear infinite; }}",
        "      .iso-bot { animation: iso-enter-3 700ms cubic-bezier(0.16, 1, 0.3, 1) 760ms both, iso-float-2 6s ease-in-out 1.6s infinite; }",
        "      .iso-mid { animation: iso-enter-2 720ms cubic-bezier(0.16, 1, 0.3, 1) 880ms both, iso-float-1 5.2s ease-in-out 1.8s infinite; }",
        "      .iso-top { animation: iso-enter-1 740ms cubic-bezier(0.16, 1, 0.3, 1) 1000ms both, iso-float-3 4.5s ease-in-out 2.0s infinite; }",
        "      .sig-pulse-h { stroke-dasharray: 28 100; animation: sig-h 4.2s linear 1.2s infinite; }",
        "      .sig-pulse-v { stroke-dasharray: 28 100; animation: sig-v 4.2s linear 1.2s infinite; }",
        *seg_css,
        "      .dual-glint { animation: dual-glint-sweep 5s cubic-bezier(0.22, 1, 0.36, 1) 1.9s infinite; }",
        "      .leg-dot { transform-box: fill-box; transform-origin: center; }",
        "      .mini-bar { transform-box: fill-box; transform-origin: left center; }",
        "      @media (prefers-reduced-motion: reduce) {",
        "        .stage-left, .stage-right, .runner-a, .runner-b, .status-ring,",
        "        .peak-ring, .spark-scanner, .dual-glint, .sig-pulse-h, .sig-pulse-v, .iso-flow {",
        "          animation: none !important;",
        "          opacity: 0 !important;",
        "          display: none !important;",
        "        }",
        "        .shell-draw, .card-draw-1, .card-draw-2, .card-draw-3,",
        "        .card1-body, .card2-body, .card3-body, .odo-col, .freq-bar,",
        "        .micro-bar, .spark-line, .spark-area, .spark-end-dot,",
        "        .gauge-arc, .gauge-scale, .iso-bot, .iso-mid, .iso-top,",
        "        .seg-item, .leg-item, .leg-dot, .mini-bar,",
        "        .brk-tl, .brk-tr, .brk-bl, .brk-br {",
        "          animation: none !important;",
        "          opacity: 1 !important;",
        "          transform: none !important;",
        "          stroke-dasharray: none !important;",
        "          stroke-dashoffset: 0 !important;",
        "        }",
        "      }",
        "    </style>",
        f'    <pattern id="{grid_pat_id}" width="16" height="16" patternUnits="userSpaceOnUse">',
        f'      <circle cx="2" cy="2" r="0.8" fill="{t["text_muted"]}" fill-opacity="0.16" />',
        "    </pattern>",
        f'    <linearGradient id="{area_grad_id}" x1="0" y1="0" x2="0" y2="1">',
        f'      <stop offset="0%" stop-color="{t["accent"]}" stop-opacity="{t["area_opacity"]}" />',
        f'      <stop offset="100%" stop-color="{t["accent"]}" stop-opacity="0" />',
        "    </linearGradient>",
        f'    <clipPath id="{shell_clip_id}">',
        '      <rect x="0.5" y="0.5" width="739" height="367" rx="16" />',
        "    </clipPath>",
        *odo1_clips,
        *odo2_clips,
        f'    <clipPath id="{clip_bar_id}">',
        f'      <rect x="32" y="{bar_y:.1f}" width="676" height="{bar_h:.1f}" rx="4" />',
        "    </clipPath>",
        "  </defs>",
        "",
        # Outer Shell Canvas
        f'  <rect x="0.5" y="0.5" width="739" height="367" rx="16" fill="{t["shell_bg"]}" />',
        "",
        # Inter-Card Signal Connectors (Activity -> Repositories -> Top languages)
        f'  <line x1="434.5" y1="105.5" x2="450.5" y2="105.5" stroke="{t["border"]}" stroke-width="1" />',
        f'  <line x1="434.5" y1="105.5" x2="450.5" y2="105.5" stroke="{t["accent"]}" stroke-opacity="0.85" stroke-width="1.5" pathLength="100" stroke-dashoffset="0" opacity="1" class="sig-pulse-h" />',
        f'  <path d="M 442.5 105.5 L 442.5 214.5" fill="none" stroke="{t["border"]}" stroke-width="1" />',
        f'  <path d="M 442.5 105.5 L 442.5 214.5" fill="none" stroke="{t["accent"]}" stroke-opacity="0.85" stroke-width="1.5" pathLength="100" stroke-dashoffset="0" opacity="1" class="sig-pulse-v" />',
        "",
        # Card 1: Full Telemetry Activity Deck (~60%)
        f'  <rect x="12.5" y="12.5" width="422" height="186" rx="12" fill="{t["card_bg"]}" />',
        f'  <rect x="12.5" y="12.5" width="422" height="186" rx="12" fill="url(#{grid_pat_id})" />',
        f'  <rect x="12.5" y="12.5" width="422" height="186" rx="12" fill="none" stroke="{t["border"]}" stroke-width="1" pathLength="100" stroke-dashoffset="0" class="card-draw-1" />',
        '  <g opacity="1" class="card1-body">',
        f'    <circle cx="36" cy="32" r="2.5" fill="{t["accent"]}" />',
        f'    <circle cx="36" cy="32" r="2.5" fill="none" stroke="{t["accent"]}" stroke-width="1" opacity="0" class="status-ring" />',
        f'    <text x="48" y="36" font-family=\'{SANS_FONT}\' font-size="13" font-weight="500" fill="{t["text_secondary"]}">Activity, last 12 months</text>',
        f'    <text x="{contrib_unit_x:.1f}" y="86" font-family=\'{SANS_FONT}\' font-size="13.5" font-weight="400" fill="{t["text_secondary"]}">contributions</text>',
        "",
        "    <!-- 3 Micro Metric Blocks -->",
        f'    <rect x="32" y="124" width="22" height="2" rx="1" class="micro-bar mb-0" fill="{t["accent"]}" />',
        f'    <text x="32" y="144" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="15" font-weight="600" fill="{t["text_primary"]}">{format_int(stats["commits_12m"])}</text>',
        f'    <text x="32" y="160" font-family=\'{SANS_FONT}\' font-size="11.5" font-weight="400" fill="{t["text_muted"]}">commits</text>',
        f'    <rect x="96" y="124" width="22" height="2" rx="1" class="micro-bar mb-1" fill="{t["text_secondary"]}" />',
        f'    <text x="96" y="144" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="15" font-weight="600" fill="{t["text_primary"]}">{format_int(stats["prs_12m"])}</text>',
        f'    <text x="96" y="160" font-family=\'{SANS_FONT}\' font-size="11.5" font-weight="400" fill="{t["text_muted"]}">PRs</text>',
        f'    <rect x="142" y="124" width="22" height="2" rx="1" class="micro-bar mb-2" fill="{t["text_secondary"]}" />',
        f'    <text x="142" y="144" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="15" font-weight="600" fill="{t["text_primary"]}">{format_int(stats["contributed_repos"])}</text>',
        f'    <text x="142" y="160" font-family=\'{SANS_FONT}\' font-size="11.5" font-weight="400" fill="{t["text_muted"]}">active repos</text>',
        "",
        "    <!-- 52-Week Telemetry Stage (height=94px) -->",
        f'    <line x1="{chart_x0:.1f}" y1="{chart_y_top:.1f}" x2="{chart_x0 + chart_w:.1f}" y2="{chart_y_top:.1f}" stroke="{t["border"]}" stroke-opacity="0.55" stroke-width="1" />',
        f'    <line x1="{chart_x0:.1f}" y1="{chart_y_top + chart_h / 3:.1f}" x2="{chart_x0 + chart_w:.1f}" y2="{chart_y_top + chart_h / 3:.1f}" stroke="{t["border"]}" stroke-opacity="0.55" stroke-width="1" />',
        f'    <line x1="{chart_x0:.1f}" y1="{chart_y_top + (2 * chart_h) / 3:.1f}" x2="{chart_x0 + chart_w:.1f}" y2="{chart_y_top + (2 * chart_h) / 3:.1f}" stroke="{t["border"]}" stroke-opacity="0.55" stroke-width="1" />',
        f'    <line x1="{chart_x0:.1f}" y1="{chart_y_top + chart_h:.1f}" x2="{chart_x0 + chart_w:.1f}" y2="{chart_y_top + chart_h:.1f}" stroke="{t["border"]}" stroke-width="1" />',
        *freq_bars,
        f'    <path d="{spark_area_d}" opacity="1" class="spark-area" fill="url(#{area_grad_id})" />',
        f'    <path d="{spark_d}" pathLength="100" stroke-dashoffset="0" class="spark-line" stroke="{t["accent"]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" fill="none" />',
        f'    <circle cx="{peak_x:.2f}" cy="{peak_y:.2f}" r="3" fill="none" stroke="{t["accent"]}" stroke-width="1.2" />',
        f'    <circle cx="{peak_x:.2f}" cy="{peak_y:.2f}" r="4" fill="none" stroke="{t["accent"]}" stroke-width="1" opacity="0" class="peak-ring" />',
        f'    <text x="{peak_lbl_x:.1f}" y="{peak_lbl_y:.1f}" text-anchor="{peak_anchor}" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{MONO_FONT}\' font-size="9.5" font-weight="500" fill="{t["accent"]}">{html.escape(peak_label)}</text>',
        f'    <circle cx="{spark_end_x:.2f}" cy="{spark_end_y:.2f}" r="2.5" opacity="1" class="spark-end-dot" fill="{t["accent"]}" />',
        '    <g opacity="0" class="spark-scanner">',
        f'      <line x1="0" y1="{chart_y_top - 2:.1f}" x2="0" y2="{chart_y_top + chart_h + 2:.1f}" stroke="{t["accent"]}" stroke-opacity="0.4" stroke-width="1" stroke-dasharray="2 2">',
        f'        <animateTransform attributeName="transform" type="translate" from="{chart_x0:.1f} 0" to="{chart_x0 + chart_w:.1f} 0" dur="5.5s" begin="1.8s" repeatCount="indefinite" />',
        "      </line>",
        "    </g>",
        '    <g opacity="0" class="spark-scanner">',
        f'      <circle cx="0" cy="0" r="6.5" fill="none" stroke="{t["accent"]}" stroke-opacity="0.55" stroke-width="1" />',
        f'      <line x1="-9" y1="0" x2="-5" y2="0" stroke="{t["accent"]}" stroke-opacity="0.6" stroke-width="1" />',
        f'      <line x1="5" y1="0" x2="9" y2="0" stroke="{t["accent"]}" stroke-opacity="0.6" stroke-width="1" />',
        f'      <circle cx="0" cy="0" r="2.5" fill="{t["accent"]}" />',
        f'      <animateMotion path="{spark_d}" dur="5.5s" begin="1.8s" repeatCount="indefinite" />',
        "    </g>",
        f'    <text x="{chart_x0:.1f}" y="160" font-family=\'{MONO_FONT}\' font-size="9.5" fill="{t["text_muted"]}">Q1</text>',
        f'    <text x="{chart_x0 + chart_w * 0.33:.1f}" y="160" font-family=\'{MONO_FONT}\' font-size="9.5" fill="{t["text_muted"]}">Q2</text>',
        f'    <text x="{chart_x0 + chart_w * 0.66:.1f}" y="160" font-family=\'{MONO_FONT}\' font-size="9.5" fill="{t["text_muted"]}">Q3</text>',
        f'    <text x="{chart_x0 + chart_w:.1f}" y="160" text-anchor="end" font-family=\'{MONO_FONT}\' font-size="9.5" fill="{t["text_muted"]}">Q4</text>',
        "  </g>",
        *odo1_els,
        "",
        # Card 2: Architectural Vault & Active Ratio Gauge (~40%)
        f'  <rect x="450.5" y="12.5" width="277" height="186" rx="12" fill="{t["card_bg"]}" />',
        f'  <rect x="450.5" y="12.5" width="277" height="186" rx="12" fill="url(#{grid_pat_id})" />',
        f'  <rect x="450.5" y="12.5" width="277" height="186" rx="12" fill="none" stroke="{t["border"]}" stroke-width="1" pathLength="100" stroke-dashoffset="0" class="card-draw-2" />',
        '  <g opacity="1" class="card2-body">',
        f'    <text x="470" y="36" font-family=\'{SANS_FONT}\' font-size="13" font-weight="500" fill="{t["text_secondary"]}">Repositories</text>',
        *repo_extra_svg,
        f'    <text x="{repos_unit_x:.1f}" y="86" font-family=\'{SANS_FONT}\' font-size="13.5" font-weight="400" fill="{t["text_secondary"]}">public repos</text>',
        "",
        "    <!-- Real Data Radial Arc Gauge -->",
        f'    <g class="gauge-scale">',
        f'      <circle cx="{gauge_cx:.1f}" cy="{gauge_cy:.1f}" r="28" fill="none" stroke="{t["text_muted"]}" stroke-opacity="0.32" stroke-width="1" stroke-dasharray="2 5" />',
        "    </g>",
        f'    <circle cx="{gauge_cx:.1f}" cy="{gauge_cy:.1f}" r="{gauge_r:.1f}" fill="none" stroke="{t["bar_track"]}" stroke-width="4" />',
        f'    <circle cx="{gauge_cx:.1f}" cy="{gauge_cy:.1f}" r="{gauge_r:.1f}" fill="none" stroke="{t["accent"]}" stroke-width="4" stroke-linecap="round" pathLength="100" transform="rotate(-90 {gauge_cx:.1f} {gauge_cy:.1f})" class="gauge-arc" />',
        f'    <text x="{gauge_cx:.1f}" y="{gauge_cy + 4:.1f}" text-anchor="middle" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{MONO_FONT}\' font-size="11.5" font-weight="600" fill="{t["text_primary"]}">{active_pct:.0f}%</text>',
        f'    <text x="{gauge_cx:.1f}" y="172" text-anchor="middle" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{MONO_FONT}\' font-size="9.5" font-weight="400" fill="{t["text_muted"]}">{active_n}/{public_n} active</text>',
        "",
        "    <!-- Upgraded 3-Layer Isometric Monolith Stack + Vertical Data Flow -->",
        '    <g opacity="1" class="iso-bot">',
        f'      <polygon points="646,134 688,151 646,168 604,151" fill="{t["iso_bot"]}" fill-opacity="0.11" stroke="{t["iso_bot"]}" stroke-opacity="0.48" stroke-width="1" />',
        "    </g>",
        '    <g opacity="1" class="iso-mid">',
        f'      <polygon points="646,118 688,135 646,152 604,135" fill="{t["iso_mid"]}" fill-opacity="0.14" stroke="{t["iso_mid"]}" stroke-opacity="0.62" stroke-width="1" />',
        "    </g>",
        '    <g opacity="1" class="iso-top">',
        f'      <polygon points="646,102 688,119 646,136 604,119" fill="{t["iso_top"]}" fill-opacity="0.22" stroke="{t["iso_top"]}" stroke-opacity="0.92" stroke-width="1.2" />',
        "    </g>",
        f'    <line x1="630" y1="104" x2="630" y2="164" stroke="{t["text_muted"]}" stroke-opacity="0.2" stroke-width="1" stroke-dasharray="2 3" />',
        f'    <line x1="646" y1="98" x2="646" y2="168" stroke="{t["accent"]}" stroke-opacity="0.28" stroke-width="1" stroke-dasharray="2 3" />',
        f'    <line x1="662" y1="104" x2="662" y2="164" stroke="{t["text_muted"]}" stroke-opacity="0.2" stroke-width="1" stroke-dasharray="2 3" />',
        '    <g class="iso-flow">',
        f'      <circle cx="630" cy="160" r="1.8" fill="{t["text_secondary"]}">',
        '        <animate attributeName="cy" values="162;104" dur="3.4s" begin="1.4s" repeatCount="indefinite" />',
        '        <animate attributeName="opacity" values="0;0.9;0.9;0" dur="3.4s" begin="1.4s" repeatCount="indefinite" />',
        "      </circle>",
        f'      <circle cx="646" cy="164" r="2.2" fill="{t["accent"]}">',
        '        <animate attributeName="cy" values="166;98" dur="2.9s" begin="1.8s" repeatCount="indefinite" />',
        '        <animate attributeName="opacity" values="0;1;1;0" dur="2.9s" begin="1.8s" repeatCount="indefinite" />',
        "      </circle>",
        f'      <circle cx="662" cy="160" r="1.8" fill="{t["text_secondary"]}">',
        '        <animate attributeName="cy" values="162;104" dur="3.8s" begin="2.2s" repeatCount="indefinite" />',
        '        <animate attributeName="opacity" values="0;0.9;0.9;0" dur="3.8s" begin="2.2s" repeatCount="indefinite" />',
        "      </circle>",
        "    </g>",
        "",
        f'    <text x="470" y="187" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="11.5" font-weight="400" fill="{t["text_muted"]}">{html.escape(followers_lbl)}</text>',
        f'    <text x="708" y="187" text-anchor="end" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="11.5" font-weight="400" fill="{t["text_muted"]}">{html.escape(owned_lbl)}</text>',
        "  </g>",
        *odo2_els,
        "",
        # Card 3: Monumental Language Spectrum & Individual Velocity Bars (100%)
        f'  <rect x="12.5" y="214.5" width="715" height="141" rx="12" fill="{t["card_bg"]}" />',
        f'  <rect x="12.5" y="214.5" width="715" height="141" rx="12" fill="url(#{grid_pat_id})" />',
        f'  <rect x="12.5" y="214.5" width="715" height="141" rx="12" fill="none" stroke="{t["border"]}" stroke-width="1" pathLength="100" stroke-dashoffset="0" class="card-draw-3" />',
        '  <g opacity="1" class="card3-body">',
        f'    <text x="32" y="238" font-family=\'{SANS_FONT}\' font-size="13" font-weight="500" fill="{t["text_secondary"]}">Top languages</text>',
        f'    <text x="708" y="238" text-anchor="end" class="tabular" style="font-variant-numeric: tabular-nums;" font-family=\'{SANS_FONT}\' font-size="12" font-weight="400" fill="{t["text_muted"]}">{html.escape(lang_caption)}</text>',
        f'    <rect x="32" y="{bar_y:.1f}" width="676" height="{bar_h:.1f}" rx="4" fill="{t["bar_track"]}" />',
        f'    <g clip-path="url(#{clip_bar_id})">',
        *bar_rects,
        '      <g opacity="0" class="dual-glint">',
        f'        <polygon points="-28,246 -10,246 -22,266 -40,266" fill="{t["glint_color"]}" fill-opacity="0.25" />',
        f'        <polygon points="-50,246 -42,246 -54,266 -62,266" fill="{t["glint_color"]}" fill-opacity="0.25" />',
        "      </g>",
        "    </g>",
        *legend_nodes,
        "  </g>",
        "",
        # Corner Architectural L-Brackets & Dual Perimeter Runners
        f'  <path d="M 8 20 L 8 8 L 20 8" fill="none" stroke="{t["text_muted"]}" stroke-opacity="0.7" stroke-width="1.2" opacity="1" class="brk-tl" />',
        f'  <path d="M 720 8 L 732 8 L 732 20" fill="none" stroke="{t["text_muted"]}" stroke-opacity="0.7" stroke-width="1.2" opacity="1" class="brk-tr" />',
        f'  <path d="M 8 348 L 8 360 L 20 360" fill="none" stroke="{t["text_muted"]}" stroke-opacity="0.7" stroke-width="1.2" opacity="1" class="brk-bl" />',
        f'  <path d="M 720 360 L 732 360 L 732 348" fill="none" stroke="{t["text_muted"]}" stroke-opacity="0.7" stroke-width="1.2" opacity="1" class="brk-br" />',
        "",
        f'  <rect x="0.5" y="0.5" width="739" height="367" rx="16" fill="none" stroke="{t["border"]}" stroke-width="1" pathLength="100" stroke-dashoffset="0" class="shell-draw" />',
        f'  <rect x="0.5" y="0.5" width="739" height="367" rx="16" fill="none" stroke="{t["accent"]}" stroke-opacity="0.78" stroke-width="1.5" pathLength="100" stroke-dashoffset="0" opacity="0" class="runner-a" />',
        f'  <rect x="0.5" y="0.5" width="739" height="367" rx="16" fill="none" stroke="{t["text_secondary"]}" stroke-opacity="0.5" stroke-width="1.3" pathLength="100" stroke-dashoffset="0" opacity="0" class="runner-b" />',
        "",
        "  <!-- Stage Curtain Split Panels (inline opacity=0 for safe static fallback) -->",
        f'  <g clip-path="url(#{shell_clip_id})">',
        f'    <rect x="0" y="0" width="370" height="368" fill="{t["shell_bg"]}" opacity="0" class="stage-left" />',
        f'    <rect x="370" y="0" width="370" height="368" fill="{t["shell_bg"]}" opacity="0" class="stage-right" />',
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
