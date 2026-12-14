# Claude Code team telemetry

Claude Code can report its usage by OpenTelemetry. This is what a team needs to receive it on its
own machines: an OpenTelemetry Collector, Prometheus, a Grafana dashboard that loads by itself, and
the managed settings that point developers' machines at it.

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

As shipped, nothing outside the host can reach it. To receive from a team:

- **Require a token.** This starts the collector with [`examples/collector-auth.yaml`](examples/collector-auth.yaml):

  ```sh
  export OTLP_TOKEN=$(openssl rand -hex 32)   # keep it in your secret store
  docker compose -f compose.yaml -f examples/compose.auth.yaml up -d
  ```

  Add `"OTEL_EXPORTER_OTLP_HEADERS": "Authorization=Bearer <token>"` to `managed-settings.json`.
  Every developer's machine then holds the token, so treat it as a filter, not as identity.
- **Encrypt.** Set `tls` (`cert_file`, `key_file`) on the collector's receivers, or put a TLS proxy
  in front, and use `https://` in the endpoint.
- **Publish only the collector.** In `compose.yaml` change `127.0.0.1:4317` and `127.0.0.1:4318` to
  an address the team can reach. Leave Prometheus on `127.0.0.1`: it has no login here.
- **Grafana.** Before anyone else can reach port 3000, remove the anonymous and disabled-login
  variables in `compose.yaml` and set up sign-in ([Grafana's docs][grafana-auth]). As shipped, any
  visitor can read every metric, email addresses included.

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

Totals are the growth of running totals inside the chosen range. A range that spans a restart of the
collector, or a session that resumes after more than a day of silence, can read low.

Metrics are kept for 90 days (`RETENTION=180d docker compose up -d` to change it).

## What leaves a developer's machine

With these settings, metrics only, to your collector. According to [Monitoring][monitoring]
(read 2026-12-14) they carry:

- `user.id`, and when signed in: `user.email`, `user.account_uuid`, `user.account_id`,
  `organization.id`;
- `session.id`, `terminal.type`, and on some metrics the model, effort, query source, and names of
  skills, plugins, agents and MCP servers (some replaced by `custom` or `third-party` unless tool
  details are on);
- `service.name`, `service.version`, `os.type`, `os.version`, `host.arch`.

A test run of Claude Code 2.1.346 on 2026-12-14 also sent attributes named `anthropic.plan`,
`anthropic.provider` and `anthropic.custom_base_url`, and `canonical_model`, which that page does
not list. Look at what your own version sends before you promise your developers anything.

To drop the email address before it is stored, add this processor to `collector.yaml` and put
`attributes/no-email` first in the metrics pipeline's `processors`:

```yaml
  attributes/no-email:
    actions:
      - key: user.email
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
an export without the token. The dashboard JSON is written by [`tools/dashboard.py`](tools/dashboard.py).

## Licence

MIT.

---

**Our own product.** We make Caprock. Caprock Teams keeps what this stream does not: what each merged
pull request and release cost, by repository and branch, whichever coding agent ran it, as an estimate
at list price, on a server you run. Free for up to 5 developers:
<https://caprock.dev/teams/?ref=otel-kit#pricing>

[monitoring]: https://code.claude.com/docs/en/monitoring-usage
[managed]: https://code.claude.com/docs/en/managed-settings
[grafana-auth]: https://grafana.com/docs/grafana/latest/setup-grafana/configure-access/configure-authentication/
