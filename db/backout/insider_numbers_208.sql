-- Backout of 208_insider_numbers.sql (never a migration: README.md): silver.xml_number back to 054's
-- body (a number written without a leading zero, '.0959', is NULL again) and
-- silver.refresh_insider_filings to 059's (no `bad_number` finding); the findings' CHECK loses the
-- kind, and its rows go. Lines already refreshed keep their numbers until refreshed again. Run it
-- as the migration owner, the migrate login `tributary` (SET ROLE as below): run as postgres, a
-- function it re-creates would belong to postgres, and the non-superuser migrate login could never
-- replace it again. The guard below refuses any login that doesn't own the functions, and any
-- database where a newer backout hasn't run yet (README.md, Order). Independent of the gold chain;
-- before insider_queue_059.sql, never after.
--
--   sudo -u postgres psql -d tributary -v ON_ERROR_STOP=1 -1 -c 'SET ROLE tributary' -f insider_numbers_208.sql

BEGIN;
SET LOCAL lock_timeout = '10s';

-- guard (scripts/backout_guards.py writes it; db/backout/README.md, Order). It refuses, changing
-- nothing, unless every newer backout has run (newest first: none, this is the newest) and this one
-- hasn't, and unless the login owns the functions (the migrate login; header).
DO $guard$
DECLARE
    w record;
    fn_owner text;
BEGIN
    FOR w IN SELECT v.fn, v.want, to_regprocedure(v.fn) AS id FROM (VALUES
        ('silver.refresh_insider_filings(text[])', 'f4b1ff956962f35e758c24007b1fb494'),
        ('silver.xml_date(text)', '7766844ec2c1ed3f90e1892aa312530a'),
        ('silver.xml_number(text)', '6939406336b333804f1a2d22925c1d35')
    ) v(fn, want) LOOP
        SELECT pg_get_userbyid(p.proowner) INTO fn_owner FROM pg_proc p WHERE p.oid = w.id;
        IF fn_owner IS NOT NULL AND fn_owner <> current_user THEN
            RAISE EXCEPTION USING MESSAGE = format('run this as %s, the owner of %s (the '
                'migrate login), not as %s: see the header. Nothing was changed.', fn_owner, w.fn,
                current_user);
        END IF;
        IF w.want IS DISTINCT FROM (SELECT md5(p.prosrc) FROM pg_proc p WHERE p.oid = w.id) THEN
            RAISE EXCEPTION USING MESSAGE = format('%s is not where this backout starts: run '
                'the newer backouts first, newest first (%s), and this one only once. Nothing was '
                'changed.', w.fn, 'none, this is the newest');
        END IF;
    END LOOP;
END
$guard$;
-- end guard

DELETE FROM ops.insider_findings WHERE kind = 'bad_number';
ALTER TABLE ops.insider_findings DROP CONSTRAINT insider_findings_kind_check;
ALTER TABLE ops.insider_findings ADD CONSTRAINT insider_findings_kind_check
    CHECK (kind IN ('bad_date', 'several_values', 'not_well_formed', 'parse_failed'));

-- 054's silver.xml_number, copied unchanged
CREATE OR REPLACE FUNCTION silver.xml_number(v text) RETURNS numeric
LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE WHEN btrim(v) ~ '^-?[0-9]+(\.[0-9]+)?$' THEN btrim(v)::numeric END
$$;

-- 059's silver.refresh_insider_filings, copied unchanged
CREATE OR REPLACE FUNCTION silver.refresh_insider_filings(p_accessions text[]) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    n integer;
BEGIN
    DELETE FROM silver.insider_filings WHERE accession_no = ANY(p_accessions);
    -- 059: a refresh re-derives the findings too
    DELETE FROM ops.insider_findings WHERE accession_no = ANY(p_accessions);

    INSERT INTO ops.insider_findings (accession_no, kind)
    SELECT d.accession_no, 'not_well_formed'
    FROM bronze.ownership_documents d
    WHERE d.accession_no = ANY(p_accessions) AND NOT xml_is_well_formed_document(d.xml);

    WITH docs AS (
        SELECT d.accession_no, d.form, d.filed, d.xml::xml AS doc
        FROM bronze.ownership_documents d
        WHERE d.accession_no = ANY(p_accessions) AND xml_is_well_formed_document(d.xml)
    ),
    heads AS (
        SELECT d.accession_no, d.form, d.filed, d.doc, h.*
        FROM docs d,
             XMLTABLE('/ownershipDocument' PASSING d.doc COLUMNS
                 issuer_cik   text PATH '(issuer/issuerCik)[1]',
                 period       text PATH '(periodOfReport)[1]',
                 aff10b5_one  text PATH '(aff10b5One)[1]',
                 -- 059: repeats of what is read once (the first is taken)
                 several      text PATH 'count(issuer/issuerCik) > 1 or count(periodOfReport) > 1
                                         or count(aff10b5One) > 1
                                         or count(reportingOwner[count(reportingOwnerId/rptOwnerCik) > 1
                                                  or count(reportingOwnerId/rptOwnerName) > 1
                                                  or count(reportingOwnerRelationship/isDirector) > 1
                                                  or count(reportingOwnerRelationship/isOfficer) > 1
                                                  or count(reportingOwnerRelationship/officerTitle) > 1
                                                  or count(reportingOwnerRelationship/isTenPercentOwner) > 1
                                                  or count(reportingOwnerRelationship/isOther) > 1
                                                  or count(reportingOwnerRelationship/otherText) > 1]) > 0') h
    ),
    filings AS (
        INSERT INTO silver.insider_filings
            (accession_no, company_id, issuer_cik, form, filed, period_of_report, owners, aff10b5_one)
        SELECT h.accession_no, k.company_id, lpad(btrim(h.issuer_cik), 10, '0'), h.form, h.filed,
               silver.xml_date(h.period),
               coalesce((SELECT jsonb_agg(jsonb_build_object(
                             'cik', lpad(btrim(o.cik), 10, '0'), 'name', btrim(o.name),
                             'director', silver.xml_flag(o.director),
                             'officer', silver.xml_flag(o.officer),
                             'title', nullif(btrim(o.title), ''),
                             'ten_percent', silver.xml_flag(o.ten_percent),
                             'other', silver.xml_flag(o.other),
                             'other_text', nullif(btrim(o.other_text), '')) ORDER BY o.ord)
                         FROM XMLTABLE('/ownershipDocument/reportingOwner' PASSING h.doc COLUMNS
                                  ord          FOR ORDINALITY,
                                  cik          text PATH '(reportingOwnerId/rptOwnerCik)[1]',
                                  name         text PATH '(reportingOwnerId/rptOwnerName)[1]',
                                  director     text PATH '(reportingOwnerRelationship/isDirector)[1]',
                                  officer      text PATH '(reportingOwnerRelationship/isOfficer)[1]',
                                  title        text PATH '(reportingOwnerRelationship/officerTitle)[1]',
                                  ten_percent  text PATH '(reportingOwnerRelationship/isTenPercentOwner)[1]',
                                  other        text PATH '(reportingOwnerRelationship/isOther)[1]',
                                  other_text   text PATH '(reportingOwnerRelationship/otherText)[1]') o),
                        '[]'::jsonb),
               silver.xml_flag(h.aff10b5_one)
        FROM heads h
        JOIN silver.company_ciks k ON k.cik = lpad(btrim(h.issuer_cik), 10, '0')
        RETURNING 1
    )
    -- 059: findings of the header (a data-modifying CTE above runs whether or not it is read)
    INSERT INTO ops.insider_findings (accession_no, kind, detail)
    SELECT h.accession_no, 'bad_date', left('periodOfReport ' || btrim(h.period), 500)
    FROM heads h
    WHERE btrim(h.period) <> '' AND silver.xml_date(h.period) IS NULL
    UNION ALL
    SELECT h.accession_no, 'several_values', 'issuer, period or a reporting owner'
    FROM heads h
    WHERE h.several = 'true'
    ON CONFLICT (accession_no, kind) DO NOTHING;

    WITH lines AS (
        SELECT f.accession_no, f.company_id, t.*
        FROM silver.insider_filings f  -- only well formed documents reached it
        JOIN bronze.ownership_documents d ON d.accession_no = f.accession_no,
             XMLTABLE('/ownershipDocument/nonDerivativeTable/* | /ownershipDocument/derivativeTable/*'
                      PASSING (d.xml::xml) COLUMNS
                 line               FOR ORDINALITY,
                 element            text PATH 'local-name()',
                 security_title     text PATH '(securityTitle/value)[1]',
                 transaction_date   text PATH '(transactionDate/value)[1]',
                 code               text PATH '(transactionCoding/transactionCode)[1]',
                 equity_swap        text PATH '(transactionCoding/equitySwapInvolved)[1]',
                 shares             text PATH '(transactionAmounts/transactionShares/value)[1]',
                 price              text PATH '(transactionAmounts/transactionPricePerShare/value)[1]',
                 acquired_disposed  text PATH '(transactionAmounts/transactionAcquiredDisposedCode/value)[1]',
                 shares_after       text PATH '(postTransactionAmounts/sharesOwnedFollowingTransaction/value)[1]',
                 direct_indirect    text PATH '(ownershipNature/directOrIndirectOwnership/value)[1]',
                 nature             text PATH '(ownershipNature/natureOfOwnership/value)[1]',
                 exercise_price     text PATH '(conversionOrExercisePrice/value)[1]',
                 underlying_title   text PATH '(underlyingSecurity/underlyingSecurityTitle/value)[1]',
                 underlying_shares  text PATH '(underlyingSecurity/underlyingSecurityShares/value)[1]',
                 -- 059: repeats of what is read once (the first is taken)
                 several            text PATH 'count(securityTitle/value) > 1
                                               or count(transactionDate/value) > 1
                                               or count(transactionCoding/transactionCode) > 1
                                               or count(transactionCoding/equitySwapInvolved) > 1
                                               or count(transactionAmounts/transactionShares/value) > 1
                                               or count(transactionAmounts/transactionPricePerShare/value) > 1
                                               or count(transactionAmounts/transactionAcquiredDisposedCode/value) > 1
                                               or count(postTransactionAmounts/sharesOwnedFollowingTransaction/value) > 1
                                               or count(ownershipNature/directOrIndirectOwnership/value) > 1
                                               or count(ownershipNature/natureOfOwnership/value) > 1
                                               or count(conversionOrExercisePrice/value) > 1
                                               or count(underlyingSecurity/underlyingSecurityTitle/value) > 1
                                               or count(underlyingSecurity/underlyingSecurityShares/value) > 1') t
        WHERE f.accession_no = ANY(p_accessions)
          AND t.element IN ('nonDerivativeTransaction', 'nonDerivativeHolding',
                            'derivativeTransaction', 'derivativeHolding')
    ),
    inserted AS (
        INSERT INTO silver.insider_transactions
            (accession_no, line, company_id, kind, derivative, security_title, transaction_date, code,
             equity_swap, shares, price, acquired_disposed, shares_after, direct_indirect, nature,
             exercise_price, underlying_title, underlying_shares)
        SELECT l.accession_no, l.line::int, l.company_id,
               CASE WHEN l.element LIKE '%Holding' THEN 'holding' ELSE 'transaction' END,
               l.element LIKE 'derivative%', nullif(btrim(l.security_title), ''),
               silver.xml_date(l.transaction_date), nullif(btrim(l.code), ''),
               silver.xml_flag(l.equity_swap), silver.xml_number(l.shares),
               silver.xml_number(l.price),
               CASE WHEN btrim(l.acquired_disposed) IN ('A', 'D') THEN btrim(l.acquired_disposed) END,
               silver.xml_number(l.shares_after), nullif(btrim(l.direct_indirect), ''),
               nullif(btrim(l.nature), ''), silver.xml_number(l.exercise_price),
               nullif(btrim(l.underlying_title), ''), silver.xml_number(l.underlying_shares)
        FROM lines l
        RETURNING 1
    )
    -- 059: findings of the lines, one row per filing and kind
    INSERT INTO ops.insider_findings (accession_no, kind, detail)
    SELECT l.accession_no, 'bad_date',
           left(string_agg('line ' || l.line || ' transactionDate ' || btrim(l.transaction_date),
                           '; ' ORDER BY l.line), 500)
    FROM lines l
    WHERE btrim(l.transaction_date) <> '' AND silver.xml_date(l.transaction_date) IS NULL
    GROUP BY l.accession_no
    UNION ALL
    SELECT l.accession_no, 'several_values',
           left('lines ' || string_agg(l.line::text, ', ' ORDER BY l.line), 500)
    FROM lines l
    WHERE l.several = 'true'
    GROUP BY l.accession_no
    ON CONFLICT (accession_no, kind) DO UPDATE
        SET detail = left(ops.insider_findings.detail || '; ' || EXCLUDED.detail, 500);

    SELECT count(*) INTO n FROM silver.insider_filings WHERE accession_no = ANY(p_accessions);
    RETURN n;
END
$$;

COMMIT;
