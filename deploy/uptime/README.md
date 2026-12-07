# Uptime check

An outside check of the live site, so an outage is noticed even when hermes itself is down
(Prometheus and Alertmanager run on hermes and can't report their own server going away). The
alert path itself has an outside heartbeat once on ([monitoring README](../helm/monitoring/README.md#heartbeat)).

`.github/workflows/uptime.yml` runs `check.py` on GitHub Actions. Its schedule asks for every 5
minutes, but GitHub runs it far less often (see Limits). It checks:

| Check | Passes when |
|---|---|
| Web app (`/`) | 200 and the page is Tributary's |
| Query API (`/api/query/health`) | 200 |
| Agent API (`/api/agent/health`) | 200 |
| Pipeline status (`/api/query/v1/status`) | 200 |
| Pipeline freshness | the newest filing was ingested within 3 h during EDGAR business hours (weekdays 10 am–5 pm ET, not federal holidays), or within 4 days otherwise |

A failing request is retried once, 30 s later, before it counts. `/v1/status` returns only two
timestamps, when the newest filing was accepted by EDGAR and when it was ingested
(`ops.feed_status()`, migration 026), so the freshness check works without a login. Since
migration 189 both count only the live paths (the feed and the hourly recheck): the nightly
republish from EDGAR's daily index, mostly filings released long after filing, made the newest
ingest read 2 am every night whatever the poller did.

When something fails, the workflow opens one issue labelled `outage` that @-mentions the repo
owner (GitHub emails them). While it stays down nothing more is posted. The first passing run
comments with how long it was down and closes the issue, so the closed `outage` issues are the
outage history. Each `gh` call in that step is tried up to three times, so a failed GitHub API
call (an HTTP 499 on 2026-10-29) doesn't turn a passing check red.

Limits: GitHub treats `schedule` as best effort and drops most runs of a small repository's
5-minute cron: from 2026-10-29 to 2026-11-02 it ran about 5 times a day, 3-7 hours apart, so an
outage can go unnoticed for hours. Manual runs (`workflow_dispatch`) aren't throttled. GitHub
also pauses scheduled workflows after 60 days without a commit (it emails first; any commit or a
manual run re-enables it).
The check uses no accounts or secrets beyond the workflow's own token.

```bash
python3 deploy/uptime/check.py                  # run it by hand (prints the report)
.venv/bin/pytest tests/uptime                   # what counts as down or stale
gh workflow run Uptime                          # run the workflow now
```
