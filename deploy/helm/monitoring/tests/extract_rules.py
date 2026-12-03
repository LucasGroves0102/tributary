"""Print the tributary PrometheusRule's groups as a Prometheus rule file, for promtool.

    helm template monitoring deploy/helm/monitoring > monitoring.yaml
    python3 deploy/helm/monitoring/tests/extract_rules.py < monitoring.yaml \\
        > deploy/helm/monitoring/tests/rules.rendered.yaml
    promtool test rules deploy/helm/monitoring/tests/rules.test.yaml
"""

import sys

import yaml


def main() -> None:
    for doc in yaml.safe_load_all(sys.stdin):
        if (doc and doc.get("kind") == "PrometheusRule"
                and doc["metadata"]["name"] == "tributary"):
            yaml.safe_dump({"groups": doc["spec"]["groups"]}, sys.stdout, sort_keys=False)
            return
    sys.exit("no PrometheusRule named tributary in the rendered chart")


if __name__ == "__main__":
    main()
