-- A share class written with a dot (BRK.B, BF.B, HEI.A) resolved to nothing (finding 146, the final
-- re-survey, 2026-12-04; db/DESIGN.md "233").
--
-- The SEC's ticker file writes a share class with a dash (BRK-B), and silver.company_aliases keeps
-- its form; users, brokers and most market tools write it with a dot (BRK.B) or a slash (BRK/B).
-- silver.resolve_company matched only the exact form, so =TRIBUTARY("BRK.B","revenue") answered
-- "not permitted to read financials for this company" for Berkshire (sheets.py words a name that
-- matches nothing like one the caller can't read, on purpose), an uploaded dataset's "BF.B" rows
-- were left out, and the formulas, portfolio and sandbox lookups missed them too. Only
-- silver.search_companies (034) and the Fidelity importer read BRK.B as BRK-B.
--
-- resolve_company now also matches a ticker with its dots and slashes read as dashes, ranked after
-- the exact ticker (a retired "SHO.PRI" still resolves as itself first) and before a name. The
-- comparison stays an equality on the alias index (= ANY of the two forms): 0.02 ms on hermes.
--
-- Measured on hermes 2026-12-04, read-only: 27 class tickers at 22 companies with gold financials,
-- none resolvable in the dotted form; five of them have no plain ticker at all (Berkshire,
-- Brown-Forman, Moog, Crawford, Embotelladora Andina). 4 SEC tickers carry a dot (all retired:
-- ALDF.U, NONE., SHO.PRI, ARES.PRB) and no dashed ticker has a dotted twin, so no name resolves to
-- a second company. The new rule, run inline: BRK.B, brk/b, BF.B and HEI.A resolve to Berkshire,
-- Brown-Forman and HEICO; SHO.PRI, AAPL and BRK-B as before.
--
-- Read time only: nothing stored, no version bumped. Locks: the function's catalog row.

SET LOCAL lock_timeout = '3s';

CREATE OR REPLACE FUNCTION silver.resolve_company(q text, as_of date DEFAULT current_date)
RETURNS TABLE (
    company_id    text,
    name          text,
    matched_on    text,
    matched_alias text,
    is_current    boolean,
    tracked       boolean
)
LANGUAGE sql STABLE AS $$
  WITH matches AS (
    SELECT k.company_id, 'cik' AS matched_on, k.cik AS matched_alias, true AS is_current,
           0 AS rank
    FROM silver.company_ciks k
    WHERE btrim(q) ~ '^\d{1,10}$' AND k.cik = lpad(btrim(q), 10, '0')
    UNION ALL
    SELECT a.company_id, a.alias_type, a.alias,
           (a.valid_from IS NULL OR a.valid_from <= as_of)
             AND (a.valid_to IS NULL OR a.valid_to > as_of),
           -- the exact ticker, then the ticker with a share class's dot or slash as the SEC's dash
           CASE WHEN a.alias_type = 'name' THEN 3
                WHEN a.normalized = upper(btrim(q)) THEN 1
                ELSE 2 END
    FROM silver.company_aliases a
    WHERE (a.alias_type = 'ticker'
           AND a.normalized = ANY (ARRAY[upper(btrim(q)), translate(upper(btrim(q)), './', '--')]))
       OR (a.alias_type = 'name' AND a.normalized = silver.normalize_name(q))
  ),
  best AS (
    SELECT DISTINCT ON (m.company_id) m.*
    FROM matches m
    ORDER BY m.company_id, m.rank, m.is_current DESC
  )
  SELECT b.company_id, c.name, b.matched_on, b.matched_alias, b.is_current, c.tracked
  FROM best b JOIN silver.companies c USING (company_id)
  ORDER BY b.rank, b.is_current DESC, c.tracked DESC, b.company_id
$$;
