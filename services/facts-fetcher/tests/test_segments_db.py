"""Stored documents → bronze.filing_xbrl → silver.segment_facts → gold.segment_financials and the
segment quality check, against a real Postgres with migrations applied. Real documents (NVIDIA,
PepsiCo, Apple, Coca-Cola fixtures), real extracts as stored on hermes (fixtures/segments: Comfort
Systems, Zoetis, Entergy, L3Harris, Tractor Supply, CarMax, Kopin), plus small synthetic iXBRL
documents for renames and TTM.
Skipped unless TEST_DATABASE_URL is set; every test is rolled back."""

import gzip
import hashlib
import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from facts_fetcher import segments
from facts_fetcher.ixbrl import EXTRACTOR_VERSION

psycopg = pytest.importorskip("psycopg")
DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")

HERE = Path(__file__).parent
PARSER = HERE.parents[1] / "parser" / "tests" / "fixtures"
IXBRL = HERE / "fixtures" / "ixbrl"
NVDA, PEP, AAPL, KO = "0001045810", "0000077476", "0000320193", "0000021344"
FIX, ZTS = "0001035983", "0001555280"  # Comfort Systems USA, Zoetis (fixtures/segments)
ETR, EAI = "0000065984", "0000007323"  # Entergy Corp, Entergy Arkansas (fixtures/segments)
LHX, TSCO, KMX = "0000202058", "0000916365", "0001170010"  # L3Harris, Tractor Supply, CarMax
KOPN = "0000771266"  # Kopin
X, Y = "9000000003", "9000000004"  # synthetic companies
COMPANIES = {NVDA: "0126", PEP: "1227", AAPL: "0927", KO: "1231", FIX: "1231", ZTS: "1231",
             ETR: "1231", EAI: "1231", LHX: "1231", TSCO: "1227", KMX: "0228", KOPN: "1231",
             X: "1231", Y: "1231"}
SEGMENTS = HERE / "fixtures" / "segments"
DOCS = [  # accession, cik, form, filed, file
    ("0001045810-26-000021", NVDA, "10-K", date(2026, 2, 25), PARSER / "nvda-10-K.htm.gz"),
    ("0001045810-26-000075", NVDA, "10-Q", date(2026, 8, 26), PARSER / "nvda-10-Q.htm.gz"),
    ("0000077476-25-000053", PEP, "10-Q", date(2025, 10, 9), IXBRL / "pep-10-Q-2025Q3.htm.gz"),
    ("0000077476-26-000007", PEP, "10-K", date(2026, 2, 3), IXBRL / "pep-10-K-2025.htm.gz"),
    ("0000320193-25-000079", AAPL, "10-K", date(2025, 10, 31), IXBRL / "aapl-10-K-2025.htm.gz"),
    ("0001628280-26-010047", KO, "10-K", date(2026, 2, 20), IXBRL / "ko-10-K-2025.htm.gz"),
]
PRODUCT, SEGMENT = "srt:ProductOrServiceAxis", "us-gaap:StatementBusinessSegmentsAxis"


def mini_doc(cik: str, facts: list[tuple[str, str | None, str, str, str]]) -> bytes:
    """A small iXBRL document: (concept, product member or None, start, end, value) facts."""
    contexts, body = [], []
    for i, (concept, member, start, end, value) in enumerate(facts):
        seg = (f'<xbrli:segment><xbrldi:explicitMember dimension="{PRODUCT}">{member}'
               "</xbrldi:explicitMember></xbrli:segment>") if member else ""
        contexts.append(
            f'<xbrli:context id="c{i}"><xbrli:entity><xbrli:identifier'
            f' scheme="http://www.sec.gov/CIK">{cik}</xbrli:identifier>{seg}</xbrli:entity>'
            f"<xbrli:period><xbrli:startDate>{start}</xbrli:startDate><xbrli:endDate>{end}"
            "</xbrli:endDate></xbrli:period></xbrli:context>")
        body.append(f'<p><ix:nonFraction name="{concept}" contextRef="c{i}" unitRef="usd"'
                    f' decimals="0" format="ixt:num-dot-decimal">{value}</ix:nonFraction></p>')
    html = ("<html><body><div style='display:none'><ix:header><ix:resources>"
            + "".join(contexts)
            + '<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>'
            "</ix:resources></ix:header></div>" + "".join(body) + "</body></html>")
    return gzip.compress(html.encode())


def add_document(conn, accession, cik, form, filed, content: bytes) -> None:
    sha = hashlib.sha256(gzip.decompress(content)).hexdigest()
    conn.execute(
        "INSERT INTO bronze.filing_documents (accession_no, cik, form, filed, document_name,"
        " url, content_gzip, content_sha256, size_bytes) VALUES (%s, %s, %s, %s, 'd.htm', 'u',"
        " %s, %s, %s)", (accession, cik, form, filed, content, sha, len(content)))


@pytest.fixture
def conn():
    with psycopg.connect(DSN) as c, c.transaction(force_rollback=True):
        c.execute("TRUNCATE gold.segment_financials, silver.segment_facts, bronze.filing_xbrl,"
                  " gold.quarterly_financials, gold.derived_financials, ops.quality_findings,"
                  " ops.quality_companies, bronze.filing_documents CASCADE")
        for cid, fye in COMPANIES.items():
            c.execute("DELETE FROM silver.company_ciks WHERE cik = %s", (cid,))
            c.execute("INSERT INTO silver.companies (company_id, name, current_cik,"
                      " fiscal_year_end) VALUES (%s, %s, %s, %s) ON CONFLICT (company_id)"
                      " DO UPDATE SET fiscal_year_end = EXCLUDED.fiscal_year_end",
                      (cid, cid, cid, fye))
            c.execute("INSERT INTO silver.company_ciks (cik, company_id) VALUES (%s, %s)",
                      (cid, cid))
        for accession, cik, form, filed, path in DOCS:
            add_document(c, accession, cik, form, filed, path.read_bytes())
        yield c


def gold(conn, company, member, metric="revenue", span="quarter"):
    return conn.execute(
        "SELECT period_start, period_end, value, value_source, source_accessions, member_label,"
        "       fiscal_year, fiscal_quarter, calendar_year, calendar_quarter, member_aliases"
        " FROM gold.segments WHERE company_id = %s AND member = %s AND metric = %s"
        " AND span = %s ORDER BY period_end", (company, member, metric, span)).fetchall()


def test_load_extracts_every_document_and_is_resumable(conn):
    first = segments.run(conn, limit=4, batch_size=3)
    assert (first.documents, first.completed, first.batches) == (4, False, [3, 1])
    second = segments.run(conn, limit=10, batch_size=3)
    assert (second.documents, second.completed) == (2, True)
    assert segments.run(conn).documents == 0  # checkpoint: nothing left
    rows = conn.execute("SELECT status, extractor_version, document_sha256 = d.content_sha256"
                        " FROM bronze.filing_xbrl x JOIN bronze.filing_documents d"
                        " USING (accession_no)").fetchall()
    assert rows == [("ok", EXTRACTOR_VERSION, True)] * len(DOCS)
    status = conn.execute("SELECT sum(documents), sum(pending), sum(ok)"
                          " FROM ops.segment_load_status").fetchone()
    assert status == (len(DOCS), 0, len(DOCS))


def test_changed_document_is_extracted_again(conn):
    segments.run(conn)
    conn.execute("UPDATE bronze.filing_documents SET content_sha256 = 'changed'"
                 " WHERE accession_no = %s", (DOCS[0][0],))
    assert segments.run(conn).documents == 1


def test_silver_classifies_segment_facts(conn):
    segments.run(conn)
    rows = dict(conn.execute(
        "SELECT axis, count(*) FROM silver.segment_facts WHERE cik = %s GROUP BY axis",
        (NVDA,)).fetchall())
    assert set(rows) == {"business_segment", "geography", "product_service", "reconciliation",
                         "total"}
    # segment figures tagged with ConsolidationItemsAxis = OperatingSegmentsMember count once
    gaming = conn.execute(
        "SELECT axis, member_label, value FROM silver.segment_facts WHERE cik = %s"
        " AND member = 'nvda:GraphicsSegmentMember' AND metric = 'operating_income'"
        " AND period_end = '2026-01-25'", (NVDA,)).fetchall()
    assert gaming == [("business_segment", "Graphics", Decimal("9156000000"))]
    assert conn.execute("SELECT count(*) FROM silver.segment_facts"
                        " WHERE member = 'us-gaap:OperatingSegmentsMember'").fetchone()[0] == 0


def test_q4_derived_from_annual_minus_nine_months_with_a_16_week_quarter(conn):
    segments.run(conn)
    rows = {r[1]: r for r in gold(conn, PEP, "pep:PepsiCoBeveragesNorthAmericaMember")}
    assert rows[date(2025, 9, 6)][:4] == (date(2025, 6, 15), date(2025, 9, 6),
                                          Decimal("7327000000"), "reported")
    q4 = rows[date(2025, 12, 27)]
    assert q4[:4] == (date(2025, 9, 7), date(2025, 12, 27),
                      Decimal("28197000000") - Decimal("19999000000"), "derived")
    assert (q4[1] - q4[0]).days + 1 == 112  # 16 weeks
    assert q4[4] == ["0000077476-25-000053", "0000077476-26-000007"]
    assert q4[5] == "PepsiCo Beverages North America"
    assert q4[6:10] == (2025, 4, 2025, 4)  # fiscal and calendar Q4 2025


def test_nvidia_quarter_labels_and_calendar(conn):
    segments.run(conn)
    rows = gold(conn, NVDA, "nvda:DataCenterMember")
    q2 = [r for r in rows if r[1] == date(2026, 7, 26)][0]
    assert (q2[2], q2[3], q2[5]) == (Decimal("89023000000"), "reported", "Data Center")
    assert q2[6:10] == (2027, 2, 2026, 2)  # fiscal Q2 FY2027 = calendar Q2 2026


def test_annual_only_filings_give_no_quarters(conn):
    segments.run(conn)
    assert gold(conn, AAPL, "aapl:IPhoneMember") == []
    labels = conn.execute("SELECT DISTINCT member_label FROM silver.segment_facts"
                          " WHERE cik = %s AND axis = 'product_service'", (AAPL,)).fetchall()
    assert {"iPhone", "iPad", "Mac", "Wearables, Home and Accessories", "Products",
            "Services"} == {r[0] for r in labels}



def test_a_company_whose_facts_make_no_gold_rows_is_built_once(conn):
    """Apple's 10-K gives its segments for years only: no gold segment rows. Each run used to
    rebuild it (76 such companies on hermes every hour); once built since its latest fact, it waits
    for a newer one."""
    segments.run(conn)
    assert conn.execute("SELECT count(*) FROM gold.segment_financials WHERE company_id = %s",
                        (AAPL,)).fetchone() == (0,)
    assert AAPL not in segments.pending_companies(conn)
    conn.execute("UPDATE silver.segment_facts SET ingested_at = clock_timestamp()"
                 " + interval '1 minute' WHERE cik = %s", (AAPL,))
    assert AAPL in segments.pending_companies(conn)

def test_renamed_members_are_merged(conn):
    tag = "us-gaap:Revenues"
    q1_24, q1_25 = ("2024-01-01", "2024-03-31"), ("2025-01-01", "2025-03-31")
    add_document(conn, "9000000003-24-000001", X, "10-Q", date(2024, 5, 1), mini_doc(X, [
        (tag, "x:OldWidgetsMember", *q1_24, "100"),
        (tag, "x:GadgetsSegmentMember", *q1_24, "50"),
        (tag, "x:SpareMember", *q1_24, "5"),
    ]))
    add_document(conn, "9000000003-25-000001", X, "10-Q", date(2025, 5, 1), mini_doc(X, [
        (tag, "x:WidgetsAndGizmosMember", *q1_25, "120"),
        (tag, "x:WidgetsAndGizmosMember", *q1_24, "100"),  # restated comparative
        (tag, "x:GadgetsMember", *q1_25, "60"),
        (tag, "x:OtherNewMember", *q1_25, "7"),
        (tag, "x:OtherNewMember", *q1_24, "6"),
    ]))
    segments.run(conn)
    members = conn.execute(
        "SELECT member, member_label, member_aliases, array_agg(value ORDER BY period_end)"
        " FROM gold.segment_financials WHERE company_id = %s AND span = 'quarter'"
        " GROUP BY 1, 2, 3 ORDER BY 1", (X,)).fetchall()
    assert members == [
        ("x:GadgetsMember", "Gadgets", ["x:GadgetsSegmentMember"],
         [Decimal(50), Decimal(60)]),                          # same label key
        ("x:OtherNewMember", "Other New", [], [Decimal(6), Decimal(7)]),
        ("x:SpareMember", "Spare", [], [Decimal(5)]),          # no equal value: not merged
        ("x:WidgetsAndGizmosMember", "Widgets and Gizmos", ["x:OldWidgetsMember"],
         [Decimal(100), Decimal(120)]),                        # equal restated value
    ]


def test_q4_pairs_a_restated_year_with_nine_months_of_its_own_cycle(conn):
    """053 (Riley #88): JPMorgan recast FY2022 in its FY2024 10-K after merging Commercial Banking
    into CIB; FY2022 Q4 was that recast year less the old nine months ($22.13B beside $12B
    quarters). A restated year now pairs with the nine months of its own reporting cycle. A year
    reported once differently and later as first reported (Vertiv's FY2022 regions) isn't
    restated: the latest value, as before."""
    tag = "us-gaap:Revenues"
    nine, year = ("2022-01-01", "2022-09-30"), ("2022-01-01", "2022-12-31")
    filings = [  # accession, form, filed, CIB nine months / year, Americas nine months / year
        ("9000000003-22-000001", "10-Q", date(2022, 11, 1), ("37500", None), ("1895", None)),
        ("9000000003-23-000001", "10-K", date(2023, 2, 20), (None, "48000"), (None, "2729")),
        ("9000000003-23-000002", "10-Q", date(2023, 11, 1), ("37500", None), ("1895", None)),
        ("9000000003-24-000001", "10-K", date(2024, 2, 20), (None, "48000"), (None, "2773")),
        ("9000000003-25-000001", "10-K", date(2025, 2, 14), (None, "59600"), (None, "2729")),
    ]
    for accession, form, filed, cib, americas in filings:
        facts = []
        for member, (n, y) in (("x:CibMember", cib), ("x:AmericasMember", americas)):
            if n:
                facts.append((tag, member, *nine, n))
            if y:
                facts.append((tag, member, *year, y))
        add_document(conn, accession, X, form, filed, mini_doc(X, facts))
    segments.run(conn)
    q4 = {m: [r for r in gold(conn, X, m) if r[1] == date(2022, 12, 31)][0]
          for m in ("x:CibMember", "x:AmericasMember")}
    assert q4["x:CibMember"][2:5] == (Decimal(48000 - 37500), "derived",
                                      ["9000000003-23-000002", "9000000003-24-000001"])
    assert q4["x:AmericasMember"][2:5] == (Decimal(2729 - 1895), "derived",
                                           ["9000000003-23-000002", "9000000003-25-000001"])


def test_ttm_sums_four_contiguous_quarters(conn):
    tag = "us-gaap:Revenues"
    quarters = [("2025-01-01", "2025-03-31"), ("2025-04-01", "2025-06-30"),
                ("2025-07-01", "2025-09-30"), ("2025-10-01", "2025-12-31")]
    add_document(conn, "9000000004-26-000001", Y, "10-K", date(2026, 2, 1), mini_doc(Y, [
        (tag, "y:AlphaMember", s, e, str(i + 1)) for i, (s, e) in enumerate(quarters)]))
    segments.run(conn)
    ttm = gold(conn, Y, "y:AlphaMember", span="ttm")
    assert [(r[0], r[1], r[2]) for r in ttm] == [(date(2025, 1, 1), date(2025, 12, 31),
                                                 Decimal(10))]


def add_total(conn, company, metric, start, end, value):
    conn.execute(
        "INSERT INTO gold.quarterly_financials (company_id, metric, period_start, period_end,"
        " value, unit, value_source, source_tag, accession_no, filed, source_accessions,"
        " ingested_at) VALUES (%s, %s, %s, %s, %s, 'USD', 'reported', 'us-gaap:Revenues',"
        " 'acc', '2026-01-01', ARRAY['acc'], now())", (company, metric, start, end, value))


def findings(conn, company):
    return conn.execute("SELECT check_name, metric, period_end, detail->>'members'"
                        " FROM ops.quality_findings WHERE company_id = %s ORDER BY 1, 2, 3",
                        (company,)).fetchall()


def test_quality_check_members_against_consolidated_totals(conn):
    add_total(conn, PEP, "revenue", "2025-06-15", "2025-09-06", 23937000000)
    add_total(conn, PEP, "operating_income", "2025-06-15", "2025-09-06", 3569000000)
    add_total(conn, PEP, "revenue", "2025-09-07", "2025-12-27", 1)  # wrong on purpose
    # NVIDIA's Data Center sits next to its parts: one subtotal overlap passes
    add_total(conn, NVDA, "revenue", "2026-04-27", "2026-07-26", 96221000000)
    segments.run(conn)
    # 231: each of the six segments is above three times that quarter's revenue of 1
    over = json.dumps([f"pep:{m}" for m in (
        "AsiaPacificFoodsSegmentMember", "EuropeMiddleEastAfricaSegmentMember",
        "InternationalBeverageFranchiseMember", "LatinAmericaFoodsSegmentMember",
        "PepsiCoBeveragesNorthAmericaMember", "PepsiCoFoodsNorthAmericaMember")])
    assert findings(conn, PEP) == [
        ("segment_over_revenue", "revenue", date(2025, 12, 27), over),
        ("segment_sum_business_segment", "revenue", date(2025, 12, 27), "6")]
    assert findings(conn, NVDA) == []
    # the financials check keeps the segment findings
    conn.execute("SELECT ops.check_financials(%s)", ([PEP],))
    assert len(findings(conn, PEP)) == 2
    summary = dict(conn.execute("SELECT check_name, findings FROM ops.quality_summary"
                                " WHERE check_name LIKE 'segment%'").fetchall())
    assert summary["segment_sum_business_segment"] == 1


def test_rebuild_reprojects_without_documents(conn):
    segments.run(conn)
    before = conn.execute("SELECT count(*) FROM gold.segment_financials").fetchone()[0]
    conn.execute("UPDATE bronze.filing_xbrl SET facts = '[]', labels = '{}'")
    conn.execute("UPDATE bronze.filing_documents SET content_gzip = '\\x00'")  # unreadable
    stats = segments.rebuild(conn)
    assert stats.documents == len(DOCS)
    assert conn.execute("SELECT count(*) FROM gold.segment_financials").fetchone()[0] == before


def test_one_call_for_many_companies_writes_what_one_call_each_writes(conn):
    """062: gold.refresh_segment_financials runs its CTEs one company at a time (they read the whole
    call's rows per join and lookup, so a call grew with the square of its facts: 25 companies 83 s,
    50 over 11 minutes). Renames, a restated year and every real document, refreshed in one call, in
    one call per company and in the other order, give the same rows."""
    tag = "us-gaap:Revenues"
    q1_24, q1_25 = ("2024-01-01", "2024-03-31"), ("2025-01-01", "2025-03-31")
    add_document(conn, "9000000003-24-000001", X, "10-Q", date(2024, 5, 1), mini_doc(X, [
        (tag, "x:OldWidgetsMember", *q1_24, "100"), (tag, "x:GadgetsSegmentMember", *q1_24, "50")]))
    add_document(conn, "9000000003-25-000001", X, "10-Q", date(2025, 5, 1), mini_doc(X, [
        (tag, "x:WidgetsAndGizmosMember", *q1_25, "120"),
        (tag, "x:WidgetsAndGizmosMember", *q1_24, "100"), (tag, "x:GadgetsMember", *q1_25, "60")]))
    nine, year = ("2022-01-01", "2022-09-30"), ("2022-01-01", "2022-12-31")
    for accession, form, filed, facts in (
            ("9000000004-22-000001", "10-Q", date(2022, 11, 1), [(*nine, "37500")]),
            ("9000000004-23-000001", "10-K", date(2023, 2, 20), [(*year, "48000")]),
            ("9000000004-23-000002", "10-Q", date(2023, 11, 1), [(*nine, "37500")]),
            ("9000000004-25-000001", "10-K", date(2025, 2, 14), [(*year, "59600")])):
        add_document(conn, accession, Y, form, filed,
                     mini_doc(Y, [(tag, "y:CibMember", s, e, v) for s, e, v in facts]))
    segments.run(conn)
    companies = sorted(COMPANIES)

    def rows():
        return conn.execute(
            "SELECT company_id, span, axis, member, member_label, member_aliases, metric,"
            " period_start, period_end, value, value_source, source_tag, accession_no, filed,"
            " source_accessions FROM gold.segment_financials ORDER BY 1, 2, 3, 4, 7, 9"
        ).fetchall()

    each = rows()
    assert {r[0] for r in each} >= {X, Y, NVDA, PEP}
    assert any(r[5] for r in each) and any(r[10] == "derived" for r in each)
    conn.execute("SELECT gold.refresh_segment_financials(%s)", (companies,))
    assert rows() == each
    conn.execute("SELECT gold.refresh_segment_financials(%s)", (companies[::-1] + companies,))
    assert rows() == each


def recorded(conn, *accessions: str) -> None:
    """Filings' extracts as stored on hermes (bronze.filing_xbrl, 2026-12-03), trimmed to their
    revenue facts (fixtures/segments), through silver and gold as the segments job writes a batch:
    silver.refresh_segment_facts, then gold.refresh_segments with the segment check."""
    ciks = []
    for accession in accessions:
        r = json.loads(gzip.decompress((SEGMENTS / f"{accession}.json.gz").read_bytes()))
        content = gzip.compress(accession.encode(), mtime=0)  # never read: the extract is stored
        add_document(conn, accession, r["cik"], r["form"], date.fromisoformat(r["filed"]), content)
        conn.execute(
            "INSERT INTO bronze.filing_xbrl (accession_no, cik, entity_cik, document_sha256,"
            " extractor_version, status, facts, labels, fact_count) VALUES (%s, %s, %s, %s, %s,"
            " 'ok', %s::jsonb, %s::jsonb, %s)",
            (accession, r["cik"], r["entity_cik"], hashlib.sha256(accession.encode()).hexdigest(),
             EXTRACTOR_VERSION, json.dumps(r["facts"]), json.dumps(r["labels"]),
             len(r["facts"])))
        ciks += segments.filing_ciks([(r["cik"], r["entity_cik"])])  # 230: the XBRL's company too
    segments.refresh_silver(conn, list(accessions))
    segments.refresh_gold(conn, segments.company_ids(conn, ciks))


def test_a_10q_figure_dated_as_the_year_ranks_after_the_annual_report_s(conn):
    """200: Comfort Systems' Q1 2026 10-Q (0001104659-26-047689) tags Q1 2025's Mechanical and
    Electrical revenue (1,402,215,000 and 429,071,000) with 2025's annual context; its 10-K
    (0001104659-26-017530) gives the year as 6,673,745,000 and 2,427,896,000. Less the nine
    months its Q3 2026 10-Q gives (0001104659-26-118159), Q4 2025 read -3,449,134,000 and
    -1,175,154,000."""
    recorded(conn, "0001104659-26-017530", "0001104659-26-047689", "0001104659-26-118159")
    for member, q4 in (("fix:MechanicalSegmentMember", 1822396000),
                       ("fix:ElectricalSegmentMember", 823671000)):
        row = [r for r in gold(conn, FIX, member) if r[1] == date(2025, 12, 31)][0]
        assert row[2:5] == (Decimal(q4), "derived",
                            ["0001104659-26-118159", "0001104659-26-017530"])
    assert findings(conn, FIX) == []


def test_a_derived_quarter_below_zero_names_the_filings_that_make_it(conn):
    """200: Zoetis' FY2025 10-K (0001555280-26-000011) prints Dogs and Cats at 6,283, 5,993 and
    5,291 ($M) but tags that row with HorsesMember contexts and the Horses row (304, 285, 285) with
    DogsAndCatsMember ones. Less the nine months its Q3 2025 10-Q gives (0001555280-25-000274),
    Dogs and Cats' Q4 2024 and Q4 2025 come out at -4,231M and -4,479M, beside reported quarters of
    1,551M and 1,586M: segment_negative_quarter names the two filings, never a value."""
    recorded(conn, "0001555280-25-000274", "0001555280-26-000011")
    q4 = {r[1]: r[2] for r in gold(conn, ZTS, "zts:DogsAndCatsMember")
          if r[1].month == 12}
    assert q4 == {date(2024, 12, 31): Decimal(-4231000000),
                  date(2025, 12, 31): Decimal(-4479000000)}
    detail = {"axis": "product_service", "members": ["zts:DogsAndCatsMember"],
              "annual_accession": "0001555280-26-000011",
              "quarter_accessions": ["0001555280-25-000274"]}
    assert conn.execute(
        "SELECT period_end, check_name, metric, severity, detail FROM ops.quality_findings"
        " WHERE company_id = %s ORDER BY 1", (ZTS,)).fetchall() == [
        (date(2024, 12, 31), "segment_negative_quarter", "revenue", "warning",
         {**detail, "ratio": -2.67}),
        (date(2025, 12, 31), "segment_negative_quarter", "revenue", "warning",
         {**detail, "ratio": -2.82})]
    assert conn.execute("SELECT findings, tier FROM ops.quality_tiers"
                        " WHERE check_name = 'segment_negative_quarter'").fetchall() == [
        (2, "warning")]


def test_a_filing_s_segments_belong_to_the_company_its_xbrl_names(conn):
    """230 (1): Entergy Corp's Q3 2026 10-Q (0000065984-26-000325) is stored under Entergy
    Arkansas' CIK; its XBRL names Entergy Corp's, one of the filing's filers. Its Utility and
    Corporate and Other segments are Entergy Corp's, as gold financials read its other facts (050):
    the batch's refresh writes them there, none on Entergy Arkansas, and keeps the SEC's filer on
    the row (the EDGAR link)."""
    conn.execute("INSERT INTO bronze.submission_filings (accession_no, cik, form, filing_date)"
                 " VALUES (%s, %s, '10-Q', '2026-11-02') ON CONFLICT DO NOTHING",
                 ("0000065984-26-000325", ETR))
    recorded(conn, "0000065984-26-000325")
    assert gold(conn, EAI, "etr:UtilityMember") == []
    assert [r[1:4] for r in gold(conn, ETR, "etr:UtilityMember")] == [
        (date(2025, 9, 30), Decimal(3797332000), "reported"),
        (date(2026, 9, 30), Decimal(4352903000), "reported")]
    assert [r[1:4] for r in gold(conn, ETR, "us-gaap:CorporateAndOtherMember")] == [
        (date(2025, 9, 30), Decimal(14709000), "reported"),
        (date(2026, 9, 30), Decimal(12265000), "reported")]
    assert conn.execute("SELECT DISTINCT filer_cik FROM gold.segment_financials"
                        " WHERE company_id = %s", (ETR,)).fetchall() == [(EAI,)]


def test_a_filing_s_segments_stay_with_the_filer_its_xbrl_names_without_a_record(conn):
    """230 (1), as gold.filed_by reads it: without a record of Entergy Corp filing it (bronze
    filings or submissions), the 10-Q stays Entergy Arkansas'."""
    recorded(conn, "0000065984-26-000325")
    assert gold(conn, ETR, "etr:UtilityMember") == []
    assert len(gold(conn, EAI, "etr:UtilityMember")) == 2


def test_an_annual_report_s_year_under_q4_dates_is_not_the_quarter(conn):
    """230 (2): L3Harris' FY2025 10-K (0000202058-26-000015) gives Communication Systems' revenue
    5,673,000,000 for the year and for Q4 (2025-10-04 to 2026-01-02), and FY2024's 5,459,000,000
    likewise. Q4 is the year less the nine months its Q3 2025 10-Q gives (0000202058-25-000173):
    1,483M and 1,437M, derived, not the year marked reported."""
    recorded(conn, "0000202058-25-000173", "0000202058-26-000015")
    both = ["0000202058-25-000173", "0000202058-26-000015"]
    q4 = {r[1]: r[2:5] for r in gold(conn, LHX, "hrs:CommunicationSystemsSegmentMember")
          if r[1].month == 1}
    assert q4 == {date(2025, 1, 3): (Decimal(1437000000), "derived", both),
                  date(2026, 1, 2): (Decimal(1483000000), "derived", both)}


def test_a_year_under_q4_dates_alone_is_read_as_the_member_s_year(conn):
    """230 (2): Tractor Supply's FY2025 10-K (0000916365-26-000014) gives its one segment's revenue
    for the year, 15,524,046,000, only under Q4's dates (2025-09-28 to 2025-12-27), the company's
    year being the same figure. Its Q3 2025 quarter (0000916365-26-000079) says that can't be Q4:
    it is read as the member's year, and Q4 is the year less the nine months, 3,898,320,000."""
    recorded(conn, "0000916365-26-000014", "0000916365-26-000079")
    ten_q = ["0000916365-26-000079"]
    assert [r[:5] for r in gold(conn, TSCO, "tsco:ReportableSegmentMember")] == [
        (date(2025, 6, 29), date(2025, 9, 27), Decimal(3719044000), "reported", ten_q),
        (date(2025, 9, 28), date(2025, 12, 27), Decimal(3898320000), "derived",
         ten_q + ["0000916365-26-000014"]),
        (date(2026, 6, 28), date(2026, 9, 26), Decimal(3910455000), "reported", ten_q)]


def test_two_qnames_one_label_far_apart_are_two_members(conn):
    """230 (3): CarMax's Q2 FY2027 10-Q (0001170010-26-000104) tags two lines "Other" (the label
    is the QName's words): kmx:OtherDomain, 5.5M for the quarter, and kmx:OtherMember, 208.4M.
    One member before, with OtherDomain's figures; now two."""
    recorded(conn, "0001170010-26-000104")
    assert [r[2] for r in gold(conn, KMX, "kmx:OtherDomain")] == [
        Decimal(3000000), Decimal(5500000)]
    assert [r[2] for r in gold(conn, KMX, "kmx:OtherMember")] == [
        Decimal(174400000), Decimal(208400000)]


def test_a_member_far_above_revenue_is_named_whatever_the_cover_says(conn):
    """231 (1): Kopin's Q1 2026 10-Q (0001493152-26-022534) gives Q1 2025's Medical revenue as
    358,920,000 (its table prints 358,920 in dollars) against revenue of 10,538,492. "ASC 606
    revenues" alone makes revenue, so the cover rule passes the group; segment_over_revenue names
    the member and the two filings, never a value."""
    add_total(conn, KOPN, "revenue", "2024-12-29", "2025-03-29", 10538492)
    recorded(conn, "0001493152-26-022534")
    assert conn.execute(
        "SELECT period_end, check_name, metric, severity, detail FROM ops.quality_findings"
        " WHERE company_id = %s ORDER BY 1, 2", (KOPN,)).fetchall() == [
        (date(2025, 3, 29), "segment_over_revenue", "revenue", "warning",
         {"axis": "product_service", "members": ["KOPN:MedicalMember"], "ratio": 34.06,
          "accession_no": "0001493152-26-022534", "total_accession": "acc"})]


def test_a_derived_quarter_far_above_the_member_s_reported_ones_names_its_filings(conn):
    """231 (2): Zoetis' FY2025 10-K (0001555280-26-000011) tags its Dogs and Cats row with
    HorsesMember contexts (200's test): Horses' Q4 2024 and Q4 2025, the year less the nine months
    its Q3 2025 10-Q gives (0001555280-25-000274), come out at 5,801M and 6,080M beside quarters of
    58M to 72M its first three 10-Qs of 2025 report. segment_high_quarter names the two filings."""
    recorded(conn, "0001555280-25-000203", "0001555280-25-000261", "0001555280-25-000274",
             "0001555280-26-000011")
    q4 = {r[1]: r[2] for r in gold(conn, ZTS, "zts:HorsesMember") if r[1].month == 12}
    assert q4 == {date(2024, 12, 31): Decimal(5801000000),
                  date(2025, 12, 31): Decimal(6080000000)}
    detail = {"axis": "product_service", "members": ["zts:HorsesMember"],
              "annual_accession": "0001555280-26-000011",
              "quarter_accessions": ["0001555280-25-000274"]}
    assert conn.execute(
        "SELECT period_end, metric, severity, detail FROM ops.quality_findings"
        " WHERE company_id = %s AND check_name = 'segment_high_quarter' ORDER BY 1",
        (ZTS,)).fetchall() == [
        (date(2024, 12, 31), "revenue", "warning", {**detail, "ratio": 80.57}),
        (date(2025, 12, 31), "revenue", "warning", {**detail, "ratio": 84.44})]
    assert conn.execute("SELECT findings, tier FROM ops.quality_tiers"
                        " WHERE check_name = 'segment_high_quarter'").fetchall() == [
        (2, "warning")]
