#!/usr/bin/env python3
"""Writes grafana/dashboards/claude-code.json. Edit this file, not the JSON."""
import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parent.parent / "grafana/dashboards/claude-code.json"
DS = {"type": "prometheus", "uid": "prometheus"}
FILTER = '{user_id=~"$user"}'


def grew(metric, window, only=""):
    """How much each series of a running total grew in the window.

    Unlike increase(), this counts the first value of a series that began inside the window.
    """
    m = metric + FILTER[:-1] + only + "}"
    return (f"clamp_min(max_over_time({m}[{window}]) - "
            f"(last_over_time({m}[24h] offset {window}) or max_over_time({m}[{window}]) * 0), 0)")


def with_user(expr):
    """Adds a "user" label: the email when the metrics carry one, else the installation id."""
    by_id = f'label_replace({expr}, "user", "$1", "user_id", "(.+)")'
    return f'label_replace({by_id}, "user", "$1", "user_email", "(.+)")'


def total(metric, only=""):
    return f'sum({grew(metric, "$__range", only)}) or vector(0)'


def by_user(metric, extra="", only=""):
    by = "user" + (f", {extra}" if extra else "")
    return f"sort_desc(sum by ({by}) ({with_user(grew(metric, '$__range', only))}))"


def by_label(metric, labels):
    return f"sort_desc(sum by ({labels}) ({grew(metric, '$__range')}))"


def over_time(metric, label):
    return f"sum by ({label}) ({grew(metric, '$__interval')})"


panels = []


def panel(kind, title, about, expr, unit, x, y, w, h, legend=None):
    target = {"datasource": DS, "expr": expr, "refId": "A"}
    options = {}
    if kind == "timeseries":
        target.update(range=True, legendFormat=legend)
    else:
        target.update(instant=True, range=False, legendFormat=legend or "")
    if kind == "stat":
        options = {"reduceOptions": {"calcs": ["lastNotNull"]}, "colorMode": "none"}
    if kind == "bargauge":
        options = {"orientation": "horizontal", "displayMode": "basic",
                   "reduceOptions": {"calcs": ["lastNotNull"]}}
    defaults = {"unit": unit}
    if unit == "currencyUSD":
        defaults["decimals"] = 2
    if kind == "timeseries":
        defaults["custom"] = {"drawStyle": "bars", "fillOpacity": 70, "stacking": {"mode": "normal"}}
    p = {"id": len(panels) + 1, "type": kind, "title": title, "description": about, "datasource": DS,
         "gridPos": {"x": x, "y": y, "w": w, "h": h}, "targets": [target],
         "fieldConfig": {"defaults": defaults, "overrides": []}, "options": options}
    if kind == "timeseries":
        p["interval"] = "1m"
    panels.append(p)


COST = "claude_code_cost_usage_USD_total"
TOKENS = "claude_code_token_usage_tokens_total"
SESSIONS = "claude_code_session_count_total"
COMMITS = "claude_code_commit_count_total"
PRS = "claude_code_pull_request_count_total"
LINES = "claude_code_lines_of_code_count_total"

NOT_UI = ',start_type!="agents_view"'
SESSION = "claude_code.session.count: starts, resumes and continues. The agents view is left out."
EST = "claude_code.cost.usage. Claude Code's own estimate, not the invoice."
panel("stat", "Cost (estimate)", EST, total(COST), "currencyUSD", 0, 0, 4, 4)
panel("stat", "Tokens", "claude_code.token.usage, all types.", total(TOKENS), "short", 4, 0, 4, 4)
panel("stat", "Sessions started", SESSION, total(SESSIONS, NOT_UI), "short", 8, 0, 4, 4)
panel("stat", "Commits", "claude_code.commit.count: commits made via Claude Code.", total(COMMITS), "short", 12, 0, 4, 4)
panel("stat", "Pull requests", "claude_code.pull_request.count: created by Claude Code.", total(PRS), "short", 16, 0, 4, 4)
panel("stat", "Lines changed", "claude_code.lines_of_code.count, added plus removed.", total(LINES), "short", 20, 0, 4, 4)

panel("bargauge", "Cost by user (estimate)", EST, by_user(COST), "currencyUSD", 0, 4, 12, 8, "{{user}}")
panel("bargauge", "Cost by model (estimate)", EST, by_label(COST, "model"), "currencyUSD", 12, 4, 12, 8, "{{model}}")
panel("timeseries", "Cost over time, by model (estimate)", EST, over_time(COST, "model"), "currencyUSD", 0, 12, 24, 8, "{{model}}")
panel("bargauge", "Tokens by user", "claude_code.token.usage.", by_user(TOKENS), "short", 0, 20, 12, 8, "{{user}}")
panel("bargauge", "Tokens by model and type", "claude_code.token.usage: input, output, cacheRead, cacheCreation.",
      by_label(TOKENS, "model, type"), "short", 12, 20, 12, 8, "{{model}} {{type}}")
panel("timeseries", "Tokens over time, by type", "claude_code.token.usage.", over_time(TOKENS, "type"), "short", 0, 28, 24, 8, "{{type}}")
panel("bargauge", "Sessions by user", SESSION, by_user(SESSIONS, only=NOT_UI), "short", 0, 36, 8, 8, "{{user}}")
panel("bargauge", "Commits by user", "claude_code.commit.count. The metric has no model.", by_user(COMMITS), "short", 8, 36, 8, 8, "{{user}}")
panel("bargauge", "Pull requests by user", "claude_code.pull_request.count. The metric has no model.", by_user(PRS), "short", 16, 36, 8, 8, "{{user}}")
panel("bargauge", "Lines by user", "claude_code.lines_of_code.count.", by_user(LINES, "type"), "short", 0, 44, 12, 8, "{{user}} {{type}}")
panel("bargauge", "Lines by model", "claude_code.lines_of_code.count.", by_label(LINES, "model, type"), "short", 12, 44, 12, 8, "{{model}} {{type}}")

dashboard = {
    "uid": "claude-code-team", "title": "Claude Code: team", "tags": ["claude-code"],
    "schemaVersion": 41, "editable": False, "refresh": "5m",
    "time": {"from": "now-7d", "to": "now"},
    "templating": {"list": [{
        "name": "user", "label": "User id", "type": "query", "datasource": DS,
        "query": {"query": f"label_values({SESSIONS}, user_id)", "refId": "user"},
        "definition": f"label_values({SESSIONS}, user_id)",
        "includeAll": True, "allValue": ".*", "multi": True, "refresh": 2,
        "current": {"text": "All", "value": "$__all"}}]},
    "panels": panels,
}
OUT.write_text(json.dumps(dashboard, indent=2) + "\n")
