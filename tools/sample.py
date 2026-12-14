#!/usr/bin/env python3
"""Sends invented metrics, shaped like Claude Code's (delta sums over OTLP/HTTP).

Every person, address and number here is made up. Run it to see the dashboard with something in it;
`docker compose down -v` removes it again.
"""
import json
import sys
import time
import urllib.request

ENDPOINT = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:4318/v1/metrics"

# name, unit, user, extra attributes, value per export
USERS = {"ada": "ada@example.invalid", "bo": "bo@example.invalid", "cy": None}  # cy: no email, as with an API key
POINTS = []
for n, who in enumerate(USERS, start=1):
    model = {"model": "sample-model-a" if who != "bo" else "sample-model-b"}
    POINTS += [
        ("claude_code.session.count", "", who, {"start_type": "fresh"}, 1),
        ("claude_code.cost.usage", "USD", who, model, n * 1.25),
        ("claude_code.token.usage", "tokens", who, {**model, "type": "input"}, n * 1000),
        ("claude_code.token.usage", "tokens", who, {**model, "type": "output"}, n * 100),
        ("claude_code.lines_of_code.count", "", who, {**model, "type": "added"}, n * 10),
        ("claude_code.commit.count", "", who, {}, n),
        ("claude_code.pull_request.count", "", who, {}, 1),
    ]


def attrs(d):
    return [{"key": k, "value": {"stringValue": v}} for k, v in d.items()]


def payload(start, end):
    metrics = []
    for name, unit, who, extra, value in POINTS:
        labels = {"user.id": "sample-" + who, "session.id": "sample-session-" + who, **extra}
        if USERS[who]:
            labels["user.email"] = USERS[who]
        metrics.append({"name": name, "unit": unit, "sum": {
            "aggregationTemporality": 1, "isMonotonic": True,
            "dataPoints": [{"attributes": attrs(labels), "startTimeUnixNano": str(start),
                            "timeUnixNano": str(end), "asDouble": value}]}})
    return {"resourceMetrics": [{"resource": {"attributes": attrs({"service.name": "claude-code"})},
                                 "scopeMetrics": [{"scope": {"name": "com.anthropic.claude_code"},
                                                   "metrics": metrics}]}]}


# Two exports by default, so that the running total has to add them.
for _ in range(int(sys.argv[2]) if len(sys.argv) > 2 else 2):
    end = time.time_ns()
    req = urllib.request.Request(ENDPOINT, json.dumps(payload(end - 5_000_000_000, end)).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        print(r.status, r.read().decode())
    time.sleep(2)
