-- The gate called a fact disagreeing when the filing printed it rounded down from a half (finding 149,
-- the final re-survey, 2026-12-04; db/DESIGN.md "234").
--
-- 167's gate agreed a printed occurrence when the silver value rounded to its printed precision
-- (silver.printed_round: Postgres round, a half away from zero) gave the printed number. The silver
-- value is itself a rounding: Adobe's 10-Q 0000796343-26-000156 tags diluted shares of 395,500,000
-- at decimals -5 and prints them twice, "395.5" (-5) in the earnings-per-share note and "395" (-6)
-- on the income statement. 395.5 rounds to 396, so the fact was 'd' (bool_or over occurrences),
-- served as "the filing prints another number", counted as a printed_mismatch warning on the
-- status page, and kept out of "stated by the filing". The two printings are consistent: 395.5 at
-- -5 is 395.45 to 395.55 million, 395 at -6 is 394.5 to 395.5, and the filer rounded about
-- 395.47 million down (XBRL International's interval rule for duplicate facts reads them alike).
--
-- silver.printed_agrees(value, printed, decimals): the printed number is within half a unit of its
-- printed precision of the value, both ends included (INF or none: equal). Every occurrence that
-- agreed by rounding still agrees (round(v, d) = p puts v within half a unit of p), so the rule
-- turns only disagreements into agreements. silver.gate_facts is 167's body with that one line
-- (marked 234); silver.gate_version() is 234.
--
-- The re-gate is scoped: ops.gate_backlog(234) counts a gate of 167 without a disagreement as
-- current (234 can change nothing in it), so the catch-up kind 'gate' re-gates only the filings
-- holding a disagreement, and the filings it gates for the first time as before. A later version
-- (p_version above 234) scopes nothing. Re-gated filings make their companies' financial checks
-- due (167's ops.company_backlog), which drops the printed_mismatch findings that rest on them.
--
-- Measured on hermes 2026-12-04, read-only: 126,187 gated filings, 104 with a disagreement (116
-- facts at 61 companies; 81 printed_mismatch findings). Re-judged over all their printed
-- occurrences, 103 facts in 96 filings at 54 companies agree under this rule (each a half-way
-- value with an exact printing elsewhere in its filing: Adobe, Paycom, FNB) and 13 in 8 filings at
-- 7 companies still disagree (TechCom's and Cannabis Bioscience's EPS of 0.000178 against
-- 0.0001779, Ingevity, Cheniere, Cummins, Astronics, Southside). The gate catch-up gates about
-- 3,000 filings in 25 s (ops.catchup_runs, 2026-11-29): the 104 take about a second and rewrite 104
-- rows of silver.fact_gates (~3 KB each); the 70 findings resting on half-way rows go with the
-- next check of their 54 companies.
--
-- Locks on hermes: a new function, CREATE OR REPLACE of silver.gate_facts, silver.gate_version and
-- ops.gate_backlog (catalog only; a running catch-up keeps its body). No db/backout file touches
-- them. Undo: 167's bodies of the three, which re-gates the 104 filings back.

SET LOCAL lock_timeout = '3s';

-- A printed number agrees with a value when it lies within half a unit of its printed precision,
-- both ends included: the value at its own decimals is a rounding too. INF or none: equal.
CREATE FUNCTION silver.printed_agrees(p_value numeric, p_printed numeric, p_decimals text)
RETURNS boolean
LANGUAGE plpgsql IMMUTABLE PARALLEL SAFE AS $$
BEGIN
    IF p_printed IS NULL OR p_value IS NULL THEN
        RETURN false;
    END IF;
    IF btrim(coalesce(p_decimals, '')) ~ '^-?[0-9]{1,2}$' THEN
        RETURN abs(p_value - p_printed)
               <= 0.5 * power(10::numeric, -(btrim(p_decimals)::integer));
    END IF;
    RETURN p_value = p_printed;
END
$$;

-- The gate's rule (167's header, 2, with 234's agreement).
CREATE OR REPLACE FUNCTION silver.gate_version() RETURNS integer
LANGUAGE sql STABLE PARALLEL SAFE AS 'SELECT 234';

-- 167's body; the edit is marked 234.
CREATE OR REPLACE FUNCTION silver.gate_facts(p_accessions text[]) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    acc text;
    v integer := silver.gate_version();
    n integer;
    total integer := 0;
BEGIN
    DELETE FROM silver.fact_disagreements WHERE accession_no = ANY(p_accessions);
    DELETE FROM silver.fact_gates WHERE accession_no = ANY(p_accessions);
    FOREACH acc IN ARRAY p_accessions LOOP
        WITH served AS MATERIALIZED (
            SELECT p.parser, p.parser_version, p.written_at, p.facts, d.form, d.cik
            FROM silver.printed_facts p
            JOIN bronze.filing_documents d ON d.accession_no = p.accession_no
            WHERE p.accession_no = acc
            ORDER BY p.parser = 'rust' DESC, p.written_at DESC
            LIMIT 1
        ), printed AS MATERIALIZED (
            SELECT e.j->>'k' AS section_key,
                   CASE WHEN position(':' IN e.j->>'c') > 0
                        THEN split_part(e.j->>'c', ':', 1) END AS prefix,
                   regexp_replace(e.j->>'c', '^.*:', '') AS tag,
                   e.j->>'m' AS unit, e.j->>'s' AS ps, e.j->>'e' AS pe, e.j->>'d' AS decimals,
                   (e.j->>'a')::integer AS a, (e.j->>'b')::integer AS b,
                   silver.printed_value(e.j->>'v', e.j->>'f', e.j->>'sc', e.j->>'sg') AS pv,
                   s.form
            FROM served s
            CROSS JOIN LATERAL jsonb_array_elements(s.facts) e(j)
        ), facts AS MATERIALIZED (
            SELECT f.cik, f.tag, f.taxonomy, f.unit, f.metric, f.period_start, f.period_end, f.value,
                   to_char(f.period_start, 'YYYY-MM-DD') AS ps,
                   to_char(f.period_end, 'YYYY-MM-DD') AS pe
            FROM silver.financial_facts f
            WHERE f.accession_no = acc AND EXISTS (SELECT 1 FROM served)
        ), matched AS (
            SELECT f.cik, f.tag, f.unit, f.ps, f.pe, f.taxonomy, p.prefix, p.section_key,
                   p.decimals, p.a, p.b, p.pv, p.form,
                   silver.printed_agrees(f.value, p.pv, p.decimals) AS agrees,  -- 234
                   count(*) FILTER (WHERE p.prefix = f.taxonomy)
                       OVER (PARTITION BY f.cik, f.tag, f.unit, f.ps, f.pe) AS own
            FROM facts f
            JOIN printed p ON p.tag = f.tag AND p.unit = f.unit AND p.pe = f.pe
                          AND p.ps IS NOT DISTINCT FROM f.ps
            WHERE position('[' IN f.tag) = 0
        ), candidates AS (
            SELECT * FROM matched WHERE own = 0 OR prefix = taxonomy
        ), verdicts AS MATERIALIZED (
            SELECT f.cik, f.tag, f.unit, f.metric, f.period_start, f.period_end, f.value,
                   CASE WHEN position('[' IN f.tag) > 0 THEN 'x'
                        WHEN count(c.cik) = 0 THEN 'n'
                        WHEN count(c.pv) = 0 THEN 'x'
                        WHEN bool_or(c.pv IS NOT NULL AND NOT c.agrees) THEN 'd'
                        ELSE 'a' END AS status,
                   CASE WHEN position('[' IN f.tag) > 0 THEN 'member'
                        WHEN count(c.cik) = 0 THEN 'not_printed'
                        WHEN count(c.pv) = 0 THEN 'format' END AS reason,
                   (array_agg(jsonb_build_object('k', c.section_key, 'a', c.a, 'b', c.b)
                              ORDER BY c.pv IS NOT NULL AND NOT c.agrees DESC,
                                       CASE WHEN c.form LIKE '10-K%' AND c.section_key = '8'
                                              OR c.form LIKE '10-Q%' AND c.section_key = 'I-1'
                                              OR c.form LIKE '20-F%' AND c.section_key = '18'
                                            THEN 0
                                            WHEN c.form LIKE '10-K%' AND c.section_key = '15'
                                              OR c.form LIKE '20-F%' AND c.section_key = '17'
                                            THEN 1 ELSE 2 END,
                                       CASE WHEN c.decimals = 'INF' THEN 99
                                            WHEN btrim(c.decimals) ~ '^-?[0-9]{1,2}$'
                                            THEN btrim(c.decimals)::integer
                                            ELSE -99 END DESC,
                                       c.a)
                        FILTER (WHERE c.section_key IS NOT NULL))[1] AS line,
                   (array_agg(c.pv ORDER BY c.section_key IS NULL, c.a)
                        FILTER (WHERE c.pv IS NOT NULL AND NOT c.agrees))[1] AS printed
            FROM facts f
            LEFT JOIN candidates c ON c.cik = f.cik AND c.tag = f.tag AND c.unit = f.unit
                                  AND c.pe = f.pe AND c.ps IS NOT DISTINCT FROM f.ps
            GROUP BY f.cik, f.tag, f.unit, f.metric, f.period_start, f.period_end, f.value
        ), gated AS (
            INSERT INTO silver.fact_gates (accession_no, cik, parser, parser_version, printed_at,
                                           gate_version, gated_at, facts, agrees, disagrees,
                                           not_located, not_applicable, lines)
            SELECT acc, s.cik, s.parser, s.parser_version, s.written_at, v, clock_timestamp(),
                   (SELECT count(*) FROM verdicts),
                   (SELECT count(*) FROM verdicts WHERE status = 'a'),
                   (SELECT count(*) FROM verdicts WHERE status = 'd'),
                   (SELECT count(*) FROM verdicts WHERE status = 'n'),
                   (SELECT count(*) FROM verdicts WHERE status = 'x'),
                   (SELECT coalesce(jsonb_agg(jsonb_strip_nulls(jsonb_build_object(
                               'c', x.cik, 't', x.tag, 'u', x.unit, 's', x.period_start,
                               'e', x.period_end, 'st', x.status, 'r', x.reason,
                               'k', x.line->>'k', 'a', (x.line->>'a')::integer,
                               'b', (x.line->>'b')::integer))
                           ORDER BY x.tag, x.unit, x.period_end, x.period_start, x.cik), '[]')
                    FROM verdicts x)
            FROM served s
            RETURNING facts
        )
        INSERT INTO silver.fact_disagreements (accession_no, cik, tag, unit, period_start,
                                               period_end, metric, value, printed, section_key,
                                               char_start, char_end)
        SELECT acc, x.cik, x.tag, x.unit, x.period_start, x.period_end, x.metric, x.value,
               x.printed, x.line->>'k', (x.line->>'a')::integer, (x.line->>'b')::integer
        FROM verdicts x
        WHERE x.status = 'd' AND EXISTS (SELECT 1 FROM gated);
        SELECT coalesce(sum(g.facts), 0) INTO n FROM silver.fact_gates g WHERE g.accession_no = acc;
        total := total + n;
    END LOOP;
    RETURN total;
END
$$;

-- 167's backlog, scoped at 234 (header): a gate of 167 without a disagreement is current.
CREATE OR REPLACE FUNCTION ops.gate_backlog(p_version integer)
RETURNS TABLE (accession_no text, filed date)
LANGUAGE sql STABLE AS $$
    SELECT d.accession_no, d.filed
    FROM (SELECT p.accession_no, max(p.written_at) AS written_at
          FROM silver.printed_facts p GROUP BY p.accession_no) p
    JOIN bronze.filing_documents d ON d.accession_no = p.accession_no
    WHERE NOT EXISTS (
          SELECT 1 FROM silver.fact_gates g
          WHERE g.accession_no = p.accession_no
            AND (g.gate_version = p_version
                 OR (p_version = 234 AND g.gate_version = 167 AND g.disagrees = 0))  -- 234
            AND g.printed_at >= p.written_at
            AND NOT EXISTS (SELECT 1 FROM silver.company_ciks k
                            JOIN ops.company_builds b ON b.kind = 'gold'
                                                     AND b.company_id = k.company_id
                            WHERE k.cik = d.cik AND b.built_at > g.gated_at))
$$;
