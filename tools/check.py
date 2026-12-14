#!/usr/bin/env python3
"""After tools/sample.py: runs every panel's query and compares the totals with what was sent."""
import json
import pathlib
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
PROM = "http://127.0.0.1:9090/api/v1/query"
GRAFANA = "http://127.0.0.1:3000"
# Sent twice by three users: see tools/sample.py.
EXPECT = {"Cost (estimate)": 15.0, "Cost by user (estimate)": 15.0, "Cost by model (estimate)": 15.0,
          "Cost over time, by model (estimate)": 15.0, "Tokens": 13200, "Tokens by user": 13200,
          "Tokens by model and type": 13200, "Tokens over time, by type": 13200, "Sessions started": 6,
          "Sessions by user": 6, "Commits": 12, "Commits by user": 12, "Pull requests": 6,
          "Pull requests by user": 6, "Lines changed": 120, "Lines by user": 120, "Lines by model": 120}


def get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.load(r)


def query(expr):
    expr = expr.replace("$__range", "1h").replace("$__interval", "1h").replace("$user", ".*")
    return get(PROM + "?" + urllib.parse.urlencode({"query": expr}))["data"]["result"]


def check():
    wrong = []
    panels = json.loads((ROOT / "grafana/dashboards/claude-code.json").read_text())["panels"]
    for p in panels:
        rows = query(p["targets"][0]["expr"])
        got = sum(float(r["value"][1]) for r in rows)
        if abs(got - EXPECT[p["title"]]) > 1e-6:
            wrong.append(f'{p["title"]}: expected {EXPECT[p["title"]]}, got {got}')
        if "by user" in p["title"]:
            users = {r["metric"].get("user") for r in rows}
            if users != {"ada@example.invalid", "bo@example.invalid", "sample-cy"}:
                wrong.append(f'{p["title"]}: users are {users}')
    found = get(GRAFANA + "/api/dashboards/uid/claude-code-team")["dashboard"]["panels"]
    if len(found) != len(panels):
        wrong.append("Grafana did not load the dashboard")
    return wrong


wrong = ["not run"]
for _ in range(30):
    try:
        wrong = check()
    except OSError as e:
        wrong = [f"not ready: {e}"]
    if not wrong:
        print("every panel shows the sample totals, and Grafana serves the dashboard")
        sys.exit(0)
    time.sleep(5)
print("\n".join(wrong))
sys.exit(1)
