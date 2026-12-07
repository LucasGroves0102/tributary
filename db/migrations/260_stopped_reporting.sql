-- 260: a company that stopped reporting is nobody's peer (the owner's decision 45, finding 209, the
-- seventh pass).
--
-- An acquired or deregistered company kept its business profile and its peer rows: Kenvue (10-Q
-- 2026-10-30, Form 15 2026-11-12, no ticker) was Colgate-Palmolive's, Church & Dwight's, Perrigo's
-- and Prestige Consumer Healthcare's #1 peer; Warner Bros. Discovery Sony's, Cumulus Media
-- Townsquare's. On hermes (2026-12-07, read-only) 117 of the 5,940 profiles are such companies, and
-- 218 of the 6,674 companies with financials (168 with no periodic report in 400 days, 65 with no
-- ticker and a Form 15 on or after their last one; 15 are both).
--
-- 1. silver.stopped_reporting(company_ids, as_of): which of the companies stopped reporting by that
--    day. Either
--    - no ticker, and its latest Form 15 (silver.last_form_15, 259, the one Form 15 test: a plan's
--      15-15D beside S-8 POS is not the company) on or after its last periodic report (10-K, 10-Q,
--      10-KT, 10-QT, 20-F, 40-F) in the 400 days, or with none in them; or
--    - a periodic report filed, but none in the 400 days to the day, and nothing else filed in them
--      after its latest Form 15 says it still reports: a notice of late filing (NT 10-K, NT 10-Q,
--      NT 20-F, amendments), a 6-K, or a registration (10-12B, 10-12G, 20FR12B, 20FR12G, 40FR12B,
--      40FR12G, amendments) no RW has withdrawn since.
--    A company that never filed a periodic report (a new registrant: 12 with financials) has
--    stopped only by such a Form 15. With a ticker a Form 15 is not enough (the owner's rule): 169
--    companies with financials have a ticker and a Form 15 on or after their last periodic report.
--    46 of them filed that report in the 400 days (some gone dark while their shares trade over
--    the counter, others with one class deregistered beside others still listed: Brookfield
--    Infrastructure Partners' 15-12G of 2026-12-04, seven tickers): not stopped. The other 123
--    are the 400 days' to judge, and 120 of them stopped.
--    What else counts in the 400 days, measured on the 185 companies with financials that filed a
--    periodic report but none in them: 17 are kept by it (Endava: NT 20-F 2026-11-03, 6-K
--    2026-12-04; First Phosphate: 15F-12G 2025-04-30, then 40FR12B 2026-07-29 and 6-Ks;
--    Qualstar: a 10-12G of 2026-11-04 after its 15-12B of 2020; db/DESIGN.md lists them, and the
--    five that may have stopped all the same: no ticker, or a 25-NSE after what keeps them). Only
--    after the latest Form 15: Telefonica's last 6-K is the day of its 15F-12B (2026-01-20),
--    Magic Software's 17 days before its 15-12G, and six more alike stay stopped. TX Rail's
--    10-12G (2026-05-22) was withdrawn (RW 2026-06-02): stopped. Not counted: an NT 11-K (an
--    employee plan's report, not the company's; none of the 185 filed one) and 8-Ks (9 of the 168
--    filed one: Daxor and Ellington Credit report as funds, N-CEN, N-PORT, N-CSRS, and stay
--    stopped: whether fund reports count, or no ticker outweighs a 6-K, is the owner's call).
--    Read once a run by parser-peers (business.py spec 1, business-3: no profile, no peer row,
--    mention or relation names it) and by the Query API (Store.size_peers,
--    Store.stopped_reporting).
-- 2. gold.peer_candidates (017's body, by SIC and size): leaves out a candidate that stopped
--    reporting. One call for all candidates: the ids reach the filing index through ANY.
-- 3. gold.business_relations.ownership's comment says what business-3 stores: a majority or a stake
--    of 10 to 50 percent (Liberty Live's 30% of Live Nation, finding 117, the owner's decision 33).
--    The rows change at parser-peers' next weekly run, as do the profiles.
--
-- Measured on hermes (2026-12-07, read-only, PG 16; 259's body inline for silver.last_form_15,
-- which isn't there yet; a SQL function's body is planned generic, so force_generic_plan; this
-- body against the first draft's, which had only the 400 days, in interleaved runs):
-- - every company with financials: 0.54-0.67 s, the draft 0.53-0.75 s (hash and merge joins off:
--   1.51-1.72 s, the draft 1.33-1.71 s).
-- - the candidates of gold.peer_candidates for Colgate (2-digit group 28: 942 candidates, 27
--   stopped), JPMorgan (60: 392, 14), Microsoft (73: 838, 28), Prologis (67: 539, 16): 017's body
--   10-26 ms; the stopped test on them 44-98 ms (the draft's 39-112 ms; either join setting).
-- - a SIC's companies (Colgate's 2844: 20, more than the size fallback asks about) 1.3-2.2 ms,
--   one company (Store.stopped_reporting) 0.3-0.5 ms (the draft's 1.4-2.0 and 0.2-0.4 ms).
-- The Form 15 is a probe per company (OFFSET 0), asked only where a branch reads it (no ticker, or
-- no report in the 400 days: 307 of 6,674): as a flattened join it read every company's Form 15s,
-- 165-195 ms for one company, and the planner ran the first EXISTS below for every company with a
-- ticker (0.95-1.1 s for all).
--
-- Read time: nothing stored, no version. Locks on hermes: one CREATE FUNCTION, one CREATE OR
-- REPLACE (catalog only) and a column comment (SHARE UPDATE EXCLUSIVE on gold.business_relations,
-- which the weekly run's delete and copy don't wait on). No backout file touches either function;
-- to undo, 017's body of gold.peer_candidates, then DROP FUNCTION
-- silver.stopped_reporting(text[], date).

SET LOCAL lock_timeout = '3s';

-- silver.stopped_reporting: the one "stopped reporting" test --------------------------------------
CREATE FUNCTION silver.stopped_reporting(p_company_ids text[], p_as_of date DEFAULT current_date)
RETURNS TABLE (company_id text, last_report date, form_15 date)
LANGUAGE sql STABLE AS $$
SELECT c.company_id, r.last_report, f.filing_date AS form_15
FROM silver.companies c
LEFT JOIN (  -- the latest periodic report within 400 days
    SELECT p.company_id, max(p.filing_date) AS last_report
    FROM silver.filings p
    WHERE p.company_id = ANY(p_company_ids)
      AND p.form IN ('10-K', '10-Q', '10-KT', '10-QT', '20-F', '40-F')
      AND p.filing_date > p_as_of - 400 AND p.filing_date <= p_as_of
    GROUP BY p.company_id) r ON r.company_id = c.company_id
LEFT JOIN LATERAL (  -- 259's Form 15 test, asked only where a branch below reads it
    SELECT x.filing_date
    FROM silver.last_form_15(p_as_of) x
    WHERE x.company_id = c.company_id
      AND (coalesce(cardinality(c.tickers), 0) = 0 OR r.last_report IS NULL)
    OFFSET 0) f ON true  -- a probe per company: flattened, it read every company's Form 15s
WHERE c.company_id = ANY(p_company_ids)
  AND (  -- no ticker, and a Form 15 on or after its last periodic report
       coalesce(cardinality(c.tickers), 0) = 0
       AND (f.filing_date >= r.last_report OR r.last_report IS NULL AND f.filing_date IS NOT NULL)
       -- a periodic report, but none in the 400 days, and nothing filed in them since its latest
       -- Form 15 says it still reports
       OR r.last_report IS NULL
          AND EXISTS (SELECT 1 FROM silver.filings e
                      WHERE e.company_id = c.company_id
                        AND e.form IN ('10-K', '10-Q', '10-KT', '10-QT', '20-F', '40-F')
                        AND e.filing_date <= p_as_of)
          AND NOT EXISTS (SELECT 1 FROM silver.filings n
                          WHERE n.company_id = c.company_id
                            AND n.form IN ('NT 10-K', 'NT 10-K/A', 'NT 10-Q', 'NT 10-Q/A',
                                           'NT 20-F', 'NT 20-F/A', '6-K', '6-K/A', '10-12B',
                                           '10-12B/A', '10-12G', '10-12G/A', '20FR12B',
                                           '20FR12B/A', '20FR12G', '20FR12G/A', '40FR12B',
                                           '40FR12B/A', '40FR12G', '40FR12G/A')
                            AND n.filing_date > greatest(p_as_of - 400, f.filing_date)
                            AND n.filing_date <= p_as_of
                            -- a registration counts unless withdrawn since (TX Rail's 10-12G)
                            AND (n.form LIKE 'NT %' OR n.form LIKE '6-K%'
                                 OR NOT EXISTS (SELECT 1 FROM silver.filings w
                                                WHERE w.company_id = c.company_id
                                                  AND w.form = 'RW'
                                                  AND w.filing_date >= n.filing_date
                                                  AND w.filing_date <= p_as_of))))
$$;

COMMENT ON FUNCTION silver.stopped_reporting(text[], date) IS
    'Which of the companies stopped reporting by the day (migration 260): no ticker and a latest '
    'Form 15 (silver.last_form_15) on or after the last periodic report, or a periodic report '
    'filed but none in 400 days and nothing filed in them after the latest Form 15 saying it still '
    'reports (a notice of late filing, a 6-K, a registration not withdrawn). The one test: peers '
    '(parser-peers, gold.peer_candidates, the size fallback) read it, never a form list of their '
    'own.';

-- gold.peer_candidates: 017's body, without companies that stopped reporting ----------------------
CREATE OR REPLACE FUNCTION gold.peer_candidates(p_company_id text)
RETURNS TABLE (company_id text, sic_level int, same_filer_category boolean)
LANGUAGE sql STABLE AS $$
    WITH candidates AS (
        SELECT c.company_id,
               CASE WHEN c.sic = t.sic THEN 4 WHEN left(c.sic, 3) = left(t.sic, 3) THEN 3 ELSE 2 END
                   AS sic_level,
               coalesce(gold.filer_category(c.filer_categories)
                        = gold.filer_category(t.filer_categories), false) AS same_filer_category
        FROM silver.companies t
        JOIN silver.companies c ON left(c.sic, 2) = left(t.sic, 2) AND c.company_id <> t.company_id
        WHERE t.company_id = p_company_id AND t.sic IS NOT NULL
          AND EXISTS (SELECT 1 FROM gold.financials_coverage v WHERE v.company_id = c.company_id)
    )
    SELECT k.company_id, k.sic_level, k.same_filer_category
    FROM candidates k
    WHERE NOT EXISTS (  -- 260: one call for every candidate
        SELECT 1 FROM silver.stopped_reporting(ARRAY(SELECT company_id FROM candidates)) s
        WHERE s.company_id = k.company_id)
$$;

COMMENT ON COLUMN gold.business_relations.ownership IS
    'The sentence says one holds a majority of the other or, since business-3 (migration 260), a '
    'stake of 10 to 50 percent (business.py spec 6). query_api/peers.py never ranks either as a '
    'peer of the other.';
