#!/usr/bin/env python3
"""Generate dark/light GitHub stats and top-languages SVG cards for moprodna.

Zero third-party dependencies (Python 3 standard library only).
Intended to run in GitHub Actions with the default GITHUB_TOKEN, or locally
using --data-file <graphql-json>.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "moprodna")
GRAPHQL_URL = "https://api.github.com/graphql"

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalRepositoryContributions
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        name
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
  }
}
"""

THEMES = {
    "light": {
        "bg": "#ffffff",
        "border": "#e5e7eb",
        "title": "#6d5dfc",
        "accent": "#7c6cff",
        "text": "#1f2937",
        "muted": "#6b7280",
        "subtle": "#9ca3af",
        "track": "#f3f4f6",
    },
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "title": "#a78bfa",
        "accent": "#a78bfa",
        "text": "#f0f6fc",
        "muted": "#8b949e",
        "subtle": "#6e7681",
        "track": "#21262d",
    },
}

FONT_STACK = '-apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif'


def fetch_graphql_data(username: str, token: str) -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "moprodna-profile-stats-generator",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL HTTP {exc.code}: {detail}") from exc
    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL errors: {data['errors']}")
    return data


def parse_metrics(data: dict) -> tuple[dict, list[tuple[str, float, str]]]:
    user = data["data"]["user"]
    contrib = user["contributionsCollection"]
    repos = user["repositories"]
    nodes = [n for n in repos.get("nodes", []) if n and not n.get("isPrivate", False)]

    total_stars = sum(int(n.get("stargazerCount", 0)) for n in nodes)
    public_repos = len(nodes) if any("isPrivate" in n for n in repos.get("nodes", [])) else int(repos.get("totalCount", len(nodes)))

    stats = {
        "commits": int(contrib.get("totalCommitContributions", 0)),
        "prs": int(contrib.get("totalPullRequestContributions", 0)),
        "issues": int(contrib.get("totalIssueContributions", 0)),
        "repos": public_repos,
        "stars": total_stars,
    }

    lang_bytes: dict[str, int] = {}
    lang_colors: dict[str, str] = {}
    for repo in nodes:
        edges = repo.get("languages", {}).get("edges", [])
        for edge in edges:
            size = int(edge.get("size", 0))
            node = edge.get("node") or {}
            name = node.get("name")
            if not name or size <= 0:
                continue
            lang_bytes[name] = lang_bytes.get(name, 0) + size
            if name not in lang_colors:
                lang_colors[name] = node.get("color") or "#8b949e"

    total_bytes = sum(lang_bytes.values())
    ranked = sorted(lang_bytes.items(), key=lambda kv: kv[1], reverse=True)
    top_langs: list[tuple[str, float, str]] = []
    if total_bytes > 0:
        for name, size in ranked[:6]:
            pct = size / total_bytes * 100.0
            top_langs.append((name, pct, lang_colors.get(name, "#8b949e")))
    return stats, top_langs


def render_stats_svg(stats: dict, theme_name: str, updated_date: str) -> str:
    t = THEMES[theme_name]
    rows = [
        ("Total Commits (1y)", f"{stats['commits']:,}", "M10.5 7.75a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Zm1.43.75a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z"),
        ("Pull Requests", f"{stats['prs']:,}", "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354Z"),
        ("Issues", f"{stats['issues']:,}", "M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3ZM8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z"),
        ("Public Repositories", f"{stats['repos']:,}", "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8Z"),
        ("Total Stars Earned", f"{stats['stars']:,}", "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"),
    ]

    row_lines = []
    start_y = 58
    step_y = 22
    for idx, (label, val, icon_path) in enumerate(rows):
        y = start_y + idx * step_y
        row_lines.append(
            f'  <g transform="translate(22, {y - 12})">'
            f'<svg width="14" height="14" viewBox="0 0 16 16" fill="{t["accent"]}">'
            f'<path fill-rule="evenodd" d="{icon_path}"/></svg></g>\n'
            f'  <text x="44" y="{y}" class="label">{html.escape(label)}</text>\n'
            f'  <text x="408" y="{y}" text-anchor="end" class="value">{html.escape(val)}</text>'
        )

    rows_svg = "\n".join(row_lines)
    return f"""<svg width="430" height="175" viewBox="0 0 430 175" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="GitHub Stats for {html.escape(USERNAME)}">
  <style>
    .title {{ font: 600 15px {FONT_STACK}; fill: {t['title']}; }}
    .updated {{ font: 400 11px {FONT_STACK}; fill: {t['subtle']}; }}
    .label {{ font: 500 12.5px {FONT_STACK}; fill: {t['muted']}; }}
    .value {{ font: 600 13px {FONT_STACK}; fill: {t['text']}; font-variant-numeric: tabular-nums; }}
  </style>
  <rect x="0.5" y="0.5" width="429" height="174" rx="10" fill="{t['bg']}" stroke="{t['border']}"/>
  <text x="22" y="32" class="title">{html.escape(USERNAME)}&apos;s GitHub Stats</text>
  <text x="408" y="32" text-anchor="end" class="updated">Updated {html.escape(updated_date)}</text>
{rows_svg}
</svg>
"""


def render_langs_svg(top_langs: list[tuple[str, float, str]], theme_name: str) -> str:
    t = THEMES[theme_name]
    bar_x = 22
    bar_y = 50
    bar_w = 286
    bar_h = 10

    total_pct = sum(pct for _, pct, _ in top_langs) or 100.0
    bar_segments = []
    cur_x = float(bar_x)
    for idx, (name, pct, color) in enumerate(top_langs):
        seg_w = (pct / total_pct) * bar_w
        if idx == len(top_langs) - 1:
            seg_w = max(0.0, (bar_x + bar_w) - cur_x)
        bar_segments.append(
            f'    <rect x="{cur_x:.2f}" y="{bar_y}" width="{seg_w:.2f}" height="{bar_h}" fill="{html.escape(color)}"/>'
        )
        cur_x += seg_w

    legend_items = []
    for idx, (name, pct, color) in enumerate(top_langs):
        col = idx % 2
        row = idx // 2
        lx = 22 if col == 0 else 172
        ly = 88 + row * 26
        legend_items.append(
            f'  <circle cx="{lx + 5}" cy="{ly - 4}" r="4.5" fill="{html.escape(color)}"/>\n'
            f'  <text x="{lx + 16}" y="{ly}" class="lang">{html.escape(name)}</text>\n'
            f'  <text x="{lx + 136}" y="{ly}" text-anchor="end" class="pct">{pct:.1f}%</text>'
        )

    bar_svg = "\n".join(bar_segments)
    legend_svg = "\n".join(legend_items)
    return f"""<svg width="330" height="175" viewBox="0 0 330 175" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Top Languages for {html.escape(USERNAME)}">
  <style>
    .title {{ font: 600 15px {FONT_STACK}; fill: {t['title']}; }}
    .sub {{ font: 400 11px {FONT_STACK}; fill: {t['subtle']}; }}
    .lang {{ font: 500 12px {FONT_STACK}; fill: {t['text']}; }}
    .pct {{ font: 400 11.5px {FONT_STACK}; fill: {t['muted']}; font-variant-numeric: tabular-nums; }}
  </style>
  <defs>
    <clipPath id="lang-bar-clip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5"/>
    </clipPath>
  </defs>
  <rect x="0.5" y="0.5" width="329" height="174" rx="10" fill="{t['bg']}" stroke="{t['border']}"/>
  <text x="22" y="32" class="title">Top Languages</text>
  <text x="308" y="32" text-anchor="end" class="sub">Public Repos</text>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" fill="{t['track']}"/>
  <g clip-path="url(#lang-bar-clip)">
{bar_svg}
  </g>
{legend_svg}
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate GitHub profile stats SVGs.")
    parser.add_argument("--data-file", type=Path, help="Optional local JSON file from GitHub GraphQL API.")
    parser.add_argument("--out-dir", type=Path, default=Path("assets"), help="Output directory for SVG files.")
    args = parser.parse_args()

    if args.data_file:
        data = json.loads(args.data_file.read_text(encoding="utf-8"))
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print("Error: GITHUB_TOKEN (or --data-file) is required.", file=sys.stderr)
            return 1
        data = fetch_graphql_data(USERNAME, token)

    stats, top_langs = parse_metrics(data)
    updated_date = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for theme in ("light", "dark"):
        (args.out_dir / f"stats-{theme}.svg").write_text(
            render_stats_svg(stats, theme, updated_date),
            encoding="utf-8",
        )
        (args.out_dir / f"langs-{theme}.svg").write_text(
            render_langs_svg(top_langs, theme),
            encoding="utf-8",
        )

    print(f"Generated SVGs in {args.out_dir} for {USERNAME}: {stats}, top_langs={len(top_langs)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
