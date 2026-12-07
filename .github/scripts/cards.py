"""Generate themed SVG cards (stats, top languages, activity) from the GitHub GraphQL API.

Runs inside GitHub Actions with GITHUB_TOKEN. Writes SVGs to the folder given as argv[1].
"""
import json
import os
import sys
import urllib.request
from datetime import date
from html import escape

BG = "#040308"
BORDER = "#182d6a"
RED = "#e11d2e"
BLUE = "#4f6bd8"
TEXT = "#e5e7eb"
MUTED = "#9ca3af"
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Sans-Serif"

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes {
        name
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if "errors" in body:
        raise SystemExit(f"GraphQL error: {body['errors']}")
    return body["data"]["user"]


def frame(w, h, title, inner):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<style>
  .t {{ font: 600 18px {FONT}; fill: {RED}; }}
  .l {{ font: 400 14px {FONT}; fill: {TEXT}; }}
  .v {{ font: 700 14px {FONT}; fill: #ffffff; }}
  .m {{ font: 400 12px {FONT}; fill: {MUTED}; }}
  .fade {{ opacity: 0; animation: in .6s ease-out forwards; }}
  @keyframes in {{ to {{ opacity: 1; }} }}
</style>
<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="8" fill="{BG}" stroke="{BORDER}"/>
<text x="25" y="35" class="t">{escape(title)}</text>
{inner}
</svg>
"""


def stats_card(u):
    repos = u["repositories"]["nodes"]
    cc = u["contributionsCollection"]
    rows = [
        ("Total stars earned", sum(r["stargazerCount"] for r in repos)),
        ("Commits (past year)", cc["totalCommitContributions"] + cc["restrictedContributionsCount"]),
        ("Pull requests", u["pullRequests"]["totalCount"]),
        ("Issues", u["issues"]["totalCount"]),
        ("Public repos", u["repositories"]["totalCount"]),
        ("Followers", u["followers"]["totalCount"]),
    ]
    inner = []
    for i, (label, value) in enumerate(rows):
        y = 70 + i * 26
        inner.append(
            f'<g class="fade" style="animation-delay:{i*120}ms">'
            f'<circle cx="31" cy="{y-5}" r="4" fill="{BLUE}"/>'
            f'<text x="45" y="{y}" class="l">{label}:</text>'
            f'<text x="300" y="{y}" class="v" text-anchor="end">{value:,}</text></g>'
        )
    return frame(330, 70 + len(rows) * 26, "Vijay's GitHub Stats", "\n".join(inner))


def langs_card(u, top=8):
    skip = {n.strip().lower() for n in os.environ.get("LANG_EXCLUDE", "").split(",") if n.strip()}
    totals = {}
    for r in u["repositories"]["nodes"]:
        if r.get("name", "").lower() in skip:
            continue
        for e in r["languages"]["edges"]:
            name = e["node"]["name"]
            t = totals.setdefault(name, [0, e["node"]["color"] or BLUE])
            t[0] += e["size"]
    ranked = sorted(totals.items(), key=lambda kv: -kv[1][0])[:top]
    total = sum(v[0] for _, v in ranked) or 1
    w, bar_w = 380, 330
    parts, x = [], 25.0
    for name, (size, color) in ranked:
        seg = bar_w * size / total
        parts.append(f'<rect x="{x:.2f}" y="52" width="{seg:.2f}" height="8" fill="{color}"/>')
        x += seg
    bar = (
        f'<clipPath id="c"><rect x="25" y="52" width="{bar_w}" height="8" rx="4"/></clipPath>'
        f'<g clip-path="url(#c)">{"".join(parts)}</g>'
    )
    legend = []
    for i, (name, (size, color)) in enumerate(ranked):
        col, row = i % 2, i // 2
        lx, ly = 25 + col * 175, 88 + row * 24
        legend.append(
            f'<g class="fade" style="animation-delay:{i*100}ms">'
            f'<circle cx="{lx+5}" cy="{ly-4}" r="5" fill="{color}"/>'
            f'<text x="{lx+16}" y="{ly}" class="l">{escape(name)}</text>'
            f'<text x="{lx+160}" y="{ly}" class="m" text-anchor="end">{size/total*100:.1f}%</text></g>'
        )
    h = 88 + ((len(ranked) + 1) // 2) * 24
    return frame(w, h, "Most Used Languages", bar + "\n".join(legend))


def activity_card(u, days=31):
    weeks = u["contributionsCollection"]["contributionCalendar"]["weeks"]
    pts = [d for wk in weeks for d in wk["contributionDays"]][-days:]
    counts = [d["contributionCount"] for d in pts]
    w, h = 900, 300
    left, right, top, bottom = 55, 25, 60, 50
    pw, ph = w - left - right, h - top - bottom
    peak = max(max(counts), 1)
    nice = max(4, -(-peak // 4) * 4)
    step = pw / max(len(counts) - 1, 1)
    xy = [(left + i * step, top + ph - c / nice * ph) for i, c in enumerate(counts)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in xy)
    area = f"M{left},{top+ph} L" + " L".join(f"{x:.1f},{y:.1f}" for x, y in xy) + f" L{xy[-1][0]:.1f},{top+ph} Z"
    grid = []
    for k in range(5):
        val = nice * k // 4
        gy = top + ph - val / nice * ph
        grid.append(
            f'<line x1="{left}" y1="{gy:.1f}" x2="{w-right}" y2="{gy:.1f}" stroke="{BORDER}" stroke-dasharray="3 4"/>'
            f'<text x="{left-10}" y="{gy+4:.1f}" class="m" text-anchor="end">{val}</text>'
        )
    labels = []
    for i, d in enumerate(pts):
        if i % 5 == 0 or i == len(pts) - 1:
            dt = date.fromisoformat(d["date"])
            labels.append(
                f'<text x="{xy[i][0]:.1f}" y="{h-20}" class="m" text-anchor="middle">{dt.day} {dt.strftime("%b")}</text>'
            )
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="#ffffff"/>' for x, y in xy)
    inner = f"""<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
<stop offset="0" stop-color="#c21224" stop-opacity=".55"/><stop offset="1" stop-color="#c21224" stop-opacity="0"/>
</linearGradient></defs>
{''.join(grid)}
<path d="{area}" fill="url(#g)" class="fade"/>
<polyline points="{line}" fill="none" stroke="{RED}" stroke-width="2.5" stroke-linejoin="round" class="fade"/>
<g class="fade">{dots}</g>
{''.join(labels)}"""
    return frame(w, h, "Contributions in the last 31 days", inner)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "dist"
    os.makedirs(out, exist_ok=True)
    if os.environ.get("CARDS_SAMPLE"):
        with open(os.environ["CARDS_SAMPLE"]) as f:
            u = json.load(f)
    else:
        u = fetch(os.environ["GH_LOGIN"], os.environ["GH_TOKEN"])
    for name, svg in (("stats.svg", stats_card(u)), ("langs.svg", langs_card(u)), ("activity.svg", activity_card(u))):
        with open(os.path.join(out, name), "w") as f:
            f.write(svg)
        print("wrote", name)


if __name__ == "__main__":
    main()
