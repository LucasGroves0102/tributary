-- A combined filing that tags the registrant's own statements under its legal-entity member
-- (finding 150, the final re-survey, 2026-12-04; db/DESIGN.md "236").
--
-- Cinemark Holdings files one 10-K/10-Q with its subsidiary Cinemark USA (CIK 0000885975). Since
-- its Q3 2022 10-Q it tags Holdings' own statements with dei:LegalEntityAxis = cnk:CnkMember and
-- Cinemark USA's with cnk:CusaMember; only revenue, net income and EPS stay undimensioned.
-- companyfacts drops dimensioned facts, and facts-fetcher-filings read only undimensioned facts,
-- sums and picks, so gold's balance sheet and cash flows stopped at 2022-09-30 and its operating
-- income at 2022-06-30 while revenue ran on to 2026-09-30; ops.coverage said not_read with no
-- cause (080's and 081's headers parked it: "073's member picks would read them").
--
-- silver.registrant_members names, per company, the one dimension set (an axis and a member) under
-- which its filings state the company itself. facts-fetcher-filings projects a stored document's
-- facts with exactly that dimension set, with the undimensioned facts of the same concepts, and
-- silver.refresh_registrant_facts (below; filings.refresh calls it after refresh_filing_facts) reads
-- each as the company's own fact of a mapped tag, source 'filing_extra', where the filing states no
-- undimensioned fact of the concept for the period (that one is the company's figure, and
-- companyfacts carries it). Picks (073) stay for one concept under a member; this is every concept.
--
-- Measured on hermes 2026-12-04, read-only, from the 30 stored 10-K/10-Q extracts
-- (bronze.filing_xbrl.raw_gzip, 2019-2026):
--   - Cinemark's latest 10-Q (0001193125-26-444406) tags 120 concepts under cnk:CnkMember alone,
--     100 of them never undimensioned: the whole balance sheet and cash flow statement, operating
--     income, tax, capex, buybacks. Holdings' total assets 4,582.7M at 2026-09-30, equity 613.3M,
--     Q3 operating income 206.6M, nine months' operating cash flow 475.8M: what the 10-Q prints.
--   - The member's figures are Holdings' consolidated ones: of 149 member facts for a period
--     companyfacts also has from the undimensioned filings before 2022, 147 equal it to the member
--     fact's rounding ($0.1M); one pretax figure is 51 thousand off (-86.5M against -86,449,000),
--     and one is companyfacts' own slip (long-term debt fair value 1,920 for 1,920M).
--   - 1,041 silver rows from 17 filings, Q3 2022 to Q3 2026.
--   - Scope: among listed companies whose total assets stopped while net income runs on, Cinemark is
--     the only operating company (the rest are commodity and crypto trusts and a land trust).
--
-- How it reaches hermes: the daily filing-facts job's extras pass reads every stored document of a
-- company with a registrant member, and again any projected before the member's added_at (073's
-- rule), then rebuilds the company's gold: Cinemark's 30 documents, no SEC request, one company.
-- Nothing by hand, no rules_version bump (073's precedent: one company's facts change and the job
-- rebuilds its gold).
--
-- Locks on hermes (lock_timeout 3 s): a new table and function. Undo: the facts-fetcher image before
-- 236 (it calls the function), DROP FUNCTION silver.refresh_registrant_facts, DROP TABLE
-- silver.registrant_members; the filing-facts job's --rebuild then drops the rows.

SET LOCAL lock_timeout = '3s';

-- No FK to silver.companies: test fixtures truncate it (047's reason).
CREATE TABLE silver.registrant_members (
    company_id text        NOT NULL,
    axis       text        NOT NULL,  -- dei:LegalEntityAxis
    member     text        NOT NULL,  -- cnk:CnkMember
    added_at   timestamptz NOT NULL DEFAULT now(),  -- the job re-reads documents projected before it
    PRIMARY KEY (company_id, axis, member)
);

INSERT INTO silver.registrant_members (company_id, axis, member) VALUES
    ('0001385280', 'dei:LegalEntityAxis', 'cnk:CnkMember');  -- Cinemark Holdings (header)

CREATE FUNCTION silver.refresh_registrant_facts(p_accessions text[]) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    n integer;
BEGIN
    -- refresh_filing_facts, called first, deleted these filings' filing_extra rows
    INSERT INTO silver.financial_facts
        (cik, metric, tag, unit, period_start, period_end, value, accession_no, form, filed,
         taxonomy, source)
    SELECT b.cik, t.metric, split_part(f->>'c', ':', 2), f->>'u', (f->>'s')::date,
           coalesce(f->>'e', f->>'i')::date, (f->>'v')::numeric, b.accession_no, b.form, b.filed,
           split_part(f->>'c', ':', 1), 'filing_extra'
    FROM bronze.filing_facts b
    JOIN silver.company_ciks k ON k.cik = b.cik
    JOIN silver.registrant_members r ON r.company_id = k.company_id
    CROSS JOIN LATERAL jsonb_array_elements(b.facts) f
    JOIN silver.metric_tags t ON t.taxonomy = split_part(f->>'c', ':', 1)
                             AND t.tag = split_part(f->>'c', ':', 2)
                             AND (t.company_id IS NULL OR t.company_id = k.company_id)
    JOIN silver.metrics m ON m.metric = t.metric AND silver.unit_fits(m.unit, f->>'u')
    WHERE b.accession_no = ANY(p_accessions)
      AND f->'m' = jsonb_build_object(r.axis, r.member)
      -- the filing's undimensioned fact of the concept for the period is the company's figure
      AND NOT EXISTS (
          SELECT 1 FROM jsonb_array_elements(b.facts) g
          WHERE g->>'c' = f->>'c' AND NOT g ? 'm'
            AND coalesce(g->>'e', g->>'i') = coalesce(f->>'e', f->>'i')
            AND (g->>'s') IS NOT DISTINCT FROM (f->>'s'))
    ORDER BY b.accession_no, t.tag, t.priority
    ON CONFLICT DO NOTHING;
    GET DIAGNOSTICS n = ROW_COUNT;
    RETURN n;
END
$$;
