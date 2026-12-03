# debezium

FR7, week 2. Kafka Connect + Debezium stream the `app` database's access tables into Kafka:
`app.public.users`, `app.public.subscriptions`, `app.public.company_grants`,
`app.public.plan_tiers`, `app.public.public_catalogs` (the open-access switch). `authz-sync`
consumes them.

- `app-connector.json`: connector config; `make cdc` registers or updates it (idempotent PUT).
  `${POSTGRES_USER}` / `${POSTGRES_PASSWORD}` are filled from `.env` at registration.
  `poll.interval.ms` is 50 (Debezium's default is 500): the connector sleeps that long both
  when the replication stream is idle and before handing a batch to Kafka, so it sets most of
  the revocation latency (tests/propagation/report.md). Polling an idle stream every 50 ms
  costs next to no CPU.
- Adding a table to `table.include.list`: with `publication.autocreate.mode: filtered` the
  connector sets the publication's tables to the list when it (re)starts, but
  `snapshot.mode: when_needed` snapshots only when the connector has no usable position (first
  start, or its slot was lost), so a table added later still reaches Kafka only when its rows next change. After deploying such a change, check
  `SELECT tablename FROM pg_publication_tables WHERE pubname = 'app_debezium'` on the app
  database, and touch the rows if the consumer needs them (`public_catalogs`: see
  [db/app](../../db/app/README.md), "Open access").
- Topics are **compacted**: Kafka keeps the latest event per row forever, so replaying a topic
  from the beginning always reconstructs the table's current state.
- Values are plain JSON envelopes: `{"before": {...}, "after": {...}, "op": "c|u|d|r", ...}`.
  Deletes carry the full `before` row because the tables use `REPLICA IDENTITY FULL`; each
  delete is followed by a tombstone (null value) that lets compaction drop the row.

Connect's REST API is on host port 8083: `curl localhost:8083/connectors/app/status`.

A lost slot (WAL past `max_slot_wal_keep_size`; `pg_replication_slots.wal_status = lost`) fails the task
("Unable to obtain valid replication slot"), which fails the platform release's setup-connector job, and the
tributary release waits on platform, so nothing deploys. Recover: drop the slot on the app database
(`SELECT pg_drop_replication_slot('app_debezium')`); delete the access tables' topics, so the
re-snapshot rebuilds them whole (for each of `app.public.users`, `subscriptions`, `plan_tiers`,
`company_grants`, `public_catalogs`: `kubectl -n platform exec kafka-0 -c scram-admin --
/opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9095 --delete --topic <topic>`); restart
the connector with its tasks (`POST /connectors/app/restart?includeTasks=true`; `when_needed`
re-snapshots the access tables and recreates the topics); once its status is `RUNNING` and the
topics hold the rows, restart authz-sync; then ask Flux to retry the platform release
(`reconcile.fluxcd.io/requestedAt` and `resetAt` annotations).
Happened 2026-11-18 to 11-20: new users and demo sandboxes read no companies until it was fixed.
The topics were kept that time, and a snapshot only re-reads rows that still exist: a row deleted
while the slot was lost has no tombstone, so its last create stays in the compacted topic and
every authz-sync replay applies it again. On hermes (2026-12-03) six demo sandboxes deleted on
11-18/19 still hold tiers in `authz.user_tiers` and OpenFGA (harmless: no token can be issued for
a deleted sandbox), but a revoked grant would have stayed granted. Never delete the topics while
the slot is intact: without a re-snapshot they would come back empty.
