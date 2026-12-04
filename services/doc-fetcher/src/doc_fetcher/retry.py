"""Failed live fetches, retried by the live consumer itself.

A filing in scope whose fetch fails (an SEC error, a page it can't read, a database error on its
data) used to be dropped: the crawl's next plan took it, up to CRAWL_PLAN_HOURS later, and nothing
recorded why. On hermes, the 14 weekdays from 2026-11-10 to 2026-12-01: of 4,359 10-Ks, 10-Qs and
material 8-Ks accepted in EDGAR's listing hours, 201 were stored by the crawl, a median 2.6 hours
after acceptance (a few by design: a company with no financials yet); 1-3.4% a normal day, 81 of
265 on 2026-11-23 and 42 of 190 on 2026-11-24. Now each failure is recorded
(ops.live_fetch_failures, migration 187) and retried after DELAYS; after the last, the crawl's
next plan takes it as before, but for a 6-K rules A-C reject (the crawl's plan reads rules A-C
only): the nightly covers run (`covers.py`, migration 235) reads its cover.

The queue is in memory: a restart loses it, and the crawl's plan, or for such a 6-K the nightly
covers run, is the fallback. A retry runs from the consumer's loop between messages, through the
same `handle` and the live SEC class.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

# seconds from a failure to the next attempt: 2 min, 10 min, 30 min, then an hour
DELAYS: tuple[float, ...] = (120.0, 600.0, 1800.0, 3600.0)


@dataclass(frozen=True)
class Failed:
    event: dict
    eight_k_items: frozenset[str] | None   # handle's filter for this filing (None: every 8-K)
    attempts: int                          # failed attempts so far
    due: float                             # clock time of the next attempt


class Retries:
    def __init__(self, clock: Callable[[], float] = time.monotonic,
                 delays: Sequence[float] = DELAYS) -> None:
        self._clock = clock
        self._delays = tuple(delays)
        self._waiting: dict[str, Failed] = {}

    def __len__(self) -> int:
        return len(self._waiting)

    def failed(self, event: dict, eight_k_items: frozenset[str] | None, attempts: int) -> bool:
        """Queue the next attempt after `attempts` failures; False once retries are used up (the
        crawl's next plan takes the filing; a 6-K rules A-C reject, the nightly covers run)."""
        accession = event["accession_no"]
        if attempts > len(self._delays):
            self._waiting.pop(accession, None)
            return False
        self._waiting[accession] = Failed(event, eight_k_items, attempts,
                                          self._clock() + self._delays[attempts - 1])
        return True

    def due(self) -> list[Failed]:
        """The filings whose next attempt is due, oldest first, taken off the queue."""
        now = self._clock()
        ready = sorted((f for f in self._waiting.values() if f.due <= now), key=lambda f: f.due)
        for f in ready:
            del self._waiting[f.event["accession_no"]]
        return ready
