from datetime import datetime, timedelta

import httpx
from prometheus_client import REGISTRY

from poller.edgar import Filing, parse_page
from poller.main import FEED_NEWEST, FeedState, SeenSet, WalkConfig, new_filings, poll_once

T0 = datetime.fromisoformat("2026-10-16T12:00:00-04:00")
TEN = WalkConfig(page_size=10)  # the saved page's 40 entries as four pages


def filing(acc: str, cik: str) -> Filing:
    return Filing(acc, cik, "Co", "Issuer", "8-K", T0, "u")


def entries(feed) -> list[Filing]:
    """The saved page's 40 filings, newest first (index = position in the feed)."""
    return parse_page(feed().page(0, 100)).filings


def test_new_filings_skips_seen():
    seen = SeenSet()
    batch = [filing("a", "1"), filing("a", "2")]
    assert new_filings(batch, seen) == batch
    assert new_filings(batch + [filing("b", "1")], seen) == [filing("b", "1")]


def test_seen_set_is_bounded():
    seen = SeenSet(maxlen=2)
    for k in [("a", "1"), ("b", "1"), ("c", "1")]:
        seen.add_if_new(k)
    assert seen.add_if_new(("a", "1"))  # evicted, so new again
    assert not seen.add_if_new(("c", "1"))
    assert ("c", "1") in seen


class FakeProducer:
    def __init__(self, undelivered=0):
        self.published = []
        self.undelivered = undelivered  # what flush reports Kafka didn't take

    def publish(self, filing):
        self.published.append(filing)

    def flush(self, timeout=10.0):
        return self.undelivered


def polls(result):
    return REGISTRY.get_sample_value("tributary_poller_polls_total", {"result": result}) or 0


def unsettled():
    return REGISTRY.get_sample_value("tributary_poller_unsettled_polls_total") or 0


def seen_state(feed, without=(), newest=None) -> FeedState:
    """As after a poll that saw every saved entry except `without`."""
    state = FeedState()
    for i, f in enumerate(entries(feed)):
        if i not in without:
            state.seen.add_if_new(f.key)
    state.newest = newest or entries(feed)[0].filed_at
    return state


def test_poll_once_publishes_new_filings_and_records_success(feed):
    producer, state, server = FakeProducer(), FeedState(), feed()
    ok = polls("ok")
    poll_once(server.client(), producer, state, clock=lambda: 1_800_000_000.0)
    poll_once(server.client(), producer, state, clock=lambda: 1_800_000_030.0)
    assert len(producer.published) == 40  # the second poll finds nothing new
    assert producer.published == list(reversed(entries(feed)))  # oldest first
    assert polls("ok") == ok + 2
    assert REGISTRY.get_sample_value("tributary_poller_last_success_timestamp_seconds") \
        == 1_800_000_030.0
    # what EDGAR listed newest, for FilingsNotArriving (a holiday's feed lists nothing new)
    assert REGISTRY.get_sample_value("tributary_poller_feed_newest_seconds") \
        == entries(feed)[0].filed_at.timestamp()
    # 40 entries where 100 were asked: the feed's end, so one page each
    assert len(server.requests) == 2 and "start" not in server.requests[0].params


def test_a_poll_kafka_didnt_take_is_no_success_and_the_next_one_publishes_again(feed):
    """Until 2026-12-03 flush's result was ignored: the filings were marked seen and the poll
    counted ok, so with the broker down PollerNotSucceeding stayed quiet and the filings waited
    for the hourly recheck."""
    state, server = FeedState(), feed()
    poll_once(server.client(), FakeProducer(), state, clock=lambda: 1_800_000_000.0)
    late = entries(feed)[:3]  # three new entries come in while Kafka is down
    for f in late:
        state.seen.forget(f.key)
    state.newest = entries(feed)[3].filed_at
    down = FakeProducer(undelivered=3)
    undelivered = polls("undelivered")
    poll_once(server.client(), down, state, clock=lambda: 1_800_000_030.0)
    assert down.published == list(reversed(late))
    assert polls("undelivered") == undelivered + 1
    assert REGISTRY.get_sample_value("tributary_poller_last_success_timestamp_seconds") \
        == 1_800_000_000.0
    up = FakeProducer()
    poll_once(server.client(), up, state, clock=lambda: 1_800_000_060.0)
    assert up.published == list(reversed(late))  # published again, now delivered
    assert REGISTRY.get_sample_value("tributary_poller_last_success_timestamp_seconds") \
        == 1_800_000_060.0


def test_the_producer_reports_what_kafka_did_not_take(feed):
    from poller.producer import FilingProducer

    class Kafka:  # confluent_kafka.Producer: delivery callbacks run in poll() and flush()
        def __init__(self):
            self.callbacks, self.left = [], 0

        def produce(self, topic, key, value, on_delivery):
            self.callbacks.append(on_delivery)

        def poll(self, timeout):
            return 0

        def flush(self, timeout):
            msg = type("Msg", (), {"topic": lambda self: "filings.raw"})()
            for i, cb in enumerate(self.callbacks):
                cb("Local: Message timed out" if i == 0 else None, msg)
            self.callbacks = []
            return self.left

    kafka = Kafka()
    producer = FilingProducer(kafka)
    failed = REGISTRY.get_sample_value("tributary_messages_delivery_failed_total",
                                       {"topic": "filings.raw"}) or 0
    for f in entries(feed)[:2]:
        producer.publish(f)
    kafka.left = 1  # and one more still queued when flush gave up
    assert producer.flush() == 2  # the first timed out
    assert REGISTRY.get_sample_value("tributary_messages_delivery_failed_total",
                                     {"topic": "filings.raw"}) == failed + 1
    producer.publish(entries(feed)[2])
    kafka.left = 0
    assert producer.flush() == 1  # the next flush counts its own: this one failed again


def test_a_feed_with_nothing_new_keeps_the_newest_listing_time(feed):
    """Thanksgiving, 2026-11-26: EDGAR listed nothing all day (no row reached bronze.filings from
    10:00 to 24:00 UTC). The gauge keeps the newest time the feed listed, so FilingsNotArriving,
    which asks for a listing within 90 minutes, stays quiet while every poll succeeds."""
    producer, server = FakeProducer(), feed()
    state = seen_state(feed)
    FEED_NEWEST.set(0)
    assert poll_once(server.client(), producer, state, clock=lambda: 1_800_000_060.0) == []
    assert producer.published == []
    assert REGISTRY.get_sample_value("tributary_poller_feed_newest_seconds") \
        == entries(feed)[0].filed_at.timestamp()
    assert REGISTRY.get_sample_value("tributary_poller_last_success_timestamp_seconds") \
        == 1_800_000_060.0


def test_poll_once_counts_edgar_errors_without_raising(feed):
    producer = FakeProducer()
    http_errors = polls("http_error")
    poll_once(feed(fail={0: 403}).client(), producer, FeedState())
    assert polls("http_error") == http_errors + 1
    assert producer.published == []


def test_a_page_that_is_not_xml_is_a_failed_poll_not_a_crash():
    client = httpx.Client(transport=httpx.MockTransport(
        lambda _req: httpx.Response(200, content=b"<html>Service Unavailable")))
    failed = polls("failed")
    assert poll_once(client, FakeProducer(), FeedState()) == []
    assert polls("failed") == failed + 1


def test_a_burst_deeper_than_a_page_is_walked_back_to_the_last_poll(feed):
    server, state, producer = feed(listed=range(30, 40)), FeedState(), FakeProducer()
    poll_once(server.client(), producer, state, config=TEN)  # the feed as it stood earlier
    assert len(producer.published) == 10
    server.listed = list(range(40))  # 30 new filer rows since: three pages' worth
    new = poll_once(server.client(), producer, state, config=TEN)
    assert new == list(reversed(entries(feed)[:30]))  # oldest first
    # three new pages, then the page the last poll saw
    assert [u.params.get("start") for u in server.requests[1:]] == [None, "10", "20", "30"]
    assert server.requests[-1].params["count"] == "10"
    assert state.newest == entries(feed)[0].filed_at


def test_one_page_misses_a_burst_and_says_so(feed):
    """What the poller did before it paged: the 20 rows below the first page were left to the
    nightly check. A walk cut short is counted."""
    server, state = feed(listed=range(30, 40)), FeedState()
    poll_once(server.client(), FakeProducer(), state, config=TEN)
    server.listed = list(range(40))
    before = unsettled()
    new = poll_once(server.client(), FakeProducer(), state,
                    config=WalkConfig(page_size=10, max_pages=1))
    assert len(new) == 10
    assert unsettled() == before + 1
    assert state.newest == entries(feed)[0].filed_at  # advanced: the next poll doesn't loop


def test_a_quiet_poll_is_one_page(feed):
    server = feed()
    state = seen_state(feed)
    assert poll_once(server.client(), FakeProducer(), state, config=TEN) == []
    assert len(server.requests) == 1


def test_an_entry_listed_late_below_seen_ones_walks_deeper(feed):
    # entries 5 (21:37:37) and 15 (21:20:01) appeared after the entries around them were seen
    server = feed()
    state = seen_state(feed, without={5, 15})
    new = poll_once(server.client(), FakeProducer(), state, config=TEN)
    assert new == [entries(feed)[15], entries(feed)[5]]
    assert len(server.requests) == 3  # page 3 shows nothing new: settled


def test_the_walk_reaches_back_the_lookback_before_the_last_poll(feed):
    # entry 10 (21:21:15) heads page 2, listed after the last poll saw everything else
    state = seen_state(feed, without={10})
    server = feed()
    wide = WalkConfig(page_size=10, lookback=timedelta(minutes=30))
    assert poll_once(server.client(), FakeProducer(), state, config=wide) == [entries(feed)[10]]
    assert len(server.requests) == 2
    # 24 minutes behind the last poll's newest, past the default 2-minute lookback: that one is
    # the hourly recheck's
    state = seen_state(feed, without={10})
    assert poll_once(feed().client(), FakeProducer(), state, config=TEN) == []


def test_the_first_poll_walks_back_the_startup_lookback(feed):
    # nothing seen yet: back to 30 minutes before the feed's own time (21:48:40)
    server = feed()
    config = WalkConfig(page_size=10, startup_lookback=timedelta(minutes=30))
    new = poll_once(server.client(), FakeProducer(), FeedState(), config=config)
    assert len(new) == 20 and len(server.requests) == 2
    server = feed(updated="2026-10-16T21:40:00-04:00")
    new = poll_once(server.client(), FakeProducer(), FeedState(),
                    config=WalkConfig(page_size=10, startup_lookback=timedelta(minutes=1)))
    assert len(new) == 10 and len(server.requests) == 1


def test_a_failed_page_publishes_what_was_found_and_keeps_the_horizon(feed):
    last = entries(feed)[20].filed_at  # the last finished poll's newest: 21:00:18
    state = seen_state(feed, without=set(range(20)), newest=last)
    server, producer = feed(fail={10: 500}), FakeProducer()
    http_errors = polls("http_error")
    assert poll_once(server.client(), producer, state, config=TEN) == \
        list(reversed(entries(feed)[:10]))
    assert polls("http_error") == http_errors + 1
    assert state.newest == last
    server.fail = {}
    # the next poll walks over the gap the failure left (entries 10-19)
    assert poll_once(server.client(), producer, state, config=TEN) == \
        list(reversed(entries(feed)[10:20]))
    assert state.newest == entries(feed)[0].filed_at


def test_a_feed_that_stops_paging_ends_the_walk(feed):
    server = feed(paging=False)
    state = FeedState(newest=entries(feed)[0].filed_at)  # a restart's memory: nothing seen
    before = unsettled()
    new = poll_once(server.client(), FakeProducer(), state, config=TEN)
    assert len(new) == 10 and len(server.requests) == 2
    assert unsettled() == before + 1


def test_max_pages_bounds_the_walk(feed):
    state = FeedState(newest=entries(feed)[39].filed_at - timedelta(hours=1))
    server = feed()
    new = poll_once(server.client(), FakeProducer(), state,
                    config=WalkConfig(page_size=10, max_pages=2))
    assert len(new) == 20 and len(server.requests) == 2
    assert state.newest == entries(feed)[0].filed_at
