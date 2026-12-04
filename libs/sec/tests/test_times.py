import json
from datetime import UTC, datetime
from pathlib import Path

from tributary_sec import acceptance_time

# NVIDIA's submissions JSON from data.sec.gov, recorded 2026-12-02 (four filings kept)
RECORDED = json.loads((Path(__file__).parent / "fixtures" / "nvda-submissions-2026-12-02.json")
                      .read_text())["filings"]["recent"]
# the same filings' acceptance times as the live latest-filings feed gave them (bronze.filings on
# hermes, source feed), and as the 10-K's filing index prints it ("Accepted 2026-02-25 16:42:19")
FEED = {
    "0001696841-26-000016": datetime(2026, 11, 23, 21, 54, 28, tzinfo=UTC),
    "0001045810-26-000090": datetime(2026, 11, 23, 13, 57, 54, tzinfo=UTC),
    "0001921094-26-001223": datetime(2026, 11, 19, 21, 45, 59, tzinfo=UTC),
    "0001045810-26-000021": datetime(2026, 2, 25, 21, 42, 19, tzinfo=UTC),  # 16:42:19 EST
}


def test_acceptance_time_is_the_instant_edgar_accepted_the_filing():
    times = dict(zip(RECORDED["accessionNumber"], RECORDED["acceptanceDateTime"], strict=True))
    assert {a: acceptance_time(times[a]) for a in FEED} == FEED


def test_blank_and_naive_values():
    assert acceptance_time("") is None
    assert acceptance_time(None) is None
    assert acceptance_time("2026-11-23T21:54:28") == FEED["0001696841-26-000016"]
