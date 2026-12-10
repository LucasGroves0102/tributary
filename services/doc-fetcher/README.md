# doc-fetcher

FR2b, week 1. Consumes `filings.raw`; for 10-K, 10-Q and 8-K filings, and foreign filers' 20-F,
40-F and results-release 6-Ks (migration 095, [below](#foreign-filers)), 8-K/As and 6-K/As by
their originals' rules (migration 258, [below](#which-filings)), fetches the filing index
page (where EDGAR's lists no documents, its `-index-headers.html`, which does: Walmart's Q3 FY2027
earnings 8-K, `index.fetch_index`), then the primary document, stores it gzip-compressed in `bronze.filing_documents` and
publishes `documents.fetched` for the [parser](../parser). For 8-Ks (and 8-K/As) it also stores the
EX-99 and EX-99.x exhibits (press releases; Target, Pfizer and Eaton type theirs plain `EX-99`, which
was not stored until 2026-12-03), for 40-Fs the annual information form, MD&A and statements
however numbered (`index.FORTY_F`: every exhibit typed like a section key, EX-1, EX-1.1, EX-13.1 or
EX-99.1, but consents, certifications and clawback policies; until 2026-12-03 only EX-99.x, so 121
stored 40-Fs of 22 filers, Royal Bank of Canada's and TransCanada's among them, held only their
cover: `cover_only`, migration 211; and since the owner's decision 26(c) a type naming the Form
40-F General Instruction it answers, CIBC's EX-99.B3(A) to EX-99.B3(D), Instruction B.(3), but
its certifications, B.(6)(a), and consents, D.(9): `index.INSTRUCTION`, a section key since
migration 261; with a dot after the letter, its 2015-2021 EX-99.B.3(A), since 270), for 6-Ks and
6-K/As the same set (a release typed EX-1 at Elbit Systems, Loma Negra and Deutsche Bank, EX-12.1
at STMicroelectronics; until 2026-12-06 only EX-99.x, so 628
stored results 6-Ks of 113 filers held only their cover, finding 176). An exhibit a 6-K's or
40-F's index types as no section key, or a second one of a type already kept, is logged and counted
(`index.note_left_out`; alert `ExhibitLeftOut` for a 6-K's or 6-K/A's), for 10-Ks the EX-13 (the annual report to shareholders, where IBM, Wells Fargo and
others print their statements, Item 8 only pointing to it; 076), in `bronze.filing_exhibits`
(`index.EXHIBITS`). Each accession is fetched once. Forms 3, 4
and 5 in the same feed are queued and stored as [insider filings](#insider-filings-forms-3-4-5).

A filing is stored whole or not at all (migration 059): the index, the document and every exhibit
are fetched first, then the document, its exhibits and an `ops.document_outbox` row commit in one
transaction. The outbox row is deleted when Kafka confirms `documents.fetched`; an unconfirmed
event (Kafka down, a crash in between) is sent again at start and every minute
(`tributary_documents_republished_total`). The oldest owed rows are taken among those whose
document is still there, and a row whose document was deleted is cleared, so no number of those
can hold the others back. A fetch error stores nothing; the filing is retried (below). (Before, an 8-K whose exhibit
fetch failed was committed without exhibits or an event, and the crawl then counted it as
published: it was never parsed.) A database error about one event's data skips that event
(`SKIPPED{reason="db"}`) instead of crash-looping the consumer; a lost connection still restarts it.

**Failed fetches are retried and recorded** (migration 187, `retry.py`). A filing in scope whose
fetch fails (an SEC error, a page it can't read, a database error on its data) is retried by the
consumer itself after 2 minutes, 10, 30 and 60 (between messages, through the same path and the
`live` class), and every failed attempt is a row in `ops.live_fetch_failures` with the error;
`retrying = false` on the last, which the crawl's next plan takes. The queue is in memory: a restart
leaves its filings to the crawl. A 6-K rules A-C reject is never the crawl's (its plan reads rules
A-C only): the nightly covers run reads its cover ([below](#results-6-ks-by-their-covers)).
Before, a failure was a log line and the filing waited for the
crawl's plan, every 6 hours: over the 14 weekdays from 2026-11-10 to 2026-12-01, of 4,359 10-Ks,
10-Qs and material 8-Ks accepted in EDGAR's listing hours, 201 were stored by the crawl instead, a
median 2.6 hours after acceptance, 1-3.4% on a normal day and 81 of 265 on 2026-11-23 (42 of 190
the next day), and no error was kept to say why. Alert `LiveDocumentFetchesFailing`: 10 or more
first attempts failing in an hour and over a quarter of the hour's filings in scope (measured:
never on a normal day, both incident days).

    SELECT attempt, reason, left(error, 80), count(*) FROM ops.live_fetch_failures
    WHERE failed_at > now() - interval '7 days' GROUP BY 1, 2, 3 ORDER BY 4 DESC;

| | |
|---|---|
| Input | `filings.raw` (consumer group `doc-fetcher`); tracked CIKs (`silver.companies.tracked`) and operating CIKs (companies with `gold.quarterly_financials`) via `silver.company_ciks`, re-read every 5 minutes |
| Output | `bronze.filing_documents`, `bronze.filing_exhibits`, `documents.fetched`; insider filings: `bronze.ownership_documents` → `silver.insider_filings`, `silver.insider_transactions` (below) |
| Metrics | `tributary_documents_fetched_total{form}`, `tributary_documents_passed_total{form}` (8-Ks of operating companies with none of `FETCH_8K_ITEMS`, 6-Ks that aren't results releases; their amendments under `8-K/A` and `6-K/A`, 258), `tributary_documents_republished_total` (owed events sent again), `tributary_documents_live_failed_total{form,reason}` (first attempts that failed), `tributary_documents_live_retried_total{outcome}` (done, failed, gave_up), `tributary_documents_live_retry_queued`, `tributary_insider_filings_fetched_total{form}`, `tributary_documents_exhibits_left_out_total{form,reason}` (a 6-K's, 6-K/A's or 40-F's exhibit not stored: `type`, no section key; `same_type`, a second of one type; the crawl counts too), shared Kafka counters from [libs/telemetry](../../libs/telemetry) |
| Ops tables | `ops.document_outbox` (events owed), `ops.live_fetch_failures` (every failed live attempt and its error, 187), `ops.cover_checks` (rule D's answer on each 6-K cover it read, 235), `ops.insider_queue` (Forms 3/4/5 waiting, or `failed` with the error), `ops.insider_findings` (what parsing one noticed) |

Documents are referenced, not embedded, in `documents.fetched`: a 10-K is ~2 MB of HTML,
over Kafka's default 1 MB message limit. Event shapes are in
[streaming/topics.md](../../streaming/topics.md).

## Which filings

`main.py` `Coverage` decides, for each filing in the feed:

- **tracked companies**: every 10-K, 10-Q and 8-K event (and 20-F, 40-F, results 6-K, and since
  204 the 10-KT and 10-QT transition reports a fiscal-year change brings), from any source (feed,
  daily index, seed);
- **every other operating company** (gold financials, the document crawl's ~6,000): new filings
  from the live feed (`source: feed`, or `recheck`: one the poller missed, found by the hourly
  recheck within the hour), so their documents and sections arrive within minutes. 8-Ks
  only when one of their items, read from the filing index (the first request anyway), is in
  `FETCH_8K_ITEMS` (default the material items: 1.01-1.03, 1.05, 2.01-2.06, 3.01-3.03, 4.01, 4.02,
  5.01-5.03, 7.01, 8.01; kept in step with the crawl's `CRAWL_8K_ITEMS`); an index that lists no
  items is fetched. `FETCH_OPERATING=false` goes back to tracked companies only.
- **8-K/As and 6-K/As** (migration 258, finding 199): as their originals, from the same sources and
  by the same filters (an 8-K/A by `FETCH_8K_ITEMS`, the items its index lists, which are the ones
  it amends; a 6-K/A by rules A-C, then rule D on its cover), with their originals' exhibits. Until
  258 neither path stored one: a results release re-filed as an amendment (IAMGOLD's Q2 2024
  release is its 6-K/A) was never read. Live, 167 8-K/As and 43 6-K/As came through the feed in
  the 90 days to 2026-12-06 at operating companies: an index request each.

The [document crawl](#document-crawl) still takes everything else (the 10-K, 10-Q, 20-F and 40-F
amendments, daily-index filings, the 8-Ks left out here, a filing whose retries all failed) at its
next plan, and skips what this stored first; since 258 its plan takes 8-K/As and 6-K/As by the
same rules (`ops.doc_crawl_plan`). But a 6-K (or 6-K/A) that only
its cover shows to be results (rule D) is the nightly covers run's
([below](#results-6-ks-by-their-covers)), whichever way it came. Before 2026-11-09
untracked companies waited for that plan: over the week to
2026-11-09 (feed 10-K/10-Q/8-K of operating companies), the median document arrived 138 minutes after
acceptance for 10-Qs (90th percentile 323) and 140 for 8-Ks (322), against 1-2 minutes for tracked
companies; sections followed within a minute either way. After the change went live (2026-11-09,
from 3 pm ET to the day's last filing at 5:19 pm), 413 of the feed's 428 10-K/10-Q/8-Ks were
stored and parsed, the median 53 s after acceptance and the 95th percentile 77 s (at most 139 s),
including the 4 pm hour's 363 filings; the other 15 were 8-Ks with none of the items or filings of
companies without financials. Over the 14 days to 2026-12-03, of the 1,446 10-Ks, 10-Qs and
material 8-Ks accepted weekdays 6 am-5:30 pm ET, sections followed a median 58 s after acceptance,
1,194 within 2 minutes, and the 95th percentile was 2.1 hours: the failed fetches above, 146 over an
hour (127 on 2026-11-23 and -24); without those two days, 991 filings, 56 s and 15.6 minutes. This costs 2-3 SEC requests per filing
(index, document, exhibits) at the `live` class of the shared limit: ~3,800 filings a week. The
busiest 10 minutes of that fortnight (2026-11-05, 16:00 ET) brought 244 filings, ~1.2 requests/s;
one consumer takes 1-2 s a filing, so the end of such a burst waits 5-15 minutes, a quiet hour's
filing a minute or two.

## Jobs

| Command | Make target | Does |
|---|---|---|
| `doc-fetcher` | `make up-all` | the consumer above |
| `doc-fetcher-seed` | `make seed-documents` | publishes each tracked company's last 2 10-Ks and last 4 10-Qs (within 2 years) and last 180 days of 8-Ks to `filings.raw` with `source: seed` and the SEC's acceptance time (UTC, `tributary_sec.acceptance_time`), so history flows through the same path as live filings without counting as live in the freshness views |
| `doc-fetcher-exhibits` | `make exhibits` | the [exhibits back-fill](#exhibits-back-fill): a stored filing's exhibits where it has none, then queues it for re-parsing |
| `doc-fetcher-covers` | `make covers` (Helm `covers-recent` nightly, `covers-backfill`) | [results 6-Ks by their covers](#results-6-ks-by-their-covers): 6-Ks the results rule missed, stored when the cover names results, queued for parsing |
| `doc-crawler` | `make crawl` | the document crawl below: every operating company's filings, not just tracked ones |
| `doc-fetcher-insiders` | (Helm `insiders-backfill`, `insiders-catchup`) | the bounded insider backfill below, and its daily 90-day catch-up |

### Exhibits back-fill

`doc-fetcher-exhibits` (`exhibits.py`) reads the index of each stored filing of a form (`--form`:
8-K by default, 10-K, 6-K, 40-F) with no exhibit stored, oldest first, optionally only 8-Ks the
submissions data lists with one of `--items` (`2.02`), filed `--since` a day, or 10-Ks an
`ops.coverage` `statements_exhibit` gap names (`--coverage`), or (`--cover-only`) the 40-Fs an
`ops.section_findings` `cover_only` finding names, exhibit or not, or (`--linked`) those whose
stored primary document links another HTML file of the filing (`index.linked_files`: a 6-K's
cover links its exhibits by name), and stores the exhibits the form keeps
(`index.EXHIBITS`) with a parse request in one transaction: a done crawl target with no
`published_at` (`db.queue_parse`), so the crawl sends `documents.backfill` and parser-backfill
re-parses it with its exhibits, behind no live filing. One index request a filing plus one per
exhibit, through the shared SEC limit.

On 2026-12-03, 8,590 stored earnings 8-Ks (item 2.02) had no exhibit, about 700 a year since 2016:
all six indexes read (Target, Pfizer, Eaton, Best Buy, Synaptics, Hawaiian Electric) type the release
plain `EX-99`, which `index.EXHIBIT` took only as EX-99.N until then. Back-filling them is about
17,000-20,000 SEC requests and, at 14.5 KB a release stored and 10.7 KB a parsed section, about
0.2 GB; 14 10-Ks whose Item 8 points to an EX-13 (IBM, Wells Fargo) are 14 index requests more:

    doc-fetcher-exhibits --items 2.02 --since 2016-01-01
    doc-fetcher-exhibits --form 10-K --coverage
    doc-fetcher-exhibits --form 40-F --cover-only   # 211: 121 40-Fs, about 700 requests, 0.2 GB
                                                    # 261: the 14 left (CIBC's 12), about 72 requests
                                                    # 270: the 9 left (CIBC's 7), 47 requests
    doc-fetcher-exhibits --form 6-K --linked        # 176: 628 6-Ks, about 2,000 requests, 0.3 GB

On 2026-12-06, 628 of the 7,318 stored 6-Ks with no exhibit linked 1,485 HTML files of their own
filing (113 filers, 93 filed in 2026): typed EX-1 or EX-2 (Elbit, Loma Negra, Pampa, Deutsche
Bank), EX-12.1 and EX-13.1 (STMicroelectronics), with a word after the type ("EX-99.1 CHARTER":
Infosys, Magic, Formula) or plain EX-99 (Novartis, Credit Suisse, Lloyds), stored before
doc-fetcher kept them; some link only certifications (Fresenius), which stay out. A stored 6-K
exhibit is 36 KB compressed and 60 KB of parsed text with about 20 KB of tables: about 0.3 GB with
search passages. The release reader reads them as the parser re-parses them; gold reads the new
release figures at the company's next rebuild.

`--linked` is the one selection that reads stored documents, so its memory is capped rather than
counted: at most 8 MiB of gzip a query (`db.size_batches`; a larger document alone), as binary
results (text would be hex, twice the size), each document inflated into one buffer of its stored
size (`db.gunzip`; `gzip.decompress` held 2.2-3.4 times the document) and released before the
next. On 2026-12-07 the 6,715 stored 6-Ks with no exhibit were 600 MB of gzip, a median of 42 KB;
the largest is a 34.9 MB PDF that doesn't compress, the largest inflated 38.5 MB from 1.05 MB.
The selection's own peak is about 105 MB, three copies of that PDF: libpq's input buffer (which
keeps its largest size while the connection is open), the query's result and Python's bytes, then
the buffer, the bytes and the inflated document (`tests/test_linked_memory.py`'s fake measures the
Python side), beside the 48 MB the process starts with: about 155 MB, under the Helm default
256 Mi limit. `--form 10-K --linked` costs about as much (42,397 10-Ks with no exhibit, one
inflating to 71.1 MB beside a full query). The list of (accession, size) pairs grows with the
selection (about 25-30 MB for `--form 8-K --linked`'s 168,935), as the list of ids did before. Until then a query read 500
documents (up to 90.5 MB of gzip, as hex), and the Job was OOM-killed three times that day. The
back-fill then holds one filing's exhibits at a time (the largest stored set, a 6-K's, is 60 MB).

On 2026-12-07, after the 40-F back-fill (358 exhibits of 107 40-Fs), 14 stored 40-Fs still had a
`cover_only` finding: CIBC's 12 (2015-2026), whose annual report is typed by General Instruction
(EX-99.B3(A) to (D) in its 2026 index; every year's cover lists B.3(a) to (d)), and Orion
Digital's and BriaCell's 2021 40-Fs (certifications and consents only). Once migration 261 is
applied, the same `--cover-only` run reads those 14 indexes and stores about 4 exhibits each of
CIBC's (about 48 exhibit requests). It also fetches Orion Digital's and BriaCell's 10 stored
exhibits again (`--cover-only` takes every filing the finding names, exhibits or not) and queues
both for re-parsing: about 72 requests in all. Done when the 40-F check (write-up item 26 (a))
names only those two: `SELECT f.accession_no FROM ops.section_findings f JOIN
bronze.filing_documents d USING (accession_no) WHERE d.form LIKE '40-F%' AND f.check_name =
'cover_only'`. Only CIBC's 2026 index is evidence of its exhibit types: an older year typed
another way stays a finding and its exhibits are logged "not stored: type". Estimated by Royal Bank of Canada's 2026 annual information
form and financial review (0.8 MB stored, 1.06 million characters parsed): about 10 MB stored and
13 million characters for CIBC's 12.

The run stored CIBC's 2022-2026 annual reports (4 exhibits each, EX-99.B3(A) to (D)) and nothing
of its 2015-2021 40-Fs, whose indexes put a dot after the letter (EX-99.B.3(A) to (D),
EX-99.B.6(A)(1), EX-99.D.9). On hermes on 2026-12-08, 9 `cover_only` findings were left: CIBC's 7
and Orion Digital's and BriaCell's. Since migration 270 `index.INSTRUCTION` and
`INSTRUCTION_DROPPED` take either spelling (certifications and consents stay out in both), and the
stored type is the one filed, so CIBC's annual information form is "EX-99.B.3(A)" before 2022 and
"EX-99.B3(A)" since. Once 270 is applied, the same `--cover-only` run reads the 9 indexes, stores
CIBC's 7 x 4 exhibits and fetches Orion Digital's and BriaCell's 10 again: 47 requests. By CIBC's
2022-2026 exhibits (0.71-0.76 MB of gzip, 0.98-1.08 million parsed characters a filing), at most
about 5.3 MB stored and 7.6 million characters. Done when the same query names only Orion
Digital's (0001564590-21-015848) and BriaCell's (0001493152-21-026729) 40-Fs. That run (2026-12-10
UTC) logged one exhibit "not stored: type" on CIBC's 2020 and 2021 40-Fs (0001193125-20-308976,
0001193125-21-346025): a certification numbered with a bare "1", EX-99.B.6(A)1. No section key, so
rightly not stored, but counted as one left out by mistake (reason `type`). `index.DROPPED` now takes
a bare number after a certification's or consent's ")", so `note_left_out` names it no more. What is
stored is unchanged (`index.FORTY_F` and `INSTRUCTION` are as before).

### Results 6-Ks by their covers

`ops.results_release` (rules A-C, 095) reads a 6-K's name, description and period of report. Many
foreign filers name every 6-K alike and date it the filing day (Alibaba's results 6-K is
`tm2630263d1_6k.htm`, "FORM 6-K", its release "EXHIBIT 99.1"): 379 operating foreign filers had
none of their 29,543 6-Ks since 2015-11-17 taken (2026-12-03). Only the cover says what a 6-K
carries, so rule D (migration 183, `ops.results_cover`) reads the cover's list of material
(`index.cover_material`: the lines after "Exhibit index", "Exhibits", "Exhibit No." or "Material
contained in this report", one item a line, from a cover of at most 8,000 characters) and takes a
line with results words and none of its own exclusions (notices of a date or meeting, "to report",
grants, buy-backs, disclosure returns). The live path asks it of every 6-K rules A-C reject (one
more request, the document: about 70 a day); the recorded covers of Alibaba, NetEase, PDD,
Trip.com, Baidu, Toyota and MUFG are its tests.

The live path records its answer in `ops.cover_checks` (a yes with the document, in its
transaction). Nothing else applied rule D until migration 235: the crawl's plan reads rules A-C
only, so a 6-K whose results only its cover names was lost when it came only by the daily index, its
live fetch gave up after the retries, or a restart lost its retry. XP's 3Q26 releases
(`dp256943_6k-er.htm`, "FORM 6-K", dated the filing day, daily index only) and Suncor's 2026 ones
are stored nowhere (2026-12-04).

`doc-fetcher-covers` (`covers.py`) is that fallback and the history: 6-Ks of operating companies
filed `--since` a day or in the last `--days`, not stored, not taken by rules A-C, whose cover
nothing has read (`ops.cover_checks`), newest first (`--silent`: only filers none of whose 6-Ks rules
A-C take; `--silent-before` a day: the same for older 6-Ks, every filer's after; `--limit`). Two
requests a 6-K (index, cover); a results one's exhibits are stored with it in one transaction and
queued for parser-backfill (`db.queue_parse`). Each cover read is recorded in `ops.cover_checks`, so
a run resumes where the last stopped, and each finished run in `ops.cover_runs` (235). A cover
over 8,000 characters is the material itself and reads as no results: PagSeguro's releases are
the 6-K's own document, `MainDocument.htm` dated the filing day (1.78 MB for 3Q25), which no rule
takes. A document over 1 MB has its body's text counted without a tree first (`index._text_past`,
stopping at the limit): a 59 MB Vale 6-K's tree took 196 MB and stopped the history run three
times on 2026-12-09 (the count: 4 MB). The count is never above the tree's, except where libxml2
cut the tree short (nesting past 256 levels, a text node over 10 MB): that text is really over. Since migration 258 a 6-K/A is a candidate as a 6-K is (`db.cover_candidates`), live and
here: in the crawl's window rules A-C reject 2,127 of the operating companies' 2,509 6-K/As
(2026-12-07), so the history run below reads at most about 4,250 more requests' worth (fewer with
`--silent-before`), a night a few more.

- Nightly (Helm `covers-recent`, 07:30 New York, after the submissions load): `--days 7`, every
  filer. Rules A-C reject about 104 6-Ks a filing day on hermes (4,248 of 1,004 filers in the 60 days
  to 2026-12-03, none stored), which the live path decides; a night reads what it didn't, a
  handful (none came only by the daily index from 2026-11-30, when the hourly recheck began). The
  first night reads the week decided before 235: about 600 covers, 1,200 requests.
- History (Helm `covers-backfill`, the owner's): every filer's 6-Ks since 2025 and, before that,
  the 379 filers' none of whose 6-Ks rules A-C take. On 2026-12-04, 66,761 6-Ks (46,658 since 2025,
  9,493 of them the 379's; 20,103 older): ~133,500 requests for indexes and covers plus ~5,000-15,000
  for exhibits (5-15% results, 1.5 exhibits each) at the bulk class, 10-23 hours at 2-4 requests a
  second; 81 KB stored and 128 KB of section text a stored 6-K (2025-2026's): 0.7-2.1 GB, about
  1-3 GB with search passages:

    doc-fetcher-covers --since 2015-11-17 --silent-before 2025-01-01

On k3s, `seed-documents` is a suspended CronJob for filling a new database
(`kubectl -n tributary create job --from=cronjob/seed-documents seed-1`).

Config (env): `SEC_USER_AGENT`, `DATABASE_URL` (both required), `KAFKA_BOOTSTRAP_SERVERS`
(default `localhost:9092`), `FETCH_OPERATING` (default `true`), `FETCH_8K_ITEMS` (default the
material items above; `all` for every 8-K), `FETCH_INSIDERS` (default `true`), `METRICS_PORT`, `LOG_LEVEL`, and the Kafka authentication variables of [libs/kafka](../../libs/kafka) (SASL/SCRAM on k3s).
The insider job reads `INSIDERS_DAYS` and `INSIDERS_LIMIT` ([below](#insider-filings-forms-3-4-5)),
the crawl its `CRAWL_*` settings ([Document crawl](#document-crawl)).
SEC requests share one rate limit with every other service (`libs/sec`): `SEC_CALLER_CLASS`
(`live` for the consumer; `bulk` for the crawl, the seed and the insider jobs in the Helm values;
default `batch`) and `SEC_LIMITER_DATABASE_URL` (default `DATABASE_URL`).

## Insider filings (Forms 3, 4, 5)

A Form 3/4/5 is the SEC's structured ownershipDocument XML, so it's read, not guessed (#117;
`ownership.py`, migration 054). One request per filing: the full submission text
(`<accession>.txt`), whose `<ownershipDocument>` element is stored as filed in
`bronze.ownership_documents` and parsed in the same transaction by
`silver.refresh_insider_filings` into `silver.insider_filings` (owners, roles, period) and
`silver.insider_transactions` (each line: code, shares, price, acquired/disposed, owned after,
direct/indirect). Idempotent on the accession; a paper filing without the XML is logged and
skipped. No new Kafka client or topic: the live doc-fetcher already reads `filings.raw`.

- **Live** (`FETCH_INSIDERS`): every Form 3/4/5 in the feed (`source` feed or recheck) under a
  tracked or operating company's CIK, other than the reporting owner's own line (the feed lists a
  Form 4 once per filer). The
  consumer only queues it (`ops.insider_queue`, migration 059) and fetches the queue, oldest first,
  when Kafka has nothing for it (up to 10 s per idle second), or for 5 s after 5 minutes of
  continuous traffic: 10-Ks, 10-Qs and 8-Ks never wait behind Form 4s (3,268 of them on
  2026-03-03 used to go through the same sequential consumer first).
- **Backfill** (`doc-fetcher-insiders`, Helm `insiders-backfill`, suspended; run once): the
  operating companies' Forms 3/4/5 in `bronze.submission_filings` over the last `INSIDERS_DAYS`
  (90, `HISTORY_DAYS`) days that bronze doesn't have (`ops.insider_missing`, migration 192), newest first, at most `INSIDERS_LIMIT` (60,000), at the
  bulk class. Running it again resumes (it only takes what's missing); a longer window is
  `INSIDERS_DAYS=365`. Deadline 17 h.
- **Daily catch-up** (Helm `insiders-catchup`, 08:45 after the nightly submissions load): the same
  job over the same 90 days, for what the live path missed (an outage, a feed gap) and for the
  history of a company that became operating since (it gained gold financials; up to 33 a day).
  At 7 days, 1,150 filings at 177 companies that became operating after the backfill were never
  stored (2026-12-03). What a run leaves is `ops.insider_gaps` (192): `overdue` (never tried, filed
  and the company operating two days or more), `failed`, `missing`; doc-crawler reports it hourly
  as `tributary_insider_filings_missing{state}` (alert `InsiderFilingsOverdue`, 26 hours).

One filing never stops the others: a date that doesn't exist (`2026-02-30`) is read as NULL, a
repeated element as its first value and a number that isn't one as NULL, each with a row in
`ops.insider_findings` (`bad_date`, `several_values`, `bad_number` (208: a number written `.0959`
or `0.` is read); also `not_well_formed`, and `parse_failed` when Postgres refused the parse: the
filing is then kept in bronze alone).

An outage never loses one. A transient error (no connection, a timeout, a 5xx, a 429 or the SEC's
rate-limit 403) never fails a queued filing: it is retried after 2, 4, 8 ... 128 minutes, then
every 3 hours for as long as the outage lasts (the backfill and the catch-up log it and take it
again next run). A 404 within 24 hours of the feed is EDGAR lagging the feed and is retried the
same way; after that it counts as gone. A filing that can't be stored (gone, no ownershipDocument,
a value Postgres refuses), or that hit any other error 5 times, is kept in `ops.insider_queue` as
`failed` with its error: the live queue leaves it, and the daily catch-up retakes it once a run
while it is inside its 90 days, after the filings it never tried.

Volume and cost, measured 2026-11-09 on hermes' submissions index: operating issuers had 178,877
insider filings in the last 365 days (160,099 Form 4, 14,933 Form 3, 2,438 4/A, 927 Form 5, the
rest amendments) from 4,699 issuers, ~490 a day: one request each, a fraction of the live class.
NVIDIA had 84. The five fixtures' XML averages 8.6 KB, 1.7 KB as Postgres stores it (TOAST), with
about five lines of ~130 bytes each. So a year is ~300 MB of bronze and ~110 MB of silver before
indexes; the 90-day backfill ~44,000 requests (about 2 h at the full 7/s when the bulk class is
idle, longer while the document crawl runs), ~75 MB and ~30 MB.

## Foreign filers

Migration 095 (roadmap f). For every operating company (gold financials) the live path and the
crawl store the 20-F and 40-F (the crawl also 20-F/A and 40-F/A) since the crawl's window (2016 on
hermes), and only the 6-Ks (and since 258 the 6-K/As, 382 of the window's 2,509) that are results
releases, by one SQL rule,
`ops.results_release(period, filed, fiscal year end, document, description)`: the crawl plan reads
it from `bronze.submission_filings`, the live path (`db.results_release`) from the filing's index
page. A 6-K has no items and most are described just "6-K" or "Form 6-K", so the rule takes one
whose period of report is a fiscal quarter's end and that was filed 8-120 days after it (a results
release or the interim statements behind it report the quarter; most other 6-Ks give their filing
month or day), or whose document name or description says results (results, earnings, quarter,
Q1-Q4, interim, half-year, financial statements, annual report, trading update) and nothing a
notice says (date, notice, voting, AGM, meeting, dividend, conference call, trial, publication,
20-F), never a Brazilian CVM 358 insider report, a notification or a bought deal. Measured on hermes
(2026-11-17, read-only): of 211,135 6-Ks filed since November 2015 by 1,326 operating companies it
takes 16,712 (about 958 companies). A random 100: 71 results releases, interim reports or
statements by name, description or XBRL, 23 opaque names filed when interim results are, 6 not (4
of them now excluded). A release dated its filing day under a generic name was missed: 379 filers
had none taken (Alibaba 0 of 126 6-Ks since 2025, Toyota 0 of 59; 2026-12-03). Since migration 183
the live path asks rule D of such a 6-K's cover ([below](#results-6-ks-by-their-covers)), and
`doc-fetcher-covers` back-fills them; since 235 it also runs nightly for the week's 6-Ks the live
path didn't decide (the crawl's plan reads rules A-C only). The plan adds 9,568 annual reports
(20-F 7,296 at
1,171 companies, 20-F/A 956, 40-F 1,184 at 187, 40-F/A 132): with the 6-Ks about 64,000 SEC
requests, about 4 GB stored and about 18 GB with sections and search passages (db/DESIGN.md "095").

## Document crawl

`doc-crawler` (`crawl.py`, `crawl_fetch.py`, `crawl_db.py`; migration `020_doc_crawl.sql`, plan
replaced in 095, 204 and 258) fetches the 10-K, 10-K/A, 10-Q, 10-Q/A, 8-K, 8-K/A, 20-F, 20-F/A, 40-F,
40-F/A and results-release 6-K and 6-K/A primary documents (by rules A-C: a 6-K only its cover shows to
be results is the covers run's, [above](#results-6-ks-by-their-covers); and the 10-KT, 10-KT/A, 10-QT and 10-QT/A
transition reports once the owner sets `ops.doc_crawl_control.transition_reports`: 167 on hermes, about 37 MB; until
then none was ever stored), 8-K EX-99.x, 6-K and 40-F `index.FORTY_F` and 10-K EX-13 exhibits (an
amendment's as its original's; a 10-K, 8-K, 6-K or 40-F reads its index first: one more request) of
every company with gold financials (the operating companies, ~6,000) for the last `CRAWL_YEARS`
years (or since `CRAWL_SINCE`, a date, when that is earlier: a backfill's fixed start), into the same
bronze tables, in the same gzip format the live doc-fetcher writes and
both parsers read. 8-Ks (and 8-K/As, 258) only with an item in `CRAWL_8K_ITEMS` (default `2.02,7.01,8.01`:
results, Reg FD and other events, where the press releases are; `all` for every 8-K).
Production also takes the material-event items (1.01-1.03, 1.05, 2.01, 2.03-2.06, 3.01-3.03, 4.01,
4.02, 5.01-5.03: deals, debt, leadership, impairments, auditor changes, non-reliance), set in the
Helm values: about 65,000 more 8-Ks over the 5 years, about 1.2 GB.
Production's window is 11 years since 2026-11-09 (`CRAWL_YEARS`), reaching back to late 2015 for the
documents of 2016 onward: about 288,000 more filings, roughly +53 GB in the database and 29 hours of fetching at
the crawl's spare rate, then search indexing. Done: the crawl finished in November 2026 (662,303 targets); the
database was 199 GB on 2026-11-24 (97 GB on 2026-11-09), with the foreign filers' documents (migration 095) and
parser v7's tables landing in the same weeks.

| | |
|---|---|
| Input | `ops.doc_crawl_plan` over `silver.filings` (+ 8-K items from `bronze.submission_filings`), `gold.quarterly_financials` |
| Output | `bronze.filing_documents`, `bronze.filing_exhibits`, `documents.backfill` (parsed by `parser-backfill`), `ops.doc_crawl_targets` |
| Ops | `ops.doc_crawl_status` (one row: state, totals, rate, ETA, projected size), `ops.doc_crawl_progress` (per form and year), both readable by `ops_reader` |
| Metrics | `tributary_doc_crawl_filings_total{form,outcome}`, `_files_total`, `_bytes_total{kind=raw\|stored}`, `_events_published_total`, `_remaining_filings`, `_disk_free_bytes`, `_min_free_bytes`, `_state{state}`, `_last_progress_timestamp_seconds`; and for other jobs (CronJobs aren't scraped), read every round, paused or not: `tributary_catchup_*{kind}` from `ops.catchup_status` and `tributary_pipeline_output_age_seconds` / `_stale{output,cronjob}` from `ops.pipeline_outputs` (migration 171), with `tributary_pipeline_outputs_read_timestamp_seconds`; hourly, `tributary_companyfacts_behind_seconds` / `_missing_filings{company_id,company}` from `ops.companyfacts_lag` (188, alert `CompanyFactsBehindEdgar`) and `tributary_insider_filings_missing{state=overdue\|failed\|all}` from `ops.insider_gaps` (192, alert `InsiderFilingsOverdue`) |
| Alerts | `DocCrawlStalled`, `DocCrawlPausedForDisk`, `DiskSpaceUnder100GB`, `DiskSpaceLow`, and for the metrics it reports for other jobs `CatchupStalled`, `PipelineOutputStale`, `PipelineOutputsUnread` (monitoring chart) |

How it runs:

- **A Deployment, not a CronJob** (`services.doc-crawler`, shipped with `replicas: 0`; on hermes it
  and `parser-backfill` run at 1 and stay on after the 5-year crawl): the crawl
  takes days, Kubernetes restarts it after a crash or node reboot, Prometheus scrapes it the whole
  time (CronJobs here aren't scraped), and `Recreate` keeps it to one pod. When the queue is
  empty it idles and re-plans every `CRAWL_PLAN_HOURS` (6), so it keeps catching what the live
  doc-fetcher leaves (periodic reports' amendments, daily-index filings, other 8-Ks, fetches whose retries
  failed) after the nightly
  `submissions` load. Since 2026-11-09 the live doc-fetcher stores every operating company's new
  10-K, 10-Q and material 8-K from the feed; scaling the crawler to 0 would stop the rest.
- **Queue and checkpoint** in `ops.doc_crawl_targets`, one row per filing. A round claims
  `CRAWL_BATCH` targets (tracked companies first, then most recent first) with a 30-minute lease,
  fetches them with `CRAWL_WORKERS` threads, and stores each filing's documents together with its
  `done` mark in one transaction. A killed run's claims are taken back when the lease expires;
  on SIGTERM unstarted targets are released at once. Re-planning and re-running never
  duplicate anything (keys: accession number); a filing the live doc-fetcher stored meanwhile is
  marked done and published without a request or an event: the live side's `documents.fetched`
  announces it, sent or still owed in `ops.document_outbox`. A filing both stored in a race (the
  live side owes its event) is skipped the same way when the crawl publishes, so it is parsed
  once.
- **Requests**: 10-K/10-Q fetch the primary document named in the submissions history directly
  (one request); 8-Ks read the filing index for the primary document and exhibits, like
  doc-fetcher (its headers page when the index lists no documents: one more request). All through `sec_client` with `SEC_CALLER_CLASS=bulk`, so the crawl only gets
  tokens the live and batch callers leave and the shared limit keeps the host under the SEC's
  10 req/s. Bodies are gzipped and hashed while they stream; files over
  `CRAWL_MAX_DOCUMENT_MB` (100) or empty are skipped. 404s fail at once; other errors retry
  with backoff (10 min, doubling) up to `CRAWL_MAX_ATTEMPTS` (4); a batch where everything
  fails backs off 5 minutes (`erroring`). Requeue failures with
  `UPDATE ops.doc_crawl_targets SET status = 'pending', attempts = 0 WHERE status = 'failed'`.
- **Parsing**: events go to `documents.backfill` (outbox: a stored filing without a confirmed
  event is republished next round), consumed by `parser-backfill`, the same image as the live
  parser with `PARSER_TOPIC` / `PARSER_GROUP`. The live parser only reads `documents.fetched`,
  so a backlog of crawled documents never delays a new filing (`streaming/topics.md`). The same
  outbox carries the parser catch-up (migration 071, parser README "Catch-up"): the hourly
  `section-index` sets `published_at` back to NULL on documents an older parser split (adding the
  crawl's 'already stored' row for live-fetched ones the plan never saw), and this publishes them.
  An idle round runs every `CRAWL_IDLE_SECONDS` (900; 300 on hermes since 071), 500 events each.
- **Disk guard**: before each round, free space on `CRAWL_DISK_PATH` (`/tmp`, an emptyDir on the
  node disk, which on hermes is the filesystem holding host Postgres) must be at least
  `CRAWL_MIN_FREE_GB` (50), else the crawler pauses (`disk_low`) and rechecks every 5 minutes.
- **Pause** without a deploy: `UPDATE ops.doc_crawl_control SET paused = true` (and `false`).

Sizes, from samples (gzip -9 as stored, measured on the NVIDIA fixtures): 10-K 1.97 MB →
166 KB (11.9×), 10-Q 1.52 MB → 95 KB (16.0×), 8-K 29 KB → 5.6 KB (5.3×). xz -9 would save
another ~28% on 10-K/10-Q (~5-7 GB in total), not worth a second format in both parsers.
Section text is 9-21% of the HTML. Tracked-company averages in bronze (parser-rs README):
10-K 3.3 MB, 10-Q 2.3 MB, 8-K 44 KB, EX-99 exhibit 310 KB. `ops.doc_crawl_status` reports the
measured compression ratio and the projected final stored size as the crawl goes.

### Documents before 2021

The first 5-year plan stored documents from 2021-10-21; XBRL figures go back to 2009. Since 2026-11-09
production's window is 11 years (`CRAWL_YEARS`), so the crawl fetches the documents of 2016 onward
(the "From 2016" figures below), newest first. Reaching further back is one setting, `CRAWL_SINCE`
(e.g. `2013-01-01`, not set): the plan then reaches back to that date, and the window never shortens.
`CRAWL_YEARS` alone rolls (14 years reaches 2012-11-09 on that day and moves a day each day), so it
can't stage 2016 then 2013. Measured on hermes (2026-11-09, read only, before the change) for
2013-01-01 to 2021-10-20, operating companies, production's 20 8-K items:

| | 10-K | 10-K/A | 10-Q | 10-Q/A | 8-K | Total |
|---|---|---|---|---|---|---|
| Filings | 27,178 | 3,409 | 80,782 | 2,374 | 294,098 | 407,841 |
| SEC requests | 27,178 | 3,409 | 80,782 | 2,374 | ~815,000 | ~928,000 |
| Stored (gzip) | 4.8 GB | 0.3 GB | 8.0 GB | 0.2 GB | 4.4 GB | 17.8 GB |
| Section text (silver) | 4.6 GB | 0.2 GB | 4.9 GB | 0.1 GB | 3.1 GB | 12.9 GB |
| Search passages (gold) | 13.0 GB | 0.6 GB | 14.2 GB | 0.3 GB | 7.5 GB | 35.6 GB |
| What changed (gold) | 1.5 GB | | 5.9 GB | | | 7.5 GB |

About 74 GB more database (97 GB on 2026-11-09), the weekly full backup about 26 GB larger, ~41
hours of fetching at the crawl's 10,000 filings an hour (the 5-year crawl's rate; parsing keeps pace) and ~53
hours of section-index. From 2016 instead: 287,853 filings, ~53 GB and ~19 GB, ~29 and ~37 hours.
Pre-2019 HTML (no inline XBRL) stores at 0.67 (10-K) and 0.72 (10-Q) of today's per-filing size: 24
sampled 2015 documents beside the same companies' 2025 ones. The parser reads them: of the 24, Item 1A
in 11 of 12 10-Ks, Item 7 in 12 (one a cross-reference), MD&A in 11 of 12 10-Qs. Where it cost, while
hermes kept backups (until 2026-11-24): the weekly full dump and the Sunday restore test
(`FREE_SPACE_FACTOR` x the dump) on the same disk ([deploy/host](../../deploy/host/README.md)).

Before changing the window or the items on hermes, check how many filings it adds without writing
anything (here `CRAWL_SINCE=2013-01-01` with production's 20 items; the function returns the count):

```sql
BEGIN;
SELECT ops.doc_crawl_plan('2013-01-01',
  '{1.01,1.02,1.03,1.05,2.01,2.02,2.03,2.04,2.05,2.06,3.01,3.02,3.03,4.01,4.02,5.01,5.02,5.03,7.01,8.01}');
SELECT form, count(*) FROM ops.doc_crawl_targets GROUP BY form;
ROLLBACK;
```

## Tests

`pytest services/doc-fetcher`: filing-index parsing (documents, exhibits, 8-K items) and seed
selection against saved EDGAR pages and submissions in `tests/fixtures/`; the live consumer's
coverage and 8-K item filter (`test_main.py`, fakes for the connection and producer); the crawl (`test_crawl.py`: fetching behind
`httpx.MockTransport`, batching, retries, resume, disk guard and publishing with an in-memory
queue and producer; `test_crawl_db.py`: planning, claim order, leases, storing and the ops views,
with `TEST_DATABASE_URL`); the outbox (`test_main.py`: one transaction per filing, republishing
what Kafka didn't confirm, no second event when the crawl and the live side both store a filing);
insider filings (`test_ownership.py`: the XML read from real NVIDIA submissions in
`tests/fixtures/ownership`, bad dates and repeated elements, a parse failure kept in bronze, the
queue's backoff through a simulated outage, the backfill going on after an error; the database
cases need `TEST_DATABASE_URL`).
