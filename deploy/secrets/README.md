# secrets

Kubernetes Secrets for the server, committed encrypted with [SOPS](https://github.com/getsops/sops)
and [age](https://github.com/FiloSottile/age). Flux's `secrets` Kustomization
([deploy/flux](../flux)) decrypts them in the cluster with the age private key held in the
`sops-age` Secret, before any Helm release is applied.

| File | Secret | Namespace | Used by |
|---|---|---|---|
| `tributary.yaml` | `tributary` | tributary | the tributary chart (database URLs, JWT secret, Anthropic key, SEC User-Agent, OpenFGA key, Kafka SCRAM passwords, GitHub OAuth app, optional data-connections master key) |
| `ghcr-tributary.yaml`, `ghcr-platform.yaml`, `flux-ghcr.yaml` | `ghcr` | tributary, platform, flux-system | pulling images from GHCR; Flux image scanning |
| `platform.yaml` | `platform` | platform | the platform chart (Postgres password, OpenFGA datastore URI and keys, Kafka SCRAM passwords) |
| `monitoring-grafana.yaml` | `grafana-admin` | monitoring | Grafana admin login |
| `monitoring-discord.yaml` | `alertmanager-discord` | monitoring | Alertmanager webhook |
| `monitoring-heartbeat.yaml` (optional; or made by kubectl) | `alertmanager-heartbeat` | monitoring | the Watchdog's dead man's switch ping URL ([Heartbeat](../helm/monitoring/README.md#heartbeat)) |
| `monitoring-postgres.yaml` | `postgres-exporter` | monitoring | postgres-exporter login |
| `monitoring-kafka-exporter.yaml` | `kafka-exporter-kafka` | monitoring | kafka-exporter's SCRAM login (Kafka SASL; `scripts/kafka-passwords.sh`) |
| `flux-discord.yaml` | `discord-webhook` | flux-system | Flux deploy notifications |
| `cloudflared.yaml` | `tunnel-token` | cloudflared | Cloudflare Tunnel connector |

Kafka SASL uses `kafka-password-*` keys in `platform.yaml` and `tributary.yaml`; which ones, and
how they were rolled out, are in the
[platform chart's README](../helm/platform/README.md#kafka-authentication-saslscram).

GitHub sign-in adds two optional keys to `tributary.yaml`: `github-client-id` and
`github-client-secret` (a GitHub OAuth app's client id and client secret; query-api reads them
with `optional: true`, so the release works before they exist, with the sign-in off). Add both,
in one edit: `sops deploy/secrets/tributary.yaml`. The OAuth app's callback URL is in the
[tributary chart's README](../helm/tributary/README.md#github-sign-in); query-api's egress to
GitHub is HTTPS to public addresses (`uses: github`).

"Connect your data" adds one optional key to `tributary.yaml`: `data-connections-key`, the master
key (`k1:<base64 of 32 random bytes>`) that encrypts users' own market-data API keys. query-api
reads it with `optional: true`, so the release works before it exists, with the feature off.
Generate it on the server without printing it (`sops set` with an `openssl rand` value) and
restart query-api: the exact commands are in the
[tributary chart's README](../helm/tributary/README.md#connect-your-data). Losing it makes the
stored keys unreadable (users reconnect), so it is backed up like the age key.

The keys each chart expects are listed in its README and `values.yaml`.

## Encryption

[`.sops.yaml`](../../.sops.yaml) encrypts every `deploy/secrets/*.yaml` to one age public key,
and only the values under `data` / `stringData`; names, namespaces and key names stay readable
in review. The matching private key lives only on the server (and in the owner's password
manager), never in this repository or in Terraform state.

Edit or add a secret on a machine with the private key:

```bash
sops deploy/secrets/tributary.yaml                         # opens decrypted in $EDITOR, re-encrypts on save
sops --encrypt --in-place deploy/secrets/new-secret.yaml   # encrypt a new plaintext file before committing
```

## Checks

`scripts/check-secrets-encrypted.py` fails if any file here has a value not starting with
`ENC[` or lacks SOPS metadata. It runs in CI and as a pre-commit hook (`make hooks`), next to a
gitleaks scan of every commit (`make secrets` scans the full history).
