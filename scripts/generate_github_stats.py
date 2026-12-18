import json
import math
import os
import urllib.request
from xml.sax.saxutils import escape

USERNAME = os.environ.get("GITHUB_USERNAME", "tushaar-05")
TOKEN = os.environ["GITHUB_TOKEN"]

API_URL = "https://api.github.com/graphql"

QUERY = """
query($username: String!, $after: String) {
  user(login: $username) {
    name
    login
    followers {
      totalCount
    }
    repositories(
      first: 100
      ownerAffiliations: OWNER
      isFork: false
      after: $after
    ) {
      totalCount
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        stargazerCount
      }
    }
    pullRequests(first: 1) {
      totalCount
    }
    issues(first: 1) {
      totalCount
    }
    repositoriesContributedTo(
      first: 1
      contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]
    ) {
      totalCount
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
      }
    }
  }
}
"""


def graphql_request(query: str, variables: dict) -> dict:
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    request = urllib.request.Request(
        API_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "github-stats-card",
        },
    )
    with urllib.request.urlopen(request) as response:
        result = json.loads(response.read())
    if "errors" in result:
        raise RuntimeError(json.dumps(result["errors"], indent=2))
    return result["data"]


def fetch_stats(username: str) -> dict:
    total_stars = 0
    after = None
    user_data = None

    while True:
        data = graphql_request(QUERY, {"username": username, "after": after})
        user = data["user"]
        if user is None:
            raise RuntimeError(f"GitHub user '{username}' not found")
        if user_data is None:
            user_data = user

        repos = user["repositories"]
        total_stars += sum(node["stargazerCount"] for node in repos["nodes"])
        page_info = repos["pageInfo"]
        if not page_info["hasNextPage"]:
            break
        after = page_info["endCursor"]

    contrib = user_data["contributionsCollection"]
    total_commits = (
        contrib["totalCommitContributions"] + contrib["restrictedContributionsCount"]
    )
    return {
        "name": user_data["name"] or user_data["login"],
        "login": user_data["login"],
        "stars": total_stars,
        "commits": total_commits,
        "prs": user_data["pullRequests"]["totalCount"],
        "issues": user_data["issues"]["totalCount"],
        "contributed_to": user_data["repositoriesContributedTo"]["totalCount"],
        "repos": user_data["repositories"]["totalCount"],
        "followers": user_data["followers"]["totalCount"],
        "yearly_contributions": contrib["contributionCalendar"]["totalContributions"],
    }


def calculate_rank(stats: dict) -> tuple[str, float]:
    """Compute a grade label and ring fill ratio (0..1) from user activity."""
    weighted = (
        stats["commits"] * 1.0
        + stats["prs"] * 3.0
        + stats["issues"] * 1.5
        + stats["stars"] * 4.0
        + stats["followers"] * 2.0
        + stats["contributed_to"] * 5.0
    )
    # Smooth saturation curve mapped to [0.12, 0.96]
    score = 1.0 - math.exp(-weighted / 2000.0)
    thresholds = [
        (0.90, "S+"),
        (0.75, "S"),
        (0.60, "A+"),
        (0.45, "A"),
        (0.30, "B+"),
        (0.15, "B"),
        (0.00, "C"),
    ]
    grade = next(label for thresh, label in thresholds if score >= thresh)
    return grade, max(0.12, min(0.96, score))


def format_number(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 10_000:
        return f"{n / 1_000:.1f}k"
    return f"{n:,}"


def render_svg(stats: dict) -> str:
    width = 500
    height = 200
    bg = "#0d1117"
    border = "#21262d"
    text_muted = "#8b949e"
    text_bright = "#c9d1d9"
    green = "#c9d1d9"
    green_dark = "#30363d"

    grade, ratio = calculate_rank(stats)
    radius = 40
    circumference = 2 * math.pi * radius
    dash_offset = circumference * (1.0 - ratio)
    ring_cx = 408
    ring_cy = 108

    # Compact 16x16 Octicon-style SVG paths
    rows = [
        (
            "Total Stars Earned",
            format_number(stats["stars"]),
            "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.75.75 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z",
        ),
        (
            "Total Commits (1y)",
            format_number(stats["commits"]),
            "M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z",
        ),
        (
            "Total PRs",
            format_number(stats["prs"]),
            "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354ZM3.75 2.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm0 9.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm8.25.75a.75.75 0 1 0 1.5 0 .75.75 0 0 0-1.5 0Z",
        ),
        (
            "Total Issues",
            format_number(stats["issues"]),
            "M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3Zm0-8a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13ZM0 8a8 8 0 1 1 16 0A8 8 0 0 1 0 8Z",
        ),
        (
            "Contributed to (1y)",
            format_number(stats["contributed_to"]),
            "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8Z",
        ),
    ]

    row_svg = []
    start_y = 62
    row_gap = 26
    for idx, (label, value, path_d) in enumerate(rows):
        y = start_y + idx * row_gap
        row_svg.append(
            f"""
  <g transform="translate(26, {y - 12})">
    <path d="{path_d}" fill="{green}"/>
  </g>
  <text x="52" y="{y}" font-family="Arial, Helvetica, sans-serif" font-size="13" fill="{text_muted}">{escape(label)}:</text>
  <text x="295" y="{y}" text-anchor="end" font-family="Arial, Helvetica, sans-serif" font-size="13" font-weight="700" fill="{text_bright}">{escape(value)}</text>"""
        )

    title = f"{stats['login']}'s GitHub Stats"
    subtitle = f"{stats['repos']} repos · {stats['followers']} followers"

    return f"""<svg xmlns="http://www.w3.org/2000/svg"
     width="{width}"
     height="{height}"
     viewBox="0 0 {width} {height}">

  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="18" fill="{bg}" stroke="{border}" stroke-width="1"/>

  <text x="26" y="34" font-family="Arial, Helvetica, sans-serif" font-size="16" font-weight="700" fill="{text_bright}">{escape(title)}</text>
  <text x="{width - 26}" y="34" text-anchor="end" font-family="Arial, Helvetica, sans-serif" font-size="11" fill="{text_muted}">{escape(subtitle)}</text>

  <line x1="26" y1="45" x2="{width - 26}" y2="45" stroke="{border}" stroke-width="1"/>
  {"".join(row_svg)}

  <line x1="324" y1="58" x2="324" y2="172" stroke="{border}" stroke-width="1"/>

  <circle cx="{ring_cx}" cy="{ring_cy}" r="{radius}" fill="none" stroke="{green_dark}" stroke-width="7"/>
  <circle cx="{ring_cx}" cy="{ring_cy}" r="{radius}" fill="none" stroke="{green}" stroke-width="7"
          stroke-linecap="round"
          stroke-dasharray="{circumference:.2f}"
          stroke-dashoffset="{dash_offset:.2f}"
          transform="rotate(-90 {ring_cx} {ring_cy})"/>

  <text x="{ring_cx}" y="{ring_cy + 8}" text-anchor="middle" font-family="Arial, Helvetica, sans-serif" font-size="24" font-weight="700" fill="{text_bright}">{escape(grade)}</text>
  <text x="{ring_cx}" y="170" text-anchor="middle" font-family="Arial, Helvetica, sans-serif" font-size="11" fill="{text_muted}">{format_number(stats['yearly_contributions'])} contribs / 1y</text>
</svg>
"""


def main():
    stats = fetch_stats(USERNAME)
    svg_content = render_svg(stats)
    os.makedirs("assets", exist_ok=True)
    out_path = os.path.join("assets", "github-stats.svg")
    with open(out_path, "w", encoding="utf-8") as file:
        file.write(svg_content)
    print(f"Generated {out_path} for {USERNAME}")
    print(
        f"Stars={stats['stars']}, Commits(1y)={stats['commits']}, "
        f"PRs={stats['prs']}, Issues={stats['issues']}, Repos={stats['repos']}"
    )


if __name__ == "__main__":
    main()
