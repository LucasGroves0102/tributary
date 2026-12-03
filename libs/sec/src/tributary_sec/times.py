"""SEC timestamp quirks."""

from datetime import UTC, datetime


def acceptance_time(s: str | None) -> datetime | None:
    """Submissions' acceptanceDateTime (data.sec.gov API and submissions.zip) as a UTC datetime.

    It is UTC, as labelled: NVIDIA's Form 4 0001696841-26-000016 reads 2026-11-23T21:54:28.000Z,
    and the latest-filings feed has it at 16:54:28 EST, the same instant (recorded 2026-12-02,
    tests/fixtures/nvda-submissions-2026-12-02.json). Until 2026-12-02 this shifted it by the
    US Eastern offset, after saved responses of 2026-10 that read 4-5 hours ahead of UTC; every
    production load (from 2026-10-20) got UTC, so every stored time was 4-5 hours early
    (migration 170 corrects them at read time)."""
    if not s:
        return None
    t = datetime.fromisoformat(s)
    return t.replace(tzinfo=UTC) if t.tzinfo is None else t.astimezone(UTC)
