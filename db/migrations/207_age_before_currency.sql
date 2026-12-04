-- 207: an old figure, or a stale company's, reads old or stale in any currency (the third
-- re-survey, 2026-12-03). gold.reading (078; 155's body) tested "an amount in another currency"
-- right after "not applicable", before every rule of age, so a figure in euros or yen read
-- `other_currency` however old it was: the screener, company pages, watchlists, compare and peers
-- showed it in its currency as the company's figure, undated, beside current ones. Fresenius
-- Medical Care's TTM free cash flow at 2020-09-30 (EUR 3,337M, a 6-K) read so in December 2026.
-- On hermes (2026-12-03) 1,614 quarter and 1,274 TTM figures (320 and 403 companies) are old, and
-- 464 and 932 at 37 stale companies. Now `other_currency` applies only when the figure is neither:
-- an old one reads `old`, a stale company's `stale`, in the order a dollar figure's do, and the
-- readers give the figure's unit with every reading so the web shows it in its currency. A
-- current or `behind` amount in another currency reads `other_currency` as before; ratios have no
-- currency and are unchanged. Read time: nothing stored or rebuilt.
--
-- Locks on hermes: CREATE OR REPLACE of one function (catalog only). Backout:
-- db/backout/reading_207.sql (155's body).

SET LOCAL lock_timeout = '3s';

CREATE OR REPLACE FUNCTION gold.reading(p_company_id text, p_metric text, p_sic text, p_latest date,
                             p_period_end date, p_value numeric, p_inputs jsonb, p_unit text,
                             p_form text, p_equity numeric, p_currency text, p_recent boolean)
RETURNS TABLE (status text, reason text)
LANGUAGE sql STABLE PARALLEL SAFE SECURITY INVOKER AS $$
    SELECT CASE WHEN p_metric = ANY(gold.not_applicable_metrics(p_company_id, p_sic))
                    THEN 'not_applicable'
                -- 056: an amount in another currency is never compared with dollars; 207: unless
                -- it is old or its company stale, which it then reads as a dollar figure would
                -- (the readers give its unit)
                WHEN p_unit ~ '^[A-Z]{3}(/shares)?$' AND p_unit !~ '^USD'
                     AND gold.period_status(p_period_end, p_latest) IS DISTINCT FROM 'old'
                     AND NOT coalesce(gold.is_stale(p_latest, p_form, p_recent)
                                      AND p_value IS NOT NULL, false)
                    THEN 'other_currency'
                -- 069: no figure (or only an old one) because Tributary computes none here
                WHEN (p_value IS NULL OR gold.period_status(p_period_end, p_latest) = 'old')
                     AND p_latest IS NOT NULL AND gold.not_computed(p_metric, p_sic) IS NOT NULL
                    THEN 'not_computed'
                -- 155: a ratio this kind of company's figures don't make (a lender's gross margin)
                WHEN p_value IS NOT NULL AND gold.not_meaningful_for(p_metric, p_sic) IS NOT NULL
                    THEN 'not_meaningful'
                WHEN gold.not_meaningful(p_metric, p_value, p_inputs, p_equity,
                                         coalesce(p_currency, 'USD')) IS NOT NULL
                    THEN 'not_meaningful'
                -- 069: the company's latest period is long past; an old value stays old
                WHEN gold.is_stale(p_latest, p_form, p_recent) AND p_value IS NOT NULL
                     AND gold.period_status(p_period_end, p_latest) IS DISTINCT FROM 'old'
                    THEN 'stale'
                ELSE gold.period_status(p_period_end, p_latest) END,
           CASE WHEN p_metric = ANY(gold.not_applicable_metrics(p_company_id, p_sic))
                    THEN 'this is a bank: deposits are its debt and lending its operations, so '
                         'the figure has no comparable meaning'
                WHEN p_unit ~ '^[A-Z]{3}(/shares)?$' AND p_unit !~ '^USD'
                     AND gold.period_status(p_period_end, p_latest) IS DISTINCT FROM 'old'
                     AND NOT coalesce(gold.is_stale(p_latest, p_form, p_recent)
                                      AND p_value IS NOT NULL, false)  -- 207
                    THEN 'reported in ' || split_part(p_unit, '/', 1)
                         || ', so it isn''t sorted, filtered or averaged with US-dollar figures'
                WHEN (p_value IS NULL OR gold.period_status(p_period_end, p_latest) = 'old')
                     AND p_latest IS NOT NULL AND gold.not_computed(p_metric, p_sic) IS NOT NULL
                    THEN gold.not_computed(p_metric, p_sic)
                WHEN p_value IS NOT NULL AND gold.not_meaningful_for(p_metric, p_sic) IS NOT NULL
                    THEN gold.not_meaningful_for(p_metric, p_sic)  -- 155
                WHEN gold.not_meaningful(p_metric, p_value, p_inputs, p_equity,
                                         coalesce(p_currency, 'USD')) IS NOT NULL
                    THEN gold.not_meaningful(p_metric, p_value, p_inputs, p_equity,
                                             coalesce(p_currency, 'USD'))
                WHEN gold.is_stale(p_latest, p_form, p_recent) AND p_value IS NOT NULL
                     AND gold.period_status(p_period_end, p_latest) IS DISTINCT FROM 'old'
                    THEN 'this company''s latest figures here are for the period ended '
                         || to_char(p_latest, 'FMMon FMDD, YYYY') || ', and no report since has '
                         'reached Tributary, so they aren''t compared with current figures' END
$$;
