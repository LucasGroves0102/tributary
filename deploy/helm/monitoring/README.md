# monitoring

Metrics, logs and alerts for the server and Tributary, in the `monitoring` namespace. An
umbrella chart over upstream charts (versions pinned in `Chart.yaml` / `Chart.lock`):

| Component | Chart | Does |
|---|---|---|
| Prometheus, Alertmanager, Grafana, node-exporter, kube-state-metrics | `kube-prometheus-stack` | metrics (15 days, 20Gi), alerts to Discord, dashboards |
| Loki | `loki` (single binary, filesystem) | logs, 14 days |
| Alloy | `alloy` | ships every pod's logs, Kubernetes events and the host journal (Postgres, k3s, sshd, ufw, pg-backup, pg-restore-test) to Loki |
| postgres-exporter | `prometheus-postgres-exporter` | host Postgres health (login `monitoring`, role `pg_monitor`) |
| ops-exporter | `prometheus-postgres-exporter` (alias) | metrics from the `ops` views (`files/ops-exporter-queries.yaml`); only with `opsDatabase.enabled` |
| kafka-exporter | `prometheus-kafka-exporter` | topic offsets and consumer-group lag (SCRAM user `kafka-exporter` on 9094, describe-only) |

Prometheus selects PodMonitors, ServiceMonitors and rules from every namespace and release, so
the tributary chart's PodMonitors are scraped without a `release` label. k3s runs etcd, the
scheduler, controller manager and kube-proxy in-process, so those targets and their default
rules are off.

## Tributary additions

- `templates/rules.yaml`: `KafkaConsumerLagGrowing`, `KafkaDeliveryFailing` (a produced message
  Kafka never took, any service), `FilingsNotArriving` (EDGAR's feed
  listed a filing accepted in the last 90 minutes, the poller's `tributary_poller_feed_newest_seconds`,
  and no `filings.raw` message came in 2 hours: quiet on EDGAR holidays, which the old weekday
  14:00-21:00 UTC rule fired on), the freshness alerts
  (`FeedCatchRateLow`, `FeedLatencyHigh`, `PollerNotSucceeding`, `FilingRecheckFindingMany`,
  `FilingRecheckNotSucceeding`: [below](#freshness)), `CompanyFactsBehindEdgar` (doc-crawler reports its series hourly, migration 188),
  `InsiderFilingsOverdue` (Forms 3/4/5 of the last 90 days a daily insiders-catchup run should
  have stored, still missing 26 hours on: doc-crawler hourly, migration 192),
  `AuthzCatalogNotLoaded` (authz-sync accepted no catalog read in 30 minutes: a company that got
  its first data stays unreadable; services/authz-sync README), `PostgresDown`,
  `ReplicationSlotRetainingWal` (a slot holding over 10 GB of WAL), `PostgresConnectionsHigh`,
  `DiskUsageHigh`, `DiskSpaceUnder100GB` (a warning: runbook below), `DiskSpaceLow` (under 50
  GB free), `LiveDocumentFetchesFailing` (doc-fetcher's live fetch failed for 10 or more filings
  in an hour, over a quarter of the hour's; each is retried and its error is in
  `ops.live_fetch_failures`, migration 187: `SELECT attempt, reason, left(error, 80), count(*) FROM
  ops.live_fetch_failures WHERE failed_at > now() - interval '1 day' GROUP BY 1, 2, 3`),
  `ExhibitLeftOut` (a stored 6-K's or 6-K/A's index typed an exhibit as no section key, so it wasn't stored:
  doc-fetcher's or doc-crawler's log names the filing, file and type; widen `index.EXHIBITS` and
  run `doc-fetcher-exhibits --form 6-K --linked`), and for the
  document crawl `DocCrawlPausedForDisk` and `DocCrawlStalled` (its `tributary_doc_crawl_*` metrics), and
  `CatchupStalled` (a kind of stored data an older rule built hasn't moved in a day, a paused kind
  never; migration 071;
  `tributary_catchup_*{kind}`, which doc-crawler reports from `ops.catchup_status`),
  `PipelineOutputStale` (a scheduled job's own record of its last run is older than its schedule
  allows: failed, suspended, or succeeding while writing nothing; `ops.pipeline_outputs`, migration
  171, which doc-crawler reports), `PipelineOutputsUnread` (nothing has read that view in an
  hour) and `CronJobNotSucceeding` (the jobs that view can't judge by output: alerts and
  demo-cleanup write to the app database, financials, filing-facts and insiders-catchup nothing on
  a quiet day; kube-state-metrics' last success against the schedule). Alertmanager
  sends every alert to Discord except `info` severity, `Watchdog` and `InfoInhibitor`;
  `Watchdog` goes to an outside dead man's switch once that is on ([Heartbeat](#heartbeat)).
- `dashboards/*.json`: loaded by the Grafana sidecar (`tributary-freshness.json`, FR11).
- `tests/`: `promtool test rules` on the rendered rules (CI: `extract_rules.py` takes the
  `tributary` PrometheusRule from `helm template`), replays of real failures: the 2026-12-02
  trust count and filings recheck through `PipelineOutputStale` and `FilingRecheckNotSucceeding`.
  A new or changed alert gets a case there. CI also checks the rendered Alertmanager config
  (`extract_alertmanager.py`: it keeps the chart's own inhibit rules; `amtool check-config`), its
  routes with the heartbeat off and on (`amtool config routes test`: `Watchdog` to `null` or
  `heartbeat`, never `discord`; ordinary alerts to `discord`, `info` to `null`), and on a running
  Alertmanager that only a failing Discord holds `Watchdog` back (`check_inhibition.py`).
- `templates/ops-database.yaml`: with `opsDatabase.enabled`, a Grafana Postgres datasource
  (uid `tributary`) on the `ops` views, used by the freshness dashboard, and the ops-exporter
  queries (`files/ops-exporter-queries.yaml`): `tributary_companyfacts_*{company}` from
  `ops.companyfacts_lag`, `tributary_financials_quality_*{check_name,severity}` from
  `ops.quality_summary` (one series per check and severity since 072), `tributary_doc_crawl_*{form}` from `ops.doc_crawl_progress`,
  `tributary_catchup_*{kind}` from `ops.catchup_status`, and `tributary_pipeline_output_*` from
  `ops.pipeline_outputs` (`tributary_companyfacts_*` and the last two also from doc-crawler, the
  companyfacts lag hourly since 188: the rules take `max by`). `opsDatabase.enabled` is off in the
  chart and in hermes' release (it needs the `grafana_reader` login and the `grafana-postgres`
  secret, below), so on hermes those panels are empty; the alerts read doc-crawler's series. The public Data status page (Query API
  `GET /v1/status/data`) reports freshness, coverage and data quality from the `ops` schema
  instead.

## Freshness

How fast and how completely new filings arrive. Inputs: bronze-loader's
`tributary_bronze_filings_total{result, source}` and `tributary_bronze_filing_latency_seconds{source}`
(its PodMonitor), the poller's `tributary_poller_last_success_timestamp_seconds`, and
kube-state-metrics' `kube_cronjob_*` for the `filings-recheck` CronJob. All five are weekday-only;
`PollerNotSucceeding` at any hour (the poller polls every 30 s, overnight too), the other four at
hours when EDGAR lists filings as it accepts them (it lists nothing 10 pm-6 am ET and, at 6 am,
the evening's late filings, hours old by design). Each rule's comment
has the history its threshold came from (hermes, 2026-10-20 to 2026-11-27: under it only on the
13F/10-Q deadline of 2026-11-16 and the stall of 2026-11-19).

| Alert | Fires when | Look at |
|---|---|---|
| `FeedCatchRateLow` | under 90% of 3 hours' filer rows came from the live poller (the hourly recheck found the rest), 300+ rows | poller logs (`stopped after N feed pages`: raise `POLL_MAX_PAGES`; HTTP errors), `tributary_poller_unsettled_polls_total`, `tributary_sec_requests_total{status}` (429/403: throttled) |
| `FeedLatencyHigh` | the live filings' 95th percentile from EDGAR to Postgres over 10 minutes in an hour | `KafkaConsumerLagGrowing` (bronze-loader behind), poller `tributary_poller_last_success_timestamp_seconds`, the SEC limiter's waits (`tributary_sec_limiter_wait_seconds_total{caller_class="live"}`) |
| `PollerNotSucceeding` | no poll fetched the feed in 10 minutes (20 polls), or no poller reports at all; weekdays (UTC), at any hour | poller logs (`EDGAR returned 403/429`, `poll failed`), `tributary_poller_polls_total{result}`, the pod (`kubectl -n tributary get pods`) |
| `FilingRecheckFindingMany` | the recheck republished 150+ rows in an hour | as `FeedCatchRateLow`; `SELECT * FROM ops.filing_recheck_status ORDER BY checked_at DESC LIMIT 5` |
| `FilingRecheckNotSucceeding` | no finished `filings-recheck` run in 3 hours (not while suspended) | `kubectl -n tributary get jobs` and the last job's logs; a run that can't reach the feed's window start says `INCOMPLETE` (still a success) |

## Disk space

`DiskSpaceUnder100GB` (warning): plan before `DiskSpaceLow` (50 GB, critical) and the crawl's own
50 GB guard. On hermes, read-only: `df -h /`; the biggest tables (`SELECT relname,
pg_size_pretty(pg_total_relation_size(oid)) FROM pg_class ORDER BY
pg_total_relation_size(oid) DESC LIMIT 10`: `gold.section_search` leads, then
`bronze.filing_documents`); `ops.doc_crawl_status` (`projected_stored_bytes`, what is still to
come). There are no backups on hermes to clear (since 2026-11-24). To stop growth while you
decide: `UPDATE ops.doc_crawl_control SET paused = true` (the crawl only; the live doc-fetcher
keeps storing new filings).

## Heartbeat

`Watchdog` (kube-prometheus-stack's, `vector(1)`) always fires. With
`kube-prometheus-stack.alertmanager.heartbeat.enabled`, Alertmanager posts it once a minute to a
[healthchecks.io](https://healthchecks.io) check (free plan), a dead man's switch that emails the
owner when the posts stop: rules not evaluated, Alertmanager not sending, the cluster or the
server down, or Discord refusing Alertmanager's messages. `Watchdog` never goes to Discord (its
route comes first, without `continue`; CI checks it).

Discord: `AlertmanagerFailedToSendAlerts` and `AlertmanagerClusterFailedToSendAlerts`
(`integration="discord"`) would go to the failing Discord too, so an inhibit rule holds
`Watchdog` back while either fires, and the posts stop. A broken webhook shows once Alertmanager
sends Discord an alert: a notification still failing after Alertmanager's retries is tried again
each group interval (5 minutes), so the alert fires 5 minutes after the first failure and stays
firing while Discord refuses; the email comes some 12 minutes after that first failure (then
period plus grace). One failed notification is enough: the email means an alert reached Discord
late or not at all. Once Discord takes messages, the posts resume when the alert's 15-minute rate
window has passed the last failure. The rule follows the chart's own four (a values list replaces
the chart's; CI fails if one is missing).

The `heartbeat` receiver reads the ping URL at each send from `/etc/alertmanager/heartbeat/url`,
key `url` of the Secret `alertmanager-heartbeat`, mounted as an optional volume: Alertmanager
starts and routes without it. Off (the chart's default), `Watchdog` goes to `null`. On without
the Secret, each send fails every 30 s (`Notify for alerts failed ... read url_file`, which names
the file, never the URL) and after 5 minutes `AlertmanagerFailedToSendAlerts` and
`AlertmanagerClusterFailedToSendAlerts` (`integration="webhook"`) reach Discord, as they do when
healthchecks.io can't be reached; other alerts route as usual.

Turning it on (the owner, once):

1. On healthchecks.io, add a check: simple schedule, period 1 minute, grace 5 minutes. After an
   Alertmanager restart the posts wait for Prometheus to resend the alert (up to a minute) and the
   group wait (30 s); a longer outage, a reboot included, alerts. Keep its email integration. Its
   ping URL is a credential (whoever has it can keep the check green): never in a commit, issue,
   chat or shell history.
2. Create the Secret with a kubeconfig that may create Secrets in `monitoring`, the URL read
   from a prompt (not on a command line, not in history):

   ```bash
   read -rs -p 'Ping URL: ' url; echo
   printf '%s' "$url" | kubectl -n monitoring create secret generic alertmanager-heartbeat \
     --from-file=url=/dev/stdin
   unset url
   ```

   It isn't in `deploy/secrets`, so Flux won't recreate it on a new cluster (the check then
   alerts). To keep it with the other monitoring Secrets, commit it SOPS-encrypted instead as
   `deploy/secrets/monitoring-heartbeat.yaml` (Secret `alertmanager-heartbeat`, key `url`;
   [deploy/secrets](../../secrets)).
3. Turn it on in the Flux release ([monitoring.yaml](../../flux/releases/monitoring.yaml), under
   `values:`), commit and push:

   ```yaml
   kube-prometheus-stack:
     alertmanager:
       heartbeat:
         enabled: true
   ```

   Only Alertmanager's config changes; it reloads in place. The kubelet copies a Secret made after
   the pod started into the volume at a later sync; if the check has no ping 5 minutes after the
   release applied, restart the pod:
   `kubectl -n monitoring delete pod alertmanager-monitoring-kube-prometheus-alertmanager-0`.

Confirm: the check turns up and its log shows a POST a minute (the body is Alertmanager's JSON
for `Watchdog`: its labels and annotations, no secret). In Prometheus,
`increase(alertmanager_notifications_total{integration="webhook"}[10m])` is about 10 and
`alertmanager_notifications_failed_total{integration="webhook"}` stays flat.

Test that it alerts: silence `Watchdog` for longer than period plus grace, 10 minutes say (the
Alertmanager UI's New Silence, `alertname="Watchdog"`, or with `kubectl -n monitoring
port-forward svc/monitoring-kube-prometheus-alertmanager 9093` running, `amtool
--alertmanager.url=http://localhost:9093 silence add alertname=Watchdog --duration=10m
--comment='heartbeat test'`). The posts stop, the check goes down about 6 minutes after the last
one and emails; within 30 s of the silence ending the posts resume and it emails that the check is
up. The Discord path, while Discord works (the fake alert goes there too, then its resolved
message): `amtool --alertmanager.url=http://localhost:9093 alert add
AlertmanagerFailedToSendAlerts integration=discord severity=warning
--start="$(date -u +%Y-%m-%dT%H:%M:%SZ)" --end="$(date -u -d '+10 min' +%Y-%m-%dT%H:%M:%SZ)"
--annotation='summary="heartbeat test"'`; the
posts stop at once and the check goes down as above. Before planned downtime longer than the
grace (a reboot), pause the check on healthchecks.io.

## Prerequisites

Secrets in `monitoring`, created from [deploy/secrets](../../secrets): `grafana-admin`
(`admin-user`, `admin-password`), `alertmanager-discord` (`webhook-url`), `postgres-exporter`
(`password`), with `opsDatabase.enabled` `grafana-postgres` (`password` of the
`grafana_reader` login, which also needs the `ops_reader` role and a `pg_hba` line on the host),
with the heartbeat on `alertmanager-heartbeat` (`url`, made by kubectl: [Heartbeat](#heartbeat)),
and for kafka-exporter over SASL `kafka-exporter-kafka` (`username`, `password`; phase B of
the [Kafka authentication rollout](../platform/README.md#kafka-authentication-saslscram):
`prometheus-kafka-exporter.kafkaServer` on port 9094 and `sasl.enabled` + `sasl.scram.enabled`,
set in the hermes release values).
No backup alerts: hermes runs without backups since 2026-11-24 ([deploy/host](../../host)); the
backup and restore-test alerts went with them.

## Install

Flux installs it from [deploy/flux/releases/monitoring.yaml](../../flux/releases). By hand:

```bash
helm dependency build deploy/helm/monitoring
helm upgrade --install monitoring deploy/helm/monitoring --namespace monitoring
kubectl -n monitoring port-forward svc/monitoring-grafana 3000:80
```

CI runs `helm lint --strict` and kubeconform on the rendered chart. It caches `charts/` per
`Chart.lock` and downloads the dependencies (three tries) only when that changes.
