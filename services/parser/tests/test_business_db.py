"""parser-peers against a real Postgres (migration 047), on real Item 1 openings; skipped unless
TEST_DATABASE_URL is set. Every test runs inside a transaction that is rolled back."""

import json
import os
from datetime import date, timedelta
from pathlib import Path

import pytest

from filing_parser import business as b

psycopg = pytest.importorskip("psycopg")
DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

FIX = Path(__file__).parent / "fixtures" / "business"
INDEX = json.loads((FIX / "index.json").read_text())


@pytest.fixture
def conn(monkeypatch):
    monkeypatch.setattr(b, "MIN_DF", 2)
    monkeypatch.setattr(b, "MAX_DF_SHARE", 0.6)
    monkeypatch.setattr(b, "COMMON_SHARE", 0.9)
    with psycopg.connect(DSN) as c, c.transaction(force_rollback=True):
        c.execute("TRUNCATE silver.filing_sections, bronze.filing_documents, gold.business_peers,"
                  " gold.business_mentions, gold.business_relations, gold.business_profiles,"
                  " gold.quarterly_financials,"
                  " silver.company_aliases, silver.company_ciks, silver.companies CASCADE")
        for key, v in INDEX.items():
            cid = v["company_id"]
            c.execute("INSERT INTO silver.companies (company_id, name, current_cik, sic)"
                      " VALUES (%s, %s, %s, %s)", (cid, v["name"], cid, v["sic"]))
            c.execute("INSERT INTO silver.company_ciks VALUES (%s, %s)", (cid, cid))
            c.execute("INSERT INTO silver.company_aliases (company_id, cik, alias_type, alias,"
                      " source) VALUES (%s, %s, 'name', %s, 'sec_submissions')",
                      (cid, cid, v["name"]))
            c.execute("INSERT INTO gold.quarterly_financials (company_id, metric, period_start,"
                      " period_end, value, unit, value_source, source_tag, accession_no, filed,"
                      " source_accessions, ingested_at) VALUES (%s, 'revenue', '2026-01-01',"
                      " '2026-03-31', 1, 'USD', 'reported', 'x', 'x', '2026-05-01', '{x}', now())",
                      (cid,))
            store(c, key, v)
        yield c


# Filing dates move with the run's date: DOCS_SQL reads only reports filed in the last MAX_AGE_DAYS
# of current_date (fixed dates in 2025-26 would age out from 2028)
FILED = date.today() - timedelta(days=287)
OLDER = FILED - timedelta(days=386)  # still within MAX_AGE_DAYS


def store(c, key, v, form="10-K", filed=None, text=None):
    text = text if text is not None else (FIX / f"{key}.txt").read_text()
    title = "Financial Statements" if key == "mchp" else "Business"
    section = b.SECTIONS[form]
    c.execute("INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name,"
              " url, content_gzip, content_sha256, size_bytes) VALUES (%s, %s, %s, %s, 'd.htm',"
              " 'u', '\\x00', 'x', 1)", (v["accession_no"], v["company_id"], form,
                                          filed or FILED))
    c.execute("INSERT INTO silver.filing_sections (accession_no, section_key, parser,"
              " parser_version, item, title, text, char_start, char_end) VALUES (%s, %s, 'rust',"
              " 'x', %s, %s, %s, 1000, %s)", (v["accession_no"], section, section, title, text,
                                             1000 + len(text)))


def rows(c, sql, *args):
    return c.execute(sql, args).fetchall()


def test_run_writes_profiles_peers_and_mentions(conn):
    counts = b.run(conn)
    # Intel's Item 1 is a cross-reference, Microchip's a mis-parsed balance sheet: no profile
    assert counts["profiles"] == 8
    profiled = {r[0] for r in rows(conn, "SELECT company_id FROM gold.business_profiles")}
    assert not {INDEX["intc"]["company_id"], INDEX["mchp"]["company_id"]} & profiled
    vrt, etn = INDEX["vrt"]["company_id"], INDEX["etn"]["company_id"]
    (acc, terms, algo), = rows(conn, "SELECT accession_no, terms, algorithm FROM"
                                     " gold.business_profiles WHERE company_id = %s", vrt)
    assert acc == INDEX["vrt"]["accession_no"] and terms and algo == b.ALGORITHM
    peers = rows(conn, "SELECT peer_id, similarity, terms FROM gold.business_peers"
                       " WHERE company_id = %s ORDER BY similarity DESC", vrt)
    assert peers and all(0 <= s <= 1 for _, s, _ in peers)
    (named, start, end), = rows(conn, "SELECT named_id, char_start, char_end FROM"
                                      " gold.business_mentions WHERE company_id = %s"
                                      " AND named_id = %s", vrt, etn)
    text = (FIX / "vrt.txt").read_text()
    assert "Eaton" in text[start - 1000:end - 1000]  # document offsets: the section starts at 1000
    # a second run replaces everything (same answer, no duplicates)
    again = b.run(conn)
    assert again == counts
    assert rows(conn, "SELECT count(*) FROM gold.business_peers")[0][0] == counts["peers"]


def test_an_older_usable_10k_stands_in_for_a_stub(conn):
    """Intel's latest Item 1 is a stub; an older 10-K with a real one is used instead."""
    v = {**INDEX["intc"], "accession_no": "0000050863-25-000009"}
    store(conn, "nvt", v, filed=OLDER)
    b.run(conn)
    (acc,), = rows(conn, "SELECT accession_no FROM gold.business_profiles WHERE company_id = %s",
                   v["company_id"])
    assert acc == "0000050863-25-000009"


def test_query_api_reads_them_under_rls(conn):
    """Readable at `filings` only: a peer row needs both companies readable."""
    b.run(conn)
    vrt, etn = INDEX["vrt"]["company_id"], INDEX["etn"]["company_id"]
    conn.execute("INSERT INTO authz.user_access (user_id, company_id, tier) VALUES"
                 " ('u-f', %s, 'filings'), ('u-f', %s, 'filings'), ('u-fin', %s, 'financials')",
                 (vrt, etn, vrt))
    conn.execute("SET LOCAL ROLE query_api")
    conn.execute("SELECT set_config('app.user_id', 'u-f', true)")
    assert {r[0] for r in rows(conn, "SELECT peer_id FROM gold.business_peers")} == {etn, vrt}
    assert {r[0] for r in rows(conn, "SELECT company_id FROM gold.business_profiles")} == {vrt, etn}
    assert rows(conn, "SELECT count(*) FROM gold.business_mentions WHERE company_id = %s",
                vrt)[0][0] >= 1
    conn.execute("SELECT set_config('app.user_id', 'u-fin', true)")
    for table in ("business_peers", "business_profiles", "business_mentions"):
        assert rows(conn, f"SELECT count(*) FROM gold.{table}")[0][0] == 0, table
    conn.execute("SELECT set_config('app.user_id', '', true)")
    assert rows(conn, "SELECT count(*) FROM gold.business_peers")[0][0] == 0


def test_a_20f_filer_is_profiled_from_item_4_and_relations_are_stored(conn):
    """business-2: a 20-F's Item 4 makes a profile (section '4'); a sentence naming another
    company outside competition is a relation (Imperial's owner, the real sentence)."""
    v = {"company_id": "0001046179", "accession_no": "0001046179-26-000001",
         "name": "TAIWAN SEMICONDUCTOR MANUFACTURING CO LTD"}
    conn.execute("INSERT INTO silver.companies (company_id, name, current_cik, sic)"
                 " VALUES (%s, %s, %s, '3674')", (v["company_id"], v["name"], v["company_id"]))
    conn.execute("INSERT INTO silver.company_ciks VALUES (%s, %s)", (v["company_id"],) * 2)
    conn.execute("INSERT INTO gold.quarterly_financials (company_id, metric, period_start,"
                 " period_end, value, unit, value_source, source_tag, accession_no, filed,"
                 " source_accessions, ingested_at) VALUES (%s, 'revenue', '2026-01-01',"
                 " '2026-03-31', 1, 'TWD', 'reported', 'x', 'x', '2026-05-01', '{x}', now())",
                 (v["company_id"],))
    owner = json.loads((FIX / "relations.json").read_text())["imo"]["text"]
    text = (FIX / "nvt.txt").read_text() + "\n" + owner.replace(
        "Exxon Mobil Corporation", "Vertiv Holdings Co")
    store(conn, "nvt", v, form="20-F", text=text)
    counts = b.run(conn)
    assert counts["profiles"] == 9
    (key,), = rows(conn, "SELECT section_key FROM gold.business_profiles WHERE company_id = %s",
                   v["company_id"])
    assert key == "4"
    vrt = INDEX["vrt"]["company_id"]
    (section, owns, start, end), = rows(
        conn, "SELECT section_key, ownership, char_start, char_end FROM gold.business_relations"
              " WHERE company_id = %s AND named_id = %s", v["company_id"], vrt)
    assert section == "4" and owns is True
    assert "owns approximately 69.6 percent" in text[start - 1000:end - 1000]
    assert counts["relations"] == rows(conn, "SELECT count(*) FROM gold.business_relations")[0][0]
    # under RLS like the mentions: the text's company at `filings`
    conn.execute("INSERT INTO authz.user_access (user_id, company_id, tier) VALUES"
                 " ('u-f', %s, 'filings'), ('u-v', %s, 'filings')", (v["company_id"], vrt))
    conn.execute("SET LOCAL ROLE query_api")
    conn.execute("SELECT set_config('app.user_id', 'u-f', true)")
    assert rows(conn, "SELECT count(*) FROM gold.business_relations WHERE named_id = %s",
                vrt)[0][0] >= 1
    conn.execute("SELECT set_config('app.user_id', 'u-v', true)")
    assert rows(conn, "SELECT count(*) FROM gold.business_relations WHERE named_id = %s",
                vrt)[0][0] == 0


def filed(c, key, form, days_ago, n=1):
    """A filing-index row (silver.filings reads bronze.submission_filings), dated from today."""
    cid = INDEX[key]["company_id"]
    c.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date)"
              " VALUES (%s, %s, %s, current_date - %s)",
              (f"{cid}-t-{form}-{days_ago}-{n}", cid, form, days_ago))


def lapsed(c, key, report, *since):
    """The company's last periodic report 500 days ago, then `since`: (form, days ago) pairs."""
    c.execute("DELETE FROM bronze.submission_filings WHERE cik = %s", (INDEX[key]["company_id"],))
    filed(c, key, report, 500)
    for form, days_ago in since:
        filed(c, key, form, days_ago)


def test_a_company_that_stopped_reporting_is_left_out(conn):
    """business-3, migration 260: silver.stopped_reporting is the one test; the job reads it once
    a run. A periodic report but none in 400 days (where nothing filed in them since its latest
    Form 15 says it still reports: a notice of late filing, a 6-K, a registration not withdrawn),
    or no ticker and a Form 15 after the last one (259's: a 15-15D beside S-8 POS is a plan's),
    stopped; a ticker, or no report ever, didn't."""
    for key in INDEX:
        filed(conn, key, "10-Q", 100)
    lapsed(conn, "etn", "10-K")                         # nothing in 400 days
    filed(conn, "nke", "15-12B", 50)                    # no ticker: stopped
    filed(conn, "deck", "15-15D", 50)                   # a plan's: S-8 POS the same day
    filed(conn, "deck", "S-8 POS", 50)
    filed(conn, "crox", "15-12B", 50)                   # a ticker still listed
    for key, ticker in (("crox", "CROX"), ("intc", "INTC")):
        conn.execute("UPDATE silver.companies SET tickers = %s WHERE company_id = %s",
                     ([ticker], INDEX[key]["company_id"]))
    conn.execute("DELETE FROM bronze.submission_filings WHERE cik = %s",
                 (INDEX["jpm"]["company_id"],))         # never reported: a new registrant
    # the 400 days: still reporting by a notice of late filing, a 6-K, a new registration
    lapsed(conn, "bac", "10-K", ("NT 10-K", 100))
    lapsed(conn, "nvt", "20-F", ("6-K", 100))
    lapsed(conn, "vrt", "10-K", ("10-12B", 100))
    # stopped: an employee plan's notice, a registration withdrawn; a 6-K before a Form 15,
    # ticker or not
    lapsed(conn, "mchp", "10-K", ("NT 11-K", 100), ("10-12G", 120), ("RW", 110))
    lapsed(conn, "intc", "20-F", ("6-K", 100), ("15F-12B", 90))
    every = [v["company_id"] for v in INDEX.values()]
    stopped = {r[0] for r in rows(conn, "SELECT company_id FROM silver.stopped_reporting(%s)",
                                  every)}
    assert stopped == {INDEX[k]["company_id"] for k in ("etn", "nke", "mchp", "intc")}
    # as of a day before the Form 15, Nike hadn't stopped
    assert {r[0] for r in rows(conn, "SELECT company_id FROM silver.stopped_reporting(%s,"
                                     " current_date - 60)", every)} == {
        INDEX[k]["company_id"] for k in ("etn", "mchp", "intc")}
    counts = b.run(conn)
    assert counts["profiles"] == 6                      # 8, less Eaton and Nike
    profiled = {r[0] for r in rows(conn, "SELECT company_id FROM gold.business_profiles")}
    assert not stopped & profiled
    for sql in ("SELECT peer_id FROM gold.business_peers", "SELECT company_id FROM"
                " gold.business_peers", "SELECT named_id FROM gold.business_mentions",
                "SELECT named_id FROM gold.business_relations"):
        assert not stopped & {r[0] for r in rows(conn, sql)}, sql
    # gold.peer_candidates (by SIC and size) leaves them out too: Deckers' SIC group holds
    # Crocs and Nike, Pentair's Eaton

    def candidates(key):
        return {r[0] for r in rows(conn, "SELECT company_id FROM gold.peer_candidates(%s)",
                                   INDEX[key]["company_id"])}

    assert candidates("deck") == {INDEX["crox"]["company_id"]}
    assert candidates("nvt") == set()
