"""Tracked-company lookups and bronze document writes."""

import gzip
import hashlib
import zlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date

import psycopg

from doc_fetcher.index import Exhibit, FilingIndex, linked_files


def tracked_ciks(conn: psycopg.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT k.cik FROM silver.company_ciks k JOIN silver.companies c USING (company_id)"
        " WHERE c.tracked"
    ).fetchall()
    return {r[0] for r in rows}


def operating_ciks(conn: psycopg.Connection) -> set[str]:
    """CIKs of the operating companies: those with gold financials, the document crawl's set
    (ops.doc_crawl_plan). ~6,000 companies, 60 ms on hermes (one index probe per CIK)."""
    rows = conn.execute(
        "SELECT k.cik FROM silver.company_ciks k WHERE EXISTS"
        " (SELECT 1 FROM gold.quarterly_financials q WHERE q.company_id = k.company_id)"
    ).fetchall()
    return {r[0] for r in rows}


def results_release(conn: psycopg.Connection, cik: str, index: FilingIndex) -> bool:
    """Whether a 6-K is a results release (migration 095's ops.results_release, the crawl plan's
    rule), from its index page: the period of report, the primary document's name and description,
    and the company's fiscal year end."""
    row = conn.execute(
        "SELECT ops.results_release(%s, %s, (SELECT c.fiscal_year_end FROM silver.company_ciks k"
        " JOIN silver.companies c ON c.company_id = k.company_id WHERE k.cik = %s LIMIT 1),"
        " %s, %s)",
        (index.period_of_report, index.filed, cik, index.document_name, index.description),
    ).fetchone()
    return bool(row and row[0])


def results_cover(conn: psycopg.Connection, material: str) -> bool:
    """Whether a 6-K's cover says it carries results (migration 183's ops.results_cover, rule D),
    from what index.cover_material read off it."""
    if not material:
        return False
    row = conn.execute("SELECT ops.results_cover(%s)", (material,)).fetchone()
    return bool(row and row[0])


def already_fetched(conn: psycopg.Connection, accession_no: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM bronze.filing_documents WHERE accession_no = %s", (accession_no,)
    ).fetchone() is not None


@dataclass(frozen=True)
class Blob:
    """A fetched file as stored: gzip bytes, plus SHA-256 and size of the uncompressed bytes."""
    content_gzip: bytes
    sha256: str
    size: int

    @classmethod
    def of(cls, content: bytes) -> "Blob":
        return cls(gzip.compress(content), hashlib.sha256(content).hexdigest(), len(content))


def gunzip(content_gzip: bytes, size: int) -> bytes:
    """A stored file's bytes from its gzip and its stored size (size_bytes), inflated into one
    buffer of that size: the file costs its own size once. gzip.decompress copies its input and
    joins the blocks it grows, 2.2 to 3.4 times the file at once beyond the gzip (measured
    2026-12-07 on 38 MB of markup from 0.13 MB and on 35 MB that doesn't compress). Both writers
    store one gzip member (Blob.of, the crawl's zlib wbits 31); a file that inflates to another
    size (several members, a wrong size) is read again by gzip.decompress."""
    content = zlib.decompress(content_gzip, wbits=31, bufsize=max(size, 1))
    if len(content) == size:
        return content
    del content  # released before the second read, so the bound holds on this path too
    return gzip.decompress(content_gzip)


def size_batches[K](items: Iterable[tuple[K, int]], cap: int) -> Iterator[list[K]]:
    """The items' keys in order, in consecutive groups whose sizes sum to at most `cap`; an item
    larger than `cap` is a group of its own, never with another."""
    group: list[K] = []
    total = 0
    for key, size in items:
        if group and total + size > cap:
            yield group
            group, total = [], 0
        group.append(key)
        total += size
    if group:
        yield group


def insert_document(
    conn: psycopg.Connection, accession_no: str, cik: str, form: str,
    index: FilingIndex, content: bytes | Blob,
) -> str:
    """Store the document; returns its SHA-256. A concurrent duplicate is ignored."""
    blob = content if isinstance(content, Blob) else Blob.of(content)
    conn.execute(
        """
        INSERT INTO bronze.filing_documents
            (accession_no, cik, form, filed, period_of_report, document_name, url,
             content_gzip, content_sha256, size_bytes)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (accession_no) DO NOTHING
        """,
        (accession_no, cik, form, index.filed, index.period_of_report, index.document_name,
         index.url, blob.content_gzip, blob.sha256, blob.size),
    )
    return blob.sha256


def insert_exhibit(conn: psycopg.Connection, accession_no: str, exhibit: Exhibit,
                   content: bytes | Blob) -> None:
    blob = content if isinstance(content, Blob) else Blob.of(content)
    conn.execute(
        """
        INSERT INTO bronze.filing_exhibits
            (accession_no, exhibit_type, description, document_name, url, content_gzip,
             content_sha256, size_bytes)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (accession_no, exhibit_type) DO NOTHING
        """,
        (accession_no, exhibit.exhibit_type, exhibit.description, exhibit.document_name,
         exhibit.url, blob.content_gzip, blob.sha256, blob.size),
    )


def owe_event(conn: psycopg.Connection, accession_no: str) -> None:
    """A documents.fetched event is owed for this stored document (migration 059's outbox):
    written in the document's own transaction, deleted when Kafka confirms the event."""
    conn.execute(
        "INSERT INTO ops.document_outbox (accession_no) VALUES (%s)"
        " ON CONFLICT (accession_no) DO NOTHING", (accession_no,))


def paid_events(conn: psycopg.Connection, accessions: list[str]) -> None:
    conn.execute("DELETE FROM ops.document_outbox WHERE accession_no = ANY(%s)", (accessions,))


def owed_events(conn: psycopg.Connection, limit: int, older_than_seconds: int = 30) -> list[dict]:
    """documents.fetched events still owed, oldest first, as the consumer first sent them
    (rows queued in the last `older_than_seconds` are left to the send in progress). Marks
    each as attempted. An owed row whose document is gone (deleted by hand: the row commits
    with its document) is cleared, never sent; the `limit` oldest are taken among the rows that
    have a document, so no number of such rows can hold the others back (pre-ship review)."""
    conn.execute(
        "DELETE FROM ops.document_outbox o WHERE o.queued_at < now() - make_interval(secs => %s)"
        " AND NOT EXISTS (SELECT 1 FROM bronze.filing_documents d"
        "                 WHERE d.accession_no = o.accession_no)", (older_than_seconds,))
    rows = conn.execute(
        """
        UPDATE ops.document_outbox o SET attempts = attempts + 1, last_attempt = now()
        FROM bronze.filing_documents d
        WHERE d.accession_no = o.accession_no
          AND o.accession_no IN (SELECT x.accession_no FROM ops.document_outbox x
                                 JOIN bronze.filing_documents y USING (accession_no)
                                 WHERE x.queued_at < now() - make_interval(secs => %s)
                                 ORDER BY x.queued_at LIMIT %s)
        RETURNING d.accession_no, d.cik, d.form, d.document_name, d.url, d.content_sha256,
                  d.size_bytes, o.queued_at
        """,
        (older_than_seconds, limit),
    ).fetchall()
    keys = ("accession_no", "cik", "form", "document_name", "url", "content_sha256",
            "size_bytes")
    return [dict(zip(keys, r[:7], strict=True)) for r in sorted(rows, key=lambda r: r[7])]


def filings_without_exhibits(conn: psycopg.Connection, form: str, *,
                             items: list[str] | None = None, since: date | None = None,
                             coverage: bool = False, cover_only: bool = False,
                             limit: int | None = None) -> list[tuple[str, str, str]]:
    """(accession_no, cik, form) of stored filings of the form with no exhibit stored, oldest
    first: those filed since `since`, those the submissions data lists with one of `items` (8-K
    items), those an ops.coverage statements_exhibit gap names (`coverage`: a 10-K whose Item 8
    points to its EX-13); `cover_only`: instead those an ops.section_findings cover_only finding
    names (211: a 40-F stored as its cover, with or without an exhibit such as TransCanada's code
    of ethics)."""
    return conn.execute(
        """
        SELECT d.accession_no, d.cik, d.form FROM bronze.filing_documents d
        WHERE d.form = %(form)s
          AND (%(cover_only)s OR NOT EXISTS (SELECT 1 FROM bronze.filing_exhibits e
                                             WHERE e.accession_no = d.accession_no))
          AND (NOT %(cover_only)s OR d.accession_no IN (
                SELECT f.accession_no FROM ops.section_findings f
                WHERE f.check_name = 'cover_only'))
          AND (%(since)s::date IS NULL OR d.filed >= %(since)s::date)
          AND (%(items)s::text[] IS NULL OR EXISTS (
                SELECT 1 FROM bronze.submission_filings s
                WHERE s.accession_no = d.accession_no AND s.cik = d.cik
                  AND string_to_array(replace(s.items, ' ', ''), ',') && %(items)s::text[]))
          AND (NOT %(coverage)s OR d.accession_no IN (
                SELECT c.detail ->> 'accession_no' FROM ops.coverage c
                WHERE c.kind = 'statements_exhibit'))
        ORDER BY d.filed, d.accession_no
        LIMIT %(limit)s
        """,
        {"form": form, "items": items, "since": since, "coverage": coverage,
         "cover_only": cover_only, "limit": limit},
    ).fetchall()


# --linked reads stored documents at most this much gzip a query, a larger one alone. On
# 2026-12-07, 6,715 stored 6-Ks had no exhibit: 600 MB of gzip, a median of 42 KB, the largest
# 34.9 MB (a PDF stored as the 6-K's document, which doesn't compress); the largest inflated
# 38.5 MB, from 1.05 MB.
LINKED_BATCH_BYTES = 8 << 20


def filings_linking_exhibits(conn: psycopg.Connection, form: str, *, since: date | None = None,
                             limit: int | None = None,
                             batch_bytes: int = LINKED_BATCH_BYTES) -> list[tuple[str, str, str]]:
    """(accession_no, cik, form) of stored filings of the form with no exhibit stored whose stored
    primary document links another HTML file of the filing (index.linked_files), oldest first:
    176's 6-Ks stored as their cover, whose exhibits were typed EX-1, EX-12.1, "EX-99.1 CHARTER"
    or plain EX-99 before doc-fetcher kept them.

    Memory is bounded by `batch_bytes` and the largest document, whatever their sizes: the
    documents come at most `batch_bytes` of gzip a query (size_batches; a larger one alone), as
    bytes (binary results: text is hex, twice the size), and are inflated one at a time (gunzip),
    each released before the next. The peak is a query's gzip three times (libpq's input buffer,
    which keeps its largest size, the result, then the rows), or twice with one inflated document.
    Only the (accession, size) list grows with the number of documents. Until 2026-12-07 a query
    read 500 documents as hex and gzip.decompress inflated them: 500 held up to 90.5 MB of gzip,
    and the exhibits-backfill Job's 256 Mi limit was OOM-killed three times."""
    sizes = conn.execute(
        """
        SELECT d.accession_no, octet_length(d.content_gzip) FROM bronze.filing_documents d
        WHERE d.form = %(form)s
          AND NOT EXISTS (SELECT 1 FROM bronze.filing_exhibits e
                          WHERE e.accession_no = d.accession_no)
          AND (%(since)s::date IS NULL OR d.filed >= %(since)s::date)
        ORDER BY d.filed, d.accession_no
        """, {"form": form, "since": since}).fetchall()
    found: list[tuple[str, str, str]] = []
    for group in size_batches(sizes, batch_bytes):
        # One expression: the cursor and its result (the group's gzip a second time) are freed as
        # soon as the rows are read.
        rows = conn.execute(
            "SELECT accession_no, cik, form, document_name, content_gzip, size_bytes"
            " FROM bronze.filing_documents WHERE accession_no = ANY(%s)"
            " ORDER BY filed, accession_no", (group,), binary=True).fetchall()
        rows.reverse()
        while rows:  # popped, so each document's gzip goes once it is read
            accession, cik, kind, name, content, size = rows.pop()
            document = gunzip(content, size)
            del content
            linked = linked_files(document, name)
            del document  # before the next document is inflated
            if linked:
                found.append((accession, cik, kind))
                if limit is not None and len(found) >= limit:
                    return found
    return found


def cover_candidates(conn: psycopg.Connection, *, since: date, silent: bool = False,
                     silent_before: date | None = None,
                     limit: int | None = None) -> list[tuple[str, str, str]]:
    """(accession_no, cik, form) of 6-Ks and 6-K/As (258) filed on or after `since` by operating
    companies (gold financials, the crawl's set) that ops.results_release doesn't take, that
    aren't stored and whose cover nothing has read (ops.cover_checks: a run, or since 235 the live
    path), newest first; `silent`: only filers none of whose 6-Ks since `since` the rule takes
    (183); `silent_before`: the same for 6-Ks filed before that day, every filer's after (235:
    XP's 3Q26 releases, filed under generic names after its 3Q25 one was taken)."""
    return [(r[0], r[1], r[2]) for r in conn.execute(
        """
        WITH f AS MATERIALIZED (
            SELECT s.accession_no, s.cik, s.form, k.company_id, s.filing_date,
                   coalesce(ops.results_release(s.report_date, s.filing_date, c.fiscal_year_end,
                                                s.primary_document, s.primary_doc_description),
                            false) AS taken
            FROM bronze.submission_filings s
            JOIN silver.company_ciks k ON k.cik = s.cik
            JOIN silver.companies c ON c.company_id = k.company_id
            WHERE s.form IN ('6-K', '6-K/A') AND s.filing_date >= %(since)s  -- 258
              AND EXISTS (SELECT 1 FROM gold.quarterly_financials q
                          WHERE q.company_id = k.company_id)
        )
        SELECT DISTINCT ON (f.filing_date, f.accession_no) f.accession_no, f.cik, f.form
        FROM f
        WHERE NOT f.taken
          AND NOT EXISTS (SELECT 1 FROM bronze.filing_documents d
                          WHERE d.accession_no = f.accession_no)
          AND NOT EXISTS (SELECT 1 FROM ops.cover_checks x WHERE x.accession_no = f.accession_no)
          AND NOT ((%(silent)s OR coalesce(f.filing_date < %(silent_before)s::date, false))
                   AND EXISTS (SELECT 1 FROM f g WHERE g.company_id = f.company_id AND g.taken))
        ORDER BY f.filing_date DESC, f.accession_no
        LIMIT %(limit)s
        """, {"since": since, "silent": silent, "silent_before": silent_before,
              "limit": limit}).fetchall()]


def record_cover(conn: psycopg.Connection, accession_no: str, results: bool) -> None:
    """Rule D's answer on a 6-K's cover (183): written by doc-fetcher-covers and, since 235, by
    the live path, so the covers runs never read a cover the live path decided."""
    conn.execute("INSERT INTO ops.cover_checks (accession_no, results) VALUES (%s, %s)"
                 " ON CONFLICT (accession_no) DO UPDATE SET results = EXCLUDED.results,"
                 " checked_at = now()", (accession_no, results))


def record_cover_run(conn: psycopg.Connection, since: date, candidates: int, read: int,
                     stored: int) -> None:
    """One finished doc-fetcher-covers run (235): the nightly run's evidence in
    ops.pipeline_outputs."""
    conn.execute("INSERT INTO ops.cover_runs (since, candidates, read, stored)"
                 " VALUES (%s, %s, %s, %s)", (since, candidates, read, stored))


def record_live_failure(conn: psycopg.Connection, accession_no: str, attempt: int, cik: str,
                        form: str, reason: str, error: str, retrying: bool) -> None:
    """One failed live fetch (migration 187). A replayed message's first attempt is recorded
    once (keyed by accession and attempt)."""
    conn.execute(
        "INSERT INTO ops.live_fetch_failures (accession_no, attempt, cik, form, reason, error,"
        " retrying) VALUES (%s, %s, %s, %s, %s, left(%s, 500), %s)"
        " ON CONFLICT (accession_no, attempt) DO NOTHING",
        (accession_no, attempt, cik, form, reason, error, retrying))


def queue_parse(conn: psycopg.Connection, accession_no: str) -> None:
    """Ask parser-backfill to parse a stored filing again (its exhibits changed): the crawl sends
    documents.backfill for a done target with no published_at (ops.parser_catchup's way). A target
    the crawl still has pending or claimed is left alone: it is published when done."""
    conn.execute(
        """
        WITH requeued AS (
            UPDATE ops.doc_crawl_targets t SET status = 'done', published_at = NULL
            WHERE t.accession_no = %(a)s AND t.status NOT IN ('pending', 'claimed')
            RETURNING t.accession_no
        )
        INSERT INTO ops.doc_crawl_targets AS t
            (accession_no, cik, company_id, form, filing_date, report_date, primary_document,
             items, priority, status, finished_at, published_at, last_error, files)
        SELECT d.accession_no, d.cik, k.company_id, d.form, d.filed, d.period_of_report,
               d.document_name, h.items, CASE WHEN c.tracked THEN 0 ELSE 1 END, 'done',
               d.fetched_at, NULL, 'already stored', 0
        FROM bronze.filing_documents d
        JOIN silver.company_ciks k ON k.cik = d.cik
        JOIN silver.companies c ON c.company_id = k.company_id
        LEFT JOIN bronze.submission_filings h ON h.accession_no = d.accession_no AND h.cik = d.cik
        WHERE d.accession_no = %(a)s AND NOT EXISTS (SELECT 1 FROM requeued)
        ON CONFLICT (accession_no) DO NOTHING
        """,
        {"a": accession_no},
    )
