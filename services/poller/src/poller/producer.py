"""Publish filings to Kafka."""

import json
import logging

from confluent_kafka import Message, Producer

from poller.edgar import Filing
from tributary_kafka import client_config
from tributary_telemetry import count_delivery, watch_topic

TOPIC = "filings.raw"

log = logging.getLogger(__name__)


class FilingProducer:
    """Publishes filings; flush() says how many since the last flush Kafka did not take."""

    def __init__(self, producer: Producer | None = None) -> None:
        watch_topic(TOPIC)
        self._failed = 0
        self._producer = producer or Producer(
            client_config(
                {
                    "enable.idempotence": True,  # no broker-side duplicates on retry
                    "acks": "all",
                }
            )
        )

    def publish(self, filing: Filing) -> None:
        """Send one filing to TOPIC, keyed by CIK so a company's events stay ordered."""
        self._producer.produce(
            TOPIC,
            key=filing.cik.encode(),
            value=json.dumps(filing.to_dict()).encode(),
            on_delivery=self._delivered,
        )
        self._producer.poll(0)  # serve delivery callbacks

    def _delivered(self, err: object, msg: Message) -> None:
        count_delivery(err, msg)
        if err is not None:
            self._failed += 1

    def flush(self, timeout: float = 10.0) -> int:
        """Wait for delivery; the messages since the last flush that failed or are still
        undelivered (0: Kafka has every one)."""
        remaining = self._producer.flush(timeout)
        if remaining:
            log.warning("%d messages still undelivered after flush", remaining)
        failed, self._failed = self._failed, 0
        return remaining + failed

