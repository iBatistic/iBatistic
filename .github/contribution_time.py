"""Refresh the profile heatmap from paginated GitHub public events (UTC)."""

import json
import sys
from datetime import datetime, timedelta, timezone
from math import ceil
from pathlib import Path

STATE = Path(".github/contribution-time.json")
CHART = Path("assets/contribution-time.svg")
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# Match the former OSSInsight widget. Each push counts once, regardless of size.
ACTIONS = {
    "IssuesEvent": "opened",
    "PullRequestEvent": "opened",
    "IssueCommentEvent": "created",
    "PullRequestReviewEvent": "created",
    "PullRequestReviewCommentEvent": "created",
}


def update(state, pages, now):
    # Allow for GitHub's six-hour feed delay before finalizing a UTC day.
    start = state["next_day"]
    stop = (now - timedelta(hours=6)).date().isoformat()
    events = {e["id"]: e for page in pages for e in page if e["public"]}
    if len(events) >= 300 and min(e["created_at"][:10] for e in events.values()) >= start:
        print("::warning::GitHub's 300-event limit may have truncated the activity history.")

    added = 0
    for event in events.values():
        timestamp = event["created_at"]
        if not start <= timestamp[:10] < stop:
            continue
        kind = event["type"]
        if kind != "PushEvent" and (
            kind not in ACTIONS or event["payload"].get("action") != ACTIONS[kind]
        ):
            continue
        when = datetime.fromisoformat(timestamp)
        state[DAYS[when.weekday()]][when.hour] += 1
        added += 1

    if added:
        state["next_day"] = stop
    print(f"Added {added} public contributions.")


def render(state):
    peak = max(max(state[day]) for day in DAYS)
    total = sum(sum(state[day]) for day in DAYS)
    start = datetime.fromisoformat(state["since"])
    end = datetime.fromisoformat(state["next_day"]) - timedelta(days=1)
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="721" height="284" viewBox="0 0 721 284">',
        '<title>Public contributions by weekday and hour (UTC)</title>',
        '<desc>Pushes, opened issues and pull requests, comments and reviews.</desc>',
        """<style>
  text { font: 13px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; fill: #59636e }
  .heading { font-size: 17px; font-weight: 600; fill: #1f2328 }
  .c0 { fill: #eff2f5 } .c1 { fill: #c6e5ff } .c2 { fill: #83c5ff }
  .c3 { fill: #399af7 } .c4 { fill: #0969da } .c5 { fill: #064694 }
  @media (prefers-color-scheme: dark) {
    text { fill: #a4afbd } .heading { fill: #f0f6fc }
    .c0 { fill: #212830 } .c1 { fill: #113665 } .c2 { fill: #16519d }
    .c3 { fill: #1f79dc } .c4 { fill: #58a6ff } .c5 { fill: #abe1ff }
  }
</style>""",
        '<text class="heading" x="9" y="23">Public contributions by weekday and hour</text>',
        '<text x="713" y="23" text-anchor="end">UTC</text>',
    ]
    for hour in range(24):
        svg.append(f'<text x="{57 + 28 * hour}" y="51" text-anchor="middle">{hour:02}</text>')
    for row, day in enumerate(DAYS):
        svg.append(f'<g transform="translate(0 {60 + 28 * row})">')
        svg.append(f'  <text x="37" y="17" text-anchor="end">{day}</text>')
        for hour, count in enumerate(state[day]):
            level = ceil(5 * count / peak) if peak else 0
            svg.append(
                f'  <rect x="{45 + 28 * hour}" width="24" height="24" rx="4" class="c{level}">'
                f'<title>{day} {hour:02}:00 UTC · {count}</title></rect>'
            )
        svg.append("</g>")
    svg.append(f'<text x="9" y="277">{total:,} events · {start:%b %Y} – {end:%d %b %Y}</text>')
    svg.append('<text x="543" y="277">Fewer</text>')
    for level in range(6):
        svg.append(f'<rect x="{587 + 15 * level}" y="266" width="12" height="12" rx="2" class="c{level}"/>')
    svg.append('<text x="682" y="277">More</text>')
    svg.append("</svg>")
    return "\n".join(svg) + "\n"


if __name__ == "__main__":
    # Seeded with public github.github_events from ClickHouse before 2026-12-12 UTC.
    # Keep one array per weekday (00–23 UTC), with no event or repository details.
    state = json.loads(STATE.read_text())
    update(state, json.load(sys.stdin), datetime.now(timezone.utc))
    CHART.parent.mkdir(exist_ok=True)
    CHART.write_text(render(state), encoding="utf-8")
    rows = [f'  "{key}": {json.dumps(value)}' for key, value in state.items()]
    STATE.write_text("{\n" + ",\n".join(rows) + "\n}\n")
