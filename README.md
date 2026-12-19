# Self-hosted dashboard for a team's Claude Code usage and cost

This is a self-hosted dashboard that shows a team's Claude Code usage and estimated cost, by user and
by model, on the team's own machines. `docker compose up -d` starts an OpenTelemetry Collector,
Prometheus and a Grafana dashboard that loads by itself, and an example managed settings file points
developers' machines at it.

Not made or endorsed by Anthropic. "Claude Code" is Anthropic's product name.

## Start

You need Docker with Compose.

```sh
git clone https://github.com/dspv/claude-code-team-telemetry.git
cd claude-code-team-telemetry
docker compose up -d
```

Open <http://127.0.0.1:3000>. There is no password: no admin account is created, and you are a
read-only viewer. Everything listens on `127.0.0.1` only.

To try it on your own machine, set the variables from [`managed-settings.json`](managed-settings.json)
in your shell and start a new Claude Code session:

```sh
export CLAUDE_CODE_ENABLE_TELEMETRY=1 OTEL_METRICS_EXPORTER=otlp \
  OTEL_EXPORTER_OTLP_PROTOCOL=grpc OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317
claude
```

The default export interval is 60 seconds, so give it a minute or two. To see the dashboard with
invented data first, run `python3 tools/sample.py`, and remove it with `docker compose down -v`
(this deletes all stored metrics).

## Point a team at it

1. Put the collector on a host the developers can reach, after reading the next section.
2. In [`managed-settings.json`](managed-settings.json) replace `localhost` with that host.
3. Put the file in place on each machine, with whatever already manages your fleet:

| System        | Path                                                            |
| ------------- | --------------------------------------------------------------- |
| macOS         | `/Library/Application Support/ClaudeCode/managed-settings.json` |
| Linux and WSL | `/etc/claude-code/managed-settings.json`                        |
| Windows       | `C:\Program Files\ClaudeCode\managed-settings.json`             |

If you already have a managed settings file, add the `env` entries to it instead of replacing it.
There are other ways to deliver managed settings; see [Anthropic's page][managed] (read 2026-12-14).

The example keeps prompt text, replies, tool details, tool content and raw API bodies off, and sends
metrics only.

## Before it listens on a network

As shipped, nothing outside the host can reach it. To look at the dashboard from your laptop you
need no change at all: `ssh -L 3000:127.0.0.1:3000 you@the-host`, then open
<http://127.0.0.1:3000>.

To receive from a team, put this in a file named `.env` next to `compose.yaml`, so that every later
`docker compose` command keeps both protections:

```sh
COMPOSE_FILE=compose.yaml:examples/compose.auth.yaml:examples/compose.login.yaml
OTLP_TOKEN=<output of: openssl rand -hex 32>
GRAFANA_ADMIN_PASSWORD=<a long password of your own>
```

Then run `docker compose up -d`.

- **The collector now requires the token** ([`examples/collector-auth.yaml`](examples/collector-auth.yaml)).
  Add `"OTEL_EXPORTER_OTLP_HEADERS": "Authorization=Bearer <token>"` to `managed-settings.json`.
  Every developer's machine then holds the token, so treat it as a filter, not as identity.
- **Grafana now asks for a sign-in** ([`examples/compose.login.yaml`](examples/compose.login.yaml)):
  user `admin` and your password. The password is applied when Grafana first creates the account. If
  you had already started the stack, run `docker compose down` and
  `docker volume rm claude-code-team-telemetry_grafana-data` once. For more accounts or single
  sign-on see [Grafana's docs][grafana-auth].
- **Encrypt.** The token and the metrics travel in clear text until you set `tls` (`cert_file`,
  `key_file`) on the collector's receivers or put a TLS proxy in front. Then use `https://` in the
  endpoint. The same goes for Grafana.
- **Publish only what is needed.** In `compose.yaml` change `127.0.0.1` for ports 4317 and 4318, and
  for 3000 if you want Grafana reachable, to an address the team can reach. Leave Prometheus on
  `127.0.0.1`: it has no login here. Ports published by Docker are not filtered by `ufw`.

## What the dashboard counts

Each panel is built on a metric Anthropic documents in [Monitoring][monitoring] (read 2026-12-14).

| Panels        | Metric                            | What it counts                             |
| ------------- | --------------------------------- | ------------------------------------------ |
| Cost          | `claude_code.cost.usage`          | USD, estimated by Claude Code              |
| Tokens        | `claude_code.token.usage`         | input, output, cache read and creation     |
| Sessions      | `claude_code.session.count`       | sessions started                           |
| Commits       | `claude_code.commit.count`        | git commits created via Claude Code        |
| Pull requests | `claude_code.pull_request.count`  | pull or merge requests Claude Code created |
| Lines         | `claude_code.lines_of_code.count` | lines added and removed                    |

**The cost is not your invoice.** Anthropic's words: "Cost metrics are approximations. For official
billing data, see Manage costs for your organization."

"By user" is the email address when the metrics carry one, otherwise `user.id`, a random identifier
of the installation. Commits, pull requests and sessions have no model, so they are split by user
only. The filter at the top is by `user.id`.

Sessions are starts, resumes and continues; the `claude agents` view is left out.

Totals are the growth of running totals inside the chosen range. A range that spans a restart of the
collector, or a session that resumes after more than a day of silence, can read low. A range that
begins after Prometheus was down for more than a day can read high.

The kit has not been load-tested. A finished session stays in Prometheus's scrape for a day, so with
many developers and long ranges the queries get heavier.

Metrics are kept for 90 days (`RETENTION=180d docker compose up -d` to change it).

## What leaves a developer's machine

With these settings, metrics only, to your collector. According to [Monitoring][monitoring]
(read 2026-12-14) they can carry:

- who: `user.id`, and when signed in `user.email`, `user.account_uuid`, `user.account_id`,
  `organization.id`; `user.groups` behind a Claude apps gateway;
- the session: `session.id`, `ccr.session.id`, `start_type`, `terminal.type`, `client.platform`;
- the work: `model`, `type`, `query_source`, `speed`, `effort`; on edit decisions `tool_name`,
  `decision`, `source` and `language`;
- names of agents, skills, plugins, marketplaces, MCP servers and tools. Some are replaced by
  `custom` or `third-party`, but **names of your own skills are sent as they are**;
- the machine: `service.name`, `service.version`, `os.type`, `os.version`, `host.arch`,
  `wsl.version`;
- anything you put in `OTEL_RESOURCE_ATTRIBUTES`.

A test run of Claude Code 2.1.346 on 2026-12-14 also sent attributes named `anthropic.plan`,
`anthropic.provider` and `anthropic.custom_base_url`, and `canonical_model`, which that page does
not list. Look at what your own version sends before you promise your developers anything.

To drop the email address and account ids before they are stored, add this processor to `collector.yaml` and put
`attributes/no-email` first in the metrics pipeline's `processors`:

```yaml
  attributes/no-email:
    actions:
      - key: user.email
        action: delete
      - key: user.account_uuid
        action: delete
      - key: user.account_id
        action: delete
```

## What this stream does not carry

- **Prompt text, replies, code, commands, file paths.** The metrics have no attribute for them
  ([Monitoring][monitoring], "Security and privacy" and the metric list). Events and traces can carry
  them when someone turns that on; this kit's settings do not, and its collector drops events.
- **Which pull request or commit.** The two metrics are counts, with no number, link or hash. Whether
  a pull request was merged is not there either.
- **Which repository**, unless you set `OTEL_METRICS_INCLUDE_REPOSITORY=true` (Claude Code 2.1.269
  or later).
- **What you are billed.** The cost is the estimate described above.
- **Other coding agents.** These are Claude Code's metrics.

Sources: [Monitoring][monitoring], read 2026-12-14.

## Test

The [workflow](.github/workflows/test.yml) starts the stack, sends invented metrics twice, runs every
panel's query and compares each total with what was sent, and checks that the token example refuses
an export without the token and the sign-in example refuses a visitor. The dashboard JSON is written by [`tools/dashboard.py`](tools/dashboard.py).

## Licence

MIT.

---

**Our own product.** We make Caprock. With the free Caprock app on each developer's machine, Caprock Teams keeps what this stream does not: what each merged
pull request and release cost, by repository and branch, whichever coding agent ran it, as an estimate
at list price, on a server you run. Free for up to 5 developers:
<https://caprock.dev/teams/?ref=otel-kit#pricing>

[monitoring]: https://code.claude.com/docs/en/monitoring-usage
[managed]: https://code.claude.com/docs/en/managed-settings
[grafana-auth]: https://grafana.com/docs/grafana/latest/setup-grafana/configure-access/configure-authentication/
