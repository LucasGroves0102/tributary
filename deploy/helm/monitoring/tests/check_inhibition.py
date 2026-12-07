"""Against a running Alertmanager on the rendered config: Alertmanager failing to send to Discord
holds back the Watchdog (the heartbeat's pings stop, so healthchecks.io emails the owner), and
nothing else does.

    alertmanager --config.file=am-on.yaml --cluster.listen-address= &
    python3 deploy/helm/monitoring/tests/check_inhibition.py http://localhost:9093

Alerts are posted as Prometheus posts them (API v2). The source that must not hold the Watchdog
back (the heartbeat's own failures) goes first: Alertmanager hands alerts to its inhibitor in
order, so once the Watchdog is active again after a later source resolved, the first was seen.
Standard library only.
"""

import json
import sys
import time
import urllib.request
from datetime import UTC, datetime, timedelta

URL = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:9093").rstrip("/")
WATCHDOG = {"alertname": "Watchdog", "severity": "none"}
OTHER = {"alertname": "PostgresDown", "severity": "critical", "namespace": "tributary"}
WEBHOOK_FAILING = {"alertname": "AlertmanagerFailedToSendAlerts", "integration": "webhook",
                   "severity": "warning", "namespace": "monitoring"}
DISCORD_FAILING = [
    {"alertname": "AlertmanagerFailedToSendAlerts", "integration": "discord",
     "severity": "warning", "namespace": "monitoring"},
    {"alertname": "AlertmanagerClusterFailedToSendAlerts", "integration": "discord",
     "severity": "critical", "namespace": "monitoring"},
]


def post(labels: dict, resolved: bool = False) -> None:
    now = datetime.now(UTC)
    alert = {"labels": labels, "startsAt": (now - timedelta(minutes=1)).isoformat()}
    if resolved:
        alert["endsAt"] = (now - timedelta(seconds=1)).isoformat()
    request = urllib.request.Request(URL + "/api/v2/alerts", data=json.dumps([alert]).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
    urllib.request.urlopen(request, timeout=5).close()


def find(labels: dict) -> dict | None:
    with urllib.request.urlopen(URL + "/api/v2/alerts", timeout=5) as response:
        return next((a for a in json.load(response) if a["labels"] == labels), None)


def state(labels: dict) -> tuple[str, list[str]] | None:
    alert = find(labels)
    return (alert["status"]["state"], alert["status"]["inhibitedBy"]) if alert else None


def ready() -> bool:
    try:
        with urllib.request.urlopen(URL + "/-/ready", timeout=2) as response:
            return response.status == 200
    except OSError:
        return False


def wait(what: str, check, timeout: float = 15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if result := check():
            return result
        time.sleep(0.2)
    sys.exit(f"FAIL: {what} within {timeout:.0f} s (Watchdog: {state(WATCHDOG)})")


def holds_back_watchdog(source: dict) -> None:
    name = source["alertname"]
    post(source)
    fingerprint = wait(f"{name} listed", lambda: (find(source) or {}).get("fingerprint"))
    wait(f"Watchdog held back by {name}",
         lambda: state(WATCHDOG) == ("suppressed", [fingerprint]))
    if state(OTHER) != ("active", []):
        sys.exit(f"FAIL: {name} holds back {OTHER['alertname']}: {state(OTHER)}")
    post(source, resolved=True)
    wait(f"Watchdog active again once {name} resolved, the heartbeat's own failure firing",
         lambda: state(WATCHDOG) == ("active", []))
    print(f"ok: {name}{{integration=\"discord\"}} holds back Watchdog, nothing else")


def main() -> None:
    wait("Alertmanager ready", ready, timeout=60)
    post(WATCHDOG)
    post(OTHER)
    wait("Watchdog active", lambda: state(WATCHDOG) == ("active", []))
    post(WEBHOOK_FAILING)
    for source in DISCORD_FAILING:
        holds_back_watchdog(source)
    print("ok: AlertmanagerFailedToSendAlerts{integration=\"webhook\"} holds back nothing")


if __name__ == "__main__":
    main()
