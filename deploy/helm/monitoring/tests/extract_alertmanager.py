"""Print the Alertmanager config the chart renders (its alertmanager-* Secret), for amtool.

    helm template monitoring deploy/helm/monitoring > monitoring.yaml
    helm show values deploy/helm/monitoring/charts/kube-prometheus-stack-*.tgz > kps-values.yaml
    python3 deploy/helm/monitoring/tests/extract_alertmanager.py kps-values.yaml \
        < monitoring.yaml > am.yaml
    amtool check-config am.yaml
    amtool config routes test --config.file=am.yaml --verify.receivers=null alertname=Watchdog

Given kube-prometheus-stack's own values, it also fails when the config drops one of the chart's
inhibit rules: values.yaml's inhibit_rules list replaces the chart's, so it copies them.
"""

import base64
import sys

import yaml


def rendered_config(stream) -> str:
    for doc in yaml.safe_load_all(stream):
        if (doc and doc.get("kind") == "Secret"
                and doc["metadata"]["name"].startswith("alertmanager-")
                and "alertmanager.yaml" in (doc.get("data") or {})):
            return base64.b64decode(doc["data"]["alertmanager.yaml"]).decode()
    sys.exit("no Alertmanager config Secret in the rendered chart")


def main() -> None:
    config = rendered_config(sys.stdin)
    if len(sys.argv) > 1:
        with open(sys.argv[1]) as f:
            chart_rules = yaml.safe_load(f)["alertmanager"]["config"]["inhibit_rules"]
        ours = yaml.safe_load(config).get("inhibit_rules") or []
        missing = [rule for rule in chart_rules if rule not in ours]
        if missing:
            sys.exit("values.yaml drops the chart's inhibit rules (copy them from its values):\n"
                     + yaml.safe_dump(missing))
    sys.stdout.write(config)


if __name__ == "__main__":
    main()
