"""doc-fetcher-exhibits --linked (db.filings_linking_exhibits) holds memory bounded by its cap and
the largest document, however many documents it reads, without a database: a fake connection
serves documents shaped like hermes' (2026-12-07: 6,715 stored 6-Ks with no exhibit, 600 MB of
gzip; the largest 34.9 MB of gzip, a PDF that doesn't compress, and 38.5 MB inflated from
1.05 MB). Until then a query read 500 documents (up to 90.5 MB of gzip) and the
exhibits-backfill Job's 256 Mi limit was OOM-killed three times. The SQL itself is
test_exhibits_db's (Postgres, CI)."""

import gzip
import os
import random
import tracemalloc
import zlib
from pathlib import Path

import pytest

from doc_fetcher.db import LINKED_BATCH_BYTES, filings_linking_exhibits, gunzip, size_batches

COVER = (Path(__file__).parent / "fixtures" / "six-k" / "elbit-6-K-cover.htm").read_bytes()
MB = 1 << 20


def check_groups(groups: list[list[str]], sizes: dict[str, int], cap: int) -> None:
    for group in groups:
        assert group, "no empty group"
        assert len(group) == 1 or sum(sizes[k] for k in group) <= cap, group


def test_a_group_never_sums_above_the_cap():
    sizes = {"a": 3, "b": 4, "c": 3, "d": 10, "e": 0, "f": 10}
    groups = list(size_batches(sizes.items(), 10))
    assert groups == [["a", "b", "c"], ["d", "e"], ["f"]]  # exactly the cap fits
    check_groups(groups, sizes, 10)


def test_a_document_above_the_cap_is_a_group_of_its_own():
    sizes = {"small": 1, "pdf": 35, "after": 1}
    assert list(size_batches(sizes.items(), 8)) == [["small"], ["pdf"], ["after"]]
    assert list(size_batches([("first", 9), ("next", 1)], 8)) == [["first"], ["next"]]
    assert list(size_batches([], 8)) == []


def test_hermes_shaped_sizes_keep_order_and_the_bound():
    """6,715 sizes drawn like hermes' (a median of tens of KB, 21 over 1 MB, 2 over 16 MB): every
    group is within LINKED_BATCH_BYTES or one document, and the groups are the documents in order.
    500 at a time had held up to 90.5 MB."""
    rng = random.Random(2026_12_07)
    sizes = {f"d{i:05}": int(rng.lognormvariate(10.6, 1.2)) for i in range(6_715)}
    for i, big in ((100, 34_880_000), (2_000, 18_000_000), (4_000, 9_000_000)):
        sizes[f"d{i:05}"] = big
    groups = list(size_batches(sizes.items(), LINKED_BATCH_BYTES))
    check_groups(groups, sizes, LINKED_BATCH_BYTES)
    assert [k for g in groups for k in g] == list(sizes)
    assert ["d00100"] in groups


def traced_peak(fn):
    """(fn's result, the most memory it held at once beyond what existed before it ran)."""
    tracemalloc.start()
    try:
        result = fn()
        return result, tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def test_gunzip_costs_the_document_once():
    """A document inflates into one buffer of its stored size; gzip.decompress grows blocks it then
    joins, over twice the document at once (2.24x measured on 38 MB of markup)."""
    markup = b'<ix:nonFraction name="us-gaap:Revenues" unitRef="usd">1,234</ix:nonFraction>\n'
    raw = markup * (8 * MB // len(markup))
    stored = gzip.compress(raw)
    content, peak = traced_peak(lambda: gunzip(stored, len(raw)))
    assert content == raw
    assert peak < 1.05 * len(raw)
    _, old = traced_peak(lambda: gzip.decompress(stored))
    assert old > 2 * len(raw)


def test_gunzip_reads_any_gzip_the_old_way_when_the_size_disagrees():
    two_members = gzip.compress(b"<html>first</html>") + gzip.compress(b"<html>second</html>")
    whole = b"<html>first</html><html>second</html>"
    assert gunzip(two_members, len(whole)) == whole
    one = gzip.compress(COVER)
    assert gunzip(one, 1) == COVER  # a stored size too small
    assert gunzip(one, 10 * len(COVER)) == COVER  # or too large
    with pytest.raises(zlib.error):
        gunzip(b"\x00", 1)  # not gzip at all: an error, as before


class Result:
    """A query's result as psycopg holds it: the rows as received (the cursor's PGresult, a copy of
    each document's gzip), and on fetchall a second copy as Python bytes. Both copies live until the
    cursor goes, so a caller that keeps the cursor while inflating holds the group twice."""

    def __init__(self, rows):
        self.received = [tuple(copy(v) for v in row) for row in rows]

    def fetchall(self):
        return [tuple(copy(v) for v in row) for row in self.received]


def copy(value):
    return bytes(memoryview(value)) if isinstance(value, bytes) else value


class FakeConn:
    """bronze.filing_documents as the two queries read it: the selection's sizes, then each
    group's rows."""

    def __init__(self, docs: list[tuple[str, str, bytes, int]]):
        self.docs = {acc: (name, stored, size) for acc, name, stored, size in docs}
        self.order = [d[0] for d in docs]  # filed, accession_no
        self.groups: list[list[str]] = []

    def execute(self, query: str, params: tuple = (), *, binary: bool = False):
        if "octet_length" in query:
            return Result([(acc, len(self.docs[acc][1])) for acc in self.order])
        assert binary, "bytea as bytes, never hex text (twice the size)"
        group = list(params[0])
        self.groups.append(group)
        return Result([(acc, "0001027664", "6-K", self.docs[acc][0], self.docs[acc][1],
                        self.docs[acc][2]) for acc in self.order if acc in group])


def document(acc: str, name: str, raw: bytes) -> tuple[str, str, bytes, int]:
    return acc, name, gzip.compress(raw, compresslevel=1), len(raw)


def stored_6ks(cap: int) -> list[tuple[str, str, bytes, int]]:
    """Covers that link their exhibits (Elbit's, as hermes stores it) among many that link nothing,
    a PDF that doesn't compress and is three times the cap, and 6 MB of markup from 40 KB of gzip,
    which links one exhibit."""
    rng = random.Random(7)
    docs = [document("a-elbit", "coveresltq320266k.htm", COVER)]
    for i in range(30):  # 100 KB each that doesn't compress: groups of about ten
        noise = rng.randbytes(100_000)
        docs.append(document(f"b-{i:02}", "notice.htm", b"<html>" + noise + b"</html>"))
    docs.append(document("c-pdf", "scan.pdf", os.urandom(3 * cap)))
    markup = b"<tr><td>Revenue</td><td>1,234</td></tr>\n"
    docs.append(document("d-markup", "results.htm",
                         markup * (6 * MB // len(markup)) + b'<a href="ex99.htm">Release</a>'))
    docs.append(document("e-elbit", "coveresltq320266k.htm", COVER))
    return docs


def test_the_linked_selection_reads_capped_groups_one_document_at_a_time():
    """The selection reads groups within the cap (the PDF alone) and inflates one
    document at a time, each released before the next: it never holds more than a group's gzip
    twice (result and rows) or once with one inflated document, however many documents it reads
    (here about 12 MB inflated)."""
    cap = 1 * MB
    docs = stored_6ks(cap)
    conn = FakeConn(docs)
    found, peak = traced_peak(lambda: filings_linking_exhibits(conn, "6-K", batch_bytes=cap))
    assert found == [("a-elbit", "0001027664", "6-K"), ("d-markup", "0001027664", "6-K"),
                     ("e-elbit", "0001027664", "6-K")]
    sizes = {acc: len(stored) for acc, _, stored, _ in docs}
    check_groups(conn.groups, sizes, cap)
    assert ["c-pdf"] in conn.groups
    assert [k for g in conn.groups for k in g] == [d[0] for d in docs]
    raw = {acc: size for acc, *_, size in docs}
    bound = max(max(2 * sum(sizes[k] for k in g), sum(sizes[k] for k in g) + max(raw[k] for k in g))
                for g in conn.groups)
    assert peak < bound + MB / 4  # lists and tuples: 85 KB here
    inflated = sorted(raw.values())
    assert peak < inflated[-1] + inflated[-2]  # never two inflated documents at once


def test_the_limit_stops_reading():
    cap = 1 * MB
    conn = FakeConn(stored_6ks(cap))
    assert filings_linking_exhibits(conn, "6-K", limit=1, batch_bytes=cap) == [
        ("a-elbit", "0001027664", "6-K")]
    assert len(conn.groups) == 1
